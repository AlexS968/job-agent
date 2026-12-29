# Phase 10.3 checkpoint A: pure offline requirements contract

> Historical record. Phase 10.3 — CLOSED. See the [production operator guide](../PRODUCTION_LLM_HANDOFF.md) for current behavior.

## Owner-approved B product and technical dispositions — 2026-12-10

After the limited S1-R confirmation (READY FOR S1/S2), the owner approved the
following combined disposition. It supersedes earlier 'unresolved/proposed'
wording for these choices; it does not claim the code already implements them.
S1/S2 are not reopened. A+B remain one PR; C is the second PR, with no A-only
publication/deployment.

1. Unconstrained TECHNOLOGY requirements may be COVERED at BASIC or above, with
   the actual level shown. Explicit higher proficiency/years/version constraints
   still require matching evidence; do not extend this threshold to languages.
2. N1: identical supported version evidence may confirm that constraint. Different
   version strings alone yield NOT_ASSESSED, not GAP; no inferred compatibility or
   generic numeric ordering. Other proven constraint failures retain their rules.
3. N6: LANGUAGE never becomes COVERED merely from BASIC/GOOD/EXCELLENT. Automatic
   confirmation requires comparable explicit employer and owner language levels;
   otherwise NOT_ASSESSED. Missing employer minimum is not silently assigned one.
4. R2: a bare known-skill bullet outside requirement scope is a source mention,
   displayed separately. It does not enter required/preferred demand or requirement
   coverage denominators. Do not remove genuine unknown-strength requirements in
   a requirements section or erase original evidence.
5. Demand counts use the selected profile; an explicit All profiles view counts
   the union of distinct Interested vacancy identities once. Inventory remains
   owner-scoped, not copied independently between profiles.
6. Initial inventory is manually assessed on the protected website in demand-rank
   order. Every edit has history. Initial aliases are a versioned reviewed file
   confirmed by the owner through the normal PR flow; no separate alias editor.

N2 is mandatory B work before persisting/exposing affected assessments: merge/split
requires explicit owner remapping with a new assessment revision and retained old
history. Do not silently drop old-ID entries or automatically copy a level to a
new/split skill. Until confirmed, report remap-needed/NOT_ASSESSED with old/new ID
lineage visible; conflicting inputs need owner resolution. No ID reuse.

N3 is mandatory B work before exposing affected counts: derive strength from the
skill's validated strength evidence and applicable scoped heading, with clause-
level negation and conservative ambiguous-scope handling. Add fixtures for isn't
required, not strictly required, nicht unbedingt erforderlich, no longer required,
not a must and cues belonging to another skill in the same quote. No false REQUIRED
claim may be justified by a cue from a different skill. This is Java-only work,
not authorization for a model call.

N4/N5 and R1/R3 remain named recall/completeness limits for B's baseline; R4 section
scan cost remains a pre-C review item. Do not label them fixed or owner-accepted
without evidence. N7 retains exact final-edit test/run coverage. Record a focused
B fix/test disposition for N1/N2/N3/N6/R2, rather than closing them by prose alone.

Digest time/timezone still needs owner selection before enabling delivery. Do not
reuse the one-time BUG-001 reminder's time as a digest choice. Private gold labels
and their source-access approval remain required for the real B baseline; synthetic
labels are not owner-labelled real data. None of these decisions authorizes cloud/
provider calls, historical processing, invitations or a change to release authority.


## State and scope — 2026-12-10

Base: `main`, `24ce0895b8e2dd8da039f16e0498efcd48861f65`.
Working branch: `codex/phase10-3-dictionary-matching`. The owner's disposition is
already applied in six modified documents. Their starting hashes were retained
and are verified unchanged on transfer. These documents travel with eventual PR 1;
there is no separate documentation/A-only PR or deployment.

A is implemented, uncommitted and awaiting one narrow independent contract review.
B/C are not started. No existing application, schema-v3 pilot, gateway, policy,
entrypoint, migration, UI, infrastructure or authorization code was changed.
No Spring annotations/context or runtime registration exist in the new package.
Do not infer production readiness, paid-extraction activation or owner product
approval from these pure fixtures.

The accepted plan records A1–A6 incorporation but does not reproduce the original
finding descriptions. Disposition here is implementation of its resulting contract
obligations, with the six evidence areas below; it does not invent finding titles
or claim a new independent review has occurred.

