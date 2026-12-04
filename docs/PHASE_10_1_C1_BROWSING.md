# Phase 10.1-C1 — Telegram browsing

Status: uncommitted implementation; approved focused local checks passed. Independent review and deployment remain pending.
Base: `09c2c4a0155a5493476f8d3910149e243987c69d`.
Branch: `codex/phase10-1c1-telegram-browsing`.
No deployment, external API call, image build, scan, commit or push was performed.
Phase 9 remains open.

## User contract and temporary staging

The bot is **Job Agent AI**. The preserved design references are
[layout](PHASE_10_1_TELEGRAM.md), [design review](PHASE_10_1_TELEGRAM_DESIGN_REVIEW.md)
and [image](design/telegram-bot-en.png). This brief supersedes their dated connection
proposals and the older bot-name wording. No Prev button or title redesign is added.

An actor with an ACTIVE account/Telegram identity and a current BROWSE grant
uses `/start` for the menu and `/help` for Help/language. `/status` retains the
connection-status behavior, including the existing expired-grant status contract. `/start <token>` retains V38 owner and existing tester linking.
Help/menu offer a website URL. Only currently granted profiles are listed.
The first authorized profile is Germany when available, otherwise Austria.
The account's existing locale is independent of its saved profile.

C1 deliberately has no decision-action or My decisions callback. Screens explicitly
say those functions arrive in C2 and nothing is saved here. Card keyboard: full-width
Open posting, full-width Details/Collapse, then Next. C2 restores the approved final
Interested/Not a fit and Clarify/Next rows after durable reason/save handling exists.

HTML titles stay linked; previews are disabled, ordinary cards remain copyable.
Rendered text is bounded to 3500 UTF-16 units. Sections are bounded before escaping;
HTML tags/entities are never cut. The original safe URL is retained separately.
Salary and structured skills/responsibilities are not invented from raw descriptions.
Expanded cards show an explicitly labelled stored source excerpt. Dates preserve
relative wording, observation time, precision and conflicting/unknown evidence.
Descriptions and evidence quotations remain in their source language.

## Queue, authority and lifecycle

Existing v1 STATUS/START_LINK messages remain accepted. v2 supports MENU, HELP and
CALLBACK, with exact field/type/NULL validation. Ingress assigns `received_at` after
webhook authentication; it never uses an input-supplied receipt timestamp.
CALLBACK carries the exact private sender/chat, bot-authored message ID, callback ID
and `c:` plus 32 random UUID hex characters. Inline mode, other bots, forwarded
messages, groups and mismatched private sender/chat pairs are unsupported.
The callback message's original date is not its click time. Queue freshness is
300 seconds from authenticated ingress receipt; DB action lifetime is 24 hours.

V39 supplies four runtime functions accepting one closed-schema JSONB argument:
`telegram_browse_process`, `telegram_browse_reconcile`, `telegram_browse_claim`,
`telegram_browse_complete`. The private fingerprint helper hashes canonical JSONB
text with SHA-256, excluding only `received_at`. All remaining normalized fields,
including exact callback/message/action identity, participate. Mandatory NULLs and
unknown fields are invalid. Completion removes exactly claim/result/message-result
fields before checking the original identity. Replayed updates neither extend
receipt age nor regenerate actions/deadlines.

Actor resolution requires an ACTIVE account/Telegram identity and a current BROWSE
grant. Every action additionally checks its selected profile. Authorization is at
the SQL statement snapshot; a later external revocation cannot recall an in-flight
HTTP request. Claims resolve current authorization again before delivery.

Lock order is account, navigation, receipt; update advisory lock serializes process
deduplication. Tokens bind account, generation, chat, profile and the confirmed
message through navigation state. A repeated click from an old generation is STALE;
a forged tuple is denied. Account navigation is shared by the account's private bot
conversation, never by profile globally. Source review-v1 context hashes accompany
cards; Details refuses changed evidence. Pending claims also reject changed card
context/decision. Rendering and navigation never write review_feedback.

Per session: descending immutable vacancy ID, fixed maximum ID, strict keyset Next.
New higher IDs wait for a fresh Show vacancies. Changed/expired/rejected rows are
filtered at the next read. End is terminal for that cursor; no exact total or frozen
membership is promised. Default includes undecided/interested/needs-clarification,
excluding saved NOT_INTERESTED. The stored website projection/currentness rules are
reused, with account feedback namespaces. Historical NULL-owner/context feedback is
visible only to the uniquely bootstrapped OWNER account, never testers; no historical
rows are rewritten. Website defaults/authorization and acquisition remain unchanged.

## Delivery and recovery

The worker acknowledges callback queries with a short empty answer before SQL;
this never claims that an action succeeded. No token is added to ingress. FIFO/cold
start/Aurora latency means prompt acknowledgement is best effort, not a latency SLA.

One fresh command screen uses sendMessage. Subsequent screens use editMessageText
on the exact confirmed message ID. There is no hidden send-and-edit initialization.
Process commits navigation, opaque actions and a bounded screen receipt atomically.
Claim fences PENDING -> SENDING before HTTP and rechecks access/current generation.
A redelivered SENDING receipt becomes UNCERTAIN without another send/edit.
Completion fences the claim and verifies the returned edit message ID.
Proven nondelivery permits at most three total attempts, respecting retry_after and
freshness. An ambiguous send/edit is never retried blindly. Completion itself may
be retried three times with the identical claim; that never repeats HTTP.

