"""C1 UI: stored evidence only, UTF-16 bounded HTML and native inline keyboards."""

from telegram_decisions import COPY as DECISION_COPY, DECISION_VIEWS, REASONS, labels

import html
import re
from urllib.parse import urlsplit

# Source descriptions are never translated. These are UI labels, not vacancy facts.
COPY = {
    "en": {
        "brand": "Job Agent AI", "intro": "Browse stored vacancies. Advertised location and permission to work there are separate facts.",
        "SHOW": "Show vacancies", "PROFILES": "Search profile", "MENU": "Menu", "HELP": "Help",
        "website": "Open website", "PROFILE_DE": "Germany", "PROFILE_AT": "Austria",
        "DETAILS": "Details", "COLLAPSE": "Collapse", "NEXT": "Next →", "posting": "Open posting ↗",
        "help": "Choose a search profile, then Show vacancies. Details expands the same card. Next moves forward. Nothing is marked reviewed by browsing. Old or uncertain screens: send /start again. Choose your interface language below.",
        "ERROR": "This card cannot be displayed safely. Open the original posting or website, or restart with /start.",
        "EMPTY": "No stored vacancies currently match this search profile.", "END": "End of this browsing session. Show vacancies starts a fresh list.",
        "profile": "Search profile", "decision": "Saved decision", "none": "No decision", "unknown": "Unknown",
        "location": "Advertised location", "arrangement": "Work arrangement", "salary": "Salary: structured evidence unavailable; inspect the posting.",
        "publication": "Publication evidence", "relative": "Source wording", "observed": "Observed", "stored": "First stored",
        "skills": "Skills: structured evidence unavailable.", "why": "Why shown", "observation": "Stored observation for this search profile; not a confirmed recommendation.",
        "clarify": "To clarify", "country": "Work-country permission and personal authorization need separate verification.",
        "excerpt": "Stored source excerpt (shortened; not extracted responsibilities or skills)",
        "source": "Source", "availability": "Availability", "earlier": "Saved decision refers to earlier evidence.",
        "INTERESTED": "Interested", "NOT_INTERESTED": "Not a fit", "NEED_MORE_INFO": "Needs clarification",
        "REMOTE": "Remote", "HYBRID": "Hybrid", "ONSITE": "On-site", "UNVERIFIED": "Unverified",
        "AVAILABLE": "Available when observed", "UNAVAILABLE": "Unavailable when observed",
    },
    "de": {
        "brand": "Job Agent AI", "intro": "Gespeicherte Stellen ansehen. Angegebener Ort und Arbeitserlaubnis sind getrennte Fakten.",
        "SHOW": "Stellen anzeigen", "PROFILES": "Suchprofil", "MENU": "Menü", "HELP": "Hilfe",
        "website": "Website öffnen", "PROFILE_DE": "Deutschland", "PROFILE_AT": "Österreich",
        "DETAILS": "Details", "COLLAPSE": "Einklappen", "NEXT": "Weiter →", "posting": "Anzeige öffnen ↗",
        "help": "Suchprofil wählen, dann Stellen anzeigen. Details erweitert dieselbe Karte. Weiter geht vorwärts. Lesen markiert nichts als geprüft. Alte oder unklare Ansichten: erneut /start senden. Sprache unten wählen.",
        "ERROR": "Diese Karte kann nicht sicher angezeigt werden. Originalanzeige oder Website öffnen oder mit /start neu beginnen.",
        "EMPTY": "Derzeit passen keine gespeicherten Stellen zu diesem Suchprofil.", "END": "Ende dieser Ansicht. Stellen anzeigen startet eine neue Liste.",
        "profile": "Suchprofil", "decision": "Gespeicherte Entscheidung", "none": "Keine Entscheidung", "unknown": "Unbekannt",
        "location": "Angegebener Ort", "arrangement": "Arbeitsmodell", "salary": "Gehalt: strukturierter Beleg fehlt; Anzeige prüfen.",
        "publication": "Veröffentlichungsbeleg", "relative": "Quellenwortlaut", "observed": "Beobachtet", "stored": "Erstmals gespeichert",
        "skills": "Kenntnisse: strukturierter Beleg fehlt.", "why": "Warum angezeigt", "observation": "Gespeicherte Beobachtung für dieses Suchprofil; keine bestätigte Empfehlung.",
        "clarify": "Zu klären", "country": "Zulässiges Arbeitsland und persönliche Arbeitserlaubnis getrennt prüfen.",
        "excerpt": "Gespeicherter Quellenauszug (gekürzt; keine extrahierten Aufgaben oder Kenntnisse)",
        "source": "Quelle", "availability": "Verfügbarkeit", "earlier": "Die gespeicherte Entscheidung bezieht sich auf frühere Belege.",
        "INTERESTED": "Interessiert", "NOT_INTERESTED": "Nicht passend", "NEED_MORE_INFO": "Klärung nötig",
        "REMOTE": "Remote", "HYBRID": "Hybrid", "ONSITE": "Vor Ort", "UNVERIFIED": "Ungeprüft",
        "AVAILABLE": "Bei Beobachtung verfügbar", "UNAVAILABLE": "Bei Beobachtung nicht verfügbar",
    },
    "ru": {
        "brand": "Job Agent AI", "intro": "Просмотр сохранённых вакансий. Указанная локация и право работать там — отдельные факты.",
        "SHOW": "Показать вакансии", "PROFILES": "Профиль поиска", "MENU": "Меню", "HELP": "Помощь",
        "website": "Открыть сайт", "PROFILE_DE": "Германия", "PROFILE_AT": "Австрия",
        "DETAILS": "Подробнее", "COLLAPSE": "Свернуть", "NEXT": "Далее →", "posting": "Открыть вакансию ↗",
        "help": "Выберите профиль поиска, затем Показать вакансии. Подробнее разворачивает ту же карточку. Далее — переход вперёд. Просмотр не отмечает вакансию проверенной. Старый или неопределённый экран: отправьте /start снова. Язык интерфейса — ниже.",
        "ERROR": "Эту карточку нельзя безопасно показать. Откройте исходное объявление или сайт либо начните заново через /start.",
        "EMPTY": "Сейчас нет сохранённых вакансий для этого профиля поиска.", "END": "Конец текущего просмотра. Показать вакансии начинает новый список.",
        "profile": "Профиль поиска", "decision": "Сохранённое решение", "none": "Нет решения", "unknown": "Неизвестно",
        "location": "Указанная локация", "arrangement": "Формат работы", "salary": "Зарплата: структурированных данных нет; проверьте объявление.",
        "publication": "Данные о публикации", "relative": "Формулировка источника", "observed": "Наблюдалось", "stored": "Впервые сохранено",
        "skills": "Навыки: структурированных данных нет.", "why": "Почему показано", "observation": "Сохранённая вакансия для этого профиля поиска; соответствие не подтверждено.",
        "clarify": "Что уточнить", "country": "Допустимую страну работы и личное право на работу нужно проверить отдельно.",
        "excerpt": "Сохранённый отрывок источника (сокращён; не извлечённые обязанности или навыки)",
        "source": "Источник", "availability": "Доступность", "earlier": "Сохранённое решение относится к прежним данным.",
        "INTERESTED": "Интересно", "NOT_INTERESTED": "Не подходит", "NEED_MORE_INFO": "Нужно уточнить",
        "REMOTE": "Удалённо", "HYBRID": "Гибрид", "ONSITE": "В офисе", "UNVERIFIED": "Не проверено",
        "AVAILABLE": "Была доступна при проверке", "UNAVAILABLE": "Была недоступна при проверке",
    },
}
EVIDENCE_COPY = {
    "en": {"noAssessment": "No current assessment matches this evidence/profile.",
           "excluded": "The current assessment excludes this observation; inspect the posting and stored conditions.",
           "SALARY_UNKNOWN": "Salary evidence is incomplete; check the posting or ask the employer.",
           "REMOTE_POLICY_UNKNOWN": "Remote terms need clarification.",
           "ROLE_NOT_ESTABLISHED": "Role relevance is not established.",
           "other": "Other stored conditions remain unresolved; inspect the original posting.",
           "evidence": "Stored work-location evidence", "reason": "Saved reason", "sourceDate": "Latest alert received"},
    "de": {"noAssessment": "Keine aktuelle Bewertung passt zu diesen Belegen und diesem Profil.",
           "excluded": "Die aktuelle Bewertung schließt diese Beobachtung aus; Anzeige und gespeicherte Bedingungen prüfen.",
           "SALARY_UNKNOWN": "Gehaltsbelege sind unvollständig; Anzeige prüfen oder Arbeitgeber fragen.",
           "REMOTE_POLICY_UNKNOWN": "Remote-Bedingungen klären.",
           "ROLE_NOT_ESTABLISHED": "Die Relevanz der Rolle ist nicht belegt.",
           "other": "Weitere gespeicherte Bedingungen sind ungeklärt; Originalanzeige prüfen.",
           "evidence": "Gespeicherter Beleg zum Arbeitsort", "reason": "Gespeicherter Grund", "sourceDate": "Letzter Stellenalarm erhalten"},
    "ru": {"noAssessment": "Нет актуальной оценки для этих данных и профиля.",
           "excluded": "Текущая оценка исключает эту вакансию; проверьте объявление и сохранённые условия.",
           "SALARY_UNKNOWN": "Данных о зарплате недостаточно; проверьте объявление или спросите работодателя.",
           "REMOTE_POLICY_UNKNOWN": "Условия удалённой работы требуют уточнения.",
           "ROLE_NOT_ESTABLISHED": "Соответствие роли не установлено.",
           "other": "Остались другие неясные условия; проверьте исходное объявление.",
           "evidence": "Сохранённые данные о месте работы", "reason": "Сохранённая причина", "sourceDate": "Последнее уведомление получено"},
}
REASON_COPY = {
    "en": {"ROLE_MISMATCH":"Role mismatch", "SENIORITY":"Seniority", "LOCATION_OR_WORK_COUNTRY":"Location or work country", "REMOTE_POLICY":"Remote policy", "SALARY":"Salary", "TECH_STACK":"Technology stack", "COMPANY_OR_BUSINESS_MODEL":"Company or business model", "OTHER":"Other", "WORK_COUNTRY_UNCONFIRMED":"Work country unconfirmed", "SALARY_UNKNOWN":"Salary unknown", "REMOTE_POLICY_UNKNOWN":"Remote policy unknown", "ROLE_DETAILS_UNKNOWN":"Role details unknown"},
    "de": {"ROLE_MISMATCH":"Rolle passt nicht", "SENIORITY":"Erfahrungsniveau", "LOCATION_OR_WORK_COUNTRY":"Ort oder Arbeitsland", "REMOTE_POLICY":"Remote-Regelung", "SALARY":"Gehalt", "TECH_STACK":"Technologien", "COMPANY_OR_BUSINESS_MODEL":"Unternehmen oder Geschäftsmodell", "OTHER":"Sonstiges", "WORK_COUNTRY_UNCONFIRMED":"Arbeitsland unbestätigt", "SALARY_UNKNOWN":"Gehalt unbekannt", "REMOTE_POLICY_UNKNOWN":"Remote-Regelung unbekannt", "ROLE_DETAILS_UNKNOWN":"Rollendetails unbekannt"},
    "ru": {"ROLE_MISMATCH":"Несоответствие роли", "SENIORITY":"Уровень опыта", "LOCATION_OR_WORK_COUNTRY":"Локация или страна работы", "REMOTE_POLICY":"Правила удалённой работы", "SALARY":"Зарплата", "TECH_STACK":"Технологии", "COMPANY_OR_BUSINESS_MODEL":"Компания или бизнес-модель", "OTHER":"Другое", "WORK_COUNTRY_UNCONFIRMED":"Страна работы не подтверждена", "SALARY_UNKNOWN":"Зарплата неизвестна", "REMOTE_POLICY_UNKNOWN":"Правила удалённой работы неизвестны", "ROLE_DETAILS_UNKNOWN":"Детали роли неизвестны"},
}
for _locale, _labels in COPY.items():
    _labels["OPEN"] = _labels["AVAILABLE"]
    _labels["CLOSED"] = _labels["UNAVAILABLE"]