| Accepted contract area | Implementation / evidence |
| --- | --- |
| v4 alongside frozen v3 | Separate DTOs, strict parser and schema-v4; source/revision/digest binding, exact quotes/offsets, unknown/duplicate fields, trailing JSON and nesting rejection |
| Stable reviewed identities | Opaque fixed UUIDs, explicit aliases, immutable merge/split/alias lineage, no ID reuse or arbitrary split redirect |
| Deterministic scanner | Bounded NFC comparison, original UTF-16 index mapping, scoped EN/DE sections, Go/R/C/Spring ambiguity, Java/JavaScript, German compounds, negation, alternatives |
| Strength/constraint interpretation | Separate versioned EN/DE lexicons; quoted minima/years/version/CEFR; unresolved or absent evidence cannot become coverage |
| Group matching | Four exact outcomes, separate OR/AND orders, exhaustive finite algebra and source/partial-group tests, strength-first summaries |
| Honest completeness/provenance | Explicit missing/oversize/partial/truncated states, processing and inventory versions, synthetic corpus and unlabelled gold template |

## v4 and bounded scanning

`evaluation.requirements` is independent of the pilot. Raw v4 carries schema and
extraction versions, public source/revision/digest, status and original evidence.
The pure matching result carries dictionary, strength/constraint lexicon, policy
and inventory revisions as separate derived identities. A does not implement paid
cache identity or provider metadata verification; those belong to C. A caller must
supply the authorized inventory in B, rather than trust a client identity.

The strict parser rejects duplicate/unknown/missing fields, trailing JSON, invalid
enums, invalid quotes, term-prefix substitutions such as Java inside JavaScript,
C inside C++, and constraints/strength quotes outside the requirement. Quotes are
exact original UTF-16 intervals, not a normalized copy or a search for similar text.
NFC/case comparison is separate; source spelling and offsets remain unchanged.
Schema shape alone is insufficient: Java enforces context, status and byte bounds.
An extractionVersion string is metadata supplied by the future trusted extraction
adapter, not proof of a model, prompt hash or billing event.

Pinned A proposal bounds: 100,000 UTF-16 source units, 256,000 UTF-8 output bytes,
64 observed top-level groups, 16 children/group, 1,024 total nodes, 2,048 units/quote,
160/name and eight constraint quotes/leaf. OR contains leaves only; AND contains
leaves or flat ORs. Empty/deeper/mixed nesting is rejected. These are pure contract
proposals, not new release gates, production admission or spending authority.
Oversize input is refused before normalization/hashing, with OVERSIZE, no groups
and null digest (not an invented digest of a clipped prefix). Empty/blank input is
NO_SOURCE_TEXT. Output/source bounds retain explicit truncation/incompleteness;
they do not silently advertise a complete comparison.

The scanner uses bounded lines and finite reviewed aliases, NFC grapheme/index
mapping and literal alias search; no CANON_EQ or nested-quantifier regex. Bounds
also cover dictionary entries/aliases and serialized output. No performance or
benchmark guarantee is claimed. Ambiguous prose remains unparsed/incomplete.
Unknown simple names in explicit skills lists retain quoted terms and produce
NOT_ASSESSED, without adding canonical entries. Unsupported descriptions or mixed
unparenthesized operator scope remain incomplete. Known partial groups yield
NOT_ASSESSED; recovered complete groups may still be compared, alongside a distinct
“additional requirements unknown; count unavailable” flag. A does not invent the
number of omitted groups.

The small `ProposedSkillDictionary` is a synthetic A proposal, not production
canonical data or an owner inventory. Related entries require explicit reviewed
relations, never lexical similarity or transitive alias guesses. Merges allocate
new IDs and retain old definitions/references; splits require explicit remapping.
Global uniqueness/history durability will need B's persistence constraints.

## Matching table and proposals

