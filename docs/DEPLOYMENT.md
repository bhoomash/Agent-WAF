# Deployment Guide

Agent WAF ships two deployment paths: a single-command Docker Compose stack for local/dev use, and an
AWS ECS Fargate deployment (behind an ALB, images in ECR, config in Secrets Manager, dashboards in
CloudWatch) driven by GitHub Actions for production.

## 1. Local deployment (Docker Compose)

### Prerequisites

- Docker Engine + Docker Compose plugin
- A copy of `.env.example` at the repo root (copy it to `.env` before starting)

### Steps

```bash
cp .env.example .env
# edit .env if you need non-default ports, a real GROQ_API_KEY, etc.
docker compose up -d --build
```

This builds and starts the full stack: PostgreSQL, Redis, the FastAPI backend (`backend/Dockerfile`,
multi-stage build, served by Gunicorn + Uvicorn workers), and the frontend (`frontend/Dockerfile`,
multi-stage build — Vite build artifacts served by Nginx using `docker/nginx/frontend.conf`).

Once containers report healthy:

| Service | URL |
|---|---|
| Frontend (Nginx gateway) | http://localhost |
| Frontend (Vite dev server, if run outside Docker via `npm run dev`) | http://localhost:5173 |
| Backend Swagger UI | http://localhost:8000/docs |
| Backend ReDoc | http://localhost:8000/redoc |
| Backend health check | http://localhost:8000/api/v1/health |

Apply database migrations (if not run automatically by an entrypoint):

```bash
docker compose exec backend alembic upgrade head
```

Tear down:

```bash
docker compose down          # stop and remove containers
docker compose down -v       # also remove the Postgres/Redis volumes
```

### Rebuilding after code changes

```bash
docker compose up -d --build backend    # rebuild only the backend image
docker compose up -d --build frontend   # rebuild only the frontend image
```

### Container health checks

Both Dockerfiles bake in a `HEALTHCHECK`:

- Backend: `curl -fsS http://127.0.0.1:8000/api/v1/health` every 30s.
- Frontend: `curl -fsS http://127.0.0.1:80/` every 30s.

`docker compose ps` shows `healthy`/`unhealthy` status once the start-period has elapsed.

## 2. AWS deployment (ECS Fargate)

Production runs on ECS Fargate behind an Application Load Balancer, with images in ECR, secrets in AWS
Secrets Manager, and dashboards/alerting in CloudWatch. The one-time infrastructure setup is done with
the scripts under `deploy/aws/`; ongoing image builds/deploys are automated by
`.github/workflows/deploy.yml`.

### One-time infrastructure setup, in order

1. **`deploy/aws/ecr-setup.sh`** — creates the ECR repositories (`agent-waf-backend`,
   `agent-waf-frontend`) that hold container images, with lifecycle policies to expire untagged/old
   images.
2. **`deploy/aws/secrets-setup.sh`** — provisions AWS Secrets Manager entries for
   `DATABASE_URL`/`DATABASE_URL_SYNC`, `REDIS_URL`, `JWT_SECRET_KEY`, and `GROQ_API_KEY`, and wires the
   IAM execution role's permissions to read them at task-start time (never bake secrets into the image
   or task definition as plaintext environment variables).
3. **CI pushes images** — `.github/workflows/deploy.yml` (triggered on push to `main` or manually via
   `workflow_dispatch`) authenticates to AWS via OIDC (`aws-actions/configure-aws-credentials` with
   `role-to-assume: ${{ secrets.AWS_DEPLOY_ROLE_ARN }}`), logs into ECR, and builds/pushes both the
   backend image (`./backend`, `backend/Dockerfile`) and the frontend image (`./frontend`,
   `frontend/Dockerfile`), tagged with both `:latest` and `:${{ github.sha }}` for traceable rollbacks.
4. **`deploy/aws/ecs-service-setup.sh`** — creates the ECS cluster (`agent-waf-cluster`), task
   definitions referencing the pushed ECR images and the Secrets Manager ARNs from step 2, the two
   Fargate services (`agent-waf-backend-service`, `agent-waf-frontend-service`), and the ALB target
   groups/listener rules that route `/api/*` (and `/ws/*`) to the backend service and everything else to
   the frontend service.
