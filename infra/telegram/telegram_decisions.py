"""C2 keyed UI copy and applicable website reasons; no transport or persistence."""

COPY = {
    'en': {
        'MY_DECISIONS': 'My decisions', 'DECISIONS': 'Choose a saved-decision filter.',
        'CHOOSE_INTERESTED': 'Interested', 'CHOOSE_NOT_INTERESTED': 'Not a fit', 'CHOOSE_NEED_MORE_INFO': 'Clarify',
        'FILTER_INTERESTED': 'Interested', 'FILTER_NOT_INTERESTED': 'Not a fit', 'FILTER_NEED_MORE_INFO': 'Needs clarification',
        'REASONS': 'Choose a reason. For clarification, select one or more, then Save.',
        'REASON_NULL': 'Confirm interest', 'CANCEL': 'Cancel', 'RETRY': 'Retry same decision',
        'RESUME': 'Open pending/result', 'REFRESH': 'Refresh this card',
        'SAVE_PENDING': 'Decision not confirmed. Retry keeps the same request and selected reasons.',
        'FAILED': 'Decision could not be confirmed. Retry the same decision; do not create a replacement request.',
        'STALE': 'The evidence changed. No decision was saved by this attempt. Refresh the card before choosing again.',
        'DENIED': 'Saving is not authorized by your current account/profile grants. No new decision was saved.',
        'CONFLICT': 'This request conflicts with a stored result. No replacement decision was saved; return to the menu.',
        'SAVED': 'Decision saved.', 'CANCELLED': 'Cancelled. No new decision was saved.',
        'CHOOSING': 'An unfinished decision is available.', 'PREPARED': 'A decision is not confirmed. Retry uses its exact saved request.',
        'SAVE_REASONS': 'Save', 'reason': 'Reasons', 'recoverySaved': 'A stored decision result is available.', 'decision': 'Decision',
    },
    'de': {
        'MY_DECISIONS': 'Meine Entscheidungen', 'DECISIONS': 'Filter für gespeicherte Entscheidungen wählen.',
        'CHOOSE_INTERESTED': 'Interessiert', 'CHOOSE_NOT_INTERESTED': 'Nicht passend', 'CHOOSE_NEED_MORE_INFO': 'Klären',
        'FILTER_INTERESTED': 'Interessiert', 'FILTER_NOT_INTERESTED': 'Nicht passend', 'FILTER_NEED_MORE_INFO': 'Klärung nötig',
        'REASONS': 'Grund wählen. Für Klärung einen oder mehrere Gründe auswählen, dann speichern.',
        'REASON_NULL': 'Interesse bestätigen', 'CANCEL': 'Abbrechen', 'RETRY': 'Dieselbe Entscheidung erneut',
        'RESUME': 'Offenen Vorgang öffnen', 'REFRESH': 'Diese Karte aktualisieren',
        'SAVE_PENDING': 'Entscheidung nicht bestätigt. Wiederholen behält dieselbe Anfrage und die ausgewählten Gründe.',
        'FAILED': 'Entscheidung nicht bestätigt. Dieselbe Entscheidung wiederholen; keine Ersatzanfrage anlegen.',
        'STALE': 'Die Belege haben sich geändert. Dieser Versuch hat nichts gespeichert. Karte vor einer neuen Auswahl aktualisieren.',
        'DENIED': 'Aktuelle Konto-/Profilrechte erlauben kein Speichern. Keine neue Entscheidung gespeichert.',
        'CONFLICT': 'Diese Anfrage widerspricht einem gespeicherten Ergebnis. Keine Ersatzentscheidung gespeichert; zurück zum Menü.',
        'SAVED': 'Entscheidung gespeichert.', 'CANCELLED': 'Abgebrochen. Keine neue Entscheidung gespeichert.',
        'CHOOSING': 'Eine unvollständige Entscheidung ist verfügbar.', 'PREPARED': 'Eine Entscheidung ist nicht bestätigt. Wiederholen nutzt exakt die gespeicherte Anfrage.',
        'SAVE_REASONS': 'Speichern', 'reason': 'Gründe', 'recoverySaved': 'Ein gespeichertes Entscheidungsergebnis ist verfügbar.', 'decision': 'Entscheidung',
    },
    'ru': {
        'MY_DECISIONS': 'Мои решения', 'DECISIONS': 'Выберите фильтр сохранённых решений.',
        'CHOOSE_INTERESTED': 'Интересно', 'CHOOSE_NOT_INTERESTED': 'Не подходит', 'CHOOSE_NEED_MORE_INFO': 'Уточнить',
        'FILTER_INTERESTED': 'Интересно', 'FILTER_NOT_INTERESTED': 'Не подходит', 'FILTER_NEED_MORE_INFO': 'Нужно уточнить',
        'REASONS': 'Выберите причину. Для уточнения выберите одну или несколько, затем нажмите «Сохранить».',
        'REASON_NULL': 'Подтвердить интерес', 'CANCEL': 'Отмена', 'RETRY': 'Повторить то же решение',
        'RESUME': 'Открыть запрос/результат', 'REFRESH': 'Обновить эту карточку',
        'SAVE_PENDING': 'Решение не подтверждено. Повтор сохраняет тот же запрос и выбранные причины.',
        'FAILED': 'Решение не подтверждено. Повторите тот же запрос, не создавая замену.',
        'STALE': 'Данные изменились. Эта попытка ничего не сохранила. Обновите карточку перед новым выбором.',
        'DENIED': 'Текущие права аккаунта/профиля не разрешают сохранение. Новое решение не сохранено.',
        'CONFLICT': 'Запрос не совпадает с сохранённым результатом. Решение-замена не сохранено; вернитесь в меню.',
        'SAVED': 'Решение сохранено.', 'CANCELLED': 'Отменено. Новое решение не сохранено.',
        'CHOOSING': 'Есть незавершённый выбор решения.', 'PREPARED': 'Решение не подтверждено. Повтор использует точный сохранённый запрос.',
        'SAVE_REASONS': 'Сохранить', 'reason': 'Причины', 'recoverySaved': 'Доступен сохранённый результат решения.', 'decision': 'Решение',
    },
}
REASONS = {
    'INTERESTED': (None,),
    'NOT_INTERESTED': ('ROLE_MISMATCH','SENIORITY','LOCATION_OR_WORK_COUNTRY','REMOTE_POLICY',
                     'SALARY','TECH_STACK','COMPANY_OR_BUSINESS_MODEL','OTHER'),
    'NEED_MORE_INFO': ('WORK_COUNTRY_UNCONFIRMED','SALARY_UNKNOWN','REMOTE_POLICY_UNKNOWN','ROLE_DETAILS_UNKNOWN','OTHER'),
}
DECISION_VIEWS = frozenset(('REASONS','SAVE_PENDING','FAILED','STALE','DENIED','CONFLICT','DECISIONS'))


def labels(locale, reason_labels):
    result = dict(COPY.get(locale, COPY['en']))
    result.update({'REASON_' + reason: text for reason, text in reason_labels.items()})
    return result
