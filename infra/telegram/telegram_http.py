"""Bounded, single-attempt Telegram sendMessage classification."""

import http.client
import json

from telegram_shared import integer

HOST = "api.telegram.org"


def send_message(bot_token, bot_id, chat_id, text, is_code, deadline, monotonic,
                 connection_factory=http.client.HTTPSConnection, *, request_payload=None, method="sendMessage"):
    if not isinstance(bot_token, str) or ":" not in bot_token:
        return ("PERMANENT", None, None, "TOKEN_CONFIG")
    prefix, suffix = bot_token.split(":", 1)
    if prefix != bot_id or not suffix or len(suffix) > 256 \
            or any(character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
                   for character in suffix):
        return ("PERMANENT", None, None, "TOKEN_CONFIG")
    if not integer(chat_id, positive=True) or not isinstance(text, str) or not text:
        return ("PERMANENT", None, None, "REQUEST_CONFIG")
    remaining = deadline - monotonic()
    if remaining <= 0:
        return ("PROVEN_NOT_DELIVERED", None, None, "BUDGET")
    try:
        connection = connection_factory(HOST, timeout=min(3, remaining))
    except Exception:
        return ("PROVEN_NOT_DELIVERED", None, None, "CONNECT")
    try:
        try:
            connection.connect()
        except Exception:
            return ("PROVEN_NOT_DELIVERED", None, None, "CONNECT")
        remaining = deadline - monotonic()
        if remaining <= 0:
            return ("PROVEN_NOT_DELIVERED", None, None, "BUDGET")
        connection.sock.settimeout(min(8, remaining))
        payload = json.dumps(request_payload if request_payload is not None else {"chat_id": chat_id, "text": text,
            "protect_content": bool(is_code)}, separators=(",", ":")).encode("utf-8")
        connection.request("POST", f"/bot{bot_token}/{method}", body=payload,
            headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        chunks = []
        size = 0
        while True:
            if monotonic() >= deadline:
                return ("AMBIGUOUS", None, None, "BUDGET")
            chunk = response.read(min(4096, 16385 - size))
            size += len(chunk)
            if size > 16384:
                return ("AMBIGUOUS", None, None, "RESPONSE_SIZE")
            if not chunk:
                break
            chunks.append(chunk)
        status = response.status
        try:
            data = json.loads(b"".join(chunks).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            data = None
        if status == 200:
            if method in ("answerCallbackQuery", "deleteMessage"):
                return ("DELIVERED", None, None, "OK") if isinstance(data, dict) and data.get("ok") is True and data.get("result") is True else ("AMBIGUOUS", None, None, "BAD_SUCCESS")
            message_id = data.get("result", {}).get("message_id") if isinstance(data, dict) \
                and isinstance(data.get("result"), dict) and data.get("ok") is True else None
            return (("DELIVERED", message_id, None, "OK") if integer(message_id, positive=True)
                    else ("AMBIGUOUS", None, None, "BAD_SUCCESS"))
        if status == 429:
            params = data.get("parameters") if isinstance(data, dict) \
                and data.get("ok") is False and data.get("error_code") == 429 else None
            seconds = params.get("retry_after") if isinstance(params, dict) else None
            if not integer(seconds, positive=True):
                return ("AMBIGUOUS", None, None, "BAD_RATE_LIMIT")
            return ("PROVEN_NOT_DELIVERED", None, seconds, "RATE_LIMIT")
        if 300 <= status < 400 or status >= 500:
            return ("AMBIGUOUS", None, None, "HTTP_UNCERTAIN")
        if 400 <= status < 500:
            # Only exact, structured edit errors for the requested bound ID prove reuse failed.
            if status == 400 and method == "editMessageText" and isinstance(data, dict) \
                    and data.get("ok") is False and data.get("error_code") == 400 \
                    and isinstance(request_payload, dict) \
                    and integer(request_payload.get("message_id"), positive=True):
                description = data.get("description")
                if description in ("Bad Request: message is not modified",
                        "Bad Request: message is not modified: specified new message content and reply markup are exactly the same as a current content and reply markup of the message"):
                    return ("DELIVERED", request_payload["message_id"], None, "NOT_MODIFIED")
                if description in ("Bad Request: message to edit not found",
                                   "Bad Request: message can't be edited"):
                    return ("UNUSABLE", None, None, "MESSAGE_UNUSABLE")
            return ("PERMANENT", None, None,
                    "TOKEN_CONFIG" if status in (401, 404) else "HTTP_PERMANENT")
        return ("AMBIGUOUS", None, None, "HTTP_UNKNOWN")
    except Exception:
        return ("AMBIGUOUS", None, None, "HTTP_UNCERTAIN")
    finally:
        try:
            connection.close()
        except Exception:
            pass


def send_screen(bot_token, bot_id, chat_id, screen, message_id, deadline, monotonic,
                connection_factory=http.client.HTTPSConnection):
    payload = dict(screen, chat_id=chat_id)
    method = "sendMessage" if message_id is None else "editMessageText"
    if message_id is not None:
        if not integer(message_id, positive=True):
            return ("PERMANENT", None, None, "REQUEST_CONFIG")
        payload["message_id"] = message_id
    result = send_message(bot_token, bot_id, chat_id, screen["text"], False, deadline,
                        monotonic, connection_factory, request_payload=payload, method=method)
    if message_id is not None and result[0] == "DELIVERED" and result[1] != message_id:
        return ("AMBIGUOUS", None, None, "BAD_SUCCESS")
    return result


def delete_command(bot_token, bot_id, chat_id, message_id, deadline, monotonic,
                   connection_factory=http.client.HTTPSConnection):
    if not integer(message_id, positive=True):
        return ("PERMANENT", None, None, "REQUEST_CONFIG")
    return send_message(bot_token, bot_id, chat_id, "delete", False, deadline, monotonic,
        connection_factory, request_payload={"chat_id": chat_id, "message_id": message_id},
        method="deleteMessage")


def answer_callback(bot_token, bot_id, chat_id, callback_id, deadline, monotonic,
                    connection_factory=http.client.HTTPSConnection):
    from telegram_shared import CALLBACK_ID
    if not isinstance(callback_id, str) or not CALLBACK_ID.fullmatch(callback_id):
        return ("PERMANENT", None, None, "REQUEST_CONFIG")
    return send_message(bot_token, bot_id, chat_id, "ack", False, deadline, monotonic,
        connection_factory, request_payload={"callback_query_id": callback_id}, method="answerCallbackQuery")
