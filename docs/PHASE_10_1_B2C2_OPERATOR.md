# Phase 10.1-B2c-2: protected Telegram operator tooling

Status: local implementation only. This document contains no real bot ID, token, user ID, webhook secret or admission list. Merging this code does not configure AWS or activate transport.

## Invocation and trust boundary

Run the human-operated tool with a short-lived `job-agent` operator session. It reuses `infra/page/prepare_reader.py`'s `credential_session` and requires `PAGE_EXPECTED_ACCOUNT_ID` and the independently verified canonical `TELEGRAM_BOT_ID`. Database commands additionally require `PAGE_CLUSTER_ARN` and `PAGE_MIGRATOR_SECRET_ARN`. Registration and probes require `TELEGRAM_API_ID` and `TELEGRAM_WEBHOOK_URL` from the reviewed deployment outputs. These variables are identifiers, never secret values. The session, current AWS account and `us-east-1` region are checked before service mutations. Database commands also verify the exact available cluster, `job_agent` database, migrator role and successful V34–V37 migrations. Shutdown has no database dependency and remains usable if Aurora is unavailable.

Example commands, with placeholder identifiers supplied in the operator's private environment:

```text
python3 infra/telegram/telegram_operator.py create-token
python3 infra/telegram/telegram_operator.py create-secret
python3 infra/telegram/telegram_operator.py create-admission
python3 infra/telegram/telegram_operator.py update-admission
python3 infra/telegram/telegram_operator.py verify-admission
python3 infra/telegram/telegram_operator.py verify-bot
python3 infra/telegram/telegram_operator.py register
python3 infra/telegram/telegram_operator.py inspect
python3 infra/telegram/telegram_operator.py probe
python3 infra/telegram/telegram_operator.py shutdown
```

The token and private numeric user IDs are read through hidden terminal input. No secret value is accepted through argv, environment variables or files. The webhook secret is generated with `secrets.token_urlsafe(32)` and never printed. SSM parameters are Standard SecureString with the AWS-managed `aws/ssm` key. The fixed names are `/job-agent/telegram/bot-token`, `/job-agent/telegram/webhook-secret` and `/job-agent/telegram/admission`. Creation uses `Overwrite=False`; existing token/secret values are preserved. Only explicit admission update uses overwrite, with read-back. If a creation response is lost, the same in-memory value is compared with read-back. A restarted process does not regenerate and replace an existing value. Different or unverifiable values require separate owner-reviewed recovery or rotation.

## Admission and webhook order

Independently verify intended numeric Telegram IDs, configure admission first, then issue a link. The list is a deny-only nonempty JSON array of at most 16 distinct canonical positive decimal IDs. Ingress caches it for up to 60 seconds. Verification compares the configured list against active Telegram identities on active accounts, including expired-grant users, and expected users from unexpired ISSUED and still-confirmable CAPTURED links on active accounts, scoped to the configured bot. A missing expected ID fails; extra IDs are reported only as a count and require operator review. Neither admission nor link possession grants database access. Numeric IDs initially remain human claims; the independent confirmation code proves possession.

Before registration, `getMe` must confirm bot status, exact numeric ID and `JobAgtBot` username. The tool checks the reviewed HTTP API ID and endpoint through the current AWS account. Registration fixes `allowed_updates=["message"]`, `max_connections=2`, `drop_pending_updates=false` and the stored secret. Uncertain requests receive at most one identical retry, then `getWebhookInfo` verifies URL, allowed updates and connection count. Telegram does **not** return the stored webhook secret; read-back cannot prove that value. A protected wrong-secret probe expects 403, then a stored-secret unsupported-event probe expects an empty 200. Neither probe proves Telegram delivery. Inspection emits only sanitized state and counts. API requests use verified HTTPS to the fixed Telegram host, no redirects and bounded time/body sizes.

Shutdown calls `deleteWebhook(drop_pending_updates=false)` and checks that the registered URL is empty. It does not change Terraform, disable the queue mapping, purge queues or drop pending updates. Queued work can continue until a fresh reviewed Terraform apply sets `enable_telegram_transport=false`. B2c-1 documents the emergency mapping-disable drift boundary.

## Minimum operator permissions and next verification

The short-lived operator identity needs these minimum actions and scopes, with `<account>`, `<cluster>`, `<migrator-secret>` and `<api-id>` replaced only from reviewed deployment evidence:

| Actions | Resource scope |
| --- | --- |
| `sts:GetCallerIdentity` | `*` (no STS resource ARN for this action) |
| `ssm:GetParameter`, `ssm:PutParameter` | The three exact `arn:aws:ssm:us-east-1:<account>:parameter/job-agent/telegram/{bot-token,webhook-secret,admission}` ARNs, expanded as three individual ARNs |
| `rds:DescribeDBClusters`, `rds-data:ExecuteStatement` | `arn:aws:rds:us-east-1:<account>:cluster:<cluster>` |
| `secretsmanager:GetSecretValue` | Exact existing migrator secret ARN `arn:aws:secretsmanager:us-east-1:<account>:secret:<migrator-secret>` for Data API database checks |
| `apigateway:GET` | `arn:aws:apigateway:us-east-1::/apis/<api-id>` |

The AWS-managed `aws/ssm` key is used; effective KMS permissions for that existing key must be reviewed during release if the operator session cannot encrypt/decrypt through SSM. No worker role is granted these administrative SSM/API permissions. The tool does not manage IAM, and exact effective permissions require release review.

B2c-3 must verify the admission SELECTs against isolated PostgreSQL with V34–V37, review effective operator IAM and partial worker-role provisioning recovery, then assemble the release runbook. No real provisioning, getMe, webhook call, endpoint probe or AWS operation was performed in B2c-2. Offline fake clients establish program contracts, not actual database, AWS or Telegram behavior. Phase 9 remains open.
