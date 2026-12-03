# Phase 10.1-B2c-1: gated Telegram infrastructure

This increment defines infrastructure and offline contracts only. It does not create AWS resources until a separately reviewed apply. Both `enable_telegram_resources` and `enable_telegram_transport` default to `false`.

## Lifecycle

| Resources | Transport | Result |
| --- | --- | --- |
| false | false | No Telegram resources |
| true | false | Archives, functions, roles, queues, integration, disabled queue mapping, logs and alarms; no webhook route or invoke permission |
| true | true | Route, exact invoke permission, route throttle and enabled queue mapping added |

Transport requires resources; resources require the existing vacancy page and Data API. Routine shutdown first calls `deleteWebhook(drop_pending_updates=false)` through the future protected operator process, then sets transport to `false` in a fresh reviewed Terraform plan/apply. Telegram delivery stops first, while queued messages may still be processed until the mapping is disabled. A manual emergency mapping disable creates drift that must be reconciled before another apply. Turning resources off is a destructive teardown, not routine shutdown; retained queue contents and logs would be lost. Queue contents are sensitive even though raw link tokens are excluded. Existing database identities and feedback are not part of this Terraform teardown.

The bot ID must be the independently verified canonical positive decimal Telegram bot ID. The worker credential ARN must be a Secrets Manager ARN in `us-east-1` for the current AWS account. Terraform does not read or create the three operator-owned SSM SecureString values: `/job-agent/telegram/bot-token`, `/job-agent/telegram/webhook-secret`, and `/job-agent/telegram/admission`. Their names and derived ARNs, plus the prospective webhook URL, queue URLs/ARNs, function names, mapping ID and flag states, are metadata outputs. The URL can exist while its route is inactive and no webhook is registered.

## Boundaries

The ingress archive contains only `telegram_ingress.py` and the canonical `telegram_shared.py`; the worker archive contains `telegram_worker.py`, that same shared source, `telegram_http.py` and `telegram_messages.py`. Both use Python 3.12 and runtime-provided boto3/botocore. The source hash is based on archive bytes. No VPC/NAT or reserved concurrency is added. Runtime code pins the Telegram host; IAM itself cannot restrict arbitrary outbound HTTPS.

Ingress IAM allows only exact webhook-secret/admission `ssm:GetParameters`, source-queue `sqs:SendMessage` and its log group writes. Worker IAM allows only exact bot-token `ssm:GetParameter`, dedicated credential `secretsmanager:GetSecretValue`, exact cluster `rds-data:ExecuteStatement`, source-queue receive/delete/attributes/visibility and its log group writes. No runtime role has DLQ redrive, administrative SQL or other page credentials. SSM parameters use AWS-managed `aws/ssm` and queues use SSE-SQS; parameter isolation is an IAM boundary, not a separate customer-key boundary. Human DLQ inspection/redrive access remains an operator setup matter.

The existing HTTP API and default stage throttle (rate 2, burst 10) remain. An active webhook route has no API authorizer because B2b verifies its secret, and gets a route throttle of rate 2, burst 5. Route/account throttling is best effort, not a hard spending ceiling or full isolation from API-wide pressure. The API 5xx alarm covers the whole existing stage, including website failures.

The FIFO source retains messages for four days, uses a 360-second visibility timeout and sends a message to the FIFO DLQ after six receives. The DLQ retains messages for 14 days. Both use SSE-SQS and TLS-deny policies. The one-message mapping has maximum concurrency two and partial-batch reporting. FIFO redrive does not relax B2b message-date or database deduplication rules.

Three console-only alarms cover visible DLQ messages, source age over ten minutes for two 60-second periods, and API-stage 5xx during a five-minute period. They have no SNS/actions. Source age does not detect every worker failure; handled partial-batch failures need not increment Lambda Errors. A person must inspect alarms during use and daily during beta, interpreting expected pauses and retained backlog alongside activation state. These alarms remain within the existing estimated allowance; no measured or hard cost guarantee is claimed.

## Release and recovery

B2c-2 supplies protected SSM/admission/webhook tooling. B2c-3 supplies worker-role partial-provisioning recovery and the final runbook. There is no deployment between these checkpoints. A coordinated release must prepare migrations, protected parameters, dedicated worker credential/grants and verified bot identity before a reviewed Terraform apply. One coordinated apply with provision and transport enabled, followed by webhook registration last, is the proposal; any need for two applies requires a revised owner decision. No early connection-only pilot is authorized. Cards/design acceptance follows C and final integration follows D. Phase 9 remains open.

Offline tests inspect configuration and import declared sources in an isolated Python interpreter. They do not build ZIPs, download providers, validate AWS provider schemas, check effective IAM, or prove a Terraform plan/apply. Those require separately approved release checks. No cloud calls or secret reads are part of B2c-1.