A lost initial-send response cannot bind a trusted message ID. An uncertain edit may
leave old or new text visible. Neither is reported as successful. `/start` creates a
fresh menu and invalidates previous actions/pending deliveries. A stale/denied action
gets no invented success; Help documents restarting with `/start`.
Oversized internal screen storage becomes an explicit bounded ERROR screen with
Menu, original-posting access when safe, and the website; it never retries the
oversized projection automatically. Invalid stored rendering
fails closed after claim; the next reconciliation terminates it as uncertain.
Receipts have no new scheduled retention/cleanup service. Actions are replaced on
screen generation changes. Retention remains a later explicitly scoped operation.

## Operator upgrade and coordinated C release

V34–V38 remain untouched. Apply V39 before runtime activation. Existing worker role
upgrade is a separate explicit `prepare_telegram_worker.py upgrade` operation:
verify target/migrations, safe effective privileges, existing secret metadata and
credential identity; require the four existing connection grants; add only missing
four browsing EXECUTE grants; verify the final allowlist. It does not repair other
privileges, rotate passwords, read secret values or enter recover. Repeating upgrade
is safe. Fresh prepare/verify use the expanded allowlist after V39.

New objects revoke inherited PUBLIC/app/page-reader/feedback-writer/worker privileges;
helpers remain non-runtime. SECURITY DEFINER uses pg_catalog, pg_temp and qualified
references. No broad table access or new IAM role/secret is required.

Release proposal for combined C1/C2: one reviewed final image build/push when needed
for migrations, one coordinated migration run, exact grants upgrade, one fresh
Terraform plan/apply for Lambda archives/configuration, then register/read back
webhook `allowed_updates=["message","callback_query"]`, then run
`configure-commands`, followed by owner acceptance. No intermediate C1 deployment is assumed. The operator's
`configure-commands` prepares start/status/help in default EN plus EN/DE/RU and
reads back each private-chat scope. For any C1 activation, this same order applies:
callback-capable runtime and grants first, webhook allowed_updates second, then
configure-commands. Development makes no Telegram calls.

Owner acceptance must exercise BUSY/STALE actions and uncertain send/edit delivery,
verify that none is presented as success, and confirm recovery with `/start`.
An ACTIVE actor still needs a current BROWSE grant to recover into the menu;
connection state remains available through `/status` under its existing contract.

New Lambda archive includes telegram_browsing.py and the existing API website URL.
Queues, IAM, flags, website settings, throttle, schedules and resource counts are
unchanged. No provider, acquisition or translation API is introduced.
Recovery keeps additive migrations/accounts/history, disables transport if needed,
and retains the existing browser path. Never downgrade by editing applied migrations.

## C2 interface

C2 extends account-scoped actions with vacancy ID, profile, review-v1 context hash,
selected decision/reason and an exact durable request UUID. It must recheck DECIDE
inside the feedback INSERT statement, retain pending/replay identity, preserve owner
versus tester namespaces, and report success only after durable save. It must not
reinterpret C1 delivery receipts as saved decisions. Additive migrations follow
merged V39 without number collisions. Reasons, revision and My decisions remain C2.

## Execution history

- Initial offline Telegram run: 50 tests, passed.
- Initial worker-tooling run: 10 tests, passed.
- Added command-menu test: 51 tests, failed because the protected HTTP method
  allowlist omitted setMyCommands/getMyCommands. Corrected within C1.
- Affected offline rerun: 51 tests, failed because the fake sender returned the
  HTTP envelope instead of the established adapter's extracted result. Corrected
  the fixture; production response handling was preserved.
- Next offline run: 52 tests, passed.
- Archive/import and stricter callback-author checks added: 53 tests, passed.
- git diff --check: passed at the recorded intermediate check.
- Final PostgreSQL primary/reordered runs: 11/11 and 7/7 passed; offline Maven:
  113 tests passed, BUILD SUCCESS. These final results supersede the early
  "not executed" checkpoint. The failed attempts remain recorded below.
- The optional test-only LocalImagesOnlyPullPolicy is selected through
  TESTCONTAINERS_PULL_POLICY. Its shouldPull always returns false. Local Testcontainers
  2.0.4 source confirms RemoteDockerImage returns without executing pullImageCmd;
  configured-policy loading errors fail instead of falling back. Missing local images
  therefore fail. The Ryuk image variable alone is not the pull prohibition.

## Actual new UI copy

These are the current runtime resources, including saved-reason labels. Source
text and descriptions are not translated. Connection-message copy remains unchanged.

