"""Owner-approved connection copy for the existing stable message keys."""

MESSAGES = {
    "en": {
        "CONNECTION_CODE": "Your connection code: {code}\n\nShare this code with the bot owner through your usual contact channel, outside this bot.",
        "LINK_UNUSABLE": "This connection link is no longer valid. Ask the bot owner for a new one.",
        "STATUS_PENDING_CONFIRMATION": "Waiting for the bot owner to confirm your connection. Once confirmed, send /status to check access.",
        "STATUS_ACTIVE": "Connected. Your access is active.",
        "STATUS_GRANTS_EXPIRED": "Your access has expired. Contact the bot owner to restore access.",
    },
    "de": {
        "CONNECTION_CODE": "Dein Verbindungscode: {code}\n\nTeile diesen Code dem Betreiber über euren üblichen Kontaktweg außerhalb dieses Bots mit.",
        "LINK_UNUSABLE": "Dieser Verbindungslink ist nicht mehr gültig. Bitte den Betreiber um einen neuen Link.",
        "STATUS_PENDING_CONFIRMATION": "Deine Verbindung wartet auf die Bestätigung durch den Betreiber. Sende danach /status, um deinen Zugang zu prüfen.",
        "STATUS_ACTIVE": "Verbunden. Dein Zugang ist aktiv.",
        "STATUS_GRANTS_EXPIRED": "Dein Zugang ist abgelaufen. Kontaktiere den Betreiber, um wieder Zugang zu erhalten.",
    },
    "ru": {
        "CONNECTION_CODE": "Код подключения: {code}\n\nПередайте этот код владельцу бота привычным способом связи, вне этого бота.",
        "LINK_UNUSABLE": "Эта ссылка для подключения больше не действует. Попросите владельца бота прислать новую.",
        "STATUS_PENDING_CONFIRMATION": "Ожидается подтверждение подключения владельцем бота. После подтверждения отправьте /status, чтобы проверить доступ.",
        "STATUS_ACTIVE": "Подключение выполнено. Доступ активен.",
        "STATUS_GRANTS_EXPIRED": "Срок доступа истёк. Свяжитесь с владельцем бота для восстановления доступа.",
    },
}


def render(message_key, locale, code=None):
    language = locale if locale in MESSAGES else "en"
    template = MESSAGES[language][message_key]
    if message_key == "CONNECTION_CODE":
        if not isinstance(code, str) or len(code) != 64:
            raise ValueError("invalid transient code")
        return template.format(code=code)
    if code is not None:
        raise ValueError("unexpected transient code")
    return template