LANGUAGES = {"LANG_EN": "English", "LANG_DE": "Deutsch", "LANG_RU": "Русский"}


def units(text):
    return len(text.encode("utf-16-le")) // 2


def clip(value, limit):
    value = str(value or "")
    result, count = [], 0
    for char in value:
        size = units(char)
        if count + size > limit - 1:
            return "".join(result) + "…"
        if ord(char) >= 32 or char == "\n":
            result.append(char)
            count += size
    return "".join(result)


def safe_url(value):
    if not isinstance(value, str) or len(value) > 2048 or any(ord(c) < 33 for c in value):
        return None
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme in ("http", "https") and parsed.hostname \
            and not parsed.username and not parsed.password else None
    except ValueError:
        return None


def render_screen(screen, website):
    """Bound every section before escaping; Telegram counts rendered UTF-16 text."""
    c = COPY.get(screen.get("locale"), COPY["en"])
    esc = lambda value, n=240: html.escape(clip(value, n))
    e = EVIDENCE_COPY.get(screen.get("locale"), EVIDENCE_COPY["en"])
    reasons = REASON_COPY.get(screen.get("locale"), REASON_COPY["en"])
    d = labels(screen.get("locale"), reasons)
    unknown = c["unknown"]
    profile = c.get("PROFILE_AT" if screen.get("profile") == "alex-at" else "PROFILE_DE")
    header = f"{c['profile']}: {profile}"
    if screen.get('filter') in ('INTERESTED','NEED_MORE_INFO','NOT_INTERESTED'):
        header += f" · {d['MY_DECISIONS']}: {c[screen['filter']]}"
    view, actions = screen["view"], screen["actions"]
    rows = []

    def button(key, label=None):
        if key in actions:
            rows.append([{"text": label or LANGUAGES.get(key) or d.get(key) or c[key], "callback_data": actions[key]}])

    if view == "CARD":
        card = screen["card"]
        url = safe_url(card.get("url"))
        title = esc(card.get("title") or unknown, 180)
        title = f'<a href="{html.escape(url, quote=True)}">{title}</a>' if url else title
        text = f"{header} · {c['decision']}: {c.get(card.get('decision'), c['none'])}\n{title}\n{esc(card.get('employer') or unknown, 140)}"
        text += f"\n{c['location']}: {esc(card.get('location') or unknown, 180)}"
        text += f"\n{c['arrangement']}: {esc(c.get(card.get('arrangement'), unknown), 60)}\n{c['salary']}"
        facts = card.get("dateFacts") or {}
        pub = facts.get("publication") or {}
        # Do not convert relative wording, precision or conflicts into a publication instant.
        publication = (pub.get("value") if pub.get("kind") in ("DATE_ONLY", "TIMESTAMP")
                       and not facts.get("publicationDisagreement") and not facts.get("evidenceLimitReached") else None)
        text += f"\n{c['publication']}: {esc(publication or unknown, 100)}"
        if pub.get("kind") == "RELATIVE" and pub.get("wording"):
            text += f"\n{c['relative']}: {esc(pub['wording'], 100)} · {c['observed']}: {esc(pub.get('observedAt') or unknown, 60)}"
        text += f"\n{c['stored']}: {esc(facts.get('firstStoredAt') or unknown, 60)}\n{c['skills']}"
        why = e['noAssessment'] if card.get('evaluationState') != 'CURRENT' else e['excluded'] if card.get('assessment') == 'EXCLUDED' else c['observation']
        text += f"\n<b>{c['why']}</b>\n{why}"
        text += f"\n<b>{c['clarify']}</b>\n{c['country']}"
        questions = list(dict.fromkeys(e.get(code, e['other']) for code in (card.get('unknowns') or [])[:6]))
        if questions:
            text += "\n" + esc(" ".join(questions), 240)
        if card.get('countryEvidence'):
            text += f"\n{e['evidence']}: {esc(card['countryEvidence'], 160)}"
        if card.get('reason'):
            text += f"\n{e['reason']}: {esc(reasons.get(card['reason'], unknown), 60)}"
        if facts.get('latestAlertReceivedAt'):
            text += f"\n{e['sourceDate']}: {esc(facts['latestAlertReceivedAt'], 40)}"
        if card.get("earlierDecisionContext"):
            text += f"\n{c['earlier']}"
        if screen.get("expanded"):
            text += f"\n<b>{c['excerpt']}</b>\n{esc(card.get('description') or unknown, 450)}"
        text += f"\n{c['source']}: {esc(card.get('source') or unknown, 50)}"
        text += f" · {c['availability']}: {esc(c.get((facts.get('availability') or {}).get('status') or card.get('availability'), unknown), 70)}"
        if url:
            rows.append([{"text": c["posting"], "url": url}])
        button("COLLAPSE" if screen.get("expanded") else "DETAILS")
        row = []
        for key in ('CHOOSE_INTERESTED', 'CHOOSE_NOT_INTERESTED'):
            if key in actions:
                row.append({'text': d[key], 'callback_data': actions[key]})
        if row:
            rows.append(row)
        row = [{'text': d[key] if key in d else c[key], 'callback_data': actions[key]}
               for key in ('CHOOSE_NEED_MORE_INFO', 'NEXT') if key in actions]
        if row:
            rows.append(row)
        if screen.get('notice') in ('SAVED', 'CANCELLED'):
            text = d[screen['notice']] + "\n" + text
    elif view in DECISION_VIEWS:
        text = f"<b>{c['brand']}</b>\n{header}\n{d[view]}"
        card = screen.get('card') or {}
        title = esc(card.get('title') or unknown, 180)
        url = safe_url(card.get('url'))
        if url:
            title = f'<a href="{html.escape(url, quote=True)}">{title}</a>'
        if view != 'DECISIONS':
            text += "\n" + title
        if view not in ('REASONS','DECISIONS') and screen.get('selectedDecision'):
            text += f"\n{d['decision']}: {c.get(screen['selectedDecision'], unknown)}"
            if screen.get('selectedReason'):
                text += f"\n{d['reason']}: {esc(reasons.get(screen['selectedReason'], unknown), 60)}"
        if view == 'REASONS':
            decision = screen.get('selectedDecision')
            text += f"\n{d['decision']}: {c.get(decision, unknown)}"
            for reason in REASONS.get(decision, ()):
                button('REASON_' + (reason or 'NULL'))
            button('CANCEL')
        elif view == 'DECISIONS':
            for key in ('FILTER_INTERESTED','FILTER_NEED_MORE_INFO','FILTER_NOT_INTERESTED','SHOW','MENU'):
                button(key)
        else:
            for key in ('RETRY','REFRESH','CANCEL','MENU'):
                button(key)
    else:
        text = f"<b>{c['brand']}</b>\n{header}\n"
        text += c["intro"] if view == "MENU" else c["help"] if view == "HELP" else c.get(view, c["PROFILES"])
        if screen.get('recovery'):
            key = 'recoverySaved' if screen['recovery'] == 'SAVED' else screen['recovery']
            text += "\n" + d.get(key, d['SAVE_PENDING'])
            summary = screen.get('pendingSummary') or {}
            title = esc(summary.get('title') or unknown, 180)
            url = safe_url(summary.get('url'))
            if url:
                title = f'<a href="{html.escape(url, quote=True)}">{title}</a>'
            text += "\n" + title
            text += f"\n{d['decision']}: {c.get(summary.get('decision'), unknown)}"
            if summary.get('reason'):
                text += f"\n{d['reason']}: {esc(reasons.get(summary['reason'], unknown), 60)}"
        if view == "PROFILES":
            for key in ("PROFILE_DE", "PROFILE_AT"):
                button(key)
            button("MENU")
        elif view == "HELP":
            for key in LANGUAGES:
                button(key)
            button("MENU")
        else:
            button("SHOW")
            button("PROFILES", c["PROFILES"] + ": " + profile + " ▾")
            button("MY_DECISIONS")
            button("HELP")
            button("RETRY")
            button("RESUME")
            if view != "MENU":
                button("MENU")
        if view == 'ERROR' and safe_url((screen.get('card') or {}).get('url')):
            rows.append([{"text": c['posting'], "url": screen['card']['url']}])
        if safe_url(website):
            rows.append([{"text": c["website"], "url": website}])
    visible = html.unescape(re.sub(r"<[^>]*>", "", text))
    if units(visible) > 3500:
        raise ValueError("SCREEN_LENGTH")
    return {"text": text, "parse_mode": "HTML", "reply_markup": {"inline_keyboard": rows},
            "link_preview_options": {"is_disabled": True}, "protect_content": False}
