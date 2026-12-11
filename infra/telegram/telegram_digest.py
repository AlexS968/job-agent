"""Independent skills-digest delivery. Never edits the browsing message or retries an uncertain send."""

import html
import json
import re
import uuid
from telegram_shared import strict_json, integer
from telegram_browsing import units, clip, safe_url


def envelope(body):
    if not isinstance(body, str) or len(body.encode("utf-8")) > 512:
        raise ValueError("DIGEST_ENVELOPE_SIZE")
    value = strict_json(body)
    if not isinstance(value, dict) or set(value) != {"v", "kind", "digest_id", "generation"} \
            or type(value["v"]) is not int or value["v"] != 1 or value["kind"] != "SKILLS_DIGEST":
        raise ValueError("DIGEST_ENVELOPE")
    for key in ("digest_id", "generation"):
        if not isinstance(value[key], str) or str(uuid.UUID(value[key])) != value[key]:
            raise ValueError("DIGEST_ID")
    if len(body.encode("utf-8")) > 512:
        raise ValueError("DIGEST_ENVELOPE_SIZE")
    return value


COPY = {
    "en": ("New skills to assess", "From your eligible sample; not a suitability score.",
           "Open skills inventory", "More outstanding skills remain for a later eligible digest.", "Germany", "Austria"),
    "de": ("Neue Kenntnisse zur Einschätzung", "Aus Ihrer aktuellen Auswahl; kein Eignungswert.",
           "Kenntnisse einschätzen", "Weitere offene Kenntnisse bleiben für eine spätere passende Übersicht.", "Deutschland", "Österreich"),
    "ru": ("Новые навыки для оценки", "Из вашей текущей подборки; это не балл соответствия.",
           "Открыть оценку навыков", "Остальные навыки остаются для следующего подходящего уведомления.", "Германия", "Австрия"),
}


def render(claim, website):
    locale = claim.get("locale") if claim.get("locale") in COPY else "en"
    title, explanation, link, more, germany, austria = COPY[locale]
    items = claim.get("items")
    # The durable selected set must fit. Never silently omit a notified skill.
    if not isinstance(items, list) or not 1 <= len(items) <= 12:
        raise ValueError("DIGEST_ITEMS")
    lines = ["<b>" + title + "</b>", explanation]
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"]:
            raise ValueError("DIGEST_ITEM")
        profiles = item.get("profiles")
        if not isinstance(profiles, list) or not profiles or any(p not in ("alex-de", "alex-at") for p in profiles):
            raise ValueError("DIGEST_PROFILES")
        names = ", ".join(germany if p == "alex-de" else austria for p in profiles)
        short = clip(item["name"], 100)
        lines.append("• " + html.escape(short) + (" …" if short != item["name"] else "") + " · " + names)
    if claim.get("incomplete"):
        lines.append({"en":"Some source evidence is pending or unavailable; this is not an exhaustive skills list.",
                      "de":"Einige Quellenbelege fehlen oder sind ausstehend; dies ist keine vollständige Kenntnisliste.",
                      "ru":"Часть данных ещё недоступна; это не полный список навыков."}[locale])
    if claim.get("more"):
        lines.append(more)
    rows = [[{"text": link, "url": website.split("#",1)[0]+"#skills"}]] if safe_url(website) else []
    text = "\n".join(lines)
    # Telegram counts rendered UTF-16 units; escaped entities are not visible characters.
    if units(html.unescape(re.sub(r"<[^>]*>", "", text))) > 3500:
        raise ValueError("DIGEST_TEXT_SIZE")
    return {"text": text, "parse_mode": "HTML", "reply_markup": {"inline_keyboard": rows},
            "link_preview_options": {"is_disabled": True}}


