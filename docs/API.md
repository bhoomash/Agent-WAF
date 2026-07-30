# API Reference

All routes are mounted under the `/api/v1` prefix. This document is a human-readable companion to the
interactive, auto-generated OpenAPI documentation FastAPI serves at **`/docs`** (Swagger UI) and
**`/redoc`** (ReDoc) — those are always the authoritative, live schema; this file exists so the shape of
the API can be reviewed without running the server.

Authentication uses OAuth2 bearer JWTs for human users (`/auth/*`) and a name + API-key pair exchanged
for a JWT for agents (`/agent/login`), or the `X-Agent-Id` / `X-Api-Key` header pair for direct agent
calls where a dependency uses `get_current_agent`. Role-gated endpoints require one of the five roles:
`admin`, `security_officer`, `developer`, `agent`, `auditor`.

## Authentication & identity

### `POST /api/v1/auth/register`

Register a human user (dashboard user). No auth required.

- **Auth**: none
- **Request** (`UserRegisterRequest`):
  ```json
  {
    "email": "officer@example.com",
    "username": "jsmith",
    "password": "a-strong-password-10+",
    "full_name": "Jane Smith",
    "role": "security_officer"
  }
  ```
- **Response** `200` (`UserResponse`):
  ```json
  {
    "id": "b6f0...",
    "email": "officer@example.com",
    "username": "jsmith",
    "full_name": "Jane Smith",
    "role": "security_officer",
    "is_active": true,
    "created_at": "2026-07-30T10:00:00Z"
  }
  ```
- **Errors**: `400` if email/username already exists.

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"officer@example.com","username":"jsmith","password":"a-strong-password-10","role":"security_officer"}'
```

### `POST /api/v1/auth/login`

Exchange username/password for a JWT access/refresh token pair. Also creates a `Session` row.

- **Auth**: none
- **Request** (`UserLoginRequest`): `{"username": "jsmith", "password": "..."}`
- **Response** `200` (`TokenResponse`):
  ```json
  {"access_token": "<jwt>", "refresh_token": "<jwt>", "token_type": "bearer", "expires_in": 1800}
  ```
- **Errors**: `401` invalid credentials or inactive user.

```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"jsmith","password":"a-strong-password-10"}'
```

### `POST /api/v1/auth/refresh`

Rotate a refresh token for a new access/refresh pair. The presented refresh token's matching `Session`
row is revoked and a new session is issued (refresh-token rotation).

- **Auth**: none (bearer refresh token in the body)
- **Request** (`RefreshTokenRequest`): `{"refresh_token": "<jwt>"}`
- **Response** `200`: `TokenResponse` (same shape as `/auth/login`)
- **Errors**: `401` if the token is invalid, expired, not type `refresh`, or its session was already
  revoked/expired.

### `POST /api/v1/agent/register`

Register a new agent and issue its API key. The plaintext key is returned exactly once.

- **Auth**: bearer JWT, role `admin` or `security_officer`
- **Request** (`AgentRegisterRequest`):
  ```json
  {"name": "billing-agent", "description": "Handles billing lookups", "department": "finance"}
  ```
- **Response** `200` (`AgentRegisterResponse`):
  ```json
  {"id": "c9e1...", "name": "billing-agent", "api_key": "plaintext-key-shown-once"}
  ```
- **Errors**: `400` if an agent with this name already exists; `403` without the required role.

```bash
curl -X POST http://localhost:8000/api/v1/agent/register \
  -H "Authorization: Bearer $ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"billing-agent","department":"finance"}'
