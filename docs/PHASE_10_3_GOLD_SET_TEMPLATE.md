# Phase 10.3: gold-set labelling template

Status: TEMPLATE ONLY. No real gold texts, owner inventory, private career facts,
provider responses, model comparison or gold acceptance are included in checkpoint A.
The executable synthetic corpus is `src/test/resources/requirements/synthetic-corpus-v1.json`.
It is not a substitute for the proposed approximately 20 labelled texts (at least
eight German) or for separately authorized cloud/local comparisons in C.

## Dataset manifest (complete privately before C)

- Dataset version and SHA-256 of exact selected texts/labels:
- Source provenance, revision/content digest, lawful acquisition and text handling:
- Private evidence location, authorized readers, retention and deletion:
- Label author/date; label changes and reasons:
- Exact selected cases, including whether retained historical descriptions occur:
- Language counts and missing/partial/negative/ambiguous-case denominators:
- Separately authorized provider/model, local model/options, attempts, USD cap and expiry:

Do not put real full texts, private inventories or provider responses in Git.
Use private references in the private manifest. Source IDs remain metadata, not
additional prompt fields; the accepted five-field public allowlist remains unchanged.
No reading/acquisition/model execution is authorized by filling in this template.

## Per-case labels

| Field | Label |
| --- | --- |
| Synthetic/public-safe case ID; EN/DE | |
| Exact private source reference/revision/digest and provenance | |
| Usable text, missing text or oversize refusal | |
| Expected observed groups; explicit AND/OR tree (depth <=2) | |
| Original term, kind, section quote and UTF-16 offsets | |
| Supporting quote and exact offsets | |
| Strength cue, negation and expected Java strength | |
| Constraint quote(s): minimum level, years, version, qualification | |
| Mapped minimum or explicit unmapped constraint | |
| Complete/partial/truncated; omitted-count unavailable where appropriate | |
| Synthetic inventory revision and owner-confirmed evidence needed | |
| Expected COVERED/GAP/NOT_ASSESSED/RELATED_ONLY per observed group | |
| Display-only group(s), strength partition and unknown additional requirements | |
| Label uncertainty/reviewer disagreement | |

## Evaluation record

Keep three denominators separate: raw extraction fidelity (including missing/extra
claims and alternatives); Java lexical interpretation; final matching against the
labelled synthetic/authorized inventory. Record rejected, incomplete and omitted
outputs so omission cannot improve apparent precision. Unknown strength is a
partition, not a fifth outcome. Never claim market demand, hiring probability,
cloud-model quality or statistical guarantees from this small corpus.
