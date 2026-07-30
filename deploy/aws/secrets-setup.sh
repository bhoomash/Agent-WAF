#!/usr/bin/env bash
# secrets-setup.sh
#
# Idempotently creates the AWS Secrets Manager secrets referenced by the
# ECS task definitions. Only PLACEHOLDER values are written here -- this
# script never contains or transmits real credentials. Replace the
# placeholder values via the AWS console or `aws secretsmanager put-secret-value`
# after creation, or export the corresponding *_VALUE environment variables
# before running this script to seed them at creation time.
#
# Usage:
#   AWS_REGION=us-east-1 ./deploy/aws/secrets-setup.sh
#
set -euo pipefail

AWS_REGION="${AWS_REGION:-us-east-1}"
SECRET_PREFIX="${SECRET_PREFIX:-agent-waf}"

# secret name => placeholder value (override by exporting the matching
# env var, e.g. DATABASE_URL_VALUE, before invoking this script)
declare -A SECRETS=(
  ["${SECRET_PREFIX}/DATABASE_URL"]="${DATABASE_URL_VALUE:-postgresql+asyncpg://REPLACE_ME:REPLACE_ME@REPLACE_ME:5432/agentwaf}"
  ["${SECRET_PREFIX}/JWT_SECRET_KEY"]="${JWT_SECRET_KEY_VALUE:-REPLACE_ME_WITH_A_STRONG_RANDOM_SECRET}"
  ["${SECRET_PREFIX}/OPENAI_API_KEY"]="${OPENAI_API_KEY_VALUE:-REPLACE_ME_WITH_OPENAI_API_KEY}"
  ["${SECRET_PREFIX}/REDIS_URL"]="${REDIS_URL_VALUE:-redis://REPLACE_ME:6379/0}"
)

echo "==> Using AWS region: ${AWS_REGION}"

for name in "${!SECRETS[@]}"; do
  value="${SECRETS[$name]}"

  if aws secretsmanager describe-secret --secret-id "${name}" --region "${AWS_REGION}" >/dev/null 2>&1; then
    echo "==> Secret '${name}' already exists, skipping creation"
  else
    echo "==> Creating secret '${name}' (placeholder value)"
    aws secretsmanager create-secret \
      --name "${name}" \
      --description "Agent WAF - ${name}" \
      --secret-string "${value}" \
      --region "${AWS_REGION}" \
      >/dev/null
  fi
done

echo "==> Secrets Manager setup complete."
echo "==> IMPORTANT: replace placeholder values with real secrets, e.g.:"
echo "    aws secretsmanager put-secret-value --secret-id ${SECRET_PREFIX}/DATABASE_URL --secret-string '<real-value>' --region ${AWS_REGION}"
