#!/usr/bin/env bash
# ecs-service-setup.sh
#
# Idempotent, safe-to-re-run script that provisions (or updates) the ECS
# infrastructure for Agent WAF:
#   - ECS cluster (Fargate)
#   - CloudWatch log groups
#   - Application Load Balancer + target groups + listeners/listener rules
#   - ECS task definitions (backend + frontend)
#   - ECS services (desired count 2 each) with ECS Exec enabled
#
# Required environment variables:
#   AWS_ACCOUNT_ID        - your AWS account id
#   VPC_ID                - VPC to deploy into
#   SUBNET_IDS             - comma-separated list of subnet ids (>=2, for ALB + tasks)
#   SECURITY_GROUP_ID      - security group id for the ECS tasks / ALB
#   ACM_CERT_ARN            - ACM certificate ARN for the HTTPS listener
#
# Optional environment variables:
#   AWS_REGION (default us-east-1)
#   ECR_BACKEND_IMAGE / ECR_FRONTEND_IMAGE - full image URIs (defaults to
#     "<account>.dkr.ecr.<region>.amazonaws.com/agent-waf-<svc>:latest")
#
# Usage:
#   AWS_ACCOUNT_ID=123456789012 \
#   VPC_ID=vpc-xxxx \
#   SUBNET_IDS=subnet-aaa,subnet-bbb \
#   SECURITY_GROUP_ID=sg-xxxx \
#   ACM_CERT_ARN=arn:aws:acm:us-east-1:123456789012:certificate/xxxx \
#   ./deploy/aws/ecs-service-setup.sh
#
set -euo pipefail

AWS_REGION="${AWS_REGION:-us-east-1}"
AWS_ACCOUNT_ID="${AWS_ACCOUNT_ID:?Set AWS_ACCOUNT_ID}"
VPC_ID="${VPC_ID:?Set VPC_ID}"
SUBNET_IDS="${SUBNET_IDS:?Set SUBNET_IDS (comma-separated)}"
SECURITY_GROUP_ID="${SECURITY_GROUP_ID:?Set SECURITY_GROUP_ID}"
ACM_CERT_ARN="${ACM_CERT_ARN:?Set ACM_CERT_ARN}"

CLUSTER_NAME="agent-waf-cluster"
BACKEND_SERVICE="agent-waf-backend-service"
FRONTEND_SERVICE="agent-waf-frontend-service"
ALB_NAME="agent-waf-alb"
BACKEND_TG_NAME="agent-waf-backend-tg"
FRONTEND_TG_NAME="agent-waf-frontend-tg"

ECR_BACKEND_IMAGE="${ECR_BACKEND_IMAGE:-${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/agent-waf-backend:latest}"
ECR_FRONTEND_IMAGE="${ECR_FRONTEND_IMAGE:-${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/agent-waf-frontend:latest}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

IFS=',' read -r -a SUBNET_ID_ARRAY <<< "${SUBNET_IDS}"

echo "==> Region: ${AWS_REGION}  Account: ${AWS_ACCOUNT_ID}  Cluster: ${CLUSTER_NAME}"

# ---------------------------------------------------------------------------
# 1. CloudWatch log groups
# ---------------------------------------------------------------------------
for lg in "/ecs/agent-waf-backend" "/ecs/agent-waf-frontend"; do
  echo "==> Ensuring log group ${lg}"
  aws logs create-log-group --log-group-name "${lg}" --region "${AWS_REGION}" >/dev/null 2>&1 \
    || echo "    log group ${lg} already exists"
done

# ---------------------------------------------------------------------------
# 2. ECS cluster
# ---------------------------------------------------------------------------
echo "==> Ensuring ECS cluster '${CLUSTER_NAME}' exists"
if ! aws ecs describe-clusters --clusters "${CLUSTER_NAME}" --region "${AWS_REGION}" \
      --query "clusters[?status=='ACTIVE']" --output text | grep -q "${CLUSTER_NAME}"; then
  aws ecs create-cluster \
    --cluster-name "${CLUSTER_NAME}" \
    --capacity-providers FARGATE FARGATE_SPOT \
    --default-capacity-provider-strategy capacityProvider=FARGATE,weight=1 \
    --region "${AWS_REGION}" >/dev/null
  echo "    created cluster"
