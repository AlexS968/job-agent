# Job Agent — Vacancy-to-Skills Match Specification (v2.0)

Status: approved by the owner on 2026-12-11.
Roles: scheme author and auditor — Claude (Reviewer); implementation — Codex; acceptance — Reviewer audit against this document.

This document is normative. Every rule has an ID (for example `SC-12`); implementation reports and audits cite these IDs.
It does not prescribe language, framework or code structure. It defines **behavior, data and contracts**. If the implementation deviates, the deviation must be listed explicitly in the report (rule ID, reason). Numbers, thresholds and definitions must not be changed silently.

Tags: **[O]** — owner decision (do not change without the owner). **[A]** — engineering assumption (a constant; keep it in the formula-version configuration; change only together with a version bump).

This specification replaces any earlier proposal for skill levels, coefficients or mappings. No previous proposal is considered agreed.

---

## 0. Principles (acceptance-level)

- **P-1** Three independent answers: (a) eligibility/category, (b) score 0–100, (c) data completeness. Never merge them into one number.
- **P-2** Never invent anything: neither the owner's knowledge nor the employer's requirements. `NOT_ASSESSED` is never turned into 0 or any other number. An unclear requirement importance means preferred.
- **P-3** The score is a degree of skill match, not a hiring probability. The UI must say so.
- **P-4** A missing mandatory skill is not compensated by anything. A missing preferred skill never excludes a vacancy.
- **P-5** One requirement contributes once. No double penalties and no double counting.
- **P-6** Every result is explainable: for any score, the system can show what it is made of.

---

## 1. Scale and owner skill states

**SC-1 [O]** Owner skill states: `NOT_ASSESSED` or an integer 0, 1, 2, 3, 4. "No row in the skills table for a canonical skill" is equivalent to `NOT_ASSESSED`.

**SC-2 [O]** `0` is set only by an explicit owner action (including a bulk "I do not have this"). The system and the migration must never write 0 on their own.

