#!/usr/bin/env bash
# Approved focused pass: existing local Python dependencies + isolated DynamoDB Local.
set -euo pipefail
cd "$(dirname "$0")/../../.."
python_bin="${SESSION_TEST_PYTHON:-python3.12}"
container=""
cleanup() { if [[ -n "$container" ]]; then docker stop "$container" >/dev/null; fi; }
trap cleanup EXIT
container=$(docker run --rm -d -p 127.0.0.1::8000 amazon/dynamodb-local:latest -jar DynamoDBLocal.jar -inMemory -sharedDb)
port=$(docker port "$container" 8000/tcp)
export SESSION_DYNAMODB_ENDPOINT="http://$port"
"$python_bin" - <<'PY'
import boto3
from botocore.config import Config
import os
import time
client=boto3.client('dynamodb', endpoint_url=os.environ['SESSION_DYNAMODB_ENDPOINT'], region_name='us-east-1',
                    aws_access_key_id='synthetic',aws_secret_access_key='synthetic',
                    config=Config(connect_timeout=1,read_timeout=1,retries={'total_max_attempts':1}))
for attempt in range(20):
    try:
        client.list_tables()
        break
    except Exception:
        if attempt == 19: raise SystemExit('DynamoDB Local did not become ready')
        time.sleep(1)
PY
"$python_bin" -m unittest infra.page.test_sessions infra.page.test_session_dynamodb infra.page.test_handler
