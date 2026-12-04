"""Protected, human-operated Telegram configuration; no clients at import time."""

import argparse
import getpass
import json
import os
import pathlib
import re
import secrets
import sys
import urllib.error
import urllib.request

from telegram_shared import canonical_id


REGION = "us-east-1"
DATABASE = "job_agent"
USERNAME = "JobAgtBot"
BOT_TOKEN = "/job-agent/telegram/bot-token"
WEBHOOK_SECRET = "/job-agent/telegram/webhook-secret"
ADMISSION = "/job-agent/telegram/admission"
PARAMETERS = (BOT_TOKEN, WEBHOOK_SECRET, ADMISSION)
TOKEN_FORMAT = re.compile(r"([1-9][0-9]{0,18}):([A-Za-z0-9_-]{35,128})\Z")
SECRET_FORMAT = re.compile(r"[A-Za-z0-9_-]{1,256}\Z")
MAX_BODY = 16384


class Stopped(Exception):
    """Constant, safe failure at the operator boundary."""


def admission_value(ids):
    if not isinstance(ids, (list, tuple)) or not 1 <= len(ids) <= 16:
        raise Stopped("Invalid admission list")
    if any(not canonical_id(item) for item in ids) or len(set(ids)) != len(ids):
        raise Stopped("Invalid admission list")
    return json.dumps(sorted(ids, key=int), separators=(",", ":"))


def parse_admission(raw):
    try:
        ids = json.loads(raw)
    except (TypeError, ValueError):
        raise Stopped("Invalid admission list") from None
    admission_value(ids)
    return set(ids)


def token_value(raw, bot_id):
    match = TOKEN_FORMAT.fullmatch(raw or "")
    if not canonical_id(bot_id) or match is None or match.group(1) != bot_id:
        raise Stopped("Bot token differs from verified bot identity")
    return raw


def common_preflight(sts, region, account):
    if region != REGION or not re.fullmatch(r"[0-9]{12}", account or ""):
        raise Stopped("Reviewed AWS target differs")
    if sts.get_caller_identity().get("Account") != account:
        raise Stopped("Reviewed AWS target differs")


def db_call(rds, cluster, migrator, sql, parameters=()):
    return rds.execute_statement(resourceArn=cluster, secretArn=migrator,
                                 database=DATABASE, sql=sql, parameters=list(parameters))


def db_text(response):
    rows = response.get("records")
    if not isinstance(rows, list) or len(rows) != 1 or len(rows[0]) != 1:
        raise Stopped("Database preflight differs")
    value = rows[0][0].get("stringValue")
    if not isinstance(value, str):
        raise Stopped("Database preflight differs")
    return value


def db_preflight(clusters, rds, account, cluster, migrator):
    if not cluster.startswith(f"arn:aws:rds:{REGION}:{account}:cluster:") or not migrator.startswith(
            f"arn:aws:secretsmanager:{REGION}:{account}:secret:"):
        raise Stopped("Reviewed database target differs")
    found = clusters.describe_db_clusters(DBClusterIdentifier=cluster).get("DBClusters", [])
    if len(found) != 1 or found[0].get("DBClusterArn") != cluster or \
            found[0].get("DatabaseName") != DATABASE or \
            found[0].get("Status") != "available" or \
            found[0].get("HttpEndpointEnabled") is not True:
        raise Stopped("Reviewed database target differs")
    if db_text(db_call(rds, cluster, migrator, "SELECT current_user::text")) != "job_agent_migrator":
        raise Stopped("Reviewed database credential differs")
    count = db_text(db_call(rds, cluster, migrator,
        "SELECT count(*)::text FROM flyway_schema_history "
        "WHERE version IN ('34','35','36','37') AND success"))
    if count != "4":
        raise Stopped("Telegram migrations are not verified")


def parameter(ssm, name):
    response = ssm.get_parameter(Name=name, WithDecryption=True)
    item = response.get("Parameter", {})
    if item.get("Name") != name or item.get("Type") != "SecureString" or \
            not isinstance(item.get("Value"), str):
        raise Stopped("Protected parameter differs")
    return item["Value"]


def existing_parameter(ssm, name):
    try:
        return parameter(ssm, name)
    except Exception as error:
        code = getattr(error, "response", {}).get("Error", {}).get("Code")
        if code == "ParameterNotFound":
            return None
        raise Stopped("Protected parameter cannot be inspected") from None