```json
{
  "ui": {
    "en": {
      "brand": "Job Agent AI",
      "intro": "Browse stored vacancies. Advertised location and permission to work there are separate facts.",
      "SHOW": "Show vacancies",
      "PROFILES": "Search profile",
      "MENU": "Menu",
      "HELP": "Help",
      "website": "Open website",
      "PROFILE_DE": "Germany",
      "PROFILE_AT": "Austria",
      "DETAILS": "Details",
      "COLLAPSE": "Collapse",
      "NEXT": "Next →",
      "posting": "Open posting ↗",
      "help": "Choose a search profile, then Show vacancies. Details expands the same card. Next moves forward. Nothing is marked reviewed by browsing. Old or uncertain screens: send /start again. Choose your interface language below.",
      "staging": "Decisions and My decisions will be available in the next increment (C2). No decision is saved here.",
      "ERROR": "This card cannot be displayed safely. Open the original posting or website, or restart with /start.",
      "EMPTY": "No stored vacancies currently match this search profile.",
      "END": "End of this browsing session. Show vacancies starts a fresh list.",
      "profile": "Search profile",
      "decision": "Saved decision",
      "none": "No decision",
      "unknown": "Unknown",
      "location": "Advertised location",
      "arrangement": "Work arrangement",
      "salary": "Salary: structured evidence unavailable; inspect the posting.",
      "publication": "Publication evidence",
      "relative": "Source wording",
      "observed": "Observed",
      "stored": "First stored",
      "skills": "Skills: structured evidence unavailable.",
      "why": "Why shown",
      "observation": "Stored observation for this search profile; not a confirmed recommendation.",
      "clarify": "To clarify",
      "country": "Work-country permission and personal authorization need separate verification.",
      "excerpt": "Stored source excerpt (shortened; not extracted responsibilities or skills)",
      "source": "Source",
      "availability": "Availability",
      "earlier": "Saved decision refers to earlier evidence.",
      "INTERESTED": "Interested",
      "NOT_INTERESTED": "Not a fit",
      "NEED_MORE_INFO": "Needs clarification",
      "REMOTE": "Remote",
      "HYBRID": "Hybrid",
      "ONSITE": "On-site",
      "UNVERIFIED": "Unverified",
      "AVAILABLE": "Available when observed",
      "UNAVAILABLE": "Unavailable when observed",
      "OPEN": "Available when observed",
      "CLOSED": "Unavailable when observed"
    },
    "de": {
      "brand": "Job Agent AI",
      "intro": "Gespeicherte Stellen ansehen. Angegebener Ort und Arbeitserlaubnis sind getrennte Fakten.",
      "SHOW": "Stellen anzeigen",
      "PROFILES": "Suchprofil",
      "MENU": "Menü",
      "HELP": "Hilfe",
      "website": "Website öffnen",
      "PROFILE_DE": "Deutschland",
      "PROFILE_AT": "Österreich",
      "DETAILS": "Details",
      "COLLAPSE": "Einklappen",
      "NEXT": "Weiter →",
      "posting": "Anzeige öffnen ↗",
      "help": "Suchprofil wählen, dann Stellen anzeigen. Details erweitert dieselbe Karte. Weiter geht vorwärts. Lesen markiert nichts als geprüft. Alte oder unklare Ansichten: erneut /start senden. Sprache unten wählen.",
      "staging": "Entscheidungen und Meine Entscheidungen folgen in C2. Hier wird keine Entscheidung gespeichert.",
      "ERROR": "Diese Karte kann nicht sicher angezeigt werden. Originalanzeige oder Website öffnen oder mit /start neu beginnen.",
      "EMPTY": "Derzeit passen keine gespeicherten Stellen zu diesem Suchprofil.",
      "END": "Ende dieser Ansicht. Stellen anzeigen startet eine neue Liste.",
      "profile": "Suchprofil",
      "decision": "Gespeicherte Entscheidung",
      "none": "Keine Entscheidung",
      "unknown": "Unbekannt",
      "location": "Angegebener Ort",
      "arrangement": "Arbeitsmodell",
      "salary": "Gehalt: strukturierter Beleg fehlt; Anzeige prüfen.",
      "publication": "Veröffentlichungsbeleg",
      "relative": "Quellenwortlaut",
      "observed": "Beobachtet",
      "stored": "Erstmals gespeichert",
      "skills": "Kenntnisse: strukturierter Beleg fehlt.",
      "why": "Warum angezeigt",
      "observation": "Gespeicherte Beobachtung für dieses Suchprofil; keine bestätigte Empfehlung.",
      "clarify": "Zu klären",
      "country": "Zulässiges Arbeitsland und persönliche Arbeitserlaubnis getrennt prüfen.",
      "excerpt": "Gespeicherter Quellenauszug (gekürzt; keine extrahierten Aufgaben oder Kenntnisse)",
      "source": "Quelle",
      "availability": "Verfügbarkeit",
      "earlier": "Die gespeicherte Entscheidung bezieht sich auf frühere Belege.",
      "INTERESTED": "Interessiert",
      "NOT_INTERESTED": "Nicht passend",
      "NEED_MORE_INFO": "Klärung nötig",
      "REMOTE": "Remote",
      "HYBRID": "Hybrid",
      "ONSITE": "Vor Ort",
      "UNVERIFIED": "Ungeprüft",
      "AVAILABLE": "Bei Beobachtung verfügbar",
      "UNAVAILABLE": "Bei Beobachtung nicht verfügbar",
      "OPEN": "Bei Beobachtung verfügbar",
      "CLOSED": "Bei Beobachtung nicht verfügbar"
    },
    "ru": {
      "brand": "Job Agent AI",
      "intro": "Просмотр сохранённых вакансий. Указанная локация и право работать там — отдельные факты.",
      "SHOW": "Показать вакансии",
      "PROFILES": "Профиль поиска",
      "MENU": "Меню",
      "HELP": "Помощь",
      "website": "Открыть сайт",
      "PROFILE_DE": "Германия",
      "PROFILE_AT": "Австрия",
      "DETAILS": "Подробнее",
      "COLLAPSE": "Свернуть",
      "NEXT": "Далее →",
      "posting": "Открыть вакансию ↗",
      "help": "Выберите профиль поиска, затем Показать вакансии. Подробнее разворачивает ту же карточку. Далее — переход вперёд. Просмотр не отмечает вакансию проверенной. Старый или неопределённый экран: отправьте /start снова. Язык интерфейса — ниже.",
      "staging": "Решения и Мои решения появятся в C2. Здесь решения не сохраняются.",
      "ERROR": "Эту карточку нельзя безопасно показать. Откройте исходное объявление или сайт либо начните заново через /start.",
      "EMPTY": "Сейчас нет сохранённых вакансий для этого профиля поиска.",
      "END": "Конец текущего просмотра. Показать вакансии начинает новый список.",
      "profile": "Профиль поиска",
      "decision": "Сохранённое решение",
      "none": "Нет решения",
      "unknown": "Неизвестно",
      "location": "Указанная локация",
      "arrangement": "Формат работы",
      "salary": "Зарплата: структурированных данных нет; проверьте объявление.",
      "publication": "Данные о публикации",
      "relative": "Формулировка источника",
      "observed": "Наблюдалось",
      "stored": "Впервые сохранено",
      "skills": "Навыки: структурированных данных нет.",
      "why": "Почему показано",
      "observation": "Сохранённая вакансия для этого профиля поиска; соответствие не подтверждено.",
      "clarify": "Что уточнить",
      "country": "Допустимую страну работы и личное право на работу нужно проверить отдельно.",
      "excerpt": "Сохранённый отрывок источника (сокращён; не извлечённые обязанности или навыки)",
      "source": "Источник",
      "availability": "Доступность",
      "earlier": "Сохранённое решение относится к прежним данным.",
      "INTERESTED": "Интересно",
      "NOT_INTERESTED": "Не подходит",
      "NEED_MORE_INFO": "Нужно уточнить",
      "REMOTE": "Удалённо",
      "HYBRID": "Гибрид",
      "ONSITE": "В офисе",
      "UNVERIFIED": "Не проверено",
      "AVAILABLE": "Была доступна при проверке",
      "UNAVAILABLE": "Была недоступна при проверке",
      "OPEN": "Была доступна при проверке",
      "CLOSED": "Была недоступна при проверке"
    }
  },
  "evidence": {
    "en": {
      "noAssessment": "No current assessment matches this evidence/profile.",
      "excluded": "The current assessment excludes this observation; inspect the posting and stored conditions.",
      "SALARY_UNKNOWN": "Salary evidence is incomplete; check the posting or ask the employer.",
      "REMOTE_POLICY_UNKNOWN": "Remote terms need clarification.",
      "ROLE_NOT_ESTABLISHED": "Role relevance is not established.",
      "other": "Other stored conditions remain unresolved; inspect the original posting.",
      "evidence": "Stored work-location evidence",
      "reason": "Saved reason",
      "sourceDate": "Latest alert received"
    },
    "de": {
      "noAssessment": "Keine aktuelle Bewertung passt zu diesen Belegen und diesem Profil.",
      "excluded": "Die aktuelle Bewertung schließt diese Beobachtung aus; Anzeige und gespeicherte Bedingungen prüfen.",
      "SALARY_UNKNOWN": "Gehaltsbelege sind unvollständig; Anzeige prüfen oder Arbeitgeber fragen.",
      "REMOTE_POLICY_UNKNOWN": "Remote-Bedingungen klären.",
      "ROLE_NOT_ESTABLISHED": "Die Relevanz der Rolle ist nicht belegt.",
      "other": "Weitere gespeicherte Bedingungen sind ungeklärt; Originalanzeige prüfen.",
      "evidence": "Gespeicherter Beleg zum Arbeitsort",
      "reason": "Gespeicherter Grund",
      "sourceDate": "Letzter Stellenalarm erhalten"
    },
    "ru": {
      "noAssessment": "Нет актуальной оценки для этих данных и профиля.",
      "excluded": "Текущая оценка исключает эту вакансию; проверьте объявление и сохранённые условия.",
      "SALARY_UNKNOWN": "Данных о зарплате недостаточно; проверьте объявление или спросите работодателя.",
      "REMOTE_POLICY_UNKNOWN": "Условия удалённой работы требуют уточнения.",
      "ROLE_NOT_ESTABLISHED": "Соответствие роли не установлено.",
      "other": "Остались другие неясные условия; проверьте исходное объявление.",
      "evidence": "Сохранённые данные о месте работы",
      "reason": "Сохранённая причина",
      "sourceDate": "Последнее уведомление получено"
    }
  },
  "savedReasons": {
    "en": {
      "ROLE_MISMATCH": "Role mismatch",
      "SENIORITY": "Seniority",
      "LOCATION_OR_WORK_COUNTRY": "Location or work country",
      "REMOTE_POLICY": "Remote policy",
      "SALARY": "Salary",
      "TECH_STACK": "Technology stack",
      "COMPANY_OR_BUSINESS_MODEL": "Company or business model",
      "OTHER": "Other",
      "WORK_COUNTRY_UNCONFIRMED": "Work country unconfirmed",
      "SALARY_UNKNOWN": "Salary unknown",
      "REMOTE_POLICY_UNKNOWN": "Remote policy unknown",
      "ROLE_DETAILS_UNKNOWN": "Role details unknown"
    },
    "de": {
      "ROLE_MISMATCH": "Rolle passt nicht",
      "SENIORITY": "Erfahrungsniveau",
      "LOCATION_OR_WORK_COUNTRY": "Ort oder Arbeitsland",
      "REMOTE_POLICY": "Remote-Regelung",
      "SALARY": "Gehalt",
      "TECH_STACK": "Technologien",
      "COMPANY_OR_BUSINESS_MODEL": "Unternehmen oder Geschäftsmodell",
      "OTHER": "Sonstiges",
      "WORK_COUNTRY_UNCONFIRMED": "Arbeitsland unbestätigt",
      "SALARY_UNKNOWN": "Gehalt unbekannt",
      "REMOTE_POLICY_UNKNOWN": "Remote-Regelung unbekannt",
      "ROLE_DETAILS_UNKNOWN": "Rollendetails unbekannt"
    },
    "ru": {
      "ROLE_MISMATCH": "Несоответствие роли",
      "SENIORITY": "Уровень опыта",
      "LOCATION_OR_WORK_COUNTRY": "Локация или страна работы",
      "REMOTE_POLICY": "Правила удалённой работы",
      "SALARY": "Зарплата",
      "TECH_STACK": "Технологии",
      "COMPANY_OR_BUSINESS_MODEL": "Компания или бизнес-модель",
      "OTHER": "Другое",
      "WORK_COUNTRY_UNCONFIRMED": "Страна работы не подтверждена",
      "SALARY_UNKNOWN": "Зарплата неизвестна",
      "REMOTE_POLICY_UNKNOWN": "Правила удалённой работы неизвестны",
      "ROLE_DETAILS_UNKNOWN": "Детали роли неизвестны"
    }
  },
  "languageButtons": {
    "LANG_EN": "English",
    "LANG_DE": "Deutsch",
    "LANG_RU": "Русский"
  }
}
```