| Input | Result |
| --- | --- |
| Unconstrained technology at BASIC/GOOD/EXCELLENT | COVERED, actual level retained (proposal) |
| NONE / NOT_ASSESSED | GAP / NOT_ASSESSED; curated related possession may instead be RELATED_ONLY |
| Direct BASIC versus mapped expert minimum | GAP |
| Present-but-unmapped constraint / required years absent | NOT_ASSESSED |
| Explicit known constraint failure | GAP |
| Supported exact version / explicit CEFR | Require corresponding evidence; no invented version compatibility or language equivalence |
| Certification/education | Require separate qualification evidence; generic proficiency is insufficient; unsupported validity wording remains NOT_ASSESSED |
| OR: COVERED plus anything | COVERED |
| OR: NOT_ASSESSED plus RELATED_ONLY/GAP | NOT_ASSESSED |
| OR: RELATED_ONLY plus GAP / all GAP | RELATED_ONLY / GAP |
| AND: all COVERED / any GAP | COVERED / GAP |
| AND: no GAP, any NOT_ASSESSED | NOT_ASSESSED |
| AND: only COVERED/RELATED_ONLY with any RELATED_ONLY | RELATED_ONLY |
| Incomplete observed group / missing alternatives | NOT_ASSESSED plus incomplete flag |
| Unknown strength | Coverage unchanged; UNKNOWN strength summary partition only |
| Negated requirement | Retain quote/negation, UNKNOWN strength and NOT_ASSESSED; never a fabricated mandatory gap |
| Soft competency | Display-only; no coverage outcome/count (proposal) |
| Missing/oversize source | No groups or coverage claim; explicit status |

OR is max under GAP < RELATED_ONLY < NOT_ASSESSED < COVERED. AND is min under
GAP < NOT_ASSESSED < RELATED_ONLY < COVERED. All finite pairs/triples exercise
commutativity, associativity, idempotence and each operator's own monotonicity;
there is no shared-lattice/distributivity assertion.

Versioned minima: expert/Expertenkenntnisse -> EXCELLENT; advanced/profound
knowledge/fundierte Kenntnisse/sehr gute Kenntnisse -> GOOD; basic/Grundkenntnisse
-> BASIC. Years compare only explicit supported amounts; ranges/unsupported text
remain unresolved. Versions compare exact supported values, not assumed newer
compatibility; unsupported plus/latest wording stays unassessed. BASIC-and-above
and display-only categories remain owner proposals, not final product decisions.
For mixed display-only OR alternatives the conservative result is NOT_ASSESSED;
AND does not count display-only children as proficiency gaps. Confirm B's product
scope before exposing these policies. No inventory edit changes review-v1 or
feedback: A contains no decision writes or runtime integration.

## Future C producer/admission handoff — no runtime implementation

Preferred design: insert one durable PENDING work row in the same transaction as
**every newly persisted text-bearing public revision**; determine eligibility at
batch drain after commit. Enqueue existence is independent of profile rejection
or budget. No scan/backfill of old revisions. Feature flags govern paid execution,
not an implicit historical enrollment. Preserve D1/new-arrival policy at admission.

| Current transaction owner | Source persistence boundary to extend in C |
| --- | --- |
| LinkedInEnrichmentService.apply | transaction.execute; insertOrFindObservedSnapshot, enrichLinkedIn, acquired evidence/outbox committed together; HTTP acquisition remains outside it |
| GreenhouseIngestionService.ingestInTransaction | insertLiveSnapshot returns null on existing revision; only a newly inserted text-bearing source revision needs PENDING |
| LeverIngestionService.ingestInTransaction | insertOrFindObservedSnapshot plus persistObserved inside transaction.execute |
| HimalayasIntakeService.store | insertOrFindObservedSnapshot plus persistObserved/facts inside transaction.execute |

The insert-or-find writers need an explicit new-insert signal or atomic unique-key
work insertion in C; receiving an existing source ID is not a new revision. Bind
work to public source/revision/content identity so DE/AT consumers and replay do
not create separate paid extraction. Alert-only LinkedInAlertParser and synthetic
ingestion are not implicitly live provider inputs. Absent usable text stays
NO_SOURCE_TEXT. Additional producers require explicit audit at C, not silent enrollment.

Drain in the existing bounded batch after commit: claim/reserve durably, execute
one provider attempt outside all transactions, then settle durably. Retry by a
later persisted state, not in-process loops or a new polling task/SQS requeue.
An outbox-event alternative would require explicit event producers, envelope,
mapper and handler support; the current queue is consumed once and accepts
VacancyDiscovered/VacancyUpdated. Its transactional per-profile evaluator must
not become a gateway-call path. The row/batch route avoids duplicate DE/AT calls
and avoids introducing a new event/service merely for public extraction.

