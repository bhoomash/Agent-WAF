#!/usr/bin/env bash
# ecr-setup.sh
#
# Idempotently creates the ECR repositories used by the Agent WAF platform,
# enables image scanning on push, and applies a lifecycle policy that keeps
# only the most recent 10 images per repository.
#
# Usage:
#   AWS_REGION=us-east-1 ./deploy/aws/ecr-setup.sh
#
set -euo pipefail

AWS_REGION="${AWS_REGION:-us-east-1}"
REPOSITORIES=("agent-waf-backend" "agent-waf-frontend")

LIFECYCLE_POLICY='{
  "rules": [
    {
      "rulePriority": 1,
      "description": "Keep only the last 10 images",
      "selection": {
        "tagStatus": "any",
        "countType": "imageCountMoreThan",
        "countNumber": 10
      },
      "action": {
        "type": "expire"
      }
    }
  ]
}'

echo "==> Using AWS region: ${AWS_REGION}"

for repo in "${REPOSITORIES[@]}"; do
  echo "==> Ensuring ECR repository '${repo}' exists"
  aws ecr create-repository \
    --repository-name "${repo}" \
    --region "${AWS_REGION}" \
    --image-scanning-configuration scanOnPush=true \
    --image-tag-mutability MUTABLE \
    >/dev/null 2>&1 || echo "    repository '${repo}' already exists, skipping creation"

  echo "==> Ensuring image scan-on-push is enabled for '${repo}'"
  aws ecr put-image-scanning-configuration \
    --repository-name "${repo}" \
    --image-scanning-configuration scanOnPush=true \
    --region "${AWS_REGION}" \
    >/dev/null

  echo "==> Applying lifecycle policy (keep last 10 images) to '${repo}'"
  aws ecr put-lifecycle-policy \
    --repository-name "${repo}" \
    --lifecycle-policy-text "${LIFECYCLE_POLICY}" \
    --region "${AWS_REGION}" \
    >/dev/null

  echo "==> Done: ${repo}"
done

echo "==> ECR setup complete."