def put_parameter(ssm, name, value, *, overwrite):
    prior = existing_parameter(ssm, name)
    if prior is not None:
        if prior == value:
            return "REPLAY"
        if not overwrite:
            raise Stopped("Existing protected parameter requires separate review")
    elif overwrite:
        raise Stopped("Admission parameter must already exist")
    try:
        ssm.put_parameter(Name=name, Value=value, Type="SecureString", Tier="Standard",
                          KeyId="alias/aws/ssm", Overwrite=overwrite)
    except Exception:
        # A lost response may have committed; compare only while the original is in memory.
        try:
            if parameter(ssm, name) == value:
                return "VERIFIED"
        except Exception:
            pass
        raise Stopped("Protected parameter outcome uncertain; inspect before retry") from None
    if parameter(ssm, name) != value:
        raise Stopped("Protected parameter read-back differs")
    return "OK"


def create_webhook_secret(ssm):
    prior = existing_parameter(ssm, WEBHOOK_SECRET)
    if prior is not None:
        if not SECRET_FORMAT.fullmatch(prior):
            raise Stopped("Existing protected parameter requires separate review")
        return "REPLAY"
    return put_parameter(ssm, WEBHOOK_SECRET, secrets.token_urlsafe(32), overwrite=False)


ADMISSION_SQL = """
SELECT DISTINCT x.user_id::text, x.role FROM (
 SELECT i.telegram_user_id AS user_id, a.role
 FROM public.account_external_identities i
 JOIN public.agent_accounts a ON a.id=i.account_id
 WHERE a.state='ACTIVE' AND i.provider='TELEGRAM' AND i.state='ACTIVE'
   AND i.issuer=:bot
 UNION
 SELECT l.expected_telegram_user_id AS user_id, a.role
 FROM public.telegram_account_links l
 JOIN public.agent_accounts a ON a.id=l.account_id
 WHERE a.state='ACTIVE' AND l.bot_id=:bot
   AND ((l.state='ISSUED' AND l.capture_deadline > statement_timestamp())
     OR (l.state='CAPTURED' AND l.confirmation_deadline > statement_timestamp()))
) x
"""


def db_expected(rds, cluster, migrator, bot_id):
    response = db_call(rds, cluster, migrator, ADMISSION_SQL,
                       ({"name": "bot", "value": {"stringValue": bot_id}},))
    rows = response.get("records")
    if not isinstance(rows, list):
        raise Stopped("Admission query differs")
    ids = set()
    roles = {"OWNER": set(), "TESTER": set()}
    for row in rows:
        if not isinstance(row, list) or len(row) != 2 or not canonical_id(row[0].get("stringValue")) or \
                row[1].get("stringValue") not in roles:
            raise Stopped("Admission query differs")
        user = row[0]["stringValue"]
        ids.add(user)
        roles[row[1]["stringValue"]].add(user)
    return ids, {role: len(users) for role, users in roles.items()}


def db_ids(rds, cluster, migrator, bot_id):
    return db_expected(rds, cluster, migrator, bot_id)[0]


def verify_admission(ssm, rds, cluster, migrator, bot_id):
    current = parse_admission(parameter(ssm, ADMISSION))
    expected, roles = db_expected(rds, cluster, migrator, bot_id)
    missing, extra = expected - current, current - expected
    if missing:
        raise Stopped("Admission missing expected entries")
    return len(expected), len(extra), roles


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise Stopped("Telegram response differs")


