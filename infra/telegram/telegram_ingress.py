"""Private Telegram webhook admission. B2c packages this with telegram_shared.py."""

import hmac
import json
import os
import re
import time

from telegram_shared import canonical_id, decode_body, parse_update, validate_payload, timing

SECRET = re.compile(r"[A-Za-z0-9_-]{1,256}\Z")
CONTENT_TYPE = re.compile(r"application/json(?:\s*;\s*charset\s*=\s*(?:[A-Za-z0-9_-]+|\"[A-Za-z0-9_-]+\"))?\Z", re.I)


def sdk_client(service, connect_timeout, read_timeout):
    import boto3
    from botocore.config import Config
    return boto3.client(service, config=Config(connect_timeout=connect_timeout,
        read_timeout=read_timeout, retries={"total_max_attempts": 1}))


class Ingress:
    def __init__(self, bot_id, secret_parameter, allowlist_parameter, queue_url,
                 ssm=None, sqs=None, wall=time.time, monotonic=time.monotonic):
        if not canonical_id(bot_id) or not all(isinstance(item, str) and item
                for item in (secret_parameter, allowlist_parameter, queue_url)) \
                or secret_parameter == allowlist_parameter:
            raise ValueError("invalid ingress configuration")
        self.bot_id, self.secret_parameter = bot_id, secret_parameter
        self.allowlist_parameter, self.queue_url = allowlist_parameter, queue_url
        self.ssm, self.sqs, self.wall, self.monotonic = ssm, sqs, wall, monotonic
        self.cached = None
        self.cache_until = 0

    def configuration(self):
        now = self.monotonic()
        if self.cached is not None and now < self.cache_until:
            return self.cached
        client = self.ssm or sdk_client("ssm", 2, 3)
        response = client.get_parameters(Names=[self.secret_parameter,
            self.allowlist_parameter], WithDecryption=True)
        parameters = response.get("Parameters")
        if response.get("InvalidParameters") or not isinstance(parameters, list) \
                or len(parameters) != 2 or any(not isinstance(p, dict) for p in parameters):
            raise ValueError("invalid ingress parameters")
        values = {p.get("Name"): p.get("Value") for p in parameters}
        if set(values) != {self.secret_parameter, self.allowlist_parameter} \
                or any(p.get("Type") != "SecureString" for p in parameters):
            raise ValueError("invalid ingress parameter shape")
        secret = values[self.secret_parameter]
        if not isinstance(secret, str) or SECRET.fullmatch(secret) is None:
            raise ValueError("invalid webhook secret")
        allowlist = json.loads(values[self.allowlist_parameter], object_pairs_hook=lambda pairs:
            dict(pairs))
        if not isinstance(allowlist, list) or not 1 <= len(allowlist) <= 16 \
                or any(not canonical_id(item) for item in allowlist) \
                or len(set(allowlist)) != len(allowlist):
            raise ValueError("invalid admission list")
        self.cached = (secret.encode("ascii"), frozenset(allowlist))
        self.cache_until = now + 60
        return self.cached

    def handle(self, event, context=None):
        try:
            body = decode_body(event)
        except (ValueError, UnicodeEncodeError):
            return {"statusCode": 400, "body": ""}
        headers = event.get("headers")
        if not isinstance(headers, dict):
            headers = {}
        supplied = next((value for key, value in headers.items()
            if isinstance(key, str) and key.lower() == "x-telegram-bot-api-secret-token"), None)
        if not isinstance(supplied, str) or not supplied:
            return {"statusCode": 403, "body": ""}
        deadline = self.monotonic() + 12
        if context is not None:
            deadline = min(deadline, self.monotonic() + context.get_remaining_time_in_millis()/1000 - 2)
        try:
            if deadline - self.monotonic() < 3:
                return {"statusCode": 503, "body": ""}
            started = self.monotonic()
            secret, allowlist = self.configuration()
            timing("ingress_config", started, self.monotonic)
        except Exception:
            return {"statusCode": 503, "body": ""}
        if not hmac.compare_digest(supplied.encode("utf-8"), secret):
            return {"statusCode": 403, "body": ""}
        content_type = next((value for key, value in headers.items()
            if isinstance(key, str) and key.lower() == "content-type"), None)
        if not isinstance(content_type, str) or CONTENT_TYPE.fullmatch(content_type.strip()) is None:
            return {"statusCode": 400, "body": ""}
        try:
            payload = parse_update(body, self.bot_id, self.wall())
        except (ValueError, TypeError):
            return {"statusCode": 400, "body": ""}
        if payload is None or str(payload["user_id"]) not in allowlist:
            return {"statusCode": 200, "body": ""}
        if deadline - self.monotonic() < 3:
            return {"statusCode": 503, "body": ""}
        started = self.monotonic()
        try:
            message = validate_payload(payload)
            client = self.sqs or sdk_client("sqs", 2, 3)
            sent = client.send_message(QueueUrl=self.queue_url, MessageBody=message,
                MessageGroupId=f"{self.bot_id}:{payload['user_id']}",
                MessageDeduplicationId=f"{self.bot_id}:{payload['update_id']}")
            if not isinstance(sent, dict) or not isinstance(sent.get("MessageId"), str) \
                    or not sent["MessageId"]:
                raise ValueError("unconfirmed queue send")
            timing("enqueue", started, self.monotonic, payload)
        except Exception:
            timing("enqueue", started, self.monotonic, payload, outcome="ERROR")
            return {"statusCode": 503, "body": ""}
        return {"statusCode": 200, "body": ""}


_runtime = None


def lambda_handler(event, context):
    global _runtime
    try:
        if _runtime is None:
            _runtime = Ingress(os.environ["TELEGRAM_BOT_ID"],
                os.environ["TELEGRAM_WEBHOOK_SECRET_PARAMETER"],
                os.environ["TELEGRAM_ADMISSION_PARAMETER"],
                os.environ["TELEGRAM_QUEUE_URL"])
        return _runtime.handle(event, context)
    except Exception:
        return {"statusCode": 503, "body": ""}