Local configuration facts (not production inspection): evaluation SQS visibility
120 seconds/maxReceiveCount 3; gateway HTTP timeout 20 seconds; pilot max attempts
3/work; batch 900 seconds/max 50 events. Telegram's separate queue is not the
120-second evaluator. Immediate repeated 20-second attempts can consume visibility
before validation/settlement. Fifty events are not fifty authorized provider calls.

C proposals remain unimplemented/unapproved for activation: one concurrent call,
at most 120 seconds of the remaining 900-second batch budget, one attempt/item,
20-second HTTP + 10-second validation/settlement envelope and separate 10-second
completion reserve; at most three attempts in a full sub-budget and fewer if time
or daily/cost caps demand. Enforce monotonic deadlines and DB/settlement timeouts;
no sleep-until-reset or new capacity/cadence is authorized.

Keep period-keyed atomic budget/attempt reservations and potentially billed
UNCERTAIN outcomes as C decisions: retain uncertain cost/attempt capacity and do
not blindly retry or reset it with a new day. Raw validated paid output must bind
source revision/digest, provider/model/options, exact prompt hash, schema and
extraction-affecting contract version. Derived interpretation adds dictionary,
lexicons and policy versions; private coverage adds inventory revision. Recompute
interpretation without invalidating paid cache for a dictionary/inventory edit.
Provider choice, gold-set exception, price/budgets, admission/owner isolation,
secret/container/IAM wiring and lawful text handling require C's explicit decisions.
No provider secret or implementation was added in A.

## Original A checks, exact source and execution history

OpenJDK 21.0.13.0.2; existing cached dependencies only. Working source:
`<local-evidence-root>/job-agent-phase10-3-checkpoint-a/work`. No installs, downloads,
Docker, database, network, model/provider/Ollama, Spring context or deployment ran.
The six classes below were explicitly owner-approved as one offline group.

1. `./mvnw -o -B -Dtest=RequirementsContractTest,DictionaryRequirementScannerTest,RequirementMatcherTest,SkillDictionaryTest,ExtractionOutputValidatorTest,ExtractionPolicyTest test`:
   FAILED, 67 tests, one scanner assertion failure and one CEFR null handling error;
   three additional errors in frozen tests were Mockito self-attach environment
   failures. No check was omitted or relabelled as passing.
2. Fixed imperative-prose admission and null language evidence. Added Unicode,
   unresolved-constraint and unsupported-condition coverage. Existing Byte Buddy
   agent supplied explicitly (no dependency installation):
   `./mvnw -o -B -DargLine=-javaagent:/Users/alex/.m2/repository/net/bytebuddy/byte-buddy-agent/1.18.11/byte-buddy-agent-1.18.11.jar -Dtest=DictionaryRequirementScannerTest,RequirementMatcherTest,ExtractionOutputValidatorTest,ExtractionPolicyTest test`:
   57/57 passed, including frozen v3 31+4.
3. Output byte/node bounds and exact technology token checks affected validator,
   scanner and matcher; repeat with `-Dtest=RequirementsContractTest,DictionaryRequirementScannerTest,RequirementMatcherTest`:
   34/34 passed. Same command after oversize refusal stopped hashing rejected
   input: 35/35 passed.
4. Final explicit negation reason plus validator import cleanup:
   `./mvnw -o -B -Dtest=RequirementsContractTest,RequirementMatcherTest test`:
   23/23 passed. Unchanged successful classes were not rerun without a reason.

5. Alias-lineage provenance clarification retains the original definition review
   reference and attributes the added alias to its separate history event:
   `./mvnw -o -B -Dtest=SkillDictionaryTest test`: 4/4 passed. No unrelated class
   was repeated for this metadata-only correction.

Original A passing class evidence: contract 11, scanner 13, matcher 12, lineage 4,
frozen v3 validator 31 and policy 4: **75 distinct tests**, from the runs above,
not a claim of one fresh 75-test invocation. Finite algebra assertions run inside
the matcher class. Hash manifests identify tested source files; exact transferred
bytes and the owner's six document hashes are checked at handoff. Whitespace
includes all new untracked files. No broad verify, integration suite or remote
CI/Sonar was run; those are not claimed green.

## BUG-001/003 observation checkpoint