else
  echo "    cluster already exists"
fi

# ---------------------------------------------------------------------------
# 3. Register task definitions (render placeholders, then register)
# ---------------------------------------------------------------------------
render_task_def() {
  local template="$1"
  sed -e "s#\${AWS_ACCOUNT_ID}#${AWS_ACCOUNT_ID}#g" \
      -e "s#\${AWS_REGION}#${AWS_REGION}#g" \
      -e "s#\${ECR_BACKEND_IMAGE}#${ECR_BACKEND_IMAGE}#g" \
      -e "s#\${ECR_FRONTEND_IMAGE}#${ECR_FRONTEND_IMAGE}#g" \
      "${template}"
}

echo "==> Registering backend task definition"
BACKEND_TASK_DEF_JSON="$(render_task_def "${SCRIPT_DIR}/ecs-task-definition-backend.json")"
BACKEND_TASK_DEF_ARN=$(aws ecs register-task-definition \
  --cli-input-json "${BACKEND_TASK_DEF_JSON}" \
  --region "${AWS_REGION}" \
  --query 'taskDefinition.taskDefinitionArn' --output text)
echo "    ${BACKEND_TASK_DEF_ARN}"

echo "==> Registering frontend task definition"
FRONTEND_TASK_DEF_JSON="$(render_task_def "${SCRIPT_DIR}/ecs-task-definition-frontend.json")"
FRONTEND_TASK_DEF_ARN=$(aws ecs register-task-definition \
  --cli-input-json "${FRONTEND_TASK_DEF_JSON}" \
  --region "${AWS_REGION}" \
  --query 'taskDefinition.taskDefinitionArn' --output text)
echo "    ${FRONTEND_TASK_DEF_ARN}"

# ---------------------------------------------------------------------------
# 4. Application Load Balancer
# ---------------------------------------------------------------------------
echo "==> Ensuring ALB '${ALB_NAME}' exists"
ALB_ARN=$(aws elbv2 describe-load-balancers --names "${ALB_NAME}" --region "${AWS_REGION}" \
  --query 'LoadBalancers[0].LoadBalancerArn' --output text 2>/dev/null || echo "None")

if [[ "${ALB_ARN}" == "None" || -z "${ALB_ARN}" ]]; then
  ALB_ARN=$(aws elbv2 create-load-balancer \
    --name "${ALB_NAME}" \
    --subnets "${SUBNET_ID_ARRAY[@]}" \
    --security-groups "${SECURITY_GROUP_ID}" \
    --scheme internet-facing \
    --type application \
    --region "${AWS_REGION}" \
    --query 'LoadBalancers[0].LoadBalancerArn' --output text)
  echo "    created ALB: ${ALB_ARN}"
else
  echo "    ALB already exists: ${ALB_ARN}"
fi

echo "==> Ensuring backend target group '${BACKEND_TG_NAME}' exists"
BACKEND_TG_ARN=$(aws elbv2 describe-target-groups --names "${BACKEND_TG_NAME}" --region "${AWS_REGION}" \
  --query 'TargetGroups[0].TargetGroupArn' --output text 2>/dev/null || echo "None")
if [[ "${BACKEND_TG_ARN}" == "None" || -z "${BACKEND_TG_ARN}" ]]; then
  BACKEND_TG_ARN=$(aws elbv2 create-target-group \
    --name "${BACKEND_TG_NAME}" \
    --protocol HTTP --port 8000 \
    --vpc-id "${VPC_ID}" \
    --target-type ip \
    --health-check-path "/api/v1/health" \
    --health-check-interval-seconds 30 \
    --health-check-timeout-seconds 5 \
    --healthy-threshold-count 2 \
    --unhealthy-threshold-count 3 \
    --region "${AWS_REGION}" \
    --query 'TargetGroups[0].TargetGroupArn' --output text)
  echo "    created backend target group: ${BACKEND_TG_ARN}"
