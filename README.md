# Agent WAF — A Production-Ready Security Gateway for AI Agents

> Every tool call an AI agent makes is a privileged action. Agent WAF makes sure none of them happen unchecked.

## The problem

AI agents built on OpenAI-style function calling can, and eventually will, misbehave: a hallucinated
argument drops a table instead of querying it, a prompt-injected instruction exfiltrates a secret over
email, a compromised agent calls an API outside its department's remit, or a runaway loop hammers a
downstream system past its rate limit. None of this requires malicious intent from the agent's author —
it only requires that the tool-calling surface be trusted by default.

Agent WAF removes that default trust. It sits between the AI agent (or the LLM orchestrating it) and the
real tools it wants to call — databases, filesystems, REST APIs, email, CRM, Slack, GitHub, AWS — and
subjects every single call to authentication, validation, policy, permission, rate-limit, sequence, and
risk checks before anything real happens.

## Architecture summary

Every tool call is POSTed to `POST /api/v1/execute` and runs through a fixed pipeline:

```
AI Agent
   │  POST /api/v1/execute
   ▼
Authentication  ──▶  Request/Parameter Validation  ──▶  Policy Engine (rules.yaml)
   (SQLi / prompt-injection / command-injection / XSS / directory-traversal / dangerous keywords)
   │
   ▼
Permission Checks  ──▶  Rate Limiting  ──▶  Sequence Enforcement  ──▶  Risk Scoring
 (per-agent / per-dept)   (Redis sliding      (login→verify_otp→        (0-100, weighted)
                            window)             read→update)
   │
   ▼
Decision Engine (allow <30 / confirm 30-60 / block >60)
   │
   ▼
Audit Logging (Postgres + structured JSON) ──▶  Realtime Dashboard (Redis + WebSocket)
   │
   ▼
Tool Execution (or Block) ──▶ Database / Filesystem / REST API / Email / CRM / Slack / GitHub / AWS
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the full mermaid diagrams, ER model, and design
rationale, or explore the same pipeline as an interactive 3D diagram (drag to orbit, click a stage for
detail): **[Agent WAF — Request Pipeline in 3D](https://claude.ai/code/artifact/5a945102-ad80-4f7e-ae62-a4209eda9aeb)**.

## Key features

- **Single choke point** — one `/api/v1/execute` endpoint every tool call must pass through; nothing
  reaches a real tool except through the pipeline above.
- **YAML-driven, hot-reloadable policy** — `backend/app/rules/config/rules.yaml` defines allowed/blocked
  tools, injection patterns, sequence rules, department restrictions, and risk weights; reload via
  `POST /api/v1/rules/reload` with no restart.
- **Multi-vector injection detection** — SQL injection, prompt injection, command injection, XSS,
  directory traversal, and dangerous-keyword scanning on every parameter, recursively.
- **Default-deny permissions** — an agent can call a tool only if an explicit `AgentPermission` grant
  exists for that tool + action; department-level tool blocklists layer on top.
- **Redis sliding-window rate limiting** — per agent, per user, per session, and per API, enforced with
  Redis sorted sets (not fixed buckets, so bursts at window boundaries can't double the effective rate).
- **Stateful sequence enforcement** — multi-step flows (e.g. `login → verify_otp → read → update`) are
  tracked per session and rejected out of order.
- **Weighted, tiered risk scoring** — action type + matched rule severities + agent trust score/history
  combine into a 0-100 score categorized low/medium/high.
- **Three-tier decisions, not binary allow/block** — auto-allow below 30, human confirmation required
  30-60, hard block at/above 60.
- **Full audit trail** — every decision is written to Postgres (`audit_logs`, `tool_executions`,
  `rule_violations`) and emitted as structured JSON logs.
- **Realtime dashboard** — Redis counters + WebSocket broadcast (`/ws/dashboard`, `/ws/logs`,
  `/ws/alerts`) drive a live React/Recharts dashboard.
- **Pluggable tool abstraction layer** — database, filesystem, REST API, email, CRM, Slack, GitHub, AWS,
  and a mock tool, all behind one registry.

## Tech stack

| Layer | Technology |
|---|---|
| Backend API | FastAPI, Python 3.12, SQLAlchemy 2.0 (async), Pydantic v2 |
| Database | PostgreSQL (via `asyncpg` / `psycopg2`), Alembic migrations |
| Cache / rate limiting / realtime counters | Redis |
| Background jobs | Celery |
| Auth | JWT (`python-jose`) + OAuth2 password flow, bcrypt password/API-key hashing |
| Policy | YAML (`PyYAML`), hot-reloadable in-process `PolicyStore` |
| Observability | `structlog` (JSON logs), Prometheus client, OpenTelemetry (optional) |
| Realtime transport | FastAPI WebSockets |
| Frontend | React 18, TypeScript, Vite, TailwindCSS, Recharts, Redux Toolkit, React Query |
| Containerization | Docker, Docker Compose (local), Nginx (frontend static + reverse proxy) |
| Cloud | AWS ECS Fargate, ALB, ECR, CloudWatch, Secrets Manager |
| CI/CD | GitHub Actions (`ci.yml`, `deploy.yml`) |

## Quickstart

```bash
cp .env.example .env
docker compose up -d --build
```

Once the stack is up:

| Service | URL |
|---|---|
| Frontend (via Nginx gateway, production-style) | http://localhost |
| Frontend (Vite dev server, `npm run dev`) | http://localhost:5173 |
| Backend interactive API docs (Swagger UI) | http://localhost:8000/docs |
| Backend alternate API docs (ReDoc) | http://localhost:8000/redoc |
| Backend health check | http://localhost:8000/api/v1/health |

See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) for the full local and AWS deployment walkthrough, and
[`docs/DEVELOPER_GUIDE.md`](docs/DEVELOPER_GUIDE.md) for running the backend/frontend without Docker.

## API overview

Everything lives under the `/api/v1` prefix. Human users authenticate via `/auth/*` (OAuth2 password
flow → JWT); agents authenticate via `/agent/login` (name + API key → JWT) or the `X-Agent-Id` /
`X-Api-Key` header pair. The interactive, always-current schema is served by FastAPI itself at
`/docs` (Swagger) and `/redoc`; the table below is the map for finding your way around it, and
[`docs/API.md`](docs/API.md) has the full reference with request/response bodies and curl examples for
every route.

| Area | Endpoint | Auth | Purpose |
|---|---|---|---|
| Identity | `POST /auth/register` | none | Register a human dashboard user |
| Identity | `POST /auth/login` | none | Exchange username/password for a JWT pair |
| Identity | `POST /auth/refresh` | refresh token | Rotate a refresh token |
| Identity | `POST /agent/register` | admin / security_officer | Register an agent, issue its API key (shown once) |
| Identity | `POST /agent/login` | none (API key) | Exchange agent name + API key for a JWT |
| Identity | `GET /agents` | any authenticated | List registered agents |
| **Gateway** | **`POST /execute`** | agent JWT / API key | **The choke point** — runs every tool call through the full pipeline (validate → policy → permission → rate-limit → sequence → risk → decide → audit) and executes on allow |
| Gateway | `POST /execute/confirm` | admin / security_officer | Approve or deny a request left `awaiting_confirmation` |
| Policy | `GET /rules` / `POST /rules/reload` | any / admin+ | List DB-backed rules; hot-reload `rules.yaml` with no restart |
| Policy | `GET /policies` / `POST /policies` | any / admin+ | List / create versioned policy documents |
| Permissions | `GET|POST /agents/{id}/permissions` | any / admin+ | Read or grant an agent's tool + action access (default-deny) |
| Observability | `GET /dashboard` | any authenticated | Aggregate counters, top agents/tools, recent violations |
| Observability | `GET /audit`, `/violations`, `/logs`, `/sessions` | any authenticated | Paginated audit trail, rule violations, execution log, active sessions |
| Observability | `GET /health`, `/liveness`, `/readiness`, `/metrics` | none | Container health checks + Prometheus scrape target |
| Realtime | `ws://.../ws/dashboard`, `/ws/logs`, `/ws/alerts` | — | Live-pushed dashboard summary, execution events, and alerts |

Every `/execute` call resolves to one of three outcomes, driven entirely by the 0-100 risk score and any
hard-block condition (disallowed tool, sequence violation, missing permission, rate limit):

| Decision | Score | What happens |
|---|---|---|
| `allow` | < 30 | Tool runs immediately; result is returned in the same response |
| `confirm` | 30–60 | Execution pauses (`status: awaiting_confirmation`) until a `security_officer` calls `/execute/confirm` |
| `block` | ≥ 60, or any hard-block condition | Request is rejected; no tool is ever invoked |

## Directory structure

```
Agent WAF/
├── README.md
├── docs/
│   ├── ARCHITECTURE.md       # pipeline + ER diagrams, component table, design decisions
│   ├── API.md                 # full endpoint reference
│   ├── DEPLOYMENT.md          # Docker Compose + AWS ECS deployment
│   ├── DEVELOPER_GUIDE.md     # local dev setup, coding standards, extending the WAF
│   ├── USER_GUIDE.md          # for security officers / admins operating the dashboard
│   └── TESTING.md             # test suite structure and how to run it
├── backend/
│   ├── app/
│   │   ├── api/routes/        # auth, rules, dashboard, execute, policies, websocket_routes...
│   │   ├── auth/               # JWT/OAuth2/RBAC (5 roles)
│   │   ├── config/             # pydantic Settings
│   │   ├── database/
│   │   │   ├── models/         # 15 SQLAlchemy models (users, agents, sessions, policies, rules, ...)
│   │   │   └── repositories/
│   │   ├── logger/audit/       # AuditLogger, realtime DashboardUpdater
│   │   ├── monitoring/         # health checks, Prometheus metrics
│   │   ├── policy/             # decision engine (allow/confirm/block)
│   │   ├── risk/               # risk scoring engine, permission checker
│   │   ├── rules/
│   │   │   ├── config/rules.yaml   # policy source of truth (hot-reloadable)
│   │   │   ├── engine/             # rule engine, rate limiter, sequence engine, tool rules
│   │   │   └── validators/         # injection + scope validators
│   │   ├── schemas/             # Pydantic request/response models
│   │   ├── services/tools/      # tool abstraction layer + registry
│   │   ├── websocket/            # connection manager, dashboard broadcaster
│   │   └── tests/                # unit / integration / security
│   ├── alembic/                  # DB migrations
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/                     # Vite/React dashboard (login, dashboard, agents, rules, audit, ...)
│   ├── Dockerfile
│   └── package.json
├── docker/nginx/                 # nginx reverse-proxy config for the frontend container
├── deploy/aws/                   # ECR/ECS/ALB/CloudWatch/Secrets Manager setup scripts
└── .github/workflows/            # ci.yml, deploy.yml
```

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — request pipeline, ER diagram, component
  responsibilities, design decisions.
- [`docs/API.md`](docs/API.md) — every REST/WebSocket endpoint, request/response schemas, curl examples.
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — Docker Compose and AWS ECS deployment, env vars, rollback.
- [`docs/DEVELOPER_GUIDE.md`](docs/DEVELOPER_GUIDE.md) — local dev without Docker, coding standards, how
  to add a rule or a tool, running tests.
- [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) — for security officers/admins: agents, permissions,
  dashboard, audit logs, confirmations, alerts.
- [`docs/TESTING.md`](docs/TESTING.md) — pytest suite layout, how to run it, security-test coverage.

## License

Licensed under the MIT License. See `LICENSE` for details (add a `LICENSE` file at the repo root with the
standard MIT text if one is not already present).

## Contributing

Contributions are welcome. Please open an issue describing the change before submitting a large pull
request, follow the coding standards in [`docs/DEVELOPER_GUIDE.md`](docs/DEVELOPER_GUIDE.md) (Clean
Architecture layering, SOLID, dependency injection via FastAPI `Depends`), add or update tests for any
behavioral change, and make sure `pytest` and `ruff check backend/app` pass locally before opening a PR.
"# Agent-waf-1" 
