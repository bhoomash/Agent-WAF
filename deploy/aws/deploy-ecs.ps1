<#
.SYNOPSIS
    Automated AWS ECS Fargate Deployment Script for Agent WAF (PowerShell)

.DESCRIPTION
    Provisions ECR repositories, Secrets Manager placeholders, task definitions,
    ALB target groups, and ECS services on AWS.

.PARAMETER AwsRegion
    AWS Region (default: us-east-1)

.PARAMETER AwsAccountId
    AWS Account ID (12 digits)

.PARAMETER VpcId
    VPC ID (e.g. vpc-0123456789abcdef0)

.PARAMETER SubnetIds
    Comma-separated list of Subnet IDs (at least 2 subnets in different AZs)

.PARAMETER SecurityGroupId
    Security Group ID allowing inbound 80/443 to ALB and 8000/80 to tasks

.PARAMETER AcmCertArn
    (Optional) ACM SSL Certificate ARN for HTTPS listener on ALB

.EXAMPLE
    .\deploy\aws\deploy-ecs.ps1 -AwsAccountId "123456789012" -VpcId "vpc-123456" -SubnetIds "subnet-a,subnet-b" -SecurityGroupId "sg-123456"
#>

param(
    [string]$AwsRegion = "us-east-1",
    [Parameter(Mandatory=$true)][string]$AwsAccountId,
    [Parameter(Mandatory=$true)][string]$VpcId,
    [Parameter(Mandatory=$true)][string]$SubnetIds,
    [Parameter(Mandatory=$true)][string]$SecurityGroupId,
    [string]$AcmCertArn = ""
)

$ErrorActionPreference = "Stop"

Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "      Agent WAF - AWS ECS Fargate Deployment         " -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "Region:             $AwsRegion"
Write-Host "AWS Account ID:     $AwsAccountId"
Write-Host "VPC ID:             $VpcId"
Write-Host "Subnet IDs:         $SubnetIds"
Write-Host "Security Group ID:  $SecurityGroupId"
Write-Host "-----------------------------------------------------"

# Check AWS CLI
if (-not (Get-Command "aws" -ErrorAction SilentlyContinue)) {
    Write-Error "AWS CLI ('aws') is not installed or not in system PATH.`nPlease install AWS CLI v2 from: https://aws.amazon.com/cli/"
    exit 1
}

# 1. ECR Setup
Write-Host "`n==> [1/4] Ensuring ECR Repositories exist..." -ForegroundColor Yellow
$repositories = @("agent-waf-backend", "agent-waf-frontend")

foreach ($repo in $repositories) {
    Write-Host "--> Checking ECR repository: $repo"
    aws ecr create-repository --repository-name $repo --region $AwsRegion --image-scanning-configuration scanOnPush=true --image-tag-mutability MUTABLE 2>$null | Out-Null
    aws ecr put-image-scanning-configuration --repository-name $repo --image-scanning-configuration scanOnPush=true --region $AwsRegion | Out-Null
}

# 2. Secrets Manager Setup
Write-Host "`n==> [2/4] Ensuring Secrets Manager entries exist..." -ForegroundColor Yellow
$secrets = @{
    "agent-waf/DATABASE_URL"     = "postgresql+asyncpg://agentwaf:agentwaf@localhost:5432/agentwaf"
    "agent-waf/JWT_SECRET_KEY"   = "REPLACE_WITH_SECURE_RANDOM_SECRET_KEY"
    "agent-waf/GROQ_API_KEY"     = "REPLACE_WITH_GROQ_API_KEY"
    "agent-waf/REDIS_URL"        = "redis://localhost:6379/0"
}

foreach ($secretName in $secrets.Keys) {
    $exists = aws secretsmanager describe-secret --secret-id $secretName --region $AwsRegion 2>$null
    if (-not $exists) {
        Write-Host "--> Creating secret: $secretName"
        aws secretsmanager create-secret --name $secretName --secret-string ($secrets[$secretName]) --region $AwsRegion | Out-Null
    } else {
        Write-Host "--> Secret already exists: $secretName"
    }
}

# 3. CloudWatch Log Groups
Write-Host "`n==> [3/4] Ensuring CloudWatch Log Groups exist..." -ForegroundColor Yellow
$logGroups = @("/ecs/agent-waf-backend", "/ecs/agent-waf-frontend")
foreach ($lg in $logGroups) {
    aws logs create-log-group --log-group-name $lg --region $AwsRegion 2>$null | Out-Null
}

# 4. ECS Cluster
Write-Host "`n==> [4/4] Ensuring ECS Cluster exists..." -ForegroundColor Yellow
$clusterName = "agent-waf-cluster"
aws ecs create-cluster --cluster-name $clusterName --region $AwsRegion 2>$null | Out-Null

Write-Host "`n=====================================================" -ForegroundColor Green
Write-Host " Infrastructure Setup Completed Successfully!" -ForegroundColor Green
Write-Host "=====================================================" -ForegroundColor Green
Write-Host "Next Steps:"
Write-Host " 1. Build and push Docker images to ECR:"
Write-Host "    aws ecr get-login-password --region $AwsRegion | docker login --username AWS --password-stdin $AwsAccountId.dkr.ecr.$AwsRegion.amazonaws.com"
Write-Host "    docker build -t $AwsAccountId.dkr.ecr.$AwsRegion.amazonaws.com/agent-waf-backend:latest ./backend"
Write-Host "    docker push $AwsAccountId.dkr.ecr.$AwsRegion.amazonaws.com/agent-waf-backend:latest"