**SC-3 [O]** Level definitions (show to the owner verbatim, in the owner's language in the UI):

| Level | Name | Definition |
|---|---|---|
| 0 | None | I do not know it and have not worked with it. An explicit decision, not "forgot to assess". |
| 1 | Familiar | I understand what it is for; I read or saw it. I have not worked with it on real tasks myself. |
| 2 | Basic | I have solved simple work or project tasks myself. Non-trivial cases need help or documentation. |
| 3 | Confident | I solve typical tasks independently, know common pitfalls and can maintain it in production. |
| 4 | Expert | I design solutions, handle complex and non-standard cases, can teach others and choose the approach. |

**SC-4 [O]** The same definitions apply to hard and soft skills. Soft skills are preferred-only by default (see RQ-5).

**SC-5 Languages.** Stored as CEFR (none, A1…C2, native). For calculation they are converted: none=0; A1–A2=1; B1=2; B2=3; C1, C2, native=4 **[A]**. Otherwise they behave like a skill (R/P, target, eligibility).
**SC-6 Certificates.** A binary fact: held (optional expiry; expired = not held) / not held / not specified. Fulfilment: held=1, not held=0, not specified=unknown.
**SC-7 Education.** An ordinal level (plus a field of study when the vacancy names one). Met / not met; unspecified = unknown.

---

## 2. Vacancy requirement model

After extraction a vacancy is a set of **requirements**. A requirement has:

| Field | Meaning |
|---|---|
| `skill` | canonical skill (or an alternatives group, see RQ-6) |
| `importance` | `R` required / `P` preferred / `M` mentioned only in the duties description |
| `target` | target level 1–4 or unset; `target_source`: explicit / years / default |
| `is_core` | "core" flag (RQ-4) |
| `evidence` | a quote from the vacancy (mandatory, shown to the user) |
| `type` | skill / language / certificate / education |

**RQ-1 Importance [O for the principle, A for the word lists].**
- `R`: the skill is in the requirements section without softening words, or has words such as "required", "must", "mandatory", "need experience with".
- `P`: "nice to have", "a plus", "preferred", "desirable", "welcome".
- `M`: the skill appears only in the duties/tasks/project stack description.
- **If unclear — `P`, with `importance_uncertain=true`** (owner decision 4).

**RQ-2 Deduplication.** One canonical skill name = one requirement per vacancy. When mentioned several times: importance is the highest in the order R>P>M; target is the highest explicit one; evidence keeps all quotes. Hierarchies (Spring ⊂ Java, Helm ⊂ Kubernetes) and "related" skills are not merged or substituted automatically.

**RQ-3 Target and eligibility floor** per requirement:

| Wording | target_score (for the score) | floor (eligibility boundary) |
|---|---|---|
| Level not stated | 3 | 2 |
| familiarity, awareness, "understanding of" | 1 | 1 |
| basic, beginner, "knowledge of the basics" | 2 | 2 |
| intermediate, good, confident, solid | 3 | 3 |
| advanced, expert, deep knowledge | 4 | 4 |
| "N+ years" | 1 year→2; 3 years→3; 5+ years→4; under 1 year→1 | **unchanged** (stays as in the row above; 2 when no level is stated) |
| Version ("Java 17+") | no effect | no effect; explanation note only |

**[A]** all values in the table. If both a worded level and years are present: target_score is the maximum of the two; floor follows the worded level. Job title ("Senior", "Lead") does not change target or floor. The owner's years of experience are not stored in v2.0: no years comparison is performed, only a note "N years required, years are not tracked".

**RQ-4 Core.** `is_core=true` when the skill is in the vacancy title or marked as the main stack ("main stack", "key", "core"). Otherwise false. **[A]**

**RQ-5 What cannot create a blocker.** A blocker is possible only for `importance=R` requirements. Soft skills, education and certificates become `R` only with an explicit "required/mandatory/by law"; otherwise `P` at most (**[O]**, decision 6). A soft skill without measurable specifics stays `P` even if the vacancy says "required".

**RQ-6 Alternatives and conjunctions.**
- "A or B" (or, /, either): **one requirement group** with one weight, one importance (the highest among mentions) and its own target per alternative. No other grouping of skills is allowed (Docker/Podman are not equivalent without an explicit "or").
- "A and B", "A, B": separate independent requirements.

**RQ-7 Alternatives group state.**
- If at least one alternative is `MET` (L ≥ floor), the group is met; fulfilment `f = max f_i`.
- Otherwise, if any alternative is unassessed, the group is `UNKNOWN` (excluded from the calculation; known shortfalls are still displayed).
- Otherwise (all assessed): the state is the best among the alternatives (a minor shortfall beats a severe one, severe beats a blocker); `f = max f_i`. It is a blocker only if **all** alternatives are 0.

---

## 3. Eligibility (states of required requirements)

For an `R` requirement with owner level `L` and boundary `floor`:

| State | Condition |
|---|---|
| `BLOCKER` (critical gap) | `L = 0` |
| `SEVERE` (serious shortfall) | `L ≥ 1` and `floor − L ≥ 2` |
| `MINOR` (small shortfall) | `L ≥ 1` and `floor − L = 1` |
| `MET` | `L ≥ floor` |
| `UNKNOWN` | `NOT_ASSESSED` |

**AD-1 [O]** A non-zero level is **not** automatically sufficient for a required skill: L=1 with floor=2 is `MINOR`, not `MET` ("familiar" does not satisfy "Java required") — but it is not a blocker either.
**AD-2 [O]** `BLOCKER` is determined regardless of whether other requirements are assessed.
**AD-3** Preferred (P) and mentioned (M) requirements have no eligibility state.
**AD-4** Vacancy category (color) by the worst state among R: any `BLOCKER` → red; else any `SEVERE` → orange; else any `MINOR` → yellow; else green. A separate flag `preliminary=true` when at least one R is `UNKNOWN`.

---

## 4. Formula (version `v2.0`)

All constants live in the formula-version configuration **[A]**.

**FM-1 Level coefficients:** `c(0)=0, c(1)=0.2, c(2)=0.5, c(3)=0.8, c(4)=1.0`.

**FM-2 Requirement fulfilment:** `f = min(1, c(L) / c(target_score))`. Exceeding the target adds nothing. For certificates `f ∈ {0,1}`. For education `f ∈ {0,1}` (met / not met).

**FM-3 Weights within a basket [A]:** `R`: core=2, otherwise 1. `P`: 1. `M`: 0.5.

**FM-4 Baskets (assessed requirements only; `UNKNOWN` is excluded from numerator and denominator):**
- `S_R = Σ(w·f) / Σ(w)` over R.
- `S_P = Σ(w·f) / Σ(w)` over P and M together.

**FM-5 Base score:**
- If the P+M basket has no assessed requirement: `Base = 100·S_R`.
- Otherwise: `Base = 100·(0.8·S_R + 0.2·S_P)` **[O: preferred share is 20%]**.
- If the vacancy has no R: `Base = 100·S_P`, flag `no_required_detected=true`, category green, completeness `null`; it is not placed in "Fits" and goes to "Insufficient data".
- If the R basket has no assessed requirement (all `UNKNOWN`): there is no score (`score=null`).

**FM-6 Caps [A]:** `cap = 25` if any `BLOCKER`; else `60` if any `SEVERE`; else `100`. `Score = min(Base, cap)`. Caps are neither multiplied nor summed (the single smallest applies).

**FM-7 Completeness (coverage):** `coverage = Σ(w of assessed R) / Σ(w of all R)`. Shown separately from the score; never part of it.

**FM-8 Upper bound ("potential")** for vacancies with `UNKNOWN` among R: recompute with every `UNKNOWN` R set to `f=1` and state `MET`; caps follow the known states. Displayed as "up to N".

**FM-9 Rounding.** Store and sort by the full value. Show the user an integer (round half up). In tests compare with a tolerance of `1e-6`.

**FM-10 Versioning.** Every calculation stores `formula_version`, a snapshot of the owner levels used and a snapshot of the extracted requirements. Old calculations are **not** recomputed automatically; recomputation creates a new record next to the old one.

---

## 5. Ranking

**RK-1 Section by priority:**
1. `BLOCKER` → section "Blockers" (collapsed by default).
2. else `SEVERE` → "Serious shortfall".
3. else `coverage < 0.5`, or `score=null`, or `no_required_detected` → "Insufficient data".
4. else → "Fits" (green and yellow, including `preliminary`).

**RK-2 Section order in the list:** Fits → Insufficient data → Serious shortfall → Blockers.
**RK-3 Sorting inside sections:**
- "Fits", "Serious shortfall" and "Blockers": by `Score` descending; tie-breakers: higher `coverage`, more satisfied P, newer vacancy.
- "Insufficient data": by FM-8 potential descending, then by the number of vacancies affected by the missing assessment.
**RK-4** The "What to assess" list: by the number of vacancies where the skill is `UNKNOWN` among R, descending (then among P).

---

## 6. Result explanation (contract)

The website and Telegram are built from one data structure. Mandatory elements:

- **EX-1 Header:** section/category, `Score` (or "no score"), a "preliminary" label when `preliminary`, `coverage`, potential "up to N" when `UNKNOWN` exists. The wording is "match with your skills", not "chance".
- **EX-2 Met:** R in state `MET` with the owner level and the target (marked when the target is a default).
- **EX-3 Missing:** R in `BLOCKER`/`SEVERE`/`MINOR` with the exact reason ("you have 0, required", "you have 1, expected from 2") and the vacancy quote.
- **EX-4 Preferred:** each P/M contribution in points (may be 0); an explicit statement that a missing preferred skill does not exclude the vacancy.
- **EX-5 What to assess:** `UNKNOWN` items (R first, then P) with the possible impact (blocker possible / potential up to N), a link/button to assess, and a quick "I do not have this" answer (sets 0 explicitly).
- **EX-6 Contribution in points:** for each requirement `contribution_i = 100·basket_share·(w_i/Σw)·f_i`; show "what lowers the score most" (top 3 losses).
- **EX-7 Notes:** years and versions as unscored notes; "importance not clear" for `importance_uncertain`; "default level target" where applicable.
- **EX-8 Correction:** the user can override a requirement's importance/target for a specific vacancy; the calculation updates and the override is stored with a date.

Telegram uses the same blocks in abbreviated form.

---

## 7. Migration from the existing system

**MG-1 [O]** Old data (`NONE/BASIC/GOOD/EXCELLENT/NOT_ASSESSED`), history and comparisons are **neither changed nor deleted**. The old scale is kept as `legacy_level` tagged scale version `v1`.
**MG-2** The new field is separate (`level_v2` 0–4 or `NOT_ASSESSED`). It is not filled without explicit owner confirmation.
**MG-3** The only automatic mapping: `NOT_ASSESSED(v1)` → `NOT_ASSESSED(v2)`.
**MG-4 [A]** Suggestions for the confirmation wizard (suggestions, not assessments): `NONE → 0`, `BASIC → 1 or 2`, `GOOD → 2 or 3`, `EXCELLENT → 3 or 4`. They are shown as prefill; none is saved without an owner action. A "accept all" button is allowed only for unambiguous ones (`NONE→0`); ranges require choosing one of two.
**MG-5** Every confirmation is journaled: skill, old value, new value, date, source (`self` / `migration_confirmed`).
**MG-6** The new calculation (v2) is switched on only after owner confirmation. Until then vacancies are shown by the old logic, without mixing scales. Confirmed skills participate in v2 immediately; unconfirmed ones stay `NOT_ASSESSED`.
**MG-7** Old comparisons keep their snapshot and formula version; recomputation is a new record (FM-10).

---

## 8. Test vectors (mandatory)

In all: `c = 0/0.2/0.5/0.8/1.0`; with `target_score=3` fulfilment for L=0/1/2/3+ is `0 / 0.25 / 0.625 / 1`. "Core" has weight 2.

| # | Scenario | Input | Expected |
|---|---|---|---|
| T1 | Missing required | R: Java(core), Docker, Kubernetes. L: Java=0, Docker=4, K8s=4 | S_R=0.5, Base=50, `BLOCKER`, **Score=25**, red |
| T2 | Missing preferred | R: Java(core), SQL; P: Kubernetes. L: Java=3, SQL=4, K8s=0 | S_R=1, S_P=0, **Score=80**, green |
| T2b | Same, K8s=2 | — | f=0.625, **Score=92.5** |
| T2c | Same, K8s=4 | — | **Score=100** |
| T3 | Weak required, default target | R: Java(core), Spring, SQL, Git, no levels stated. L: Java=1, Spring=3, SQL=4, Git=4 | Java: floor=2, `MINOR`; f=0.25; S_R=0.7; **Score=70**, yellow, no cap |
| T3b | Same, explicit "Java good" | Java target=floor=3, L=1 | `SEVERE`; f=0.25; Base=70; **Score=60** (cap) |
| T4 | Unassessed required | R: Java(core), Kafka, SQL, Docker. L: Java=3, SQL=3, Docker=2, Kafka=NOT_ASSESSED | S_R=0.90625; **Score=90.625** (shown 91); coverage=0.8; `preliminary`; potential **92.5** |
| T5 | Java OR Kotlin | R: (Java\|Kotlin)(core), SQL, Docker. L: Java=0, Kotlin=3, SQL=4, Docker=2 | group f=1; S_R=0.90625; **Score=90.625**, green, no blocker |
| T5b | Java OR Kotlin, both 0 | Java=0, Kotlin=0 | `BLOCKER` |
| T5c | Java=0, Kotlin=NOT_ASSESSED | — | group `UNKNOWN`, no blocker |
| T6 | Explicit expert | R: Java expert(core, target=floor=4), SQL, Docker (no level). L: Java=3, SQL=4, Docker=2 | f Java=0.8; S_R=0.80625; `MINOR`; **Score=80.625** |
| T6b | Same, Java=2 | — | f=0.5; S_R=0.65625; `SEVERE`; **Score=60** |
| T7 | Many preferred | R: Java (L=2, default target 3); P: 10 skills, all L=4 | S_R=0.625, S_P=1, **Score=70**; without P it would be 62.5 |
| T8 | Mentioned only | R: Java(core), SQL (both f=1); M: Terraform=0 | S_P=0; **Score=80**; Terraform is not under "Missing" |
| T9 | Deduplication | Docker in "Requirements" and in "Duties" | one requirement, importance=R, one weight |
| T10 | Unclear importance | A skill in an unusual context without markers | importance=P, `importance_uncertain=true`, no blocker |
| T11 | Unassessed preferred | P: Terraform=NOT_ASSESSED | excluded from S_P; not counted as 0; appears in "What to assess" |
| T12 | All R unassessed | R: Java, SQL — both NOT_ASSESSED | `score=null`, section "Insufficient data", potential computed |
| T13 | Blocker with other unassessed | R: Java=0, Kafka=NOT_ASSESSED | `BLOCKER`, section "Blockers" |
| T14 | Years | "5+ years Java", no level words, L=3 | target_score=4, floor=2; f=0.8; state `MET`; years note |

A calculation that disagrees with any vector is a defect.

---

## 9. Audit checklist (acceptance)

The auditor checks conformance to these items, not the code "in general". Each item is marked `OK / Deviation (ID, description) / Not verified`.

1. **Data:** SC-1…SC-3 (separate "not assessed", 0 only explicit, level definitions shown verbatim); no automatic level filling.
2. **Requirements:** RQ-1…RQ-7 (importance, deduplication, targets/floors, OR/AND, blockers only for R, unclear → P).
3. **Eligibility:** AD-1…AD-4 (states, category, preliminary flag).
4. **Formula:** FM-1…FM-10; all vectors T1–T14 produce the expected values; constants live in the version configuration, not scattered through the code.
5. **Ranking:** RK-1…RK-4 (section order, sorting, "What to assess" list).
6. **Explanations:** EX-1…EX-8 for both the website and Telegram; quotes, point contributions, "up to N" and the quick "I do not have this" are present.
7. **Migration:** MG-1…MG-7; verified on a copy of data: no old record changed, no v2 level appeared without confirmation, the journal is kept.
8. **Prohibitions:** no "hiring probability" is computed anywhere; no skill hierarchies or "similar" substitutions; no repeated counting of one requirement; no penalty for both OR alternatives.
9. **Implementation report:** lists changed areas, deviations from the specification by ID, and the vector test results.

## 10. Out of scope of this document

Language, framework, database schema, the model-based requirement extraction (prompts), UI layout, Telegram delivery. Codex chooses freely here, but every decision must preserve the behavior above.