Reused retained read-only evidence dated **2026-12-10 13:09:45.718505 UTC** from
`<local-evidence-root>/job-agent-phase10-2-acceptance-check/result-20261210T130945Z.private.json`.
Salary window: eligible work enrolled after successful V49 deployment, newest 100;
0 work and 0 acquired v2 salary examples. Alert window: received after parser
release, newest 25; 0 saved alerts. Management-link presence was not established
from metadata. Both results remain **NO_SUITABLE_DATA**, not PASS/FAIL or closure.

This task explicitly forbids database/network access. Consequently no refreshed
checkpoint SELECT or email read was performed; the timestamp above is retained
evidence, not a new production observation. Refresh needs only explicit permission
for the already bounded check (and a valid session), not new collection/provider
work. Carry both bugs OPEN and preserve the one-time reminder; absent new data
is not an offline A failure. No private message/decision body was exported.

## Stop before B

Request one narrow independent review of A's actual contract, source and tests.
Do not advance into storage, migration, UI/digest, provider/cache/budget runtime
or private-data work. Before B, record review disposition and the existing owner
choices: BASIC threshold/category scope, initial inventory/account isolation,
combined/per-profile demand counts, alias review and digest time/timezone.
C additionally needs the accepted plan's bounded comparison/data-handling/budget
and activation decisions. A is not a product sign-off, complete PR 1 or a release.

## S1/S2 narrow scanner corrections — 2026-12-10

This section records a separate uncommitted review correction on the same base
and branch; it does not reopen the accepted schema/algebra or start B. The six
owner documents, frozen v3 pilot and unrelated files remain byte-for-byte unchanged.

S1: one boundary recognizer is used by the scanner and activeSection. Explicit
required/preferred headings take priority. Other non-bullet colon headings and
short title-style headings without a current-dictionary skill hit reset inherited
strength to UNKNOWN. The short-title heuristic is bounded to 80 units/six words,
starts with an uppercase letter and excludes sentence punctuation. A heading does
not become REQUIRED just because its wording is new. These bounds describe the
pure A heuristic, not a production admission/release gate. Supported inline
statements remain intact; a bare known-skill bullet after an unknown boundary is
retained with UNKNOWN strength rather than disappearing or inheriting old strength.
Both scanner and matcher supply the actual dictionary; the no-argument lexicon
constructor remains only the existing synthetic-proposal convenience.

S1 regression matrix: Requirements/Preferred skills -> Java -> each of Your tasks,
Tech stack, What we offer, Deine Aufgaben, Was wir bieten, with and without colon
-> Docker. Java retains its original strength; Docker is retained with UNKNOWN.
A retained old section quote cannot reauthorize REQUIRED/PREFERRED across the new
boundary. Tests preserve exact original evidence offsets and cover known headings,
bullets, inline Required/Preferred statements and custom-dictionary skill hits.
Additional required-heading vocabulary is recall work, not addressed by S1.

S2: AND/OR ambiguity is detected separately in each parser span's own parenthesis
level. A comma uses the same AND classification in parsing and ambiguity checks.
Parentheses in other spans cannot disable the check. Source evidence, DTO/schema
nesting and matching truth tables are unchanged. Regressions retain incomplete
NOT_ASSESSED for Java, Kotlin or Go; (Java or Go) and Docker or Kotlin; and a
parenthesized ambiguous comma/OR group. Controls keep Go, R, C; (Java or Go) and
Docker; Java and (Kotlin or Go); and Java, (Kotlin or Go) complete and COVERED under
the synthetic all-possessed inventory.

### N1–N7: unresolved observations, not owner-accepted deferrals

| ID | Status and required disposition |
| --- | --- |
| N1 | Version constraint semantics remain unresolved. The draft's exact-string comparison is not approval of compatibility ordering, nor evidence that a different version proves a gap. Owner decision is required; S1/S2 do not infer version compatibility. |
| N2 | Lineage/inventory remapping remains unresolved. Merge/split references and old inventory evidence must receive an explicit disposition before B exposes affected inventory or derived counts. S1/S2 do not implement automatic remapping. |
| N3 | Strength/negation scope remains unresolved beyond these section-boundary corrections. No claim of general clause/alternative scope correctness is made; disposition is required before B exposes affected counting/inventory behaviour. |
| N4 | Review recall limitation remains open; carry to B's labelled dictionary baseline/error accounting before considering a narrow recall increment. Additional required-heading vocabulary is explicitly outside S1. |
| N5 | Review recall limitation remains open; carry to B's labelled dictionary baseline/error accounting. No additional scanner/constraint lexical recall is claimed fixed here. |
| N6 | Language threshold/evidence semantics require an owner decision. Generic BASIC-and-above is still a proposal, not proof of proficiency/CEFR or approval of a language threshold. |
| N7 | Final checks cover only the explicitly listed scanner/contract/matcher classes at the recorded source fingerprint. SkillDictionaryTest, ExtractionOutputValidatorTest and ExtractionPolicyTest were NOT rerun after final S1/S2 edits. Their previous passing results remain dated evidence, not fresh validation of this correction. |