class DigestDatabase:
    """Existing four browse EXECUTEs; no new runtime database privilege."""
    def __init__(self, client, cluster, database, secret, bot):
        self.client, self.cluster, self.database, self.secret, self.bot = client, cluster, database, secret, bot

    def call(self, operation, payload, **extra):
        if operation not in ("process", "claim", "reconcile", "complete"):
            raise ValueError("DIGEST_OPERATION")
        request = dict(payload, bot_id=self.bot, **extra)
        response = self.client.execute_statement(resourceArn=self.cluster, secretArn=self.secret,
            database=self.database, sql=f"SELECT public.telegram_browse_{operation}(CAST(:request AS jsonb))::text",
            parameters=[{"name": "request", "value": {"stringValue": json.dumps(request, separators=(",", ":"))}}])
        records = response.get("records", [])
        if len(records) != 1 or len(records[0]) != 1 or "stringValue" not in records[0][0]:
            raise ValueError("DIGEST_DB_SHAPE")
        result = strict_json(records[0][0]["stringValue"])
        if not isinstance(result, dict) or result.get("outcome") not in {
                "READY", "DISABLED", "CLAIMED", "ARMED", "SENT", "UNCERTAIN", "PENDING", "BUSY", "STALE", "FAILED", "CONFLICT"}:
            raise ValueError("DIGEST_DB_OUTCOME")
        return result


def deliver(worker, record, payload, deadline):
    """One fenced external send; uncertain database writes never authorize a blind HTTP retry."""
    if not worker.digest_enabled:
        return True
    if deadline - worker.monotonic() < 25:
        worker.defer(record)
        return False
    try:
        # Do not fetch a token when DB delivery is disabled or the job is terminal.
        from telegram_worker import sdk_client
        db = DigestDatabase(worker.rds or sdk_client("rds-data", 1, 3), worker.cluster,
                            worker.database_name, worker.secret, worker.bot_id)
        outcome = db.call("process", payload)["outcome"]
        if outcome in ("SENT", "UNCERTAIN", "DISABLED", "STALE", "FAILED", "CONFLICT"):
            return True
        if outcome != "READY":
            worker.defer(record)
            return False
        claim = db.call("claim", payload)
        if claim["outcome"] != "CLAIMED":
            return claim["outcome"] in ("SENT", "UNCERTAIN", "DISABLED", "STALE", "FAILED", "CONFLICT")
        token_id = claim["claim"]
        if str(uuid.UUID(token_id)) != token_id or not integer(claim.get("chat_id"), positive=True):
            raise ValueError("DIGEST_CLAIM")
        screen = render(claim, worker.website)
        token = worker.token()
        if deadline - worker.monotonic() < 15:
            worker.defer(record)
            return False
        # Any uncertain ARM result causes NO send. A redelivery never inherits this claim token.
        armed = db.call("reconcile", payload, claim=token_id, step="ARM")
        if armed["outcome"] != "ARMED":
            return armed["outcome"] in ("SENT", "UNCERTAIN", "DISABLED", "STALE", "FAILED", "CONFLICT")
        result, message, _retry, _category = worker.screen_sender(token, worker.bot_id, claim["chat_id"],
            screen, None, deadline - 5, worker.monotonic)
        if result not in ("DELIVERED", "PROVEN_NOT_DELIVERED", "AMBIGUOUS", "PERMANENT"):
            result, message = "AMBIGUOUS", None
        if result == "DELIVERED" and not integer(message, positive=True):
            result, message = "AMBIGUOUS", None
        if result != "DELIVERED":
            message = None
        for _ in range(3):
            if deadline - worker.monotonic() < 3:
                break
            try:
                completed = db.call("complete", payload, claim=token_id, result=result, message=message)
                return completed["outcome"] in ("SENT", "UNCERTAIN", "PENDING", "FAILED", "STALE", "CONFLICT")
            except Exception:
                continue
    except Exception:
        # Constant diagnostic; no actor IDs, tokens, body or database diagnostics.
        print("SKILLS_DIGEST_DEFERRED")
    worker.defer(record)
    return False
