"""FIFO Telegram connection worker. B2c packages shared, HTTP and copy modules."""

import json
import os
import re
import time
import uuid

from telegram_shared import canonical_id, expired, integer, parse_payload, timing
from telegram_http import send_message, send_screen, answer_callback, delete_command
from telegram_browsing import render_screen
from telegram_messages import MESSAGES, render

CODE = re.compile(r"[0-9a-f]{64}\Z")
TOKEN = re.compile(r"([1-9][0-9]*):([A-Za-z0-9_-]{1,256})\Z")
SQL = {
    "process": ("SELECT * FROM public.telegram_process_update(:bot,:upd,:kind,decode(:digest,'hex'),:usr,:chat)", 5),
    "reconcile": ("SELECT * FROM public.telegram_reconcile_update(:bot,:upd,:kind,decode(:digest,'hex'),:usr,:chat)", 2),
    "claim": ("SELECT * FROM public.telegram_claim_reply(:bot,:upd,:kind,decode(:digest,'hex'),:usr,:chat,CAST(:cap AS uuid))", 4),
    "complete": ("SELECT public.telegram_complete_reply(:bot,:upd,:kind,decode(:digest,'hex'),:usr,:chat,CAST(:claim AS uuid),:result,:message)", 1),
}
TERMINAL = frozenset(("SENT", "UNCERTAIN", "FAILED_PERMANENT"))
CLAIM_ACK = TERMINAL | {"SILENT", "LIMIT_REACHED", "MISMATCH", "INVALID", "CONFLICT", "NOT_FOUND"}


def diagnostic(code):
    print("TELEGRAM_WORKER_" + code)


def sdk_client(service, connect_timeout, read_timeout):
    import boto3
    from botocore.config import Config
    return boto3.client(service, config=Config(connect_timeout=connect_timeout,
        read_timeout=read_timeout, retries={"total_max_attempts": 1}))


def value(field):
    if not isinstance(field, dict) or len(field) != 1:
        raise ValueError("DATA_API_FIELD")
    if field.get("isNull") is True:
        return None
    if "stringValue" in field and isinstance(field["stringValue"], str):
        return field["stringValue"]
    if "longValue" in field and integer(field["longValue"]):
        return field["longValue"]
    raise ValueError("DATA_API_FIELD")