N4/N5 are retained by their supplied review IDs and recall category. The fix brief
does not include their full original wording, so no invented per-ID technical
description or owner acceptance is asserted. None of N1–N7 is silently closed or
labelled an accepted deferral. No B storage/UI/counting exposure is authorized.

### BUG-001/003 and stop boundary

The existing checkpoint observation requirement remains in force. Reuse retained
NO_SUITABLE_DATA evidence at the timestamp/window above; this correction does not
perform database/network reads, mail search or collection. A fresh bounded read
requires the applicable scope/access authorization. Both bugs remain OPEN; neither
an empty window nor these unit tests establish production acceptance. The reminder
is unchanged. Stop for S1/S2 re-review before B and before the listed product/
lineage/scope decisions are used by runtime behaviour.

### S1S2-R1 verification and exact source (before S1-R)

One owner-approved command, executed offline from
`<local-evidence-root>/job-agent-phase10-3-checkpoint-a/work`:

```sh
./mvnw -o -B -Dtest=DictionaryRequirementScannerTest,RequirementsContractTest,RequirementMatcherTest test
```

Clean first run: **41/41 passed**, zero failures/errors/skipped (scanner 18,
contract 11, matcher 12). No affected repeat was necessary. The existing contract
depth/quote rejection and finite OR/AND truth tables passed unchanged.

Base HEAD: `24ce0895b8e2dd8da039f16e0498efcd48861f65`.
Uncommitted tested draft: **S1S2-R1**.
Source/test/resource fingerprint:
`b8b052e799e55405ae6081e7eac9414e742f16d65a6a891f13c455cc29eab8ad`.
Per-file hashes and run log are retained in
`<local-evidence-root>/job-agent-phase10-3-checkpoint-a/s1-s2-run-1-source.json` and
`s1-s2-run-1.log`. This fingerprint is not a new Git revision. No Java/test/schema
edit followed the successful run; only this handoff was updated. Transfer and
tracked/untracked whitespace checks cover the actual final working tree.

The original A 75-test aggregate above is historical. It is not reissued as a fresh
run against S1S2-R1. N7 explicitly lists the three prior classes not rerun after
these final edits; all other project suites also remain unrun for this correction.
No Maven verify, Docker, database, network, provider, migration, production change,
commit, push or deployment occurred.

## S1-R narrow completeness correction — 2026-12-10

The independent static re-review resolved S2 and found one new blocker, S1-R:
tentative title-style headings could omit requirements while reporting COMPLETE.
The reviewer ran no tests and did not verify the earlier composite fingerprint.
That review is source evidence, not an independently executed check or approval
of the remaining product/lineage observations.

The scanner still resets inherited strength at these boundaries, but now marks
extraction incomplete when the boundary is recognized **only** by the title-style
heuristic. A shared explicitHeading classifier distinguishes listed required/
preferred/other headings and non-bullet colon headings; these remain COMPLETE-
capable. This is one behaviour line plus classifier extraction, not broader
heading vocabulary/punctuation, schema, S2 or matching-policy work.

Two regression methods cover:

- Requirements -> Java -> Docker -> Kubernetes;
  Requirements -> Java -> Strong communication skills;
  Requirements -> Java -> Abgeschlossenes Informatikstudium.
  Each returns PARTIAL with additionalRequirementsUnknown=true from the real
  matcher, retains recovered evidence and its original offsets, and does not
  invent the number of omitted requirements.
- Requirements/Requirements: -> Java -> Benefits/Benefits:.
  Known explicit headings remain COMPLETE-capable without inventing unknown
  additional requirements.

### R1–R5 remain open observations, not owner-accepted deferrals