5. **Route53 cutover** — once the ALB is confirmed healthy (target groups green, a smoke test against
   the ALB's DNS name succeeds), point the production DNS record (e.g. `waf.yourdomain.com`) at the
   ALB via a Route53 alias record, completing the cutover from any previous environment.
6. **`deploy/aws/cloudwatch-dashboard.sh`** — imports the CloudWatch dashboard JSON (request rate, error
   rate, p50/p95/p99 latency, ECS CPU/memory utilization per service, ALB 4xx/5xx counts) and the
   companion CloudWatch Alarms (e.g. sustained 5xx rate, unhealthy target count > 0, CPU > 80% for 5
   minutes) that page on-call via SNS.

### Ongoing deploys

After the one-time setup, every push to `main` re-runs the `deploy` job in `.github/workflows/deploy.yml`:
it rebuilds and pushes both images, then calls `aws ecs update-service --force-new-deployment` for both
services and waits (`aws ecs wait services-stable`) for the rolling deployment to finish before the
workflow reports success. `.github/workflows/ci.yml` runs first on every push/PR (backend lint + pytest
with coverage, frontend lint + build, and a Docker build verification job) — `deploy.yml` is only ever
run against code that has already passed CI.

### Environment variable reference

| Variable | Where used | Purpose | Local default |
|---|---|---|---|
| `APP_NAME` / `APP_VERSION` | backend | Displayed in `/health`, logs | `Agent WAF` / `1.0.0` |
| `ENVIRONMENT` | backend | `development` \| `staging` \| `production`; gates `is_production` behavior | `development` |
| `DEBUG` | backend | Verbose error responses / debug tooling | `false` |
| `HOST` / `PORT` | backend | Bind address for Uvicorn/Gunicorn | `0.0.0.0` / `8000` |
| `DATABASE_URL` | backend | Async SQLAlchemy/asyncpg connection string | `postgresql+asyncpg://agentwaf:agentwaf@localhost:5432/agentwaf` |
| `DATABASE_URL_SYNC` | backend (Alembic) | Sync psycopg2 connection string for migrations | `postgresql+psycopg2://agentwaf:agentwaf@localhost:5432/agentwaf` |
| `DATABASE_POOL_SIZE` / `DATABASE_MAX_OVERFLOW` | backend | SQLAlchemy pool sizing | `20` / `10` |
| `REDIS_URL` | backend | Rate limiting, dashboard counters, sequence-state cache, WebSocket fan-out | `redis://localhost:6379/0` |
| `REDIS_MAX_CONNECTIONS` | backend | Redis connection pool cap | `50` |
| `JWT_SECRET_KEY` | backend | HMAC signing key for access/refresh tokens — **must** be overridden in every non-local environment | `CHANGE_ME_IN_PRODUCTION` |
| `JWT_ALGORITHM` | backend | JWT signing algorithm | `HS256` |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` / `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | backend | Token lifetimes | `30` / `7` |
| `CORS_ORIGINS` | backend | Allowed frontend origins | `["http://localhost:5173", "http://localhost:3000"]` |
| `GROQ_API_KEY` / `GROQ_MODEL` | backend | LLM configuration surfaced by `/health`'s `llm` field | empty / `llama-3.3-70b-versatile` |
| `RULES_CONFIG_PATH` | backend | Path to the hot-reloadable policy YAML | `app/rules/config/rules.yaml` |
| `RULES_HOT_RELOAD_INTERVAL_SECONDS` | backend | Optional background poll interval for auto-reload | `10` |
| `RISK_LOW_THRESHOLD` / `RISK_HIGH_THRESHOLD` | backend | Fallback risk-category boundaries | `30` / `60` |
| `RATE_LIMIT_WINDOW_SECONDS` | backend | Fallback sliding-window size | `60` |
| `LOG_LEVEL` / `LOG_JSON` | backend | Structlog verbosity/format | `INFO` / `true` |
| `PROMETHEUS_ENABLED` | backend | Toggles `/metrics` | `true` |
| `OTEL_ENABLED` / `OTEL_EXPORTER_OTLP_ENDPOINT` | backend | Optional OpenTelemetry tracing export | `false` / `http://localhost:4317` |
| `BUILD_SHA` | backend | Stamped into `/health`'s `build` field, set from `github.sha` in CI | `local` |
| `VITE_API_BASE_URL` | frontend (build-time) | Base URL the SPA calls; baked into the static bundle at build time | `/api` |
| `AWS_REGION`, `AWS_DEPLOY_ROLE_ARN` | deploy workflow | OIDC role and region used to push images/update ECS services | — |

Populate real values for staging/production via `deploy/aws/secrets-setup.sh` (Secrets Manager) rather
than plaintext task-definition environment variables for anything sensitive (`JWT_SECRET_KEY`,
`DATABASE_URL`, `GROQ_API_KEY`).

### Rollback procedure

Every deploy pushes an image tagged with the immutable `github.sha`, and ECS retains prior task
definition revisions. To roll back a bad deploy:

1. Identify the last known-good revision:
   ```bash
   aws ecs list-task-definitions --family-prefix agent-waf-backend --sort DESC
   ```
2. Point the service at that revision:
   ```bash
   aws ecs update-service \
     --cluster agent-waf-cluster \
     --service agent-waf-backend-service \
     --task-definition agent-waf-backend:<previous-revision-number> \
     --force-new-deployment
   ```
3. Repeat for `agent-waf-frontend-service` with its own task-definition family if the frontend also
   needs rolling back.
4. Wait for stability before declaring the rollback complete:
   ```bash
   aws ecs wait services-stable \
     --cluster agent-waf-cluster \
     --services agent-waf-backend-service agent-waf-frontend-service
   ```
5. Confirm via `GET /api/v1/health` (through the ALB) and the CloudWatch dashboard that error rates and
   latency have returned to baseline before closing the incident.

Because task definitions are immutable and reference a specific image tag, rollback never requires a
rebuild — it only requires pointing the service back at a previously-registered task definition
revision.