```

### `POST /api/v1/agent/login`

Exchange an agent's name + API key for a JWT (role `agent`).

- **Auth**: none (credentials in body)
- **Request** (`AgentLoginRequest`): `{"name": "billing-agent", "api_key": "..."}`
- **Response** `200`: `TokenResponse`
- **Errors**: `401` invalid name/key, `403` if the agent's status is not `active`.

### `GET /api/v1/agents`

List all registered agents.

- **Auth**: bearer JWT (any authenticated user)
- **Response** `200`: `list[AgentResponse]` — `id`, `name`, `description`, `department`, `status`,
  `trust_score`, `created_at`, `updated_at`.

```bash
curl http://localhost:8000/api/v1/agents -H "Authorization: Bearer $TOKEN"
```

## Execution (the core gateway endpoint)

### `POST /api/v1/execute`

The single choke point every tool call passes through. Runs the full pipeline described in
`docs/ARCHITECTURE.md` (validation → policy → permissions → rate limiting → sequence → risk scoring →
decision → audit → dashboard update) and, on `allow`, invokes the corresponding tool via the tool
registry.

- **Auth**: agent credentials (JWT issued by `/agent/login`, or `X-Agent-Id`/`X-Api-Key` headers)
- **Request** (`ExecuteRequest`):
  ```json
  {
    "agent_id": "c9e1...",
    "session_id": "a1b2...",
    "tool": "read_database",
    "action_type": "read",
    "parameters": {"query": "SELECT * FROM invoices WHERE id = :id", "row_count": 20},
    "correlation_id": "optional-caller-supplied-id"
  }
  ```
  `action_type` is one of `read | create | update | delete | delete_all | execute`.
- **Response** `200` (`ExecuteResponse`) on allow:
  ```json
  {
    "correlation_id": "8f4e2c10-...",
    "decision": "allow",
    "risk_score": 10,
    "risk_category": "low",
    "matched_rules": [],
    "status": "executed",
    "result": {"rows": [...]},
    "message": null,
    "execution_time_ms": 18.4
  }
  ```
  On `confirm`, `status` is `awaiting_confirmation` and `result` is `null` until a matching
  `POST /api/v1/execute/confirm` call approves it. On `block`, `status` is `blocked`, `result` is
  `null`, and `message` carries the reason (e.g. `"tool 'drop_database' is explicitly blocked"` or
  `"risk score 82 is at or above block threshold 60"`).
- **Errors**: `401` invalid agent credentials, `403` inactive/suspended/revoked agent, `422` invalid
  request shape (e.g. unknown `action_type`).

```bash
curl -X POST http://localhost:8000/api/v1/execute \
  -H "Authorization: Bearer $AGENT_TOKEN" -H "Content-Type: application/json" \
  -d '{
        "agent_id": "c9e1...",
        "tool": "read_database",
        "action_type": "read",
        "parameters": {"query": "SELECT * FROM invoices LIMIT 20"}
      }'