| ID | Recorded disposition |
| --- | --- |
| R1 | Residual no-colon boundary gaps (punctuation, digits, long titles, skill-containing titles) remain. Do not broaden the heuristic in this fix; measure strength leaks in B's labelled baseline. |
| R2 | A bare known-skill bullet under unknown scope remains an UNKNOWN-strength leaf. Whether tasks/tech-stack mentions belong in demand counts needs disposition before B exposes that behaviour. No new product approval is inferred. |
| R3 | Tentative title boundaries now honestly make documents PARTIAL and can end a bare-line requirement section. Measure this recall/completeness cost in the B baseline, not just precision on recovered groups. |
| R4 | Repeated activeSection alias scans remain a cost risk for model-produced C documents. Precompute/review section spans before C; no optimization or performance guarantee is included here. |
| R5 | N1–N7 remain open as above: N2 lineage and N3 strength/negation scope need disposition before affected B behaviour; N1 version semantics and N6 language threshold need owner decisions. N4/N5 recall follow-up remains B's labelled baseline. |

### S1R-R1 verification and reproducible identity

One explicitly approved offline invocation from
`<local-evidence-root>/job-agent-phase10-3-checkpoint-a/work`:

```sh
./mvnw -o -B -Dtest=DictionaryRequirementScannerTest test
```

**20/20 passed**, zero failures/errors/skipped, first run; no correction/repeat was
needed. This includes the class's existing S1/S2 controls, but the standalone
matcher algebra suite was not rerun. No other Java class was executed after the
final S1-R edits: specifically RequirementsContractTest, RequirementMatcherTest,
SkillDictionaryTest, ExtractionOutputValidatorTest and ExtractionPolicyTest were
NOT rerun. Earlier results are dated evidence, not a fresh full-contract result.

Base HEAD remains `24ce0895b8e2dd8da039f16e0498efcd48861f65`.
Uncommitted tested draft: **S1R-R1**.
Source/test/resource fingerprint:
`502552951b0cfc1b0e01e3c88266ebc5a33f33c638fe53fa78518ef6c0ed5207`.
Manifest: `<local-evidence-root>/job-agent-phase10-3-checkpoint-a/s1r-run-1-source.json`;
log: `s1r-run-1.log` in the same directory. The hash is not a Git commit.

Reproduce it locally without a build: for every relative POSIX path in the
manifest's files map, SHA-256 the actual file bytes; sort paths lexicographically;
concatenate UTF-8 `path + NUL + lowercase file SHA256 + LF`; SHA-256 those bytes.
Do not hash the manifest's expected values as a substitute for reading the files.
All final source bytes match the tested manifest; only this handoff changed after
the test. Whitespace includes tracked and untracked files. Six owner documents,
frozen v3, schema, S2 and unrelated code remain unchanged by S1-R.

BUG-001/003 observation requirements and their retained NO_SUITABLE_DATA evidence
remain unchanged. No refreshed read, database/network/provider operation,
collection or deployment occurred; both bugs stay OPEN. Stop for S1-R-only
re-review; this fix does not authorize B or resolve its pending dispositions.


## Later B baseline correction disposition — 2026-12-11

The accepted S1/S2 and S1-R historical records above are retained unchanged.
The measured B baseline exposed concrete R1/R3 scope/recall failures; these are now
corrected under the owner's separate baseline-fix authorization, not retroactively
claimed as part of A. The [B finding/result report](../PHASE_10_3_SYNTHETIC_BASELINE.md#baseline-and-related-finding-corrections--2026-12-11)
records all eight original error cases, new EN/DE controls, unchanged frozen labels,
source identities and execution/failure/correction history. No dictionary expansion.

Shared scanner/matcher boundaries now recognize finite punctuated/digit/task/stack
headings and retain genuine experience statements as requirements. N3 also excludes
nested aliases as a different skill's cue; exact source-mention separation holds
on annotated input. Scoped ambiguity, negation, explicit constraints, remapping,
N1 version equality and N6 language-evidence semantics retain focused passing tests.
Final synthetic root outcomes: 31/31 in both paths, no false REQUIRED/COVERED.

This resolves the concrete measured R1/R3 failures, not arbitrary-language recall.
N4/N5 remain category-only recall observations without their full original wording;
no invented per-ID closure or owner acceptance. R4 performance review remains
required before C; real owner-labelled gold is still outstanding. B remains open.