class Database:
    def __init__(self, client, cluster, database, secret):
        self.client, self.cluster, self.database, self.secret = client, cluster, database, secret

    def call(self, operation, payload, **extra):
        statement, width = SQL[operation]
        digest = payload.get("token_digest")
        parameters = [
            {"name": "bot", "value": {"stringValue": payload["bot_id"]}},
            {"name": "upd", "value": {"longValue": payload["update_id"]}},
            {"name": "kind", "value": {"stringValue": payload["kind"]}},
            {"name": "digest", "value": {"stringValue": digest} if digest is not None else {"isNull": True}},
            {"name": "usr", "value": {"longValue": payload["user_id"]}},
            {"name": "chat", "value": {"longValue": payload["private_chat_id"]}},
        ]
        if operation == "claim":
            parameters.append({"name": "cap", "value": {"stringValue": extra["cap"]}
                if extra.get("cap") else {"isNull": True}})
        elif operation == "complete":
            parameters.extend((
                {"name": "claim", "value": {"stringValue": extra["claim"]}},
                {"name": "result", "value": {"stringValue": extra["result"]}},
                {"name": "message", "value": {"longValue": extra["message"]}
                    if extra.get("message") is not None else {"isNull": True}},
            ))
        response = self.client.execute_statement(resourceArn=self.cluster, secretArn=self.secret,
            database=self.database, sql=statement, parameters=parameters)
        records = response.get("records") if isinstance(response, dict) else None
        if not isinstance(records, list) or len(records) != 1 \
                or not isinstance(records[0], list) or len(records[0]) != width:
            raise ValueError("DATA_API_SHAPE")
        result = tuple(value(field) for field in records[0])
        if operation == "process":
            outcome, key, locale, code, cap = result
            if outcome not in ("OK", "REPLAY", "SILENT", "INVALID", "CONFLICT"):
                raise ValueError("DATA_API_OUTCOME")
            if outcome == "OK":
                if key not in MESSAGES.get(locale, {}) or (key == "CONNECTION_CODE") != \
                        (isinstance(code, str) and CODE.fullmatch(code) is not None):
                    raise ValueError("DATA_API_PROCESS")
                if key == "CONNECTION_CODE":
                    try:
                        uuid.UUID(cap)
                    except (ValueError, TypeError, AttributeError):
                        raise ValueError("DATA_API_PROCESS") from None
                elif cap is not None:
                    raise ValueError("DATA_API_PROCESS")
            elif any(part is not None for part in result[1:]):
                raise ValueError("DATA_API_PROCESS")
        elif operation == "reconcile":
            if result[0] == "FOUND":
                if result[1] not in ("PENDING", "SENDING") and result[1] not in TERMINAL:
                    raise ValueError("DATA_API_RECONCILE")
            elif result[0] not in ("NOT_FOUND", "CONFLICT", "INVALID") or result[1] is not None:
                raise ValueError("DATA_API_RECONCILE")
        elif operation == "claim":
            outcome, claim_id, key, locale = result
            if outcome == "OK":
                if key not in MESSAGES.get(locale, {}):
                    raise ValueError("DATA_API_CLAIM")
                try:
                    uuid.UUID(claim_id)
                except (ValueError, TypeError, AttributeError):
                    raise ValueError("DATA_API_CLAIM") from None
            elif outcome not in CLAIM_ACK or any(part is not None for part in result[1:]):
                raise ValueError("DATA_API_CLAIM")
        elif result[0] not in ("PENDING", "STALE", "INVALID", "NOT_FOUND", "CONFLICT") \
                and result[0] not in TERMINAL:
            raise ValueError("DATA_API_COMPLETE")
        return result


class BrowseDatabase(Database):
    def call(self, operation, payload, **extra):
        if operation not in ("process", "reconcile", "claim", "complete"):
            raise ValueError("BROWSE_OPERATION")
        response = self.client.execute_statement(resourceArn=self.cluster, secretArn=self.secret,
            database=self.database,
            sql=f"SELECT public.telegram_browse_{operation}(CAST(:request AS jsonb))::text",
            parameters=[{"name": "request", "value": {"stringValue": json.dumps(payload, separators=(",", ":"))}}])
        records = response.get("records") if isinstance(response, dict) else None
        if not isinstance(records, list) or len(records) != 1 or len(records[0]) != 1:
            raise ValueError("BROWSE_SHAPE")
        result = json.loads(value(records[0][0]))
        allowed = {"process": {"OK", "REPLAY", "CONFLICT", "INVALID", "SILENT", "STALE", "BUSY", "EXPIRED"},
                   "reconcile": {"FOUND", "NOT_FOUND", "CONFLICT", "INVALID"},
                   "claim": {"OK", "NOT_FOUND", "INVALID", "CONFLICT", "SILENT", "STALE", "SENT", "UNCERTAIN", "FAILED_PERMANENT"},
                   "complete": {"SENT", "UNCERTAIN", "FAILED_PERMANENT", "PENDING", "STALE", "INVALID", "NOT_FOUND", "CONFLICT", "CLEANUP"}}
        if not isinstance(result, dict) or result.get("outcome") not in allowed[operation]:
            raise ValueError("BROWSE_OUTCOME")
        expected = {"outcome"}
        if operation == "reconcile" and result["outcome"] == "FOUND":
            expected.add("state")
            if result.get("state") not in TERMINAL | {"PENDING", "SENDING"}:
                raise ValueError("BROWSE_STATE")
        if operation == "claim" and result["outcome"] == "OK":
            expected |= {"claim", "screen", "message_id"}
            uuid.UUID(result.get("claim"))
            if not isinstance(result.get("screen"), dict) or (result.get("message_id") is not None
                    and not integer(result["message_id"], positive=True)):
                raise ValueError("BROWSE_CLAIM")
        if operation == "complete" and result["outcome"] == "CLEANUP":
            expected |= {"previous_message_id", "command_message_id"}
            if any(result.get(key) is not None and not integer(result[key], positive=True)
                   for key in ("previous_message_id", "command_message_id")):
                raise ValueError("BROWSE_CLEANUP")
        if set(result) != expected:
            raise ValueError("BROWSE_SHAPE")
        return result