def post_json(url, payload, opener=None):
    opener = opener or urllib.request.build_opener(NoRedirect())
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    request = urllib.request.Request(url, data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with opener.open(request, timeout=5) as response:
            if response.status != 200:
                raise Stopped("Telegram request failed")
            raw = response.read(MAX_BODY + 1)
    except Exception:
        raise Stopped("Telegram request outcome uncertain") from None
    if len(raw) > MAX_BODY:
        raise Stopped("Telegram response differs")
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        raise Stopped("Telegram response differs") from None
    if not isinstance(value, dict) or value.get("ok") is not True:
        raise Stopped("Telegram response differs")
    return value.get("result")


def telegram_method(token, method, data=None, sender=post_json):
    if method not in ("getMe", "setWebhook", "getWebhookInfo", "deleteWebhook", "setMyCommands", "getMyCommands"):
        raise Stopped("Unsupported Telegram operation")
    return sender(f"https://api.telegram.org/bot{token}/{method}", data or {})


def verify_bot(token, bot_id, sender=post_json):
    result = telegram_method(token, "getMe", sender=sender)
    if not isinstance(result, dict) or result.get("is_bot") is not True or \
            type(result.get("id")) is not int or str(result["id"]) != bot_id or \
            result.get("username") != USERNAME:
        raise Stopped("Verified bot identity differs")


def reviewed_endpoint(api, api_id, endpoint):
    if not re.fullmatch(r"[a-z0-9]{10}", api_id or ""):
        raise Stopped("Reviewed API identity differs")
    expected = f"https://{api_id}.execute-api.{REGION}.amazonaws.com/telegram/webhook"
    if endpoint != expected:
        raise Stopped("Reviewed webhook endpoint differs")
    actual = api.get_api(ApiId=api_id)
    if actual.get("ApiId") != api_id or actual.get("ApiEndpoint") != expected.rsplit("/telegram/webhook", 1)[0] or \
            actual.get("ProtocolType") != "HTTP":
        raise Stopped("Reviewed API identity differs")
    return expected


def webhook_info(token, sender=post_json):
    result = telegram_method(token, "getWebhookInfo", sender=sender)
    if not isinstance(result, dict) or not isinstance(result.get("url"), str):
        raise Stopped("Webhook inspection differs")
    return result


def register_webhook(token, secret, endpoint, sender=post_json):
    payload = {"url": endpoint, "allowed_updates": ["message", "callback_query"],
               "max_connections": 2, "drop_pending_updates": False,
               "secret_token": secret}
    for _ in range(2):
        try:
            result = telegram_method(token, "setWebhook", payload, sender=sender)
            if result is True:
                break
        except Stopped:
            pass
    info = webhook_info(token, sender)
    if info.get("url") != endpoint or info.get("allowed_updates") != ["message", "callback_query"] or \
            info.get("max_connections") != 2:
        raise Stopped("Webhook read-back differs")
    return "VERIFIED"


def configure_commands(token, sender=post_json):
    """Explicit human-operated release step; no API call during development."""
    descriptions = {
        "en": ("Open menu", "Connection status", "Help and language"),
        "de": ("Menü öffnen", "Verbindungsstatus", "Hilfe und Sprache"),
        "ru": ("Открыть меню", "Статус подключения", "Помощь и язык"),
    }
    for language in ("", "en", "de", "ru"):
        commands = [{"command": key, "description": text} for key, text in
                    zip(("start", "status", "help"), descriptions.get(language, descriptions["en"]))]
        payload = {"commands": commands, "language_code": language, "scope": {"type": "all_private_chats"}}
        if telegram_method(token, "setMyCommands", payload, sender) is not True:
            raise Stopped("Command configuration differs")
        observed = telegram_method(token, "getMyCommands", {"language_code": language,
            "scope": {"type": "all_private_chats"}}, sender)
        if observed != commands:
            raise Stopped("Command read-back differs")
    return "VERIFIED"


def delete_webhook(token, sender=post_json):
    for _ in range(2):
        try:
            result = telegram_method(token, "deleteWebhook",
                                     {"drop_pending_updates": False}, sender=sender)
            if result is True:
                break
        except Stopped:
            pass
    if webhook_info(token, sender).get("url") != "":
        raise Stopped("Webhook shutdown read-back differs")
    return "VERIFIED"


def probe(endpoint, secret, *, wrong, opener=None):
    # Distinct probe values avoid accidental replay. Unsupported events cannot enqueue work.
    value = ("invalid-probe-secret" if secret != "invalid-probe-secret"
             else "invalid-probe-secret-2") if wrong else secret
    body = json.dumps({"update_id": 0, "edited_message": {"message_id": 1}}).encode()
    request = urllib.request.Request(endpoint, data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "X-Telegram-Bot-Api-Secret-Token": value})
    opener = opener or urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=5) as response:
            status, raw = response.status, response.read(1025)
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read(1025)
    except Exception:
        raise Stopped("Protected endpoint probe failed") from None
    if len(raw) > 1024 or status != (403 if wrong else 200) or \
            (not wrong and raw not in (b"", b"{}")):
        raise Stopped("Protected endpoint probe differs")
    return "VERIFIED"