```

### `POST /api/v1/execute/confirm`

Resolve a request left in `awaiting_confirmation` state by a human reviewer (typically a
`security_officer` acting from the dashboard's "pending confirmations" view).

- **Auth**: bearer JWT, role `admin` or `security_officer`
- **Request** (`ConfirmationRequest`):
  ```json
  {"correlation_id": "8f4e2c10-...", "approved": true, "approver_id": "b6f0..."}
  ```
- **Response** `200`: the finalized `ExecuteResponse` — `status` becomes `executed` (with `result`
  populated) if `approved: true`, or `blocked` if `approved: false`.
- **Errors**: `404` if no pending execution matches `correlation_id`, `409` if it was already resolved.

## Policy & rules

### `GET /api/v1/rules`

List all rules stored in Postgres (`Rule` rows — the database-backed record of policy, separate from the
live YAML the engine evaluates against).

- **Auth**: bearer JWT
- **Response** `200`: `list[RuleResponse]` — `name`, `rule_type`, `description`, `severity`, `is_active`,
  `config`, `risk_weight`, timestamps.

### `POST /api/v1/rules/reload`

Hot-reload `rules.yaml` from disk with no server restart. Recomputes the file's SHA-256 hash so callers
can confirm the running policy matches what they expect.

- **Auth**: bearer JWT, role `admin` or `security_officer`
- **Response** `200` (`RulesReloadResponse`):
  ```json
  {"reloaded": true, "rule_count": 12, "version_hash": "a3f9c1..."}
  ```

```bash
curl -X POST http://localhost:8000/api/v1/rules/reload -H "Authorization: Bearer $ADMIN_TOKEN"
```

### `GET /api/v1/policies`

List versioned policy documents (`Policy` rows — named, versioned JSON policy definitions distinct from
individual `Rule` rows).

- **Auth**: bearer JWT
- **Response** `200`: `list[PolicyResponse]` — `name`, `description`, `version`, `is_active`,
  `definition`, `created_by`, timestamps.

### `POST /api/v1/policies`

Create a new policy document.

- **Auth**: bearer JWT, role `admin` or `security_officer`
- **Request** (`PolicyCreate`):
  ```json
  {"name": "finance-department-policy", "description": "Extra restrictions for finance agents", "definition": {"blocked_tools": ["payroll_database"]}}
  ```
- **Response** `201`: `PolicyResponse`

## Permissions

### `POST /api/v1/agents/{agent_id}/permissions`

Grant an agent access to a tool and a set of allowed actions (default-deny — an agent has no access
until a grant like this exists).

- **Auth**: bearer JWT, role `admin` or `security_officer`
- **Request** (`AgentPermissionCreate`):
  ```json
  {"agent_id": "c9e1...", "tool_name": "read_database", "allowed_actions": ["read"], "scope": {"tables": ["invoices"]}, "is_allowed": true}
  ```
- **Response** `201`: `AgentPermissionResponse`

### `GET /api/v1/agents/{agent_id}/permissions`

List the tool/action grants for one agent.

- **Auth**: bearer JWT
- **Response** `200`: `list[AgentPermissionResponse]`

## Dashboard & observability

### `GET /api/v1/dashboard`

Realtime dashboard payload: aggregate counters (from Redis, via `DashboardUpdater`), top agents/tools by
volume, top violation types (aggregated live from `rule_violations` in Postgres), and a recent
request timeseries.

- **Auth**: bearer JWT
- **Response** `200` (`DashboardResponse`):
  ```json
  {
    "summary": {
      "total_requests": 15234, "allowed": 14800, "blocked": 210, "confirmations_required": 224,
      "threats_detected": 340, "rate_limit_violations": 12, "injection_attempts": 88,
      "average_response_time_ms": 22.7, "active_sessions": 41, "policy_hits": 402
    },
    "top_agents": [{"key": "billing-agent", "count": 3021}],
    "top_tools": [{"key": "read_database", "count": 8021}],
    "top_violations": [{"key": "sql_injection", "count": 44}],
    "requests_timeseries": [{"timestamp": 1753858800.1, "decision": "allow", "risk_score": 10}]
  }
  ```

### `GET /api/v1/metrics`

Prometheus text-format metrics for scraping.

- **Auth**: none (typically restricted at the network/ingress layer, not application layer)
- **Response** `200`, `Content-Type: text/plain; version=0.0.4`

### `GET /api/v1/health`

Aggregate health of database, Redis, and LLM configuration.

- **Auth**: none
- **Response** `200` (`HealthResponse`):
  ```json
  {"status": "healthy", "database": "healthy", "redis": "healthy", "llm": "configured", "version": "1.0.0", "build": "local", "uptime_seconds": 4213.9}
  ```

### `GET /api/v1/liveness`

Bare liveness probe for the container orchestrator (does not touch the database or Redis).

- **Auth**: none
- **Response** `200`: `{"status": "alive"}`

### `GET /api/v1/readiness`

Same checks as `/health`, but returns `503` (rather than `200` with `status: "unhealthy"`) if any
dependency is down — suitable for an ECS/ALB target-group health check.

- **Auth**: none
- **Response** `200` if healthy, `503` with the `HealthResponse` body in the error detail otherwise.

### `GET /api/v1/audit`

Paginated audit log query.

- **Auth**: bearer JWT
- **Query params**: `page` (default 1), `page_size` (default 50, max 500), `agent_id` (UUID, optional),
  `decision` (`allow`/`confirm`/`block`, optional)
- **Response** `200`: `list[AuditLogResponse]`

```bash
curl "http://localhost:8000/api/v1/audit?decision=block&page=1&page_size=20" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /api/v1/violations`

Paginated rule-violation query.

- **Auth**: bearer JWT
- **Query params**: `page`, `page_size`
- **Response** `200`: `list[ViolationResponse]`

### `GET /api/v1/logs`

Paginated raw tool-execution log (one row per attempted execution, including blocked ones).

- **Auth**: bearer JWT
- **Query params**: `page`, `page_size`
- **Response** `200`: `list[ToolExecutionResponse]`

### `GET /api/v1/sessions`

Currently active (non-revoked, non-expired) sessions.

- **Auth**: bearer JWT
- **Query params**: `page`, `page_size`
- **Response** `200`: `list[SessionSummary]` — `id`, `user_id`, `ip_address`, `expires_at`.

## WebSocket channels

All three channels send `{"type": "connected", "channel": "<name>"}` immediately on connect, then
receive server-pushed JSON messages. Clients don't need to send anything; the connection is read-mostly
(the handler loop calls `receive_text()` only to detect disconnects).

| Channel | Path | Payload |
|---|---|---|
| Dashboard | `ws://localhost:8000/api/v1/ws/dashboard` | Periodic (~every 3s) broadcast of the same summary shape as `GET /dashboard`'s `summary` field |
| Logs | `ws://localhost:8000/api/v1/ws/logs` | Live stream of tool-execution/audit events as they're recorded |
| Alerts | `ws://localhost:8000/api/v1/ws/alerts` | Pushed when a new `Alert` row is created (e.g. a critical-severity violation) |

```bash
# Quick manual check with websocat or wscat:
wscat -c ws://localhost:8000/api/v1/ws/dashboard
```

## Error shape

Unless otherwise noted, error responses follow FastAPI's default shape:

```json
{"detail": "human-readable message"}
```

Validation errors (`422`) follow FastAPI/Pydantic's standard validation-error array shape under
`detail`.
