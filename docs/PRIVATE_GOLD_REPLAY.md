# Phase 10.3 | Private gold replay input and execution

Status: evaluation-only private loader and two replay paths. The original
private study completed with separately approved owner reconciliation and
transmission. Its evidence is retained outside Git. Any future private
execution or inference requires new authorization.

## Annotation handoff

Use [the JSON Schema](../src/test/resources/requirements/private-gold-replay-v1.schema.json)
and [the complete synthetic example](../src/test/resources/requirements/private-gold-example-v1.json).
The Java loader enforces cross-field invariants beyond the structural schema.
The real dataset is a single UTF-8 JSON file, outside any Git checkout. Use
`scope=PRIVATE`, `source.provenance=PRIVATE`, 30 distinct cases, 15 EN and 15 DE,
20 INITIAL_20 and 10 ADDED_10. Each source reference, case ID and description
must be distinct. Independent owner labels are input values and must not be hard-coded.
Report the observed split privately and reconcile discrepancies with the
owner before inference.

- IDs and revisions are opaque tokens with letters, digits, dot, underscore,
  colon or hyphen. `source.reference` is a private stable vacancy reference;
  its revision and SHA-256 bind the exact retained description. Do not normalize
  line endings or whitespace. `historical` records selection context, not a
  different profile. Language is the actual description language as labelled.
- `profile.status` and every `annotationStatus` must be `CONFIRMED`. One
  evaluation date and profile revision apply to every case. The SHA-256 of
  the complete input file binds the frozen profile, labels and corrections.
  An absent assessment key means unknown. Explicit numeric 0 means confirmed
  absence. v4 and v2 inventories are independent representations. Include all
  applicable frozen assessments, classifications and corrections. Aliases must
  resolve in the frozen dictionary without duplicate canonical IDs.
- For each root group, `anchor` covers all leaf evidence. Leaf `quote`, `section`,
  `strengthEvidence`, every constraint `quote`, and `anchor` are objects with
  exact `text`, zero-based UTF-16 `start`, exclusive `end`. Each non-null quote
  must occur exactly once in the entire source, even at overlapping positions.
  Reuse of the same unique source span by alternatives or nested evidence is
  valid. Separate headings must include the complete original line, including
  punctuation. Same-line recognized headings use null `section` and include
  the heading in the evidence. Constraints and strength cues must be contained
  inside the leaf quote. Keep explicit AND/OR trees and independently labelled
  group strength and outcome. Label strength, role, outcome and constraint
  check independently of Java predictions.
- Per-case `gold.completeness` explicitly records COMPLETE, PARTIAL, TRUNCATED
  or NO_SOURCE_TEXT. The latter is supported by synthetic fixtures, while the
  current real corpus requires 30 present descriptions. Empty COMPLETE requires
  confirmed `verifiedNoExplicitRequirements=true`; it is replayed as PARTIAL
  by the v4 contract and direct gold retains the existing verified-empty KEEP.
  The decoder does not get the independent empty-label exception.
- `gold.skillsVerdict` is separate from owner interest and logistics. Use the
  explicit enums in the schema. `unknownDependentKeep=true` is allowed only
  for a labelled KEEP. An unresolved label is UNCERTAIN, never an inferred KEEP.
  Corrections are ordered source-scoped records with matching `sourceReference`
  and `sourceRevision`, dictionary alias `alternative` and `importance` and
  `target`, both present with at least one non-null. Explicit null clears the
  earlier value when replaying the ordered corrections. Preserve the original order of effective owner corrections. Set
  the frozen V59 freshness state explicitly.

## Future private execution (requires owner authorization)

Create a fresh private output directory (mode 0700) outside Git, and protect the
input file with mode 0600. The entry point is disabled in ordinary test discovery
and rejects CI. The Java runner checks real paths and Git ancestry. Do not pass
real source content, names or profile information in command arguments.

```sh
export MODEL_COMPARISON_PRIVATE_INPUT="$APPROVED_PRIVATE_INPUT"
export MODEL_COMPARISON_PRIVATE_OUTPUT="$APPROVED_FRESH_OUTPUT"
./mvnw -o -B -Dtest=PrivateGoldReplayExecutionTest \
  -Dmodel.comparison.privateReplay=true test
```

The input is validated in full before either replay begins. Direct gold uses
verified reference offsets; decoder gold serializes only original quotes and
claims and uses the existing shared model-output decoder. No model transport is
called. Both run the same interpretation and Skills bridge on the same frozen
profile and text. `private-replay.json` (0600, create-only) contains the private
per-case results, exact input hash and reconciliation list. `aggregate.json`
(0600, create-only) contains aggregate counts only. Keep both files outside Git;
only approved aggregates may be published. Validation errors contain a bounded
case ordinal, allowlisted field and code. I/O failure has a fixed error code;
never reuse a partially written run directory. The private command's exit 0
means reports were written, and does not itself establish the gate.

At least 29/30 usable decisions are required independently for both paths.
`usableThresholdMet` records this numeric gate. `readyWithoutReconciliation`
is true only if the numeric gate passes and no discrepancies are recorded.
Every interpretation or visibility discrepancy, including disagreements with requirement-level annotations even when both paths agree, owner label
mismatches and UNCERTAIN cases, requires independent owner reconciliation.
Record any permitted reconciliation separately before paid inference; never
fit the mapper, labels or profile to produce expected results. P1/P8 software
preparation did not itself authorize actual private execution. The completed
experiment proceeded through the separate approved gates. Future use requires
its own authorization. This offline replay step has no provider or production
cost.