Command-menu descriptions (start/status/help):

```json
{
  "en": [
    "Open menu",
    "Connection status",
    "Help and language"
  ],
  "de": [
    "Menü öffnen",
    "Verbindungsstatus",
    "Hilfe und Sprache"
  ],
  "ru": [
    "Открыть меню",
    "Статус подключения",
    "Помощь и язык"
  ]
}
```

## Synthetic rendered screens

Generated through the actual renderer; all identities, URLs and vacancy facts below
are synthetic. Hyperlinked titles and button URLs are listed explicitly.

### EN — menu

```text
Job Agent AI
Search profile: Germany
Browse stored vacancies. Advertised location and permission to work there are separate facts.
Decisions and My decisions will be available in the next increment (C2). No decision is saved here.

[Show vacancies]
[Search profile: Germany ▾]
[Help]
[Open website] → https://example.test/
```

### EN — card

```text
Search profile: Germany · Saved decision: No decision
Synthetic Java Backend Engineer
Example Company
Advertised location: Germany · Remote
Work arrangement: Remote
Salary: structured evidence unavailable; inspect the posting.
Publication evidence: Unknown
First stored: 2026-12-01T10:00:00Z
Skills: structured evidence unavailable.
Why shown
No current assessment matches this evidence/profile.
To clarify
Work-country permission and personal authorization need separate verification.
Salary evidence is incomplete; check the posting or ask the employer. Remote terms need clarification.
Latest alert received: 2026-12-01T09:00:00Z
Source: LINKEDIN · Availability: Unverified
Decisions and My decisions will be available in the next increment (C2). No decision is saved here.

Title link: https://example.test/jobs/88001
[Open posting ↗] → https://example.test/jobs/88001
[Details]
[Next →]
```