else
  echo "    backend target group already exists: ${BACKEND_TG_ARN}"
fi

echo "==> Ensuring frontend target group '${FRONTEND_TG_NAME}' exists"
FRONTEND_TG_ARN=$(aws elbv2 describe-target-groups --names "${FRONTEND_TG_NAME}" --region "${AWS_REGION}" \
  --query 'TargetGroups[0].TargetGroupArn' --output text 2>/dev/null || echo "None")
if [[ "${FRONTEND_TG_ARN}" == "None" || -z "${FRONTEND_TG_ARN}" ]]; then
  FRONTEND_TG_ARN=$(aws elbv2 create-target-group \
    --name "${FRONTEND_TG_NAME}" \
    --protocol HTTP --port 80 \
    --vpc-id "${VPC_ID}" \
    --target-type ip \
    --health-check-path "/" \
    --health-check-interval-seconds 30 \
    --health-check-timeout-seconds 5 \
    --healthy-threshold-count 2 \
    --unhealthy-threshold-count 3 \
    --region "${AWS_REGION}" \
    --query 'TargetGroups[0].TargetGroupArn' --output text)
  echo "    created frontend target group: ${FRONTEND_TG_ARN}"
else
  echo "    frontend target group already exists: ${FRONTEND_TG_ARN}"
fi

echo "==> Ensuring HTTPS listener (443) on ALB, default action -> frontend"
HTTPS_LISTENER_ARN=$(aws elbv2 describe-listeners --load-balancer-arn "${ALB_ARN}" --region "${AWS_REGION}" \
  --query "Listeners[?Port==\`443\`].ListenerArn" --output text 2>/dev/null || echo "")
if [[ -z "${HTTPS_LISTENER_ARN}" ]]; then
  HTTPS_LISTENER_ARN=$(aws elbv2 create-listener \
    --load-balancer-arn "${ALB_ARN}" \
    --protocol HTTPS --port 443 \
    --certificates CertificateArn="${ACM_CERT_ARN}" \
    --ssl-policy ELBSecurityPolicy-TLS13-1-2-2021-06 \
    --default-actions Type=forward,TargetGroupArn="${FRONTEND_TG_ARN}" \
    --region "${AWS_REGION}" \
    --query 'Listeners[0].ListenerArn' --output text)
  echo "    created HTTPS listener: ${HTTPS_LISTENER_ARN}"
else
  echo "    HTTPS listener already exists: ${HTTPS_LISTENER_ARN}"
fi

echo "==> Ensuring HTTP (80) listener redirects to HTTPS"
HTTP_LISTENER_ARN=$(aws elbv2 describe-listeners --load-balancer-arn "${ALB_ARN}" --region "${AWS_REGION}" \
  --query "Listeners[?Port==\`80\`].ListenerArn" --output text 2>/dev/null || echo "")
if [[ -z "${HTTP_LISTENER_ARN}" ]]; then
  aws elbv2 create-listener \
    --load-balancer-arn "${ALB_ARN}" \
    --protocol HTTP --port 80 \
    --default-actions Type=redirect,RedirectConfig='{Protocol=HTTPS,Port=443,StatusCode=HTTP_301}' \
    --region "${AWS_REGION}" >/dev/null
  echo "    created HTTP -> HTTPS redirect listener"
else
  echo "    HTTP listener already exists"
fi

echo "==> Ensuring listener rules route /api/* and /ws/* to backend target group"
EXISTING_RULES=$(aws elbv2 describe-rules --listener-arn "${HTTPS_LISTENER_ARN}" --region "${AWS_REGION}" \
  --query 'Rules[].Priority' --output text 2>/dev/null || echo "")

if ! echo "${EXISTING_RULES}" | grep -qw "10"; then
  aws elbv2 create-rule \
    --listener-arn "${HTTPS_LISTENER_ARN}" \
    --priority 10 \
    --conditions Field=path-pattern,Values='/api/*' \
    --actions Type=forward,TargetGroupArn="${BACKEND_TG_ARN}" \
    --region "${AWS_REGION}" >/dev/null
  echo "    created rule: /api/* -> backend"