class Worker:
    def __init__(self, bot_id, token_parameter, cluster, database, secret,
                 rds=None, ssm=None, sqs=None, queue_url=None,
                 wall=time.time, monotonic=time.monotonic, sender=send_message, screen_sender=send_screen,
                 acknowledger=answer_callback, website=None, command_deleter=delete_command, digest_enabled=False):
        if not canonical_id(bot_id) or database != "job_agent" \
                or not all(isinstance(item, str) and item
                for item in (token_parameter, cluster, database, secret, queue_url)):
            raise ValueError("WORKER_CONFIG")
        self.bot_id, self.token_parameter = bot_id, token_parameter
        self.cluster, self.database_name, self.secret = cluster, database, secret
        self.rds, self.ssm, self.sqs, self.queue_url = rds, ssm, sqs, queue_url
        self.wall, self.monotonic, self.sender = wall, monotonic, sender
        self.screen_sender, self.acknowledger = screen_sender, acknowledger
        self.command_deleter = command_deleter
        self.digest_enabled = digest_enabled is True
        self.website = website
        self.cached_token = None
        self.token_until = 0

    def token(self):
        now = self.monotonic()
        if self.cached_token is not None and now < self.token_until:
            return self.cached_token
        client = self.ssm or sdk_client("ssm", 2, 3)
        response = client.get_parameter(Name=self.token_parameter, WithDecryption=True)
        parameter = response.get("Parameter") if isinstance(response, dict) else None
        token = parameter.get("Value") if isinstance(parameter, dict) \
            and parameter.get("Name") == self.token_parameter \
            and parameter.get("Type") == "SecureString" else None
        match = TOKEN.fullmatch(token) if isinstance(token, str) else None
        if match is None or match.group(1) != self.bot_id:
            raise ValueError("TOKEN_CONFIG")
        self.cached_token = token
        self.token_until = now + 60
        return token

    @staticmethod
    def receive_attempt(record):
        attributes = record.get("attributes")
        value = attributes.get("ApproximateReceiveCount") if isinstance(attributes, dict) else None
        return min(int(value), 100000) if isinstance(value, str) and value.isdecimal() \
            and len(value)<7 and int(value)>0 else 1

    def defer(self, record, delay=30, *, payload=None):
        if not isinstance(record.get("receiptHandle"), str) or not record["receiptHandle"]:
            return False
        started = self.monotonic()
        category = "ERROR"
        try:
            client = self.sqs or sdk_client("sqs", 2, 3)
            client.change_message_visibility(QueueUrl=self.queue_url,
                ReceiptHandle=record["receiptHandle"], VisibilityTimeout=min(delay, 60))
            category = "DEFERRED"
        except Exception:
            return False
        finally:
            if payload is not None and payload.get("v") == 2:
                timing("queue_deferral", started, self.monotonic, payload,
                       self.receive_attempt(record), category)
        return True

    def budget(self, context):
        left = context.get_remaining_time_in_millis()/1000 if context is not None else 60
        return min(self.monotonic() + 50, self.monotonic() + left - 5)

    def run_record(self, record, deadline):
        if not isinstance(record, dict):
            return True
        # Private queue-only envelope; ingress never derives this kind from Telegram input.
        try:
            raw=record.get("body")
            if isinstance(raw,str) and len(raw.encode("utf-8"))<=512:
                candidate=json.loads(raw)
                if isinstance(candidate,dict) and candidate.get("kind")=="SKILLS_DIGEST":
                    from telegram_digest import envelope,deliver
                    return deliver(self,record,envelope(raw),deadline)
        except (ValueError,TypeError,UnicodeEncodeError):
            return True
        try:
            payload = parse_payload(record.get("body"), self.bot_id, self.wall())
        except (ValueError, TypeError, UnicodeEncodeError):
            return True
        if expired(payload, self.wall()):
            return True
        if payload["v"] == 2:
            now = self.monotonic()
            timing("queue_age", now-max(0, self.wall()-payload["received_at"]), self.monotonic,
                   payload, self.receive_attempt(record))
            if payload["kind"] != "CALLBACK":
                timing("command_age", now-max(0, self.wall()-payload["message_date"]), self.monotonic,
                       payload, self.receive_attempt(record))
        if deadline - self.monotonic() < 25:
            self.defer(record, payload=payload)
            return False
        try:
            started = self.monotonic()
            token_outcome = "ERROR"
            try:
                token = self.token()
                token_outcome = "OK"
            finally:
                if payload["v"] == 2:
                    timing("token", started, self.monotonic, payload,
                           self.receive_attempt(record), token_outcome)
            db = Database(self.rds or sdk_client("rds-data", 2, 8),
                          self.cluster, self.database_name, self.secret)
        except Exception:
            self.defer(record, payload=payload)
            return False
        if expired(payload, self.wall()):
            return True
        if deadline - self.monotonic() < 25:
            self.defer(record, payload=payload)
            return False
        if payload["v"] == 2:
            return self.run_browse(record, payload, token, deadline)
        transient_code = None
        capability = None
        lost_code_candidate = False
        try:
            result = db.call("process", payload)
        except Exception:
            try:
                observed = db.call("reconcile", payload)
            except Exception:
                self.defer(record, payload=payload)
                return False
            if observed[0] == "NOT_FOUND" and deadline - self.monotonic() >= 25:
                if expired(payload, self.wall()):
                    return True
                try:
                    result = db.call("process", payload)  # Same identity, one explicit retry.
                except Exception:
                    self.defer(record, payload=payload)
                    return False
            elif observed[0] == "FOUND":
                result = ("REPLAY", None, None, None, None)
            elif observed[0] in ("CONFLICT", "INVALID"):
                diagnostic("IDENTITY_CONFLICT")
                return True
            else:
                self.defer(record, payload=payload)
                return False
        outcome, key, locale, transient_code, capability = result
        if outcome == "OK":
            if key not in MESSAGES.get(locale, {}) or (key == "CONNECTION_CODE") != \
                    (isinstance(transient_code, str) and CODE.fullmatch(transient_code) is not None):
                self.defer(record, payload=payload)
                return False
            if key == "CONNECTION_CODE":
                try:
                    uuid.UUID(capability)
                except (ValueError, TypeError, AttributeError):
                    self.defer(record, payload=payload)
                    return False
            elif transient_code is not None or capability is not None:
                self.defer(record, payload=payload)
                return False
        elif outcome == "REPLAY":
            transient_code = None
            capability = None
            try:
                state, detail = db.call("reconcile", payload)
            except Exception:
                self.defer(record, payload=payload)
                return False
            if state == "FOUND" and detail in TERMINAL:
                return True
            if state == "FOUND" and detail in ("PENDING", "SENDING"):
                lost_code_candidate = detail == "PENDING"
                pass  # NULL capability abandons a lost code; SENDING becomes UNCERTAIN.
            elif state in ("CONFLICT", "INVALID"):
                diagnostic("IDENTITY_CONFLICT")
                return True
            else:
                self.defer(record, payload=payload)
                return False
        elif outcome in ("SILENT", "INVALID", "CONFLICT"):
            if outcome != "SILENT":
                diagnostic("IDENTITY_CONFLICT" if outcome == "CONFLICT" else "CONTRACT_INVALID")
            return True
        else:
            self.defer(record, payload=payload)
            return False
        if expired(payload, self.wall()):
            if transient_code is not None or lost_code_candidate:
                diagnostic("CODE_REPLY_UNCERTAIN")
            return True
        if deadline - self.monotonic() < 25:
            if transient_code is not None or lost_code_candidate:
                diagnostic("CODE_REPLY_UNCERTAIN")
            self.defer(record, payload=payload)
            return False
        try:
            claim = db.call("claim", payload, cap=capability)
        except Exception:
            if transient_code is not None:
                diagnostic("CODE_REPLY_UNCERTAIN")
            self.defer(record, payload=payload)
            return False
        claim_outcome, claim_id, message_key, ui_locale = claim
        if claim_outcome in CLAIM_ACK:
            if claim_outcome == "MISMATCH":
                diagnostic("CLAIM_MISMATCH")
            if claim_outcome == "UNCERTAIN" and (transient_code is not None or lost_code_candidate):
                diagnostic("CODE_REPLY_UNCERTAIN")
            return True
        if claim_outcome != "OK" or not isinstance(claim_id, str) \
                or message_key not in MESSAGES.get(ui_locale, {}):
            if transient_code is not None or lost_code_candidate:
                diagnostic("CODE_REPLY_UNCERTAIN")
            self.defer(record, payload=payload)
            return False
        try:
            uuid.UUID(claim_id)
            text = render(message_key, ui_locale, transient_code)
        except (ValueError, TypeError, KeyError):
            if transient_code is not None:
                diagnostic("CODE_REPLY_UNCERTAIN")
            self.defer(record, payload=payload)
            return False
        age_expired = expired(payload, self.wall())
        if age_expired or deadline - self.monotonic() < 12:
            return self.finish(db, payload, claim_id, "PROVEN_NOT_DELIVERED", None,
                               record, deadline, terminal_age=age_expired,
                               is_code=message_key == "CONNECTION_CODE")
        try:
            result, message_id, retry_after, _reason = self.sender(token, self.bot_id,
                payload["private_chat_id"], text, message_key == "CONNECTION_CODE",
                deadline - 8, self.monotonic)
        except Exception:
            if message_key == "CONNECTION_CODE":
                diagnostic("CODE_REPLY_UNCERTAIN")
            self.defer(record, payload=payload)
            return False
        if _reason == "TOKEN_CONFIG":
            diagnostic("TOKEN_CONFIG")
        if result == "DELIVERED" and not integer(message_id, positive=True):
            result, message_id = "AMBIGUOUS", None
        if result != "DELIVERED" and message_id is not None:
            result, message_id = "AMBIGUOUS", None
        if retry_after is not None and not integer(retry_after, positive=True):
            result, retry_after = "AMBIGUOUS", None
        if result == "PROVEN_NOT_DELIVERED" and retry_after is not None \
                and (retry_after > 60 or self.wall() + retry_after - payload["message_date"] > 300):
            result = "PERMANENT"
        return self.finish(db, payload, claim_id, result, message_id, record, deadline,
                           retry_after=retry_after, is_code=message_key == "CONNECTION_CODE")

    def finish(self, db, payload, claim_id, result, message_id, record, deadline,
               retry_after=None, terminal_age=False, is_code=False):
        if result not in ("DELIVERED", "PROVEN_NOT_DELIVERED", "AMBIGUOUS", "PERMANENT"):
            if is_code:
                diagnostic("CODE_REPLY_UNCERTAIN")
            self.defer(record, payload=payload)
            return False
        completion = None
        for _ in range(3):
            if deadline - self.monotonic() < 3:
                break
            try:
                completion = db.call("complete", payload, claim=claim_id,
                    result=result, message=message_id)[0]
                break
            except Exception:
                pass
        if is_code and completion != "SENT":
            diagnostic("CODE_REPLY_UNCERTAIN")
        if completion in TERMINAL or completion == "STALE":
            return True
        if completion == "PENDING":
            if terminal_age:
                return True  # Redelivery's age gate will silently acknowledge it.
            self.defer(record, retry_after or 30, payload=payload)
            return False
        if completion in ("INVALID", "NOT_FOUND", "CONFLICT"):
            diagnostic("COMPLETION_CONSISTENCY")
            return True  # Critical consistency failure; never resend an already attempted HTTP call.
        self.defer(record, payload=payload)
        return False

    def run_browse(self, record, payload, token, deadline):
        attempt = self.receive_attempt(record)
        def measured(stage, call):
            started = self.monotonic()
            category = "ERROR"
            try:
                result = call()
                category = (result.get("outcome", "OK") if isinstance(result, dict) else
                            result[0] if isinstance(result, (tuple, list)) and result else "OTHER")
                return result
            finally:
                timing(stage, started, self.monotonic, payload, attempt, category)
        if payload["kind"] == "CALLBACK":
            # No success claim; acknowledge before any Aurora resume/read.
            measured("callback_ack", lambda: self.acknowledger(token, self.bot_id,
                payload["private_chat_id"], payload["callback_id"],
                min(deadline, self.monotonic()+2), self.monotonic))
        db = BrowseDatabase(self.rds or sdk_client("rds-data", 2, 8),
                            self.cluster, self.database_name, self.secret)
        def call(operation, request):
            return measured("db_"+operation, lambda: db.call(operation, request))
        def complete(request):
            # Retry only the same fenced completion, never repeat uncertain HTTP.
            for index in range(3):
                if deadline-self.monotonic()<10:
                    raise TimeoutError("COMPLETION_BUDGET")
                try:
                    return call("complete", request)
                except Exception:
                    if index == 2:
                        raise
        def http_result(stage, result):
            delivery, _message, _retry, reason = result
            category = ({"OK": "HTTP_CONFIRMED", "NOT_MODIFIED": "NOT_MODIFIED",
                         "MESSAGE_UNUSABLE": "MESSAGE_UNUSABLE", "RATE_LIMIT": "RATE_LIMIT",
                         "TOKEN_CONFIG": "AUTH_CONFIG", "REQUEST_CONFIG": "REQUEST_REJECTED",
                         "HTTP_PERMANENT": "REQUEST_REJECTED"}.get(reason)
                        if isinstance(reason, str) else None)
            if category is None:
                category = "NOT_DELIVERED" if delivery == "PROVEN_NOT_DELIVERED" else "HTTP_UNCERTAIN"
            timing(stage, self.monotonic(), self.monotonic, payload, attempt, category)
        try:
            try:
                result = call("process", payload)
            except Exception:
                observed = call("reconcile", payload)
                if observed["outcome"] == "NOT_FOUND":
                    result = call("process", payload)  # Identical update, one explicit retry.
                elif observed["outcome"] == "FOUND":
                    result = {"outcome": "REPLAY"}
                else:
                    return True
            if result["outcome"] not in ("OK", "REPLAY"):
                return True
            for delivery_attempt in range(2):
                if expired(payload, self.wall()) or deadline-self.monotonic()<20:
                    self.defer(record, payload=payload)
                    return False
                claim = call("claim", payload)
                if claim["outcome"] != "OK":
                    return True
                screen = render_screen(claim["screen"], self.website)
                if expired(payload, self.wall()) or deadline-self.monotonic()<10:
                    delivery, message, retry = "PROVEN_NOT_DELIVERED", None, None
                else:
                    target = None if payload["kind"] == "MENU" else claim["message_id"]
                    response = measured("telegram_screen", lambda: self.screen_sender(
                        token, self.bot_id, payload["private_chat_id"], screen,
                        target, deadline-10, self.monotonic))
                    delivery, message, retry, _ = response
                    http_result("telegram_send_result" if target is None else "telegram_edit_result", response)
                replacement = (delivery == "UNUSABLE" and claim["message_id"] is not None
                               and payload["kind"] == "HELP" and delivery_attempt == 0)
                if delivery == "UNUSABLE" and not replacement:
                    delivery = "PERMANENT"
                if retry is not None and (retry > 60 or self.wall()+retry > payload["received_at"]+300):
                    delivery = "PERMANENT"
                done = complete(dict(payload, claim=claim["claim"], result=delivery,
                                     delivered_message_id=message))
                if replacement and done["outcome"] == "PENDING":
                    continue  # SQL has authorized exactly one replacement claim.
                if done["outcome"] == "PENDING":
                    self.defer(record, retry or 30, payload=payload)
                    return False
                if done["outcome"] == "SENT" and payload["kind"] == "MENU" \
                        and delivery == "DELIVERED" and integer(message, positive=True) \
                        and deadline-self.monotonic()>=10:
                    try:
                        # Do not retry an uncertain cleanup authorization. It is one-use.
                        cleanup = call("complete", dict(payload, claim=claim["claim"],
                                       result="CLEANUP", delivered_message_id=message))
                        if cleanup["outcome"] == "CLEANUP":
                            deleted = set()
                            for key, stage in (("previous_message_id", "previous_delete"),
                                               ("command_message_id", "command_delete")):
                                old = cleanup.get(key)
                                if not integer(old, positive=True) or old == message or old in deleted:
                                    continue
                                deleted.add(old)
                                if deadline<=self.monotonic():
                                    break
                                try:
                                    response = measured(stage, lambda: self.command_deleter(token,
                                        self.bot_id, payload["private_chat_id"], old,
                                        min(deadline, self.monotonic()+2), self.monotonic))
                                    http_result(stage+"_result", response)
                                except Exception:
                                    pass
                    except Exception:
                        pass  # Best effort; no cleanup on stale/uncertain completion or claim.
                return True
            return True
        except Exception:
            timing("deferral", self.monotonic(), self.monotonic, payload, attempt, "DEFERRED")
            self.defer(record, payload=payload)
            return False

    def handle(self, event, context=None):
        records = event.get("Records") if isinstance(event, dict) else None
        if not isinstance(records, list):
            return {"batchItemFailures": []}
        deadline = self.budget(context)
        for index, record in enumerate(records):
            try:
                done = self.run_record(record, deadline)
            except Exception:
                done = False  # No exception text or payload in Lambda logs.
            if not done:
                return {"batchItemFailures": [{"itemIdentifier": item.get("messageId", "") if isinstance(item, dict) else ""}
                    for item in records[index:]]}
        return {"batchItemFailures": []}


_runtime = None


def lambda_handler(event, context):
    global _runtime
    try:
        if _runtime is None:
            _runtime = Worker(os.environ["TELEGRAM_BOT_ID"],
                os.environ["TELEGRAM_BOT_TOKEN_PARAMETER"], os.environ["TELEGRAM_CLUSTER_ARN"],
                os.environ["TELEGRAM_DATABASE"],
                os.environ["TELEGRAM_WORKER_SECRET_ARN"],
                queue_url=os.environ["TELEGRAM_QUEUE_URL"],
                website=os.environ.get("TELEGRAM_WEBSITE_URL"),
                digest_enabled=os.environ.get("SKILLS_DIGEST_DELIVERY_ENABLED")=="true")
        return _runtime.handle(event, context)
    except Exception:
        records = event.get("Records", []) if isinstance(event, dict) else []
        return {"batchItemFailures": [{"itemIdentifier": item.get("messageId", "")}
            for item in records if isinstance(item, dict)]}