### EN — details

```text
Search profile: Germany · Saved decision: No decision
Synthetic Java Backend Engineer
Example Company
Advertised location: Germany · Remote
Work arrangement: Remote
Salary: structured evidence unavailable; inspect the posting.
Publication evidence: Unknown
First stored: 2026-12-01T10:00:00Z
Skills: structured evidence unavailable.
Why shown
No current assessment matches this evidence/profile.
To clarify
Work-country permission and personal authorization need separate verification.
Salary evidence is incomplete; check the posting or ask the employer. Remote terms need clarification.
Latest alert received: 2026-12-01T09:00:00Z
Stored source excerpt (shortened; not extracted responsibilities or skills)
The stored source describes Java services. Required/preferred skill categories have not been extracted.
Source: LINKEDIN · Availability: Unverified
Decisions and My decisions will be available in the next increment (C2). No decision is saved here.

Title link: https://example.test/jobs/88001
[Open posting ↗] → https://example.test/jobs/88001
[Collapse]
[Next →]
```

### DE — menu

```text
Job Agent AI
Suchprofil: Deutschland
Gespeicherte Stellen ansehen. Angegebener Ort und Arbeitserlaubnis sind getrennte Fakten.
Entscheidungen und Meine Entscheidungen folgen in C2. Hier wird keine Entscheidung gespeichert.

[Stellen anzeigen]
[Suchprofil: Deutschland ▾]
[Hilfe]
[Website öffnen] → https://example.test/
```

### DE — card

