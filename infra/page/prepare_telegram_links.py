"""Protected B1 operator commands. Never use this credential in a runtime worker."""

import argparse
from datetime import datetime, timezone
import getpass
import hashlib
import os
import re
import secrets
import sys
import uuid

import prepare_accounts

OPERATIONS = ("owner-account", "create-tester", "issue", "inspect", "cancel",
              "cancel-open", "confirm",
              "disconnect-owner", "revoke-tester")
BOT_RE = re.compile(r"[1-9][0-9]*\Z")
USER_MAX = 9223372036854775807


def identifier(value):
    return str(uuid.UUID(value)) if value and str(uuid.UUID(value)) == value.lower() else invalid()


def invalid():
    raise ValueError("Invalid operator input")


def positive_id(value):
    if not BOT_RE.fullmatch(value or "") or int(value) > USER_MAX:
        invalid()
    return value


def absolute_expiry(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        invalid()
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")


def sql_value(result, position=0):
    rows = result.get("records", [])
    if len(rows) != 1 or len(rows[0]) <= position:
        raise RuntimeError("Unexpected database result")
    field = rows[0][position]
    if field.get("isNull"):
        return None
    return field.get("stringValue") or str(field.get("longValue")) if field else None


def execute(rds, cluster, secret, sql, parameters=()):
    return prepare_accounts.call(rds, cluster, secret, sql, parameters)


def p(name, value):
    return prepare_accounts.param(name, value)


def preflight(sts, clusters, cognito, rds, values):
    prepare_accounts.preflight(sts, clusters, cognito, rds, *values)
    account, cluster, migrator, *_ = values
    version = execute(rds, cluster, migrator,
        "SELECT count(*)::text FROM flyway_schema_history WHERE version = '35' AND success")
    if sql_value(version) != "1":
        raise RuntimeError("V35 migration is not verified")
    if not cluster.startswith(f"arn:aws:rds:us-east-1:{account}:cluster:"):
        raise RuntimeError("Reviewed cluster differs")


def run_operation(rds, cluster, secret, operation, *, account=None, link=None,
                  key=None, expiry=None, bot=None, bot_username=None, user=None, purpose=None,
                  owner_issuer=None, owner_subject=None,
                  read_code=getpass.getpass, token_factory=lambda: secrets.token_urlsafe(32)):
    if operation == "owner-account":
        if not owner_issuer or not owner_subject:
            invalid()
        result = execute(rds, cluster, secret,
            "SELECT account_id::text FROM public.account_actor_for_cognito("
            ":issuer,:subject,'alex-de','BROWSE')",
            (p("issuer", owner_issuer), p("subject", owner_subject)))
        return "OK", {"account_id": sql_value(result)}
    if operation == "create-tester":
        result = execute(rds, cluster, secret,
            "SELECT outcome, account_id::text, feedback_namespace FROM "
            "public.telegram_create_tester(CAST(:key AS uuid),CAST(:expiry AS timestamptz))",
            (p("key", identifier(key)), p("expiry", absolute_expiry(expiry))))
        outcome = sql_value(result)
        if outcome not in ("OK", "REPLAY"):
            return outcome, None
        return outcome, {"account_id": sql_value(result, 1), "namespace": sql_value(result, 2)}
    if operation == "issue":
        account = identifier(account)
        bot = positive_id(bot)
        user = positive_id(user)
        if purpose not in ("OWNER_CONNECT", "TESTER_CONNECT"):
            invalid()
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,31}", bot_username or ""):
            invalid()
        raw = token_factory()
        if not isinstance(raw, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", raw):
            invalid()
        digest = hashlib.sha256(raw.encode("ascii")).hexdigest()
        result = execute(rds, cluster, secret,
            "SELECT outcome,link_id::text,capture_deadline::text FROM "
            "public.telegram_issue_link(CAST(:account AS uuid),:bot,:purpose,CAST(:user AS bigint),decode(:digest,'hex'))",
            (p("account", account), p("bot", bot), p("purpose", purpose),
             p("user", user), p("digest", digest)))
        outcome = sql_value(result)
        if outcome != "OK":
            return outcome, None
        return "OK", {"link_id": sql_value(result, 1), "capture_deadline": sql_value(result, 2),
                      "deep_link": f"https://t.me/{bot_username}?start={raw}"}
    link = identifier(link) if operation in ("inspect", "cancel", "confirm") else None
    if operation == "inspect":
        result = execute(rds, cluster, secret,
            "SELECT outcome,state,capture_deadline::text,confirmation_deadline::text,"
            "attempts_remaining::text FROM public.telegram_inspect_link(CAST(:link AS uuid))", (p("link", link),))
        outcome = sql_value(result)
        return outcome, ({"state": sql_value(result, 1), "capture_deadline": sql_value(result, 2),
                          "confirmation_deadline": sql_value(result, 3),
                          "attempts_remaining": sql_value(result, 4)} if outcome == "OK" else None)
    if operation == "cancel":
        result = execute(rds, cluster, secret,
            "SELECT public.telegram_cancel_link(CAST(:link AS uuid))", (p("link", link),))
    elif operation == "cancel-open":
        result = execute(rds, cluster, secret,
            "SELECT public.telegram_cancel_open_link(CAST(:account AS uuid))",
            (p("account", identifier(account)),))
    elif operation == "confirm":
        bot = positive_id(bot)
        user = positive_id(user)
        if purpose not in ("OWNER_CONNECT", "TESTER_CONNECT"):
            invalid()
        code = read_code("Confirmation code: ")
        if not re.fullmatch(r"[0-9a-f]{64}", code or ""):
            invalid()
        result = execute(rds, cluster, secret,
            "SELECT public.telegram_confirm_link(CAST(:link AS uuid),:bot,:purpose,CAST(:user AS bigint),:code)",
            (p("link", link), p("bot", bot), p("purpose", purpose), p("user", user), p("code", code)))
    elif operation in ("disconnect-owner", "revoke-tester"):
        account = identifier(account)
        function = ("telegram_disconnect_owner" if operation == "disconnect-owner"
                    else "telegram_revoke_tester")
        result = execute(rds, cluster, secret,
            f"SELECT public.{function}(CAST(:account AS uuid))", (p("account", account),))
    else:
        invalid()
    return sql_value(result), None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Protected Telegram account linking")
    parser.add_argument("operation", choices=OPERATIONS)
    parser.add_argument("--account")
    parser.add_argument("--link")
    parser.add_argument("--key")
    parser.add_argument("--expiry")
    parser.add_argument("--bot")
    parser.add_argument("--bot-username")
    parser.add_argument("--user")
    parser.add_argument("--purpose")
    args = parser.parse_args(argv)
    if args.operation in ("issue", "confirm"):
        configured_bot = os.environ.get("TELEGRAM_EXPECTED_BOT_ID")
        if not configured_bot or args.bot != configured_bot:
            raise RuntimeError("Configured bot identity differs")
        if args.operation == "issue" and args.bot_username != os.environ.get("TELEGRAM_BOT_USERNAME"):
            raise RuntimeError("Configured bot destination differs")
    required = ("PAGE_EXPECTED_ACCOUNT_ID", "PAGE_CLUSTER_ARN", "PAGE_MIGRATOR_SECRET_ARN",
                "PAGE_READER_SECRET_ARN", "PAGE_FEEDBACK_WRITER_SECRET_ARN", "PAGE_OWNER_ISSUER",
                "PAGE_OWNER_SUB", "PAGE_OWNER_USER_POOL_ID")
    values = tuple(os.environ.get(name) for name in required)
    if not all(values):
        raise RuntimeError("Reviewed target and verified owner evidence are required")
    import prepare_reader
    session = prepare_reader.credential_session()
    sts, clusters, cognito, rds = (session.client(name) for name in
                                   ("sts", "rds", "cognito-idp", "rds-data"))
    preflight(sts, clusters, cognito, rds, values)
    outcome, detail = run_operation(rds, values[1], values[2], args.operation,
        account=args.account, link=args.link, key=args.key, expiry=args.expiry,
        bot=args.bot, bot_username=args.bot_username, user=args.user, purpose=args.purpose,
        owner_issuer=values[5], owner_subject=values[6])
    if outcome not in ("OK", "REPLAY"):
        print(f"Operation stopped: {outcome}", file=sys.stderr)
        return 1
    if detail:
        for name, value in detail.items():
            print(f"{name}={value}")
    print(f"outcome={outcome}")
    return 0


def safe_main(argv=None):
    try:
        return main(argv)
    except Exception:
        print("Telegram account operation stopped; inspect reviewed metadata before retrying.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(safe_main())
