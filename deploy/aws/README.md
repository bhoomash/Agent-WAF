# Agent WAF - AWS Deployment Guide

This directory contains the scripts and IaC-lite (plain AWS CLI + JSON
templates) needed to deploy Agent WAF (FastAPI backend + React/nginx
frontend) to AWS ECS Fargate behind an Application Load Balancer.

No Terraform/CDK is required — everything here runs with just the AWS CLI
and bash. All scripts are idempotent (safe to re-run) and region-parameterized
via the `AWS_REGION` environment variable (default `us-east-1`). No script
contains real credentials, secrets, or account IDs — everything is a
placeholder or environment variable that you supply.

## Prerequisites

- AWS CLI v2 installed and configured (`aws configure` or SSO) with an
  identity that has sufficient privileges to create the resources below
  (ECR, ECS, IAM roles for tasks, ELBv2, Secrets Manager, CloudWatch, Logs).
- An existing VPC with at least two subnets (public subnets are simplest
  for this setup, since `assignPublicIp=ENABLED` is used) and a security
  group allowing inbound 80/443 to the ALB and 8000/80 from the ALB's
  security group to the tasks.
- A Route 53 hosted zone for the domain you intend to serve the app on.
- An ACM certificate (in the same region as the ALB) covering that domain,
  already issued/validated. Its ARN is passed as `ACM_CERT_ARN`.
- Two IAM roles for ECS tasks (referenced as placeholders in the task
  definition JSON files):
  - `agent-waf-ecs-execution-role` — standard ECS task execution role
    (`AmazonECSTaskExecutionRolePolicy` + `secretsmanager:GetSecretValue`
    on the `agent-waf/*` secrets).
  - `agent-waf-backend-task-role` / `agent-waf-frontend-task-role` — the
    application-facing task role(s); grant only what the app itself needs
    at runtime (e.g. none, if the backend talks to RDS/ElastiCache only via
    connection strings from Secrets Manager).
- Docker images for `backend` and `frontend` built and ready to push (this
  happens automatically via `.github/workflows/deploy.yml`, or manually).

## Order of operations

1. **`ecr-setup.sh`** — creates the `agent-waf-backend` and
   `agent-waf-frontend` ECR repositories, enables scan-on-push, and applies
   a lifecycle policy that keeps only the last 10 images.

   ```bash
   AWS_REGION=us-east-1 ./deploy/aws/ecr-setup.sh
   ```

2. **`secrets-setup.sh`** — creates the Secrets Manager entries
   (`agent-waf/DATABASE_URL`, `agent-waf/JWT_SECRET_KEY`,
   `agent-waf/OPENAI_API_KEY`, `agent-waf/REDIS_URL`) with placeholder
   values. Replace the placeholders with real values immediately after
   (via console or `aws secretsmanager put-secret-value`) — never commit
   real secrets to this repo.

   ```bash
   AWS_REGION=us-east-1 ./deploy/aws/secrets-setup.sh
   ```

3. **Push images to ECR** — either let the `deploy.yml` GitHub Actions
   workflow do this on every push to `main` (recommended — see below), or
   push manually:

   ```bash
   aws ecr get-login-password --region us-east-1 | \
     docker login --username AWS --password-stdin "${AWS_ACCOUNT_ID}.dkr.ecr.us-east-1.amazonaws.com"

   docker build -t "${AWS_ACCOUNT_ID}.dkr.ecr.us-east-1.amazonaws.com/agent-waf-backend:latest" ./backend
   docker push "${AWS_ACCOUNT_ID}.dkr.ecr.us-east-1.amazonaws.com/agent-waf-backend:latest"

   docker build -t "${AWS_ACCOUNT_ID}.dkr.ecr.us-east-1.amazonaws.com/agent-waf-frontend:latest" ./frontend
   docker push "${AWS_ACCOUNT_ID}.dkr.ecr.us-east-1.amazonaws.com/agent-waf-frontend:latest"
   ```

4. **`ecs-service-setup.sh`** — creates the ECS cluster, CloudWatch log
   groups, ALB + target groups + HTTPS/HTTP listeners with path-based
   routing (`/api/*` and `/ws/*` → backend target group on port 8000,
   everything else → frontend target group on port 80), registers both
   task definitions, and creates/updates both ECS services (desired count
   2 each, ECS Exec enabled for `aws ecs execute-command` debugging).

   ```bash
   AWS_REGION=us-east-1 \
   AWS_ACCOUNT_ID=123456789012 \
   VPC_ID=vpc-xxxxxxxx \
   SUBNET_IDS=subnet-aaaaaaa,subnet-bbbbbbb \
   SECURITY_GROUP_ID=sg-xxxxxxxx \
   ACM_CERT_ARN=arn:aws:acm:us-east-1:123456789012:certificate/xxxxxxxx-xxxx \
   ./deploy/aws/ecs-service-setup.sh
   ```

   The script prints the ALB's DNS name at the end.

5. **Point Route 53 at the ALB** — create (or update) an `A`/`AAAA` alias
   record for your domain targeting the ALB DNS name printed above:

   ```bash
   # Example — adjust hosted zone id, record name, and ALB hosted zone id
   aws route53 change-resource-record-sets \
     --hosted-zone-id "${HOSTED_ZONE_ID}" \
     --change-batch '{
       "Changes": [{
         "Action": "UPSERT",
         "ResourceRecordSet": {
           "Name": "app.example.com",
           "Type": "A",
           "AliasTarget": {
             "HostedZoneId": "'"${ALB_HOSTED_ZONE_ID}"'",
             "DNSName": "'"${ALB_DNS_NAME}"'",
             "EvaluateTargetHealth": true
           }
         }
       }]
     }'
   ```

