# Phase 10.1-B2c coordinated release and acceptance runbook

Status: preparation only. No production migration, role/secret provisioning, Terraform operation, bot call or activation was performed by B2c-3. Phase 9 remains open. B2c-1/2 code checkpoints do not authorize a connection-only pilot. Use placeholders from independently reviewed private deployment evidence, never actual credentials or Telegram user IDs in this repository.

## 1. Freeze and verify the release target

1. Select the reviewed Git revision and record its full commit, immutable container image digest and CI/security evidence. Build/push the release image only with separate authorization. Confirm the image contains all pending migrations through V37 and the reviewed B2b runtime. A local image ID is not a published registry digest.
2. Verify the intended AWS account, `us-east-1`, exact Aurora cluster ARN/database `job_agent`, migrator/admin credential ARNs, existing HTTP API/stage, Terraform state and current deployment flags. Read the production Flyway history and compare it with the release revision before mutation. Stop on any mismatch. Review the current owner account, browser grants and feedback continuity; do not rebuild or overwrite them.
3. Confirm the owner-created `@JobAgtBot` through an independent human source. The token and numeric bot ID are not supplied to this development task. Never paste the token, webhook secret, admission IDs, confirmation code or worker password into argv, logs, chat, plan output or repository files.

## 2. Prepare database, identity and protected configuration

4. Perform one separately approved coordinated image release and apply pending migrations through V37 with the established migrator path. Confirm Flyway success and existing browser/owner access. Apply no historical migration again.
5. Verify the owner bootstrap/account grants and exact namespace through the established protected tools. Prepare the dedicated `job_agent_telegram_worker` role and `job-agent-p10-telegram-worker` credential using `prepare`, or explicit `recover` only after inspecting a safe partial state. The tool refuses inherited PUBLIC access, extra effective rights, unexpected role attributes/memberships, uncertain secret state and pending deletion. It restores only reviewed grants and changes the password only while the secret is confirmed absent. If the secret exists after an uncertain creation result, supply its exact ARN for `verify`; do not rotate or overwrite it automatically. Record the role/secret ARN for Terraform without recording the secret value.
6. Through the protected B2c-2 tool, create the fixed SSM Standard SecureString token and webhook secret without overwrite. Verify `getMe` shows `is_bot=true`, the independently verified canonical numeric bot ID and username `JobAgtBot`. Pin that numeric ID in private reviewed configuration. An existing mismatched value stops; rotation/deletion needs a separate owner decision.
7. Independently obtain and verify intended numeric owner/tester user IDs. Create or explicitly update the nonempty admission list **before sending any link**, and run read-only admission verification. Include active connected users even with expired grants and still-valid expected pending users. Missing IDs fail; extra IDs are a warning for manual review. Ingress may retain its previous list for up to 60 seconds. Admission is deny-only; PostgreSQL remains the authority for access and revocation. The independent confirmation code proves possession of a claimed user identity.

## 3. Review infrastructure and activate transport

8. With separate authorization, run provider initialization/validation and a fresh Terraform plan against the reviewed account/state. Both flags default `false`. The proposed single coordinated apply sets `enable_telegram_resources=true` and `enable_telegram_transport=true` only after the prerequisites above. Review the bot ID and dedicated worker secret ARN; ensure no secret values appear in state, plan or outputs. Confirm archive contents, exact IAM scopes, FIFO source/DLQ parameters, disabled-to-enabled mapping transition, route/invoke permission, log retention and three alarms. The existing API stage must change only by the conditional Telegram route throttle: default website rate 2/burst 10 stays intact; Telegram route rate 2/burst 5. A saved plan becomes stale if state/configuration changes. No apply is authorized by this document or development task. If evidence requires two applies, obtain a revised owner decision before executing either.
9. After a separately approved apply, verify the prospective webhook URL, exact API ID and active route. Run protected probes before registration: wrong secret returns 403; stored secret with a valid unsupported event returns an empty 200 and creates no queued command. Probes verify endpoint authentication, not Telegram's stored webhook secret or end-to-end delivery.
10. Register the webhook last through the protected tool with `allowed_updates=["message"]`, `max_connections=2`, `drop_pending_updates=false` and the stored secret. Read back URL, update types and connection count. **Matching `getWebhookInfo` after both uncertain `setWebhook` attempts does not prove that the secret was registered**: Telegram does not return it. If needed, repeat identical registration through the protected tool. Do not mark activation accepted until an actual Telegram update passes ingress and produces the expected result.

## 4. Controlled acceptance observations

Record exact UTC timestamps, request/update identities only in protected evidence, observed outcomes and the final published image/plan identity. Do not copy secret-bearing payloads into reports.

| Check | Expected observation and failure handling |
| --- | --- |
| Owner link | Admission configured first; link capture only from the expected private user/chat, independent confirmation succeeds, then `/status` reports active. A link alone grants no access. |
| Temporary tester | Separate account/namespace, current grants and profile isolation. Expiry or revocation removes authorization without changing owner browser access or historical feedback. |
| Duplicate update | One committed receipt/capture and no repeated code or ordinary reply. Investigate receipt state before any manual retry. |
| Lost or uncertain code | Never resend blindly. Cancel the link and issue a new one; a confirmed receipt cannot reveal the code. |
| Cold Aurora resume | Measure actual elapsed time and SQS receive count against the 30-second deferral and `maxReceiveCount=6`. These are unmeasured now; repeated cold resumes may reach the DLQ. |
| DLQ/redrive | Inspect retained receipt and immutable message date before redrive. FIFO enqueue time resets on movement, but database deduplication and age limits remain. Redrive cannot recover a lost code. |
| No code within two minutes | Inspect constant diagnostics, queue/receipt/link state and delivery uncertainty. If code delivery is lost or uncertain, cancel and reissue; do not rotate or replay the code. |
| Alarms | Inspect three console-only alarms during acceptance and daily during beta: DLQ visible, source age and API-stage 5xx. API 5xx includes website routes; source age and Lambda Errors do not cover every handled worker failure. No SNS notification exists. |

The B2b ingress and worker must be observed with a real incoming update before claiming activation. Record provider responses and exact failure points privately without raw bodies, headers, IDs, secrets, tokens or codes in public artifacts. Test account use and Telegram messages require their own owner-controlled acceptance authorization.

## 5. Stop, recover and retain evidence

First call `deleteWebhook(drop_pending_updates=false)` through the protected tool to stop new delivery. Queued work may continue. Durable shutdown requires a fresh reviewed Terraform plan/apply setting `enable_telegram_transport=false`: this removes the route/invoke permission and disables the mapping while retaining queues, logs, alarms, parameters, identities, feedback and receipts. Emergency manual mapping disable creates drift; reconcile it before a later apply. `enable_telegram_resources=false` destroys infrastructure and retained queue/log data and is **not** routine shutdown.

Keep the browser path available during recovery. Investigate DLQ and receipt state without replaying code-bearing messages. Receipt rows currently have indefinite retention; erasure/cleanup remains a future reviewed policy, not a B2c task. Do not claim a fixed Aurora or Telegram spending cap from throttles or alarms. These are console-only signals and best-effort rate limits. Historical unresolved bugs and Phase 9 closure remain separate decisions.