```text
Suchprofil: Deutschland · Gespeicherte Entscheidung: Keine Entscheidung
Synthetic Java Backend Engineer
Example Company
Angegebener Ort: Germany · Remote
Arbeitsmodell: Remote
Gehalt: strukturierter Beleg fehlt; Anzeige prüfen.
Veröffentlichungsbeleg: Unbekannt
Erstmals gespeichert: 2026-12-01T10:00:00Z
Kenntnisse: strukturierter Beleg fehlt.
Warum angezeigt
Keine aktuelle Bewertung passt zu diesen Belegen und diesem Profil.
Zu klären
Zulässiges Arbeitsland und persönliche Arbeitserlaubnis getrennt prüfen.
Gehaltsbelege sind unvollständig; Anzeige prüfen oder Arbeitgeber fragen. Remote-Bedingungen klären.
Letzter Stellenalarm erhalten: 2026-12-01T09:00:00Z
Quelle: LINKEDIN · Verfügbarkeit: Ungeprüft
Entscheidungen und Meine Entscheidungen folgen in C2. Hier wird keine Entscheidung gespeichert.

Title link: https://example.test/jobs/88001
[Anzeige öffnen ↗] → https://example.test/jobs/88001
[Details]
[Weiter →]
```

### DE — details

```text
Suchprofil: Deutschland · Gespeicherte Entscheidung: Keine Entscheidung
Synthetic Java Backend Engineer
Example Company
Angegebener Ort: Germany · Remote
Arbeitsmodell: Remote
Gehalt: strukturierter Beleg fehlt; Anzeige prüfen.
Veröffentlichungsbeleg: Unbekannt
Erstmals gespeichert: 2026-12-01T10:00:00Z
Kenntnisse: strukturierter Beleg fehlt.
Warum angezeigt
Keine aktuelle Bewertung passt zu diesen Belegen und diesem Profil.
Zu klären
Zulässiges Arbeitsland und persönliche Arbeitserlaubnis getrennt prüfen.
Gehaltsbelege sind unvollständig; Anzeige prüfen oder Arbeitgeber fragen. Remote-Bedingungen klären.
Letzter Stellenalarm erhalten: 2026-12-01T09:00:00Z
Gespeicherter Quellenauszug (gekürzt; keine extrahierten Aufgaben oder Kenntnisse)
The stored source describes Java services. Required/preferred skill categories have not been extracted.
Quelle: LINKEDIN · Verfügbarkeit: Ungeprüft
Entscheidungen und Meine Entscheidungen folgen in C2. Hier wird keine Entscheidung gespeichert.

Title link: https://example.test/jobs/88001
[Anzeige öffnen ↗] → https://example.test/jobs/88001
[Einklappen]
[Weiter →]
```

### RU — menu

```text
Job Agent AI
Профиль поиска: Германия
Просмотр сохранённых вакансий. Указанная локация и право работать там — отдельные факты.
Решения и Мои решения появятся в C2. Здесь решения не сохраняются.

[Показать вакансии]
[Профиль поиска: Германия ▾]
[Помощь]
[Открыть сайт] → https://example.test/
```

### RU — card

```text
Профиль поиска: Германия · Сохранённое решение: Нет решения
Synthetic Java Backend Engineer
Example Company
Указанная локация: Germany · Remote
Формат работы: Удалённо
Зарплата: структурированных данных нет; проверьте объявление.
Данные о публикации: Неизвестно
Впервые сохранено: 2026-12-01T10:00:00Z
Навыки: структурированных данных нет.
Почему показано
Нет актуальной оценки для этих данных и профиля.
Что уточнить
Допустимую страну работы и личное право на работу нужно проверить отдельно.
Данных о зарплате недостаточно; проверьте объявление или спросите работодателя. Условия удалённой работы требуют уточнения.
Последнее уведомление получено: 2026-12-01T09:00:00Z
Источник: LINKEDIN · Доступность: Не проверено
Решения и Мои решения появятся в C2. Здесь решения не сохраняются.

Title link: https://example.test/jobs/88001
[Открыть вакансию ↗] → https://example.test/jobs/88001
[Подробнее]
[Далее →]
```

### RU — details

```text
Профиль поиска: Германия · Сохранённое решение: Нет решения
Synthetic Java Backend Engineer
Example Company
Указанная локация: Germany · Remote
Формат работы: Удалённо
Зарплата: структурированных данных нет; проверьте объявление.
Данные о публикации: Неизвестно
Впервые сохранено: 2026-12-01T10:00:00Z
Навыки: структурированных данных нет.
Почему показано
Нет актуальной оценки для этих данных и профиля.
Что уточнить
Допустимую страну работы и личное право на работу нужно проверить отдельно.
Данных о зарплате недостаточно; проверьте объявление или спросите работодателя. Условия удалённой работы требуют уточнения.
Последнее уведомление получено: 2026-12-01T09:00:00Z
Сохранённый отрывок источника (сокращён; не извлечённые обязанности или навыки)
The stored source describes Java services. Required/preferred skill categories have not been extracted.
Источник: LINKEDIN · Доступность: Не проверено
Решения и Мои решения появятся в C2. Здесь решения не сохраняются.

Title link: https://example.test/jobs/88001
[Открыть вакансию ↗] → https://example.test/jobs/88001
[Свернуть]
[Далее →]
```

## Approved focused verification — 2026-12-04

Stopped on the first PostgreSQL failure, as agreed. No correction or automatic
rerun was performed in this execution turn.