6. **`cloudwatch-dashboard.json`** — deploy the operational dashboard
   (ECS CPU/Memory per service, ALB target response time, ALB 5xx count,
   running task count). The template uses `${AWS_REGION}` and
   `${ALB_NAME_SUFFIX}` placeholders (the ALB's `app/<name>/<id>` suffix,
   visible in the ALB's ARN) — substitute them before calling
   `put-dashboard`, since that API does not do variable expansion itself:

   ```bash
   ALB_NAME_SUFFIX=$(aws elbv2 describe-load-balancers --names agent-waf-alb \
     --region us-east-1 --query 'LoadBalancers[0].LoadBalancerArn' --output text \
     | sed -E 's#.*(app/.*)#\1#')

   sed -e "s#\${AWS_REGION}#us-east-1#g" \
       -e "s#\${ALB_NAME_SUFFIX}#${ALB_NAME_SUFFIX}#g" \
       deploy/aws/cloudwatch-dashboard.json > /tmp/dashboard-rendered.json

   aws cloudwatch put-dashboard \
     --dashboard-name agent-waf-production \
     --dashboard-body file:///tmp/dashboard-rendered.json \
     --region us-east-1
   ```

## Continuous deployment (GitHub Actions)

- `.github/workflows/ci.yml` — runs on every push/PR to `main`: backend
  lint (`ruff`) + tests (`pytest` with real Postgres/Redis service
  containers), frontend lint + build, and a Docker build verification
  for both images (no push).
- `.github/workflows/deploy.yml` — runs on push to `main` (or manually via
  `workflow_dispatch`): builds and pushes both images to ECR (tagged with
  the git SHA and `latest`), then forces a new ECS deployment for both
  services and waits for them to stabilize via
  `aws ecs wait services-stable`.

### OIDC role for GitHub Actions (no long-lived AWS keys)

`deploy.yml` uses `aws-actions/configure-aws-credentials@v4` with
`role-to-assume: ${{ secrets.AWS_DEPLOY_ROLE_ARN }}` — i.e. GitHub's OIDC
provider assumes an IAM role scoped to only what the deploy job needs.
Create an IAM OIDC identity provider for `token.actions.githubusercontent.com`
(if you don't already have one) and a role trusting it, restricted to this
repository, then attach a least-privilege policy such as:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ECRAuthAndPush",
      "Effect": "Allow",
      "Action": [
        "ecr:GetAuthorizationToken",
        "ecr:BatchCheckLayerAvailability",
        "ecr:GetDownloadUrlForLayer",
        "ecr:BatchGetImage",
        "ecr:PutImage",
        "ecr:InitiateLayerUpload",
        "ecr:UploadLayerPart",
        "ecr:CompleteLayerUpload",
        "ecr:DescribeRepositories"
      ],
      "Resource": "*"
    },
    {
      "Sid": "ECSDeploy",
      "Effect": "Allow",
      "Action": [
        "ecs:UpdateService",
        "ecs:DescribeServices",
        "ecs:DescribeTaskDefinition",
        "ecs:RegisterTaskDefinition"
      ],
      "Resource": "*"
    },
    {
      "Sid": "PassTaskRoles",
      "Effect": "Allow",
      "Action": "iam:PassRole",
      "Resource": [
        "arn:aws:iam::*:role/agent-waf-ecs-execution-role",
        "arn:aws:iam::*:role/agent-waf-backend-task-role",
        "arn:aws:iam::*:role/agent-waf-frontend-task-role"
      ]
    }
  ]
}
```

Notes:
- `ecr:GetAuthorizationToken` and `ecr:DescribeRepositories` require
  `Resource: "*"` (ECR API constraint); the write actions can be further
  scoped to the two specific repository ARNs
  (`arn:aws:ecr:<region>:<account>:repository/agent-waf-backend` /
  `.../agent-waf-frontend`) if you want tighter scoping than shown above.
- `iam:PassRole` is restricted to exactly the task execution/task roles
  used by the ECS services — never grant it against `*`.
- Set the repo secret `AWS_DEPLOY_ROLE_ARN` to the resulting role's ARN,
  and optionally a repo/environment variable `AWS_REGION` if it differs
  from the `us-east-1` default baked into the workflow.

## Files in this directory

| File | Purpose |
|---|---|
| `ecr-setup.sh` | Create ECR repos, enable scan-on-push, apply lifecycle policy (keep last 10 images) |
| `secrets-setup.sh` | Create Secrets Manager placeholders for DATABASE_URL, JWT_SECRET_KEY, OPENAI_API_KEY, REDIS_URL |
| `ecs-task-definition-backend.json` | Fargate task def template for the backend (port 8000, 512 CPU / 1024 MB, health check, awslogs) |
| `ecs-task-definition-frontend.json` | Fargate task def template for the frontend (port 80, 256 CPU / 512 MB, health check, awslogs) |
| `ecs-service-setup.sh` | Create cluster, ALB, target groups, listener rules, task defs, and services (desired count 2, ECS Exec on) |
| `cloudwatch-dashboard.json` | Dashboard definition: ECS CPU/Memory, ALB latency, ALB 5xx, running task count |
| `README.md` | This guide |

## Updating a running deployment

Re-running `ecs-service-setup.sh` after pushing new images (or re-run just
the deploy GitHub Actions workflow) will register a new task definition
revision and force a new rolling deployment — the script and the workflow
are both safe to run repeatedly.
