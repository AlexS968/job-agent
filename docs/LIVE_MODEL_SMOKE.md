# Phase 10.3 | Live model transport and synthetic smoke

**Historical first smoke.** Its evidence is preserved. The legacy live execution
entry point is retired to prevent bypassing the persistent experiment budget.
See [final preparation and results](MODEL_COMPARISON_REPORT.md#9-synthetic-reproduction-and-privacy)
and the explicit `ExperimentPreparationExecutionTest` / `RealExperimentExecutionTest`
entry points for the current evaluation-only workflow.

Evaluation-only. The ordinary synthetic and private gold replay paths retain
mock/offline behavior. The live smoke is explicitly enabled, selects exactly
one existing case (`mandatory`, source `C++ required`) and contains no private
input loader or production integration.

## Provider compatibility and safety

Official references checked on 2026-12-20:

- [Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview)
- [Messages API](https://platform.claude.com/docs/en/api/messages/create),
  [API versioning](https://platform.claude.com/docs/en/api/versioning),
  [effort](https://platform.claude.com/docs/en/build-with-claude/effort),
  [pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- [Ollama chat](https://docs.ollama.com/api/chat), [list models](https://docs.ollama.com/api/tags),
  [show details](https://docs.ollama.com/api-reference/show-model-details),
  [running models](https://docs.ollama.com/api/ps).

The approved model is `claude-haiku-5-5`, invoked by POST to the fixed HTTPS
Messages endpoint with `anthropic-version: 2026-10-21`. The documented API
accepts top-level medium effort and disabled thinking. Standard-only service tier is requested explicitly. No temperature, seed,
cache control, tools or provider-specific JSON mode are supplied. Standard
prices through 100k prompt tokens are USD 0.10 per million input tokens and
USD 0.50 per million output tokens. Above 100k the respective rates are USD
0.50 and USD 2.50. The smoke bounds input to 8,192 tokens using the existing
conservative UTF-8 bytes plus overhead check, caps output at 4,096 tokens, and
reserves USD 0.014336 at the higher rates. The standard-rate ceiling for these
same bounds is USD 0.0028672. The approved smoke maximum is USD 0.05, and the
reservation counts toward the experiment budget. Estimate is computed from
provider-reported token counts at the applicable published rates; billing
actuals remain unavailable. A failed or uncertain request retains its reservation.

The Qwen request uses the installed local `qwen3:14b`, Q4_K_M, thinking off,
temperature 0, seed 7, requested context 16,384, 4,096 output tokens and no
streaming. Installed metadata must uniquely identify the expected quantisation,
full digest, Qwen3 architecture and sufficient native context, and report a
valid Ollama runtime version. The post-inference `/api/ps` check binds the
running digest and effective context when available. Model downloads and
replacements are not part of this tool.

Both HTTP clients use standard Java HTTPS/HTTP, fixed endpoints, no proxy,
redirect or application retry, a 10-second connect timeout, and a 120-second
whole inference deadline including response reads (metadata 10 seconds per
request). Body subscription bounds inference responses to 256,000 bytes and
metadata to 1 MB. Unknown status and malformed or incomplete responses cannot
establish success. A single-use transport instance and one-attempt budget
prevent retries. The only secret is retrieved through the current macOS user's
`job-agent-local` Keychain item at the time of the Anthropic request. The key is
never written to a file, command argument, environment variable or receipt.
No raw error responses, credentials or sensitive headers appear in logs.

## Historical execution boundary

The one-case smoke was an explicitly authorized preliminary experiment.
The legacy LiveModelSmokeExecutionTest entry point is now intentionally
retired and fails closed if explicitly enabled. Ordinary discovery skips it.
The later explicit preparation and real-experiment entry points enforce the
persistent reservation ledger and independent private-input gate.

The completed evaluation used the separately approved execution sequence. Any
future provider call requires a new owner authorization and budget clearance.
Use a fresh private output location outside Git; never print or persist the
provider credential in an experiment artifact.

The report records HTTP status, failure category, elapsed time, token counts,
estimated price, model pins and actual local metadata, prompt/schema/source
hashes, original Java decoder and Skills decision, and raw extraction/matching
metrics. For the mandatory case, success requires both complete validated
responses with the expected C++ mandatory claim and EXCLUDE. The ordinary
synthetic harness and private gold evidence remain separate. This smoke cannot
establish general model quality or the required long-input P6 behavior.

The completed experiment passed its separately authorized gold acceptance,
owner reconciliation, persistent budget, long-input, freeze and private-text
clearance gates. The historical smoke and preparation receipts remain separate.
No private dataset, profile or CV was opened by the one-case synthetic smoke.
No external infrastructure was provisioned for the evaluation.
