"""C1 UI: stored evidence only, UTF-16 bounded HTML and native inline keyboards."""

from telegram_decisions import COPY as DECISION_COPY, DECISION_VIEWS, REASONS, labels

from datetime import datetime, timezone

import html
import re
from urllib.parse import urlsplit, urlunsplit, urlencode

# Source descriptions are never translated. These are UI labels, not vacancy facts.
COPY = {
    "en": {
        "brand": "Job Agent AI", "intro": "New arrivals only. For review uses the selected profile; Needs assessment keeps unresolved cases separate. Source work-country conditions and personal work authorization are separate facts.",
        "SKILLS_EXCLUDED": "Excluded by Skills", "SHOW": "For review", "ASSESS": "Needs assessment", "PROFILES": "Search profile", "MENU": "Menu", "HELP": "Help",
        "website": "Open website", "PROFILE_DE": "Germany", "PROFILE_AT": "Austria",
        "DETAILS": "Details", "COLLAPSE": "Collapse", "NEXT": "Next →", "BACK": "← Back", "posting": "Open posting ↗",
        "help": "Choose a search profile, then For review or Needs assessment. Details expands the same card. Back returns to visited cards; Next moves forward. Nothing is marked reviewed by browsing. Old or uncertain screens: send /start again. Choose your interface language below.",
        "ERROR": "This card cannot be displayed safely. Open the original posting or website, or restart with /start.",
        "EMPTY": "No new vacancies in this list for the selected profile.", "END": "End of this browsing session. Choose For review or Needs assessment to restart.",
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
        "brand": "Job Agent AI", "intro": "Nur neue Eingänge. Zur Prüfung nutzt das Suchprofil; Bewertung ausstehend hält ungeklärte Fälle getrennt. Arbeitsländer laut Quelle und persönliche Arbeitserlaubnis sind getrennte Fakten.",
        "SKILLS_EXCLUDED": "Durch Kenntnisse ausgeschlossen", "SHOW": "Zur Prüfung", "ASSESS": "Bewertung ausstehend", "PROFILES": "Suchprofil", "MENU": "Menü", "HELP": "Hilfe",
        "website": "Website öffnen", "PROFILE_DE": "Deutschland", "PROFILE_AT": "Österreich",
        "DETAILS": "Details", "COLLAPSE": "Einklappen", "NEXT": "Weiter →", "BACK": "← Zurück", "posting": "Anzeige öffnen ↗",
        "help": "Suchprofil wählen, dann Zur Prüfung oder Bewertung ausstehend. Details erweitert dieselbe Karte. Zurück zeigt besuchte Karten; Weiter geht vorwärts. Lesen markiert nichts als geprüft. Alte oder unklare Ansichten: erneut /start senden. Sprache unten wählen.",
        "ERROR": "Diese Karte kann nicht sicher angezeigt werden. Originalanzeige oder Website öffnen oder mit /start neu beginnen.",
        "EMPTY": "Keine neuen Stellen in dieser Liste für das gewählte Suchprofil.", "END": "Ende dieser Ansicht. Zur Prüfung oder Bewertung ausstehend startet neu.",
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
        "brand": "Job Agent AI", "intro": "Только новые поступления. «К рассмотрению» — отбор по профилю; «Требуют оценки» — неясное соответствие. Условия страны работы и личное право на работу — разные факты.",
        "SHOW": "К рассмотрению", "ASSESS": "Требуют оценки", "PROFILES": "Профиль поиска", "MENU": "Меню", "HELP": "Помощь",
        "website": "Открыть сайт", "PROFILE_DE": "Германия", "PROFILE_AT": "Австрия",
        "DETAILS": "Подробнее", "COLLAPSE": "Свернуть", "NEXT": "Далее →", "BACK": "← Назад", "posting": "Открыть вакансию ↗",
        "help": "Выберите профиль поиска, затем К рассмотрению или Требуют оценки. Подробнее разворачивает ту же карточку. Назад — к просмотренным карточкам, Далее — вперёд. Просмотр не отмечает вакансию проверенной. Старый или неопределённый экран: отправьте /start снова. Язык интерфейса — ниже.",
        "ERROR": "Эту карточку нельзя безопасно показать. Откройте исходное объявление или сайт либо начните заново через /start.",
        "EMPTY": "В этом списке пока нет новых вакансий для выбранного профиля.", "END": "Конец просмотра. Выберите К рассмотрению или Требуют оценки для нового просмотра.",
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


SALARY_COPY = {'en': {'SALARY_NOT_COMPARABLE': 'Pay is stated but cannot be compared with the profile currency or period; no conversion is assumed.', 'SALARY_EVIDENCE_UNRESOLVED': 'Source pay evidence is incomplete or conflicting; inspect Details.', 'SALARY_FACTS_UNAVAILABLE': 'Stored pay facts are unavailable; this does not mean the source omitted pay.', 'BASE': 'base salary'}, 'de': {'SALARY_NOT_COMPARABLE': 'Die Vergütung ist angegeben, aber Währung oder Zeitraum sind nicht mit dem Profil vergleichbar; keine Umrechnung wird angenommen.', 'SALARY_EVIDENCE_UNRESOLVED': 'Die Vergütungsbelege sind unvollständig oder widersprüchlich; Details prüfen.', 'SALARY_FACTS_UNAVAILABLE': 'Gespeicherte Vergütungsfakten sind nicht verfügbar; das bedeutet nicht, dass die Quelle keine Vergütung nennt.', 'BASE': 'Grundgehalt'}, 'ru': {'SALARY_NOT_COMPARABLE': 'Оплата указана, но её валюта или период несопоставимы с профилем; пересчёт не предполагается.', 'SALARY_EVIDENCE_UNRESOLVED': 'Данные об оплате неполны или противоречивы; проверьте Подробнее.', 'SALARY_FACTS_UNAVAILABLE': 'Сохранённые факты об оплате недоступны; это не означает, что источник не указал оплату.', 'BASE': 'базовая оплата'}}
for _locale, _salary in SALARY_COPY.items():
    EVIDENCE_COPY[_locale].update(_salary)

COPY["ru"]["SKILLS_EXCLUDED"]="Исключены по навыкам"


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


FACT_COPY = {
    "ru": {"contract":"Договор", "workload":"Нагрузка", "skills":"Навыки", "salary":"Оплата", "AT_LEAST":"от ",
        "hourly":"час", "monthly":"месяц", "annual":"год", "weekly":"неделю", "daily":"день",
        "Contractor":"Контракт", "Full Time":"Полная занятость", "Part Time":"Частичная занятость",
        "countries":"Страны по данным источника", "WORLDWIDE":"Весь мир", "published":"Опубликовано",
        "updated":"Обновлено", "stored":"Сохранено", "sourceClaim":"по данным источника",
        "conditions":"Условия из описания", "evidence":"Фрагменты с навыками", "Berlin":"Берлин"},
    "de": {"contract":"Vertrag", "workload":"Arbeitszeit", "skills":"Kenntnisse", "salary":"Vergütung", "AT_LEAST":"ab ",
        "hourly":"Stunde", "monthly":"Monat", "annual":"Jahr", "weekly":"Woche", "daily":"Tag",
        "Contractor":"Auftrag", "Full Time":"Vollzeit", "Part Time":"Teilzeit",
        "countries":"Länder laut Quelle", "WORLDWIDE":"Weltweit", "published":"Veröffentlicht",
        "updated":"Aktualisiert", "stored":"Gespeichert", "sourceClaim":"laut Quelle",
        "conditions":"Bedingungen aus der Beschreibung", "evidence":"Kenntnisbelege", "Berlin":"Berlin"},
    "en": {"contract":"Contract", "workload":"Workload", "skills":"Skills", "salary":"Pay", "AT_LEAST":"from ",
        "hourly":"hour", "monthly":"month", "annual":"year", "weekly":"week", "daily":"day",
        "countries":"Countries reported by source", "WORLDWIDE":"Worldwide", "published":"Published",
        "updated":"Updated", "stored":"Stored", "sourceClaim":"source claim",
        "conditions":"Conditions from description", "evidence":"Skill evidence", "Berlin":"Berlin"},
}

# Source facts share canonical period keys across channels; render localized labels.
for _labels in FACT_COPY.values():
    for _canonical, _source_key in {"year":"annual", "month":"monthly", "hour":"hourly", "week":"weekly"}.items():
        _labels[_canonical]=_labels[_source_key]

for _locale, _values in {
    "ru": {"REQUIRED":"Требуется", "PREFERRED":"Желательно", "MENTIONED":"Упоминается",
        "countryUnknown":"Допустимость работы из вашей страны нужно уточнить", "predominantlyRemote":"Преимущественно удалённо"},
    "en": {"REQUIRED":"Required", "PREFERRED":"Preferred", "MENTIONED":"Mentioned",
        "countryUnknown":"Eligibility to work from your country needs clarification", "predominantlyRemote":"Predominantly remote"},
    "de": {"REQUIRED":"Erforderlich", "PREFERRED":"Wünschenswert", "MENTIONED":"Erwähnt",
        "countryUnknown":"Zulässigkeit der Arbeit aus Ihrem Land muss geklärt werden", "predominantlyRemote":"Überwiegend remote"},
}.items():
    FACT_COPY[_locale].update(_values)

for _locale, _values in {
    "ru": {"sourceCandidates":"Названия источника — нормализация не проверена", "requirementText":"Текст требований"},
    "en": {"sourceCandidates":"Source names — normalization unverified", "requirementText":"Requirement text"},
    "de": {"sourceCandidates":"Quellenbezeichnungen — Normalisierung ungeprüft", "requirementText":"Anforderungstext"},
}.items():
    FACT_COPY[_locale].update(_values)


def clip_words(value, limit):
    value = str(value or "")
    shortened = clip(value, limit)
    if shortened == value:
        return value
    prefix = shortened.rstrip("…")
    # Only complete source words, including when a UTF-16 boundary splits a word.
    return re.sub(r"\s+\S*$", "", prefix).rstrip() + "…"


def ordered_skills(source):
    priority = {"REQUIRED": 0, "PREFERRED": 1, "MENTIONED": 2}
    selected = {}
    for item in sorted(source.get("skills") or [], key=lambda x: priority.get(x.get("requirement"), 2)):
        key = item.get("key") or str(item.get("name") or "").casefold()
        selected.setdefault(key, item)
    return list(selected.values())



def readable_date(value, locale):
    if not isinstance(value, str):
        return None
    try:
        if len(value) == 10:
            return datetime.strptime(value, "%Y-%m-%d").strftime("%d.%m.%Y")
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if instant.tzinfo is None:
            return None
        local = instant.astimezone(timezone.utc)
        return local.strftime("%d.%m.%Y · %H:%M") + " (" + "UTC" + ")"
    except (ValueError, OverflowError):
        return None


COMPARISON_COPY = {
 "en": {"title":"Skills comparison", "CURRENT":"Current", "PENDING":"Pending batch refresh", "STALE":"Stale comparison — no current result",
  "NO_EVIDENCE":"No stored requirement evidence", "NO_SOURCE_TEXT":"Source text unavailable", "OVERSIZE":"Source text exceeds the bound",
  "FAILED":"Comparison processing failed", "UNAVAILABLE":"Comparison unavailable", "CONTEXT_CHANGED":"Source changed; reopen the card",
  "strengths":["Required","Preferred","Strength unknown"], "outcomes":["Covered","Gap","Unassessed","Related only"],
  "partial":"Partial evidence; not every vacancy requirement is covered.", "groups":"Counts are stored requirement groups, not a suitability score.",
  "mention":"Source mention / display only", "more":"More comparison evidence on the website; details shortened.","proof":"Source", "assessed":"Your assessment", "condition":"Condition", "parent":"Group"},
 "de": {"title":"Kompetenzvergleich", "CURRENT":"Aktuell", "PENDING":"Batch-Aktualisierung ausstehend", "STALE":"Vergleich veraltet — kein aktuelles Ergebnis",
  "NO_EVIDENCE":"Keine gespeicherten Anforderungsbelege", "NO_SOURCE_TEXT":"Quelltext fehlt", "OVERSIZE":"Quelltext überschreitet die Grenze",
  "FAILED":"Vergleichsverarbeitung fehlgeschlagen", "UNAVAILABLE":"Vergleich nicht verfügbar", "CONTEXT_CHANGED":"Quelle geändert; Karte erneut öffnen",
  "strengths":["Erforderlich","Bevorzugt","Stärke unbekannt"], "outcomes":["Abgedeckt","Lücke","Unbewertet","Nur verwandt"],
  "partial":"Teilbelege; keine vollständige Abdeckung aller Anforderungen.", "groups":"Gezählt werden gespeicherte Anforderungsgruppen, kein Eignungswert.",
  "mention":"Quellenerwähnung / nur Anzeige", "more":"Weitere Vergleichsbelege auf der Website; Details gekürzt.","proof":"Quelle", "assessed":"Ihre Einschätzung", "condition":"Bedingung", "parent":"Gruppe"},
 "ru": {"title":"Сравнение навыков", "CURRENT":"Актуально", "PENDING":"Ожидает обновления batch", "STALE":"Сравнение устарело — актуального результата нет",
  "NO_EVIDENCE":"Нет сохранённых требований", "NO_SOURCE_TEXT":"Текст источника недоступен", "OVERSIZE":"Текст превышает допустимый размер",
  "FAILED":"Ошибка обработки сравнения", "UNAVAILABLE":"Сравнение недоступно", "CONTEXT_CHANGED":"Источник изменился; откройте карточку заново",
  "strengths":["Обязательно","Желательно","Важность неизвестна"], "outcomes":["Покрыто","Пробел","Не оценено","Только смежное"],
  "partial":"Данные неполны; это не покрытие всех требований вакансии.", "groups":"Считаются сохранённые группы требований, не общий балл соответствия.",
  "mention":"Упоминание источника / без оценки", "more":"Больше доказательств на сайте; детали сокращены.","proof":"Источник", "assessed":"Ваша оценка", "condition":"Условие", "parent":"Группа"},
}


MATCH_LABELS = {
 "en": {"MET":"met","MINOR":"small shortfall","SEVERE":"serious shortfall","BLOCKER":"critical gap","UNKNOWN":"not assessed",
 "REQUIRED":"required","PREFERRED":"preferred","MENTIONED":"mentioned","CERTIFICATE_EXPIRED":"certificate expired",
 "CERTIFICATE_HELD":"certificate held","CERTIFICATE_NOT_HELD":"certificate not held","CERTIFICATE_UNASSESSED":"certificate not assessed",
 "EDUCATION_TYPE_UNRESOLVED":"education type needs clarification","EDUCATION_FIELD_UNRESOLVED":"field equivalence needs clarification",
 "ACADEMIC_LEVEL_UNRESOLVED":"academic level needs clarification","ACADEMIC_LEVEL_BELOW_REQUIRED":"academic level below requirement","EDUCATION_MATCH":"education meets requirement",
 "BLOCKER_POSSIBLE":"required: blocker or shortfall possible","GROUP_BLOCKER_RULED_OUT":"known alternatives rule out a group blocker","PREFERRED_ONLY":"preferred contribution only","points":"points"},
 "de": {"MET":"erfüllt","MINOR":"kleine Lücke","SEVERE":"deutliche Lücke","BLOCKER":"kritische Lücke","UNKNOWN":"nicht eingeschätzt",
 "REQUIRED":"erforderlich","PREFERRED":"wünschenswert","MENTIONED":"erwähnt","CERTIFICATE_EXPIRED":"Zertifikat abgelaufen",
 "CERTIFICATE_HELD":"Zertifikat vorhanden","CERTIFICATE_NOT_HELD":"Zertifikat fehlt","CERTIFICATE_UNASSESSED":"Zertifikat nicht eingeschätzt",
 "EDUCATION_TYPE_UNRESOLVED":"Ausbildungsart klären","EDUCATION_FIELD_UNRESOLVED":"Gleichwertigkeit des Fachs klären",
 "ACADEMIC_LEVEL_UNRESOLVED":"akademischen Abschluss klären","ACADEMIC_LEVEL_BELOW_REQUIRED":"Abschluss unter Anforderung","EDUCATION_MATCH":"Abschluss erfüllt Anforderung",
 "BLOCKER_POSSIBLE":"erforderlich: Ausschluss oder Lücke möglich","GROUP_BLOCKER_RULED_OUT":"bekannte Alternativen schließen Gruppenausschluss aus","PREFERRED_ONLY":"nur Wunschkenntnisse","points":"Punkte"},
 "ru": {"MET":"выполнено","MINOR":"небольшой пробел","SEVERE":"существенный пробел","BLOCKER":"критический пробел","UNKNOWN":"не оценено",
 "REQUIRED":"обязательно","PREFERRED":"желательно","MENTIONED":"упоминание","CERTIFICATE_EXPIRED":"сертификат просрочен",
 "CERTIFICATE_HELD":"сертификат есть","CERTIFICATE_NOT_HELD":"сертификата нет","CERTIFICATE_UNASSESSED":"сертификат не оценён",
 "EDUCATION_TYPE_UNRESOLVED":"уточнить вид образования","EDUCATION_FIELD_UNRESOLVED":"уточнить соответствие специальности",
 "ACADEMIC_LEVEL_UNRESOLVED":"уточнить уровень образования","ACADEMIC_LEVEL_BELOW_REQUIRED":"образование ниже требования","EDUCATION_MATCH":"образование соответствует",
 "BLOCKER_POSSIBLE":"обязательно: возможен критический или иной пробел","GROUP_BLOCKER_RULED_OUT":"известные альтернативы исключают критический пробел группы","PREFERRED_ONLY":"влияет только на желательные навыки","points":"баллы"}
}

def match_fact(value, locale):
    if not isinstance(value,dict):return str(value)
    terms={"en":{"ACADEMIC":"academic","VOCATIONAL":"vocational","OTHER":"other","BACHELOR":"Bachelor","MASTER":"Master","DOCTORATE":"Doctorate",True:"held",False:"not held"},
           "de":{"ACADEMIC":"akademisch","VOCATIONAL":"beruflich","OTHER":"andere","BACHELOR":"Bachelor","MASTER":"Master","DOCTORATE":"Promotion",True:"vorhanden",False:"fehlt"},
           "ru":{"ACADEMIC":"академическое","VOCATIONAL":"профессиональное","OTHER":"иное","BACHELOR":"бакалавр","MASTER":"магистр","DOCTORATE":"докторская степень",True:"есть",False:"нет"}}
    return " · ".join(str(terms[locale].get(item,item)) for item in value.values() if item is not None)

def match_note(note, locale):
    if note.startswith("Version: "):
        return {"en":"Version","de":"Version","ru":"Версия"}[locale]+": "+note[9:]
    suffix=" required; owner years are untracked."
    if note.endswith(suffix):
        return note[:-len(suffix)]+" · "+{"en":"required; owner years are not tracked","de":"erforderlich; eigene Berufsjahre werden nicht erfasst","ru":"требуется; стаж владельца не учитывается"}[locale]
    return note

def comparison_text(value, expanded, locale):
    c=COMPARISON_COPY[locale];data=value or {"state":"UNAVAILABLE"}
    if data.get("state")=="UNAVAILABLE" and data.get("reason")=="NOT_ACTIONABLE":
        return {"en":"Other observation — outside actionable skill matching.","de":"Weitere Beobachtung — außerhalb der aktiven Bewertung.","ru":"Прочее наблюдение — вне активного сопоставления навыков."}[locale]
    exclusion=data.get("skillsExclusion") or {}
    excluded_label=COPY[locale]["SKILLS_EXCLUDED"] if exclusion.get("excluded") else None
    lines=["<b>"+c["title"]+"</b>: "+c.get(data.get("state"),c["UNAVAILABLE"])]
    if excluded_label: lines.append(excluded_label)
    if data.get("reasonContext")=="UPDATED":
        lines.append({"en":"Skills evidence changed; these details describe the current calculation.",
         "de":"Die Kenntnisbelege haben sich geändert; diese Details zeigen die aktuelle Berechnung.",
         "ru":"Данные по навыкам изменились; здесь показан текущий расчёт."}[locale])
    if expanded and data.get("identity") is not None:
        lines.append({"en":"Calculation", "de":"Berechnung", "ru":"Расчёт"}[locale]+": "+html.escape(str(data["identity"])))
    if data.get("state")!="CURRENT":return "\n".join(lines)
    if data.get("formulaVersion") == "v2.0":
        labels = {"en": ("Match with your skills", "No score", "Preliminary", "Coverage", "Up to"),
                  "de": ("Passung zu Ihren Fähigkeiten", "Keine Punktzahl", "Vorläufig", "Abdeckung", "Bis zu"),
                  "ru": ("Соответствие вашим навыкам", "Без оценки", "Предварительно", "Покрытие", "До")}[locale]
        def rounded(value):
            from decimal import Decimal, ROUND_HALF_UP
            return str(Decimal(str(value)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        score = data.get("score")
        lines.append(labels[0] + ": " + (labels[1] if score is None else rounded(score) + "/100"))
        if data.get("category") in ("red","orange","yellow","green"):
            marks={"red":"🔴","orange":"🟠","yellow":"🟡","green":"🟢"}
            lines.append(marks[data["category"]]+" "+MATCH_LABELS[locale].get(data.get("worst"),""))
        if data.get("preliminary"):
            lines.append(labels[2])
        if data.get("coverage") is not None:
            lines.append(labels[3] + ": " + rounded(100 * data["coverage"]) + "%")
        if data.get("potential") is not None:
            lines.append(labels[4] + " " + rounded(data["potential"]))
        sections={"en":["Fits","Insufficient data","Serious shortfall","Blockers"],"de":["Passend","Unzureichende Daten","Deutliche Lücke","Ausschlussgründe"],
                  "ru":["Соответствуют","Недостаточно данных","Существенный пробел","Критические пробелы"]}
        names=("FITS","INSUFFICIENT_DATA","SERIOUS_SHORTFALL","BLOCKERS")
        if data.get("section") in names:
            lines.append(sections[locale][names.index(data["section"])])
        if expanded:
            optional={"en":"Missing preferred skills do not exclude the vacancy.","de":"Fehlende Wunschkenntnisse schließen die Stelle nicht aus.","ru":"Отсутствие желательных навыков не исключает вакансию."}
            losses=data.get("largestLosses") or []
            if losses:
                title={"en":"Largest score losses","de":"Größte Punktabzüge","ru":"Основные потери баллов"}[locale]
                lines.append(title+": "+", ".join(html.escape(clip_words(" / ".join(x["names"]),45))+" −"+str(round(x["points"],2)) for x in losses[:3]))
            if any(item.get("importance") in ("PREFERRED","MENTIONED") for item in data.get("items") or []):
                lines.append(optional[locale])
            for item in data.get("items") or []:
                choices=item.get("alternatives") or []
                rows=[]
                for term in choices:
                    actual=(item.get("assessed") or {}).get(term["id"])
                    if isinstance(actual,dict): actual=match_fact(actual,locale)
                    target={"en":"target/floor","de":"Ziel/Minimum","ru":"цель/минимум"}[locale]
                    rows.append(clip_words(term["name"],45)+" · "+c["assessed"]+" "+("?" if actual is None else str(actual))+
                                " · "+target+" "+str(term["target"])+"/"+str(term["floor"]))
                quote=next((q["text"] for a in choices for q in a.get("evidence",[])), "")
                row=" / ".join(rows)+" · "+MATCH_LABELS[locale].get(item.get("eligibility") or item.get("importance"),"?")
                if item.get("importanceUncertain"): row+=" · "+{"en":"importance unclear","de":"Bedeutung unklar","ru":"важность неясна"}[locale]
                if any(term.get("targetSource")=="default" for term in choices):
                    row+=" · "+{"en":"default target","de":"Standardziel","ru":"цель по умолчанию"}[locale]
                for term in choices:
                    for note in term.get("notes") or []: row+=" · "+clip_words(match_note(note,locale),55)
                for edit in item.get("overrides") or []:
                    row+=" · "+{"en":"corrected","de":"korrigiert","ru":"исправлено"}[locale]+" "+str(edit.get("recordedAt",""))[:10]
                if item.get("points") is not None: row+=" · "+str(round(item["points"],2))+" "+MATCH_LABELS[locale]["points"]
                for term in choices:
                    effect=(item.get("assessmentEffects") or {}).get(term["id"])
                    if effect: row+=" · "+MATCH_LABELS[locale].get(effect,"")
                    reason=(item.get("qualificationReasons") or {}).get(term["id"])
                    if reason: row+=" · "+MATCH_LABELS[locale].get(reason,{"en":"needs clarification","de":"Klärung erforderlich","ru":"требует уточнения"}[locale])
                if quote: row+=" · "+clip_words(quote,80)
                if item.get("unresolved"): row=c["partial"]+" · "+clip_words(item["unresolved"]["text"],80)
                if units("\n".join(lines+[row,c["more"]]))>900:
                    lines.append(c["more"]);break
                lines.append(html.escape(row))
            if data.get("nextOffset") is not None and c["more"] not in lines:lines.append(c["more"])
        return "\n".join(lines)
    for key,label in zip(("REQUIRED","PREFERRED","UNKNOWN"),c["strengths"]):
        counts=(data.get("summary") or {}).get(key)
        if counts is not None:
            lines.append(label+": "+" · ".join(text+" "+(str(counts[code]) if type(counts.get(code)) is int and counts[code]>=0 else "?") for code,text in zip(("COVERED","GAP","NOT_ASSESSED","RELATED_ONLY"),c["outcomes"])))
    lines.append(c["partial"] if data.get("additionalRequirementsUnknown") or data.get("sourceStatus")!="COMPLETE" else c["groups"])
    # Reserve a visible truncation notice rather than losing status or overflowing the card.
    maximum=950;shown=0
    if expanded:
        for item in data.get("items") or []:
            outcome=dict(zip(("COVERED","GAP","NOT_ASSESSED","RELATED_ONLY"),c["outcomes"])).get(item.get("outcome"),c["outcomes"][2])
            name=({"en":"ALL (AND)","de":"ALLE (AND)","ru":"ВСЕ (AND)"}[locale] if item.get("operator")=="AND" else {"en":"ANY (OR)","de":"EINE Alternative (OR)","ru":"ЛЮБОЕ (OR)"}[locale]) if item.get("operator") else item.get("name","")
            label=({"en":"Negated requirement · excluded from counts","de":"Verneinte Anforderung · nicht mitgezählt","ru":"Отрицаемое требование · вне подсчёта"}.get(locale,"Negated requirement · excluded from counts") if item.get("reason")=="NEGATED_REQUIREMENT" else c["mention"]) if item.get("displayOnly") else dict(zip(("REQUIRED","PREFERRED","UNKNOWN"),c["strengths"])).get(item.get("strength"),c["strengths"][2])+" · "+outcome
            row=str(item.get("index",0)+1)+". "+clip_words(name,55)+" · "+label
            if item.get("parent") is not None:row+=" · "+c["parent"]+" "+str(item["parent"]+1)
            if item.get("sourceExcerpt"):row+="\n"+c["proof"]+": "+clip_words(item["sourceExcerpt"],100)+(" …" if item.get("excerptTruncated") else "")
            for constraint in item.get("constraints") or []:
                row+="\n"+c["condition"]+": "+str(constraint.get("kind",""))+" · "+clip_words(constraint.get("sourceExcerpt",""),60)+(" …" if constraint.get("excerptTruncated") else "")
            assessed=item.get("assessed") or {}
            parts=[]
            if item.get("kind")=="LANGUAGE" and assessed.get("languageLevel"):
                parts.append(assessed["languageLevel"])
            elif item.get("kind") in ("EDUCATION","CERTIFICATION") and type(assessed.get("qualificationConfirmed")) is bool:
                parts.append(({"en":["Qualification not held","Qualification confirmed"],"de":["Qualifikation fehlt","Qualifikation bestätigt"],"ru":["Квалификация отсутствует","Квалификация подтверждена"]}[locale])[assessed["qualificationConfirmed"]])
            elif item.get("kind") not in ("LANGUAGE","EDUCATION","CERTIFICATION"):
                level=assessed.get("level") or item.get("actualLevel")
                levels={"en":{"NONE":"None","BASIC":"Basic","GOOD":"Good","EXCELLENT":"Excellent","NOT_ASSESSED":"Not assessed"},"de":{"NONE":"Keine","BASIC":"Grundlagen","GOOD":"Gut","EXCELLENT":"Sehr gut","NOT_ASSESSED":"Unbewertet"},"ru":{"NONE":"Нет","BASIC":"Базовый","GOOD":"Хороший","EXCELLENT":"Отличный","NOT_ASSESSED":"Не оценено"}}
                if level:parts.append(levels[locale].get(level,c["outcomes"][2]))
            if assessed.get("years") is not None:parts.append({"en":"Years","de":"Jahre","ru":"Лет"}[locale]+": "+str(assessed["years"]))
            if assessed.get("version"):parts.append({"en":"Version","de":"Version","ru":"Версия"}[locale]+": "+str(assessed["version"]))
            assessment=" · ".join(parts)
            if assessment:row+="\n"+c["assessed"]+": "+assessment
            plain="\n".join(lines)+"\n"+row+"\n"+c["more"]
            if units(html.unescape(re.sub(r"<[^>]*>","",plain)))>maximum:break
            lines.append(html.escape(row));shown+=1
        if shown<len(data.get("items") or []) or data.get("nextOffset") is not None or data.get("pageTruncated") or data.get("detailsTruncated") or data.get("detailsUnavailable"):
            lines.append(c["more"])
    return "\n".join(lines)


def card_body(card, expanded, locale, header):
    saved_reasons = card.get("ownerReasons")
    if saved_reasons is None: saved_reasons = [card["reason"]] if card.get("reason") else []
    reason_budget = units("; ".join(REASON_COPY[locale].get(x,COPY[locale]["unknown"]) for x in saved_reasons))
    c, e, f = COPY[locale], EVIDENCE_COPY[locale], FACT_COPY[locale]
    esc = lambda value, n=240: html.escape(clip(value, n))
    source = card.get("sourceFacts") or {}
    url = safe_url(card.get("url"))
    title = esc(card.get("title") or c["unknown"], 180)
    if url:
        title = f'<a href="{html.escape(url, quote=True)}">{title}</a>'
    text = header + "\n" + title
    employer = source.get("employer") or card.get("employer")
    if employer and employer not in ("Employer unknown", "Employer not verified"):
        text += "\n" + esc(employer, 160) + " · " + f["sourceClaim"]
    location = source.get("locationRestrictions") or []
    arrangement = source.get("arrangement") or card.get("arrangement")
    remote = str(source.get("remoteEvidence") or "").casefold()
    places = [f["predominantlyRemote"] if "überwiegend" in remote else c[arrangement]] if arrangement in ("REMOTE", "HYBRID", "ONSITE") else []
    if source.get("remoteScope") == "WORLDWIDE":
        places.append(f["WORLDWIDE"])
    if location:
        places.append(f["countries"] + ": " + ", ".join(str(x) for x in location))
    elif card.get("location"):
        places.append(card["location"])
    if places:
        text += "\n" + esc(" · ".join(places), 260)
    terms = []
    if source.get("contract"):
        terms.append(f.get(source["contract"], source["contract"]))
    if source.get("workload"):
        terms.append(source["workload"])
    if terms:
        text += "\n" + esc(" · ".join(terms), 180)
    pay = source.get("salary") or {}
    if pay.get("minSalary") is not None or pay.get("maxSalary") is not None:
        bounds = [str(pay[k]).rstrip("0").rstrip(".") if "." in str(pay[k]) else str(pay[k])
                  for k in ("minSalary", "maxSalary") if pay.get(k) is not None]
        text += "\n" + f["salary"] + ": " + f.get(pay.get("qualifier"), "") + esc("–".join(dict.fromkeys(bounds)) + " " +
            str(pay.get("currency") or "") + (" / " + f.get(pay["period"], pay["period"]) if pay.get("period") else ""), 120)
    if pay.get("basis") == "BASE":
        text += " · " + SALARY_COPY[locale]["BASE"]
    salary_code = ("SALARY_FACTS_UNAVAILABLE" if source.get("salaryStatus") == "UNAVAILABLE" else
                   "SALARY_EVIDENCE_UNRESOLVED" if source.get("salaryStatus") in ("AMBIGUOUS", "CONFLICTING") else
                   next((code for code in (card.get("unknowns") or []) if code in SALARY_COPY[locale]), None))
    if salary_code:
        text += "\n" + SALARY_COPY[locale][salary_code]
    summary = source.get("summary") or card.get("description")
    if summary:
        text += "\n\n" + esc(summary, 350)
    groups = source.get("skillGroups") or {}
    if not groups:
        for skill in ordered_skills(source):
            groups.setdefault(skill.get("requirement", "MENTIONED"), []).append(skill.get("name", ""))
    for requirement in ("REQUIRED", "PREFERRED", "MENTIONED"):
        names = list(dict.fromkeys(groups.get(requirement) or []))
        if names:
            text += "\n" + f[requirement] + ": " + esc(clip_words(", ".join(names), 110), 110)
    dates = card.get("dateFacts") or {}
    publication = dates.get("publication") or {}
    valid = not dates.get("publicationDisagreement") and not dates.get("evidenceLimitReached")
    date = readable_date(publication.get("value"), locale) if valid and publication.get("kind") in ("DATE_ONLY", "TIMESTAMP") else None
    if publication.get("kind") == "RELATIVE" and publication.get("wording"):
        text += "\n" + c["relative"] + ": " + esc(publication["wording"], 100)
        observed = readable_date(publication.get("observedAt"), locale)
        if observed:
            text += " · " + c["observed"] + ": " + observed
    if date:
        field = str(publication.get("field") or "").lower()
        text += "\n" + f["updated" if field in ("updatedat", "updated_at", "updateddate", "lastmodified") or (field == "pubdate" and (card.get("source") == "HIMALAYAS" or publication.get("namespace") == "himalayas")) else "published"] + ": " + date
    else:
        date = readable_date(dates.get("firstStoredAt"), locale)
        if date:
            text += "\n" + f["stored"] + ": " + date
    # Country eligibility is independent of payment and other warning priorities.
    if card.get("countryEligibility") != "CONFIRMED":
        text += "\n" + f["countryUnknown"]
    conditions = list(dict.fromkeys(source.get("conditions") or []))
    pay_condition = source.get("payCondition") or next((x for x in conditions if "paid per task" in x.lower() or "output-based" in x.lower()), None)
    warning = e["excluded"] if card.get("assessment") == "EXCLUDED" else c["earlier"] if card.get("earlierDecisionContext") else pay_condition
    if warning:
        text += "\n\n⚠ " + esc(clip_words(warning, 180), 180)
    if expanded:
        # Conditions get individual limits; a preceding broad paragraph cannot consume their budget.
        if conditions:
            text += "\n<b>" + f["conditions"] + "</b>"
            for condition in conditions[:3]:
                text += "\n" + esc(clip_words(condition, 160), 160)
        seen_evidence = set()
        evidence = []
        evidence_identities = []
        for skill in ordered_skills(source):
            original = skill.get("evidence") or ""
            identity = " ".join(original.split()).casefold()
            if identity and identity not in seen_evidence:
                seen_evidence.add(identity)
                evidence.append(f.get(skill.get("requirement"), f["MENTIONED"]) + ": " + clip_words(original, 120))
                evidence_identities.append(identity)
        if evidence:
            text += "\n<b>" + f["evidence"] + "</b>"
            for line in evidence[:6]:
                text += "\n" + esc(line, 145)
        def extra_line(label, value, limit):
            nonlocal text
            # Reserve footer/decision space; extra source records never cause an ERROR screen.
            visible = html.unescape(re.sub(r"<[^>]*>", "", text))
            prefix = label + ": " if label else ""
            available = 3150 - max(0, reason_budget-70) - units(visible) - units(prefix) - 1
            if available >= 40:
                text += "\n" + prefix + esc(clip_words(value, min(limit, available)), min(limit, available))
        if source.get("salaryEvidence"):
            extra_line(f["salary"], source["salaryEvidence"], 320)
        shown_source = set(evidence_identities[:6])
        candidate_preview = (source.get("skillCandidates") or [])[:3]
        if candidate_preview:
            names = "; ".join(str(item.get("name") or "") + " · " + f.get(item.get("requirement"), f["MENTIONED"]) for item in candidate_preview)
            extra_line(f["sourceCandidates"], names, 220)
            for item in candidate_preview:
                proof = item.get("evidence") or ""
                identity = " ".join(proof.split()).casefold()
                if identity and identity not in shown_source:
                    extra_line(f["evidence"], proof, 120)
                    shown_source.add(identity)
                    break
        for requirement in (source.get("unparsedRequirements") or [])[:1]:
            value = requirement.get("text") or ""
            if " ".join(value.split()).casefold() not in shown_source:
                extra_line(f["requirementText"], value, 140)
        details = source.get("description") or card.get("description")
        if details and not source.get("skillCandidates") and not source.get("unparsedRequirements"):
            extra_line("", details, 200)
    text += "\n" + c["source"] + ": " + esc(card.get("source") or c["unknown"], 50)
    text += " · " + c["decision"] + ": " + c.get(card.get("decision"), c["none"])
    if saved_reasons:
        text += "\n" + e["reason"] + ": " + esc("; ".join(REASON_COPY[locale].get(x,c["unknown"]) for x in saved_reasons), 360)
    return text


COUNTER_COPY = {
    "en": {"reopen": "Open the list again: choose For review or Needs assessment.",
           "position": "Vacancy {n} of {m}", "undecided": "Without a decision: {k}",
           "changed": "This vacancy is no longer available in this list. Choose Next.",
           "end": "No more available vacancies ahead in this list. Earlier vacancies passed without a decision may still remain undecided.",
           "help": "Positions refer to the list captured when you opened it; numbers may skip. The undecided count includes only captured vacancies currently available in that list. Open a fresh list for new arrivals."},
    "de": {"reopen": "Liste erneut öffnen: Zur Prüfung oder Bewertung ausstehend wählen.",
           "position": "Stelle {n} von {m}", "undecided": "Ohne Entscheidung: {k}",
           "changed": "Diese Stelle ist in dieser Liste nicht mehr verfügbar. Weiter wählen.",
           "end": "Keine weiteren verfügbaren Stellen vor Ihnen in dieser Liste. Zuvor ohne Entscheidung übersprungene Stellen können noch offen sein.",
           "help": "Positionen beziehen sich auf die beim Öffnen erfasste Liste; Nummern können springen. Ohne Entscheidung zählt nur darin aktuell verfügbare Stellen. Für neue Eingänge eine neue Liste öffnen."},
    "ru": {"reopen": "Откройте список заново: выберите «К рассмотрению» или «Требуют оценки».",
           "position": "Вакансия {n} из {m}", "undecided": "Без решения: {k}",
           "changed": "Эта вакансия больше недоступна в выбранном списке. Нажмите «Далее».",
           "end": "Дальше в этом списке нет доступных вакансий. Ранее пройденные без решения вакансии могут оставаться без оценки.",
           "help": "Номера относятся к списку на момент открытия и могут пропускаться. «Без решения» учитывает только сейчас доступные вакансии этого списка. Для новых поступлений откройте список заново."},
}


def counter_header(screen, locale):
    value = screen.get("counters")
    if not value or screen.get("filter") not in ("NORMAL", "ASSESSMENT", "SKILLS_EXCLUDED"):
        return ""
    total, undecided, position = value.get("total"), value.get("undecided"), value.get("position")
    if type(total) is not int or type(undecided) is not int or not 0 <= undecided <= total:
        raise ValueError("COUNTER_SHAPE")
    lines = []
    if position is not None:
        if type(position) is not int or not 1 <= position <= total:
            raise ValueError("COUNTER_SHAPE")
        lines.append(COUNTER_COPY[locale]["position"].format(n=position, m=total))
    lines.append(COUNTER_COPY[locale]["undecided"].format(k=undecided))
    return "\n".join(lines)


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
    counter_locale = screen.get("locale") if screen.get("locale") in COPY else "en"
    counter_text = counter_header(screen, counter_locale)
    if counter_text:
        header += " · " + c["SKILLS_EXCLUDED" if screen["filter"]=="SKILLS_EXCLUDED" else "SHOW" if screen["filter"] == "NORMAL" else "ASSESS"]
        header += "\n" + counter_text
    view, actions = screen["view"], screen["actions"]
    rows = []

    def button(key, label=None):
        if key in actions:
            rows.append([{"text": label or LANGUAGES.get(key) or d.get(key) or c[key], "callback_data": actions[key]}])

    def navigation():
        row = [{"text": c[key], "callback_data": actions[key]}
               for key in ("BACK", "NEXT") if key in actions]
        if row:
            rows.append(row)

    if view == "CARD":
        card = screen["card"]
        url = safe_url(card.get("url"))
        locale = screen.get("locale") if screen.get("locale") in COPY else "en"
        comparison=comparison_text({**(card.get("comparison") or {}),"skillsExclusion":card.get("skillsExclusion")},screen.get("expanded"),locale)
        more=COMPARISON_COPY[locale]["more"]
        if safe_url(website):comparison=comparison.replace(more,'<a href="'+html.escape(website,quote=True)+'">'+html.escape(more)+'</a>')
        details = card.get("comparison") or {}
        if screen.get("expanded") and details.get("formulaVersion") == "v2.0" and safe_url(website):
            missing_items = [term for item in sorted(details.get("items") or [],key=lambda i:{"REQUIRED":0,"PREFERRED":1,"MENTIONED":2}.get(i.get("importance"),3)) for term in item.get("alternatives") or []
                            if (item.get("assessed") or {}).get(term["id"]) is None
                            and re.fullmatch(r"[a-fA-F0-9-]{36}", term["id"])]
            for missing in missing_items:
                root = urlsplit(website)
                href = urlunsplit((root.scheme, root.netloc, root.path, urlencode({"assess":missing["id"],"skillProfile":screen["profile"],"skillVacancy":card.get("vacancyId",card.get("id","")),"skillSource":details.get("sourceId",""),"skillContext":details.get("sourceRevision","")}), "skills"))
                label = {"en": "Assess", "de": "Einschätzen", "ru": "Оценить"}[locale]
                options=[{"text": label + " · " + clip_words(missing["name"], 45), "url": href}]
                if missing.get("kind") in ("TECHNOLOGY","COMPETENCY"):
                    zero={"en":"I do not have this","de":"Keine Kenntnisse","ru":"Не владею"}[locale]
                    options.append({"text":zero,"url":urlunsplit((root.scheme,root.netloc,root.path,
                                    urlencode({"assess":missing["id"],"draft":"zero","skillProfile":screen["profile"],"skillVacancy":card.get("vacancyId",card.get("id","")),"skillSource":details.get("sourceId",""),"skillContext":details.get("sourceRevision","")}),"skills"))})
                rows.append(options)
        header += "\n" + comparison
        text = card_body(card, screen.get("expanded"), locale, header)
        if url:
            rows.append([{"text": c["posting"], "url": url}])
        button("COLLAPSE" if screen.get("expanded") else "DETAILS")
        row = []
        for key in ('CHOOSE_INTERESTED', 'CHOOSE_NOT_INTERESTED'):
            if key in actions:
                row.append({'text': d[key], 'callback_data': actions[key]})
        if row:
            rows.append(row)
        button('CHOOSE_NEED_MORE_INFO')
        navigation()
        button('MENU')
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
            selected = screen.get('selectedReasons')
            if selected is None: selected = [screen['selectedReason']] if screen.get('selectedReason') else []
            if selected:
                text += f"\n{d['reason']}: {esc('; '.join(reasons.get(x,unknown) for x in selected),360)}"
        if view == 'REASONS':
            decision = screen.get('selectedDecision')
            text += f"\n{d['decision']}: {c.get(decision, unknown)}"
            for reason in REASONS.get(decision, ()):
                key = 'REASON_' + (reason or 'NULL')
                label = reasons.get(reason) if decision == 'NEED_MORE_INFO' else None
                if label is not None:
                    label = ('✓ ' if reason in (screen.get('selectedReasons') or []) else '○ ') + label
                button(key, label)
            if decision == 'NEED_MORE_INFO': button('SAVE_REASONS')
            button('CANCEL')
        elif view == 'DECISIONS':
            for key in ('FILTER_INTERESTED','FILTER_NEED_MORE_INFO','FILTER_NOT_INTERESTED','SHOW','ASSESS','SKILLS_EXCLUDED','MENU'):
                button(key)
        else:
            for key in ('RETRY','REFRESH','CANCEL','MENU'):
                button(key)
    else:
        text = f"<b>{c['brand']}</b>\n{header}\n"
        text += (COUNTER_COPY[counter_locale]["changed"] if view == "UNAVAILABLE" else
                 COUNTER_COPY[counter_locale]["end"] if view == "END" and screen.get("counters") else
                 COUNTER_COPY[counter_locale]["reopen"] if view == "MENU" and screen.get("notice") == "REOPEN_LIST" else
                 c["intro"] if view == "MENU" else c["help"] if view == "HELP" else c.get(view, c["PROFILES"]))
        if view == "UNAVAILABLE" and screen.get("notice") == "SAVED":
            text = d["SAVED"] + "\n" + text
        if view == "HELP":
            text += "\n" + COUNTER_COPY[counter_locale]["help"]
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
            selected = summary.get('reasons')
            if selected is None: selected = [summary['reason']] if summary.get('reason') else []
            if selected:
                text += f"\n{d['reason']}: {esc('; '.join(reasons.get(x,unknown) for x in selected),360)}"
        if view == "UNAVAILABLE":
            navigation()
            button("MENU")
        elif view == "PROFILES":
            for key in ("PROFILE_DE", "PROFILE_AT"):
                button(key)
            button("MENU")
        elif view == "HELP":
            for key in LANGUAGES:
                button(key)
            button("MENU")
        else:
            if view == "END":
                navigation()
            button("SHOW")
            button("ASSESS")
            button("SKILLS_EXCLUDED")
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