else
  echo "    rule for /api/* already exists"
fi

if ! echo "${EXISTING_RULES}" | grep -qw "20"; then
  aws elbv2 create-rule \
    --listener-arn "${HTTPS_LISTENER_ARN}" \
    --priority 20 \
    --conditions Field=path-pattern,Values='/ws/*' \
    --actions Type=forward,TargetGroupArn="${BACKEND_TG_ARN}" \
    --region "${AWS_REGION}" >/dev/null
  echo "    created rule: /ws/* -> backend"
else
  echo "    rule for /ws/* already exists"
fi

# ---------------------------------------------------------------------------
# 5. ECS services (desired count 2, ECS Exec enabled)
# ---------------------------------------------------------------------------
NETWORK_CONFIG="awsvpcConfiguration={subnets=[$(IFS=,; echo "${SUBNET_ID_ARRAY[*]}")],securityGroups=[${SECURITY_GROUP_ID}],assignPublicIp=ENABLED}"

echo "==> Ensuring backend ECS service '${BACKEND_SERVICE}'"
if aws ecs describe-services --cluster "${CLUSTER_NAME}" --services "${BACKEND_SERVICE}" --region "${AWS_REGION}" \
     --query "services[?status=='ACTIVE']" --output text 2>/dev/null | grep -q "${BACKEND_SERVICE}"; then
  aws ecs update-service \
    --cluster "${CLUSTER_NAME}" \
    --service "${BACKEND_SERVICE}" \
    --task-definition "${BACKEND_TASK_DEF_ARN}" \
    --desired-count 2 \
    --enable-execute-command \
    --region "${AWS_REGION}" >/dev/null
  echo "    updated existing backend service"
else
  aws ecs create-service \
    --cluster "${CLUSTER_NAME}" \
    --service-name "${BACKEND_SERVICE}" \
    --task-definition "${BACKEND_TASK_DEF_ARN}" \
    --desired-count 2 \
    --launch-type FARGATE \
    --platform-version LATEST \
    --network-configuration "${NETWORK_CONFIG}" \
    --load-balancers "targetGroupArn=${BACKEND_TG_ARN},containerName=agent-waf-backend,containerPort=8000" \
    --enable-execute-command \
    --health-check-grace-period-seconds 60 \
    --region "${AWS_REGION}" >/dev/null
  echo "    created backend service"
fi

echo "==> Ensuring frontend ECS service '${FRONTEND_SERVICE}'"
if aws ecs describe-services --cluster "${CLUSTER_NAME}" --services "${FRONTEND_SERVICE}" --region "${AWS_REGION}" \
     --query "services[?status=='ACTIVE']" --output text 2>/dev/null | grep -q "${FRONTEND_SERVICE}"; then
  aws ecs update-service \
    --cluster "${CLUSTER_NAME}" \
    --service "${FRONTEND_SERVICE}" \
    --task-definition "${FRONTEND_TASK_DEF_ARN}" \
    --desired-count 2 \
    --enable-execute-command \
    --region "${AWS_REGION}" >/dev/null
  echo "    updated existing frontend service"
else
  aws ecs create-service \
    --cluster "${CLUSTER_NAME}" \
    --service-name "${FRONTEND_SERVICE}" \
    --task-definition "${FRONTEND_TASK_DEF_ARN}" \
    --desired-count 2 \
    --launch-type FARGATE \
    --platform-version LATEST \
    --network-configuration "${NETWORK_CONFIG}" \
    --load-balancers "targetGroupArn=${FRONTEND_TG_ARN},containerName=agent-waf-frontend,containerPort=80" \
    --enable-execute-command \
    --health-check-grace-period-seconds 60 \
    --region "${AWS_REGION}" >/dev/null
  echo "    created frontend service"
fi

echo "==> ECS service setup complete."
echo "==> ALB DNS name:"
aws elbv2 describe-load-balancers --load-balancer-arns "${ALB_ARN}" --region "${AWS_REGION}" \
  --query 'LoadBalancers[0].DNSName' --output text
echo "==> Point your Route53 alias record at the DNS name above."