1. Initial local-image inspection could not access the Docker socket inside the
   restricted environment (`permission denied`). The authorized local Docker
   execution path then succeeded. All three required images were already local:
   postgres:17.11-alpine, testcontainers/ryuk:0.14.0, and
   softwaremill/elasticmq-native:1.7.1. No image was pulled.
2. The approved primary PostgreSQL command used JOB_AGENT_TEST_NO_PULL=1.
   setUpClass failed while applying V39, before any test method ran:

```text
ERROR: syntax error at end of input
LINE 8: ...v_keys IS DISTINCT FROM CASE WHEN p->>'kind'='CALLBACK' THEN
                                                                  ^
Ran 0 tests
FAILED (errors=1)
```

   The failure is in telegram_browse_fingerprint's conditional CASE expression.
   The harness exception path calls docker stop for the isolated --rm container.
3. At this historical stop, the reordered PostgreSQL run, offline Maven and final
   git diff --check had not run. The later final results supersede that checkpoint;
   this failure record is retained.

At this historical checkpoint the increment was not verified. The syntax correction
and resumed checks are recorded below; their final successful results supersede
this checkpoint without erasing its failure.
No AWS, Telegram, deployment, commit, push or PR operation was performed.

## Approved syntax correction and resumed verification — 2026-12-04

Applied the minimal V39 syntax correction: parenthesized the CASE expression in
`IF v_keys IS DISTINCT FROM (CASE ... END)`. Fingerprint inputs, NULL rules and
outcomes are unchanged. The successful local-image inspection was not repeated.

The approved primary PostgreSQL command applied V39 and ran 11 tests:
10 passed, one failed. Execution stopped without another correction or rerun.

```text
FAIL: test_telegram_c1_navigation_and_context
ERROR: new row for relation "review_feedback" violates check constraint "review_feedback_context"
Ran 11 tests in 5.533s
FAILED (failures=1)
```

The failing statement is the new synthetic legacy-feedback fixture: it inserts a
NOT_INTERESTED/OTHER row with NULL evaluation_id, profile_version and
vacancy_revision. The existing review_feedback_context constraint rejects that
shape. No production feedback or applied migration was changed.

The harness completed container teardown. The reordered PostgreSQL run, offline
Maven and final git diff --check had not run at this historical stop. The final
successful sequence below supersedes that checkpoint.
No AWS, Telegram, deployment, commit, push or PR operation was performed.

## Final fixture correction and focused results — 2026-12-04

Only the test fixture was changed in this follow-up. The legacy decision now
references a real historical evaluation/profile/revision, retaining NULL owner and
review-context fields. The tester decision fixture copies evaluation/profile/revision
from its own review-v1 snapshot, preserving owner/tester isolation without weakening
the existing constraint. No production function, constraint or contract changed.

The preceding failures above are preserved, not reclassified as passed runs.
After this correction the approved sequence completed:

- Primary PostgreSQL run: 11 tests, OK (5.549 seconds).
- Reordered isolation run: 7 tests, OK (5.140 seconds).
- Both Python runs used JOB_AGENT_TEST_NO_PULL=1, which supplies --pull=never.
  The harness stopped the isolated containers. No image inspection was repeated.
- Offline Maven: BUILD SUCCESS, 3:17 minutes. Both Surefire and Failsafe logs
  confirmed LocalImagesOnlyPullPolicy. No image pull or dependency install was used.
  - SyntheticIngestionIT: 12 tests, 0 failures, 0 errors, 0 skipped.
  - LeverIngestionIT: 16 tests, 0 failures, 0 errors, 0 skipped.
  - OutboxMigrationIT: 1 tests, 0 failures, 0 errors, 0 skipped.
  - OutboxIT: 21 tests, 0 failures, 0 errors, 0 skipped.
  - GreenhouseIngestionIT: 18 tests, 0 failures, 0 errors, 0 skipped.
  - RuleEvaluationIT: 24 tests, 0 failures, 0 errors, 0 skipped.
  - BatchStartupIT: 21 tests, 0 failures, 0 errors, 0 skipped.

Exact resumed commands (from the task worktree):

```bash
JOB_AGENT_TEST_NO_PULL=1 python3 -m unittest discover -s infra/page -p test_sql_integration.py -k test_telegram_c1_ -k test_telegram_b2a_process_dedup_and_silent -k test_telegram_b2a_claim_and_reconcile -k test_telegram_owner_start_connects_atomically -k test_telegram_b2a_concurrent_duplicate_has_one_capture -k test_telegram_inherited_defaults_are_revoked_at_migration
JOB_AGENT_TEST_NO_PULL=1 python3 -m unittest infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_inherited_defaults_are_revoked_at_migration infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_c1_runtime_acl infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_c1_concurrent_duplicate infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_c1_delivery_uncertainty infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_c1_callback_ownership_replay_and_revocation infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_c1_navigation_and_context infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_c1_menu_profiles_locale
TESTCONTAINERS_PULL_POLICY=com.alexs.jobagent.LocalImagesOnlyPullPolicy TESTCONTAINERS_RYUK_CONTAINER_IMAGE=testcontainers/ryuk:0.14.0 ./mvnw -o -B -Dtest=SyntheticIngestionIT,LeverIngestionIT,OutboxMigrationIT,OutboxIT,GreenhouseIngestionIT,RuleEvaluationIT -Dit.test=BatchStartupIT verify
git diff --check
```