def operator_session():
    page = pathlib.Path(__file__).resolve().parents[1] / "page"
    sys.path.insert(0, str(page))
    import prepare_reader
    return prepare_reader.credential_session()


def main(argv=None, *, session_factory=operator_session, hidden=getpass.getpass):
    parser = argparse.ArgumentParser(description="Protected Telegram operator tool")
    parser.add_argument("operation", choices=("create-token", "create-secret", "create-admission",
        "update-admission", "verify-admission", "verify-bot", "register", "inspect", "probe",
        "shutdown", "configure-commands"))
    args = parser.parse_args(argv)
    account = os.environ.get("PAGE_EXPECTED_ACCOUNT_ID")
    bot_id = os.environ.get("TELEGRAM_BOT_ID")
    api_id = os.environ.get("TELEGRAM_API_ID")
    endpoint = os.environ.get("TELEGRAM_WEBHOOK_URL")
    if not canonical_id(bot_id):
        raise Stopped("Verified bot ID is required")
    session = session_factory()
    sts = session.client("sts", region_name=REGION)
    common_preflight(sts, session.region_name, account)
    ssm = session.client("ssm", region_name=REGION)
    if args.operation == "create-token":
        value = token_value(hidden("Bot token: "), bot_id)
        prior = existing_parameter(ssm, BOT_TOKEN)
        if prior is not None:
            token_value(prior, bot_id)
        outcome = put_parameter(ssm, BOT_TOKEN, value, overwrite=False)
    elif args.operation == "create-secret":
        outcome = create_webhook_secret(ssm)
    elif args.operation in ("create-admission", "update-admission", "verify-admission"):
        cluster = os.environ.get("PAGE_CLUSTER_ARN", "")
        migrator = os.environ.get("PAGE_MIGRATOR_SECRET_ARN", "")
        clusters = session.client("rds", region_name=REGION)
        rds = session.client("rds-data", region_name=REGION)
        db_preflight(clusters, rds, account, cluster, migrator)
        if args.operation == "verify-admission":
            expected, extra, roles = verify_admission(ssm, rds, cluster, migrator, bot_id)
            print(f"expected_count={expected} owner_count={roles['OWNER']} "
                  f"tester_count={roles['TESTER']} extra_count={extra}")
            return 0
        raw = hidden("Admission IDs (comma-separated): ")
        ids = raw.split(",")
        value = admission_value(ids)
        if not db_ids(rds, cluster, migrator, bot_id) <= set(ids):
            raise Stopped("Admission missing expected entries")
        prior = existing_parameter(ssm, ADMISSION)
        if prior is not None:
            parse_admission(prior)
        outcome = put_parameter(ssm, ADMISSION, value,
                                overwrite=args.operation == "update-admission")
    else:
        token = token_value(parameter(ssm, BOT_TOKEN), bot_id)
        verify_bot(token, bot_id)
        if args.operation == "verify-bot":
            outcome = "VERIFIED"
        elif args.operation == "configure-commands":
            outcome = configure_commands(token)
        elif args.operation == "shutdown":
            outcome = delete_webhook(token)
        elif args.operation == "inspect":
            info = webhook_info(token)
            pending = info.get("pending_update_count", 0)
            if type(pending) is not int or pending < 0:
                raise Stopped("Webhook inspection differs")
            print(f"configured={bool(info['url'])} pending_count={pending}")
            return 0
        else:
            api = session.client("apigatewayv2", region_name=REGION)
            reviewed_endpoint(api, api_id, endpoint)
            secret = parameter(ssm, WEBHOOK_SECRET)
            if not SECRET_FORMAT.fullmatch(secret):
                raise Stopped("Protected parameter differs")
            if args.operation == "register":
                outcome = register_webhook(token, secret, endpoint)
            else:
                probe(endpoint, secret, wrong=True)
                outcome = probe(endpoint, secret, wrong=False)
    print(f"outcome={outcome}")
    return 0


def safe_main(argv=None, **kwargs):
    try:
        return main(argv, **kwargs)
    except KeyboardInterrupt:
        print("Telegram operator action interrupted; inspect state before retry.", file=sys.stderr)
        return 130
    except Exception:
        print("Telegram operator action stopped; inspect reviewed state before retry.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(safe_main())
