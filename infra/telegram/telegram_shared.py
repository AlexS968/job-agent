"""One versioned normalization contract shared by ingress and worker archives."""

import base64
import hashlib
import json
import re

MAX_BIGINT = 9223372036854775807
BOT_ID = re.compile(r"[1-9][0-9]*\Z")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
START = re.compile(r"/start ([A-Za-z0-9_-]{43})\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
FORWARD_MARKERS = frozenset(("forward_origin", "forward_from", "forward_from_chat",
    "forward_date", "forward_sender_name", "forward_signature",
    "is_automatic_forward", "via_bot", "sender_chat"))


def integer(value, *, positive=False):
    return type(value) is int and (0 < value if positive else 0 <= value) and value <= MAX_BIGINT


def canonical_id(value):
    return isinstance(value, str) and BOT_ID.fullmatch(value) is not None and \
        len(value) <= 19 and int(value) <= MAX_BIGINT


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def strict_json(data):
    def reject_constant(_value):
        raise ValueError("invalid JSON constant")
    return json.loads(data, object_pairs_hook=unique_pairs, parse_constant=reject_constant)


def decode_body(event):
    if not isinstance(event, dict):
        raise ValueError("invalid event")
    body = event.get("body")
    if not isinstance(body, str):
        raise ValueError("missing body")
    if event.get("isBase64Encoded") is True:
        if len(body) > 87384:
            raise ValueError("oversized body")
        try:
            raw = base64.b64decode(body, validate=True)
        except (ValueError, base64.binascii.Error):
            raise ValueError("invalid base64") from None
    elif event.get("isBase64Encoded") is False or event.get("isBase64Encoded") is None:
        raw = body.encode("utf-8")
    else:
        raise ValueError("invalid body representation")
    if len(raw) > 65536:
        raise ValueError("oversized body")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("invalid UTF-8") from None


def parse_update(body, bot_id, wall_time):
    if not canonical_id(bot_id):
        raise ValueError("invalid bot ID")
    update = strict_json(body)
    if not isinstance(update, dict):
        raise ValueError("invalid update")
    if "message" not in update:
        return None  # Edited messages and other unsupported Telegram update kinds.
    message = update["message"]
    if not isinstance(message, dict) or not integer(update.get("update_id")):
        raise ValueError("invalid message update")
    date = message.get("date")
    if not integer(date, positive=True) or date > wall_time + 60:
        raise ValueError("invalid timestamp")
    sender, chat = message.get("from"), message.get("chat")
    if sender is None or chat is None:
        return None
    if not isinstance(sender, dict) or not isinstance(chat, dict):
        raise ValueError("invalid actor")
    chat_type = chat.get("type")
    if not isinstance(chat_type, str):
        raise ValueError("invalid actor")
    if chat_type != "private":
        return None
    user, private_chat = sender.get("id"), chat.get("id")
    if not integer(user, positive=True) or not integer(private_chat, positive=True) \
            or type(sender.get("is_bot")) is not bool:
        raise ValueError("invalid actor")
    if user != private_chat or sender["is_bot"]:
        return None
    if FORWARD_MARKERS.intersection(message):
        return None
    text = message.get("text")
    if text is None:
        return None
    if not isinstance(text, str):
        raise ValueError("invalid text")
    if len(text) > 256:
        return None
    entities = message.get("entities")
    if entities is None:
        return None
    if not isinstance(entities, list):
        raise ValueError("invalid entities")
    for entity in entities:
        if not isinstance(entity, dict) or not integer(entity.get("offset")) \
                or not integer(entity.get("length"), positive=True) \
                or not isinstance(entity.get("type"), str):
            raise ValueError("invalid entity")
    command = text.split(" ", 1)[0]
    if not any(entity["type"] == "bot_command" and entity["offset"] == 0
               and entity["length"] == len(command) for entity in entities):
        return None
    if text in ("/start", "/status"):
        kind, digest = "STATUS", None
    else:
        match = START.fullmatch(text)
        if match is None:
            return None
        kind = "START_LINK"
        digest = hashlib.sha256(match.group(1).encode("ascii")).hexdigest()
    result = {"v": 1, "bot_id": bot_id, "update_id": update["update_id"],
              "kind": kind, "user_id": user, "private_chat_id": private_chat,
              "message_date": date}
    if digest is not None:
        result["token_digest"] = digest
    return result


def validate_payload(value):
    if not isinstance(value, dict) or set(value) != ({"v", "bot_id", "update_id", "kind",
            "user_id", "private_chat_id", "message_date"} |
            ({"token_digest"} if value.get("kind") == "START_LINK" else set())):
        raise ValueError("invalid queue schema")
    if type(value["v"]) is not int or value["v"] != 1 or not canonical_id(value["bot_id"]) \
            or not integer(value["update_id"]) or not integer(value["user_id"], positive=True) \
            or not integer(value["private_chat_id"], positive=True) \
            or value["user_id"] != value["private_chat_id"] \
            or not integer(value["message_date"], positive=True):
        raise ValueError("invalid queue fields")
    if value["kind"] == "START_LINK":
        if not isinstance(value["token_digest"], str) or not DIGEST.fullmatch(value["token_digest"]):
            raise ValueError("invalid token digest")
    elif value["kind"] != "STATUS":
        raise ValueError("invalid command")
    encoded = json.dumps(value, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    if len(encoded) > 16384:
        raise ValueError("oversized queue payload")
    return encoded.decode("ascii")


def parse_payload(data, bot_id, wall_time):
    if not isinstance(data, str) or len(data.encode("utf-8")) > 16384:
        raise ValueError("invalid queue body")
    value = strict_json(data)
    validate_payload(value)
    if value["bot_id"] != bot_id or value["message_date"] > wall_time + 60:
        raise ValueError("wrong bot or future command")
    return value


def expired(value, wall_time):
    return wall_time - value["message_date"] > 300