Earlier offline Python passes remain: 53 Telegram tests and 10 worker-tool tests.
They were not unnecessarily repeated after this SQL-fixture-only change.
The final diff check is recorded by the execution result accompanying this handoff.
No broader suite, AWS/Telegram API call, image build, scan, deployment, commit, push
or PR was performed. Real Telegram rendering/latency and coordinated C release
acceptance remain unverified. V39 remains unapplied to production; C2 remains out
of scope. Source, UI copy, synthetic examples and C2/recovery interfaces above are
the uncommitted review package; Phase 9 remains open.

## Review B1 packaging follow-up — 2026-12-04

The existing exact archive expectation now includes telegram_browsing.py. The
isolated-import check remains intact, including its SDK-import and socket guards.
Only that test expectation and these documentation clarifications changed. V39,
runtime and approved UI copy were not changed. The approved offline Terraform-test
command and git diff --check are the only checks for this follow-up; results are
recorded below after execution. PostgreSQL/Maven and earlier successful suites
are not repeated. Historical failed runs remain above, with final results explicitly
superseding their earlier unexecuted checkpoints.

Executed: `python3 -m unittest discover -s infra/terraform/tests`: 15 tests,
OK (0.178 seconds), including the exact worker archive and isolated-import check.
The final `git diff --check` result accompanies this handoff. No external calls,
PostgreSQL/Maven reruns, deployment, commit, push or PR were performed.

## CI isolation correction — run 47313320156

The shared-database predecessor test
`test_current_profiles_sources_pagination_and_reader_permissions` commits supported
Greenhouse observations (including cmp-* rows) outside a rollback transaction.
Their IDs are below the C1 navigation fixtures. V39's descending keyset legitimately
returns another matching stored observation after 88001; the same inherited corpus
also invalidates an EMPTY assumption. The reported CI output does not identify the
exact extra card, so no exact CI vacancy ID is claimed.

Only navigation/context scenarios opt into corpus isolation: c1_fixture starts
BEGIN, then TRUNCATEs vacancies/source_items/employers/evaluation_profiles with
transactional RESTART IDENTITY CASCADE before bootstrap and test data. All four
scenario transactions, including EMPTY and historical decisions, roll back on normal
completion or psql session exit after an error. Other C1 fixtures keep their original
behavior. Production filtering, V39, runtime and END expectations are unchanged.

The new pre-existing-vacancy regression commits one owned supported observation,
proves it is a candidate after 88001 before isolation, runs navigation/EMPTY/context
checks, then compares its row snapshot and corpus counts after rollback. It also
forces a SQL error after the transactional TRUNCATE and checks restoration. Cleanup
is registered before mutations and removes only its identified synthetic fixtures;
the preservation check is registered before invoking the navigation test.

Proposed one-container PostgreSQL command (not executed yet):

```bash
JOB_AGENT_TEST_NO_PULL=1 python3 -m unittest infra.page.test_sql_integration.SqlIntegrationTest.test_current_profiles_sources_pagination_and_reader_permissions infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_c1_navigation_and_context_with_preexisting_vacancies
```

This ordered run includes the real committed predecessor and an explicit additional
browseable fixture; it is not an empty-database-only navigation check. The existing
harness uses --pull=never and removes its isolated container. No PostgreSQL run,
Maven, Terraform, AWS, deployment, scan, commit or push was performed for this
correction before approval. Prior execution/failure records remain unchanged.

## Approved isolation regression run — 2026-12-04

Executed the exact two-test command above once, with JOB_AGENT_TEST_NO_PULL=1.
Result: 2 tests in 9.215 seconds, FAILED (1 failure).

- The real committed predecessor passed.
- The new regression proved its pre-existing vacancy was browseable, completed
  navigation/EMPTY/context assertions and checked its unchanged snapshot.
- It then failed in the deliberately induced SQL-error assertion. TRUNCATE CASCADE
  emits many NOTICE lines; the existing sql helper keeps only stderr[:1000], so
  the expected `division by zero` text was outside the retained prefix.
  assertRaisesRegex therefore failed on truncated diagnostic text. This is a
  test-diagnostic issue, not an observed production filtering defect.
- Registered preservation/fixture cleanup produced no additional failure; the
  harness completed teardown. No rerun or automatic correction was performed.

The focused check remains failed until the diagnostic assertion is corrected and
an affected rerun is authorized. All prior failures/results are retained. No Maven,
Terraform, AWS, deployment, scan, commit or push was performed.

## Approved diagnostic correction and affected rerun — 2026-12-04

Only the isolated test SQL transaction now sets
`SET LOCAL client_min_messages = warning` before TRUNCATE CASCADE. ERROR output
and the deliberate division-by-zero assertion remain enabled; production code and
the shared sql helper are unchanged. The setting ends with the transaction.

The identical two-test PostgreSQL command was repeated once using
JOB_AGENT_TEST_NO_PULL=1 (--pull=never): 2 tests, OK, 7.339 seconds. It covers the
real committed predecessor, navigation/EMPTY with pre-existing data, restoration
of fixtures and rollback after the deliberately induced SQL error. Container
teardown completed. This successful rerun supersedes the earlier failed diagnostic
checkpoint while retaining its history. The final git diff --check result accompanies
this handoff. No additional suite, AWS, deployment, commit or push was performed.
