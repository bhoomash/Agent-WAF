# Architecture

Agent WAF is a security gateway, not a proxy that merely forwards calls. Every tool invocation an AI
agent wants to make is submitted as a structured request to `POST /api/v1/execute` and evaluated by a
fixed sequence of stages before (if ever) reaching a real tool. This document describes that pipeline,
the data model behind it, the responsibility of each backend module, and the reasoning behind the main
design choices.

## 1. Request pipeline

```mermaid
flowchart TD
    U[User] --> L[LLM]
    L --> A[AI Agent]
    A -->|"POST /api/v1/execute"| WAF

    subgraph WAF[Agent WAF]
        direction TB
        Auth[Authentication\nJWT / API key] --> Val[Request & Parameter Validation\nSQLi, prompt-injection, command-injection,\nXSS, directory-traversal, dangerous keywords]
        Val --> Policy[Policy Engine\nYAML rules.yaml, hot-reloadable]
        Policy --> RuleEng[Rule Engine\ntool allow/deny, department scope,\ndata-scope limits]
        RuleEng --> Risk[Risk Analyzer\naction weight + violation weights +\nagent trust score/history]
        Risk --> Decide[Decision Engine\nallow <30 / confirm 30-60 / block >=60]
        Decide --> Audit[Audit Logger\nPostgres + structured JSON]
        Audit --> Mon[Monitoring\nRedis counters, Prometheus, WebSocket broadcast]
    end

    WAF -->|allow / confirm-then-allow| Tool[Tool Abstraction Layer]
    WAF -->|block| Blocked[Blocked — 4xx response, no execution]

    Tool --> DB[(Database)]
    Tool --> FS[(Filesystem)]
    Tool --> REST[REST API]
    Tool --> Email[Email]
    Tool --> CRM[CRM]
    Tool --> Slack[Slack]
    Tool --> GitHub[GitHub]
    Tool --> AWS[AWS]
```

Within the "Policy Engine / Rule Engine" box, the actual per-request evaluation order (see
`app/rules/engine/rule_engine.py`) is:

1. **Tool allow/deny** — is the tool in `tools.blocked` or missing from a non-empty `tools.allowed`?
2. **Department restriction** — is the tool blocked for the caller's department (`permission_rules`)?
3. **Rate limiting** — sliding-window check against agent, user, and session scopes (first breach wins).
4. **Injection/scope scanning** — recursively scans every parameter value against `parameter_rules`
   (SQLi, prompt-injection, command-injection, XSS, directory-traversal, dangerous keywords, oversized
   payloads) and against `data_scope_rules` (row/record/file-size/batch limits).
5. **Sequence enforcement** — if the tool name matches a step in a configured `sequence_rules` flow,
   checks it's the expected next step for that session.

Every matched violation is persisted as a `RuleViolation` row regardless of the eventual decision, so
even an "allow" that tripped a low-severity rule is traceable later.

Permission checks (`app/risk/permission_checker.py`) and risk scoring (`app/risk/risk_engine.py`) run
alongside/after rule evaluation, and the `DecisionEngine` (`app/policy/decision_engine.py`) applies a
strict precedence: tool-not-allowed → sequence violation → permission denied → rate-limited (all hard
blocks, independent of score) → risk-score thresholds (allow / confirm / block).

## 2. Data model

Fifteen tables back the system. Runtime counters (rate limits, dashboard tiles) live primarily in Redis;
Postgres holds the durable audit trail, configuration, and permission grants.

```mermaid
erDiagram
    USERS {
        uuid id PK
        string email
        string username
        string hashed_password
        enum role "admin|security_officer|developer|agent|auditor"
        bool is_active
        bool mfa_enabled
    }
    SESSIONS {
        uuid id PK
        uuid user_id FK
        string refresh_token_hash
        string ip_address
        datetime expires_at
        bool revoked
    }
    AGENTS {
        uuid id PK
        string name
        string api_key_hash
        uuid owner_id
        string department
        string status "active|suspended|revoked"
        int trust_score
    }
    AGENT_PERMISSIONS {
        uuid id PK
        uuid agent_id FK
        string tool_name
        json allowed_actions
        json scope
        bool is_allowed
    }
    TOOL_PERMISSIONS {
        uuid id PK
        string tool_name
        string action_type
        bool is_allowed
        int max_rows
        int max_payload_bytes
    }
    POLICIES {
        uuid id PK
        string name
        int version
        bool is_active
        json definition
    }
    RULES {
        uuid id PK
        string name
        string rule_type
        string severity
        bool is_active
        json config
        int risk_weight
    }
    RULE_VIOLATIONS {
        uuid id PK
        uuid rule_id FK
        uuid tool_execution_id FK
        uuid agent_id
        string rule_name
        string severity
        json details
        string correlation_id
    }
    TOOL_EXECUTIONS {
        uuid id PK
        string correlation_id
        uuid agent_id
        uuid session_id
        string tool_name
        string action_type
        string status
        int risk_score
        json result
    }
    AUDIT_LOGS {
        uuid id PK
        string correlation_id
        uuid agent_id
        uuid user_id
        string tool
        string decision
        int risk_score
        json matched_rules
    }
    RATE_LIMITS {
        uuid id PK
        string scope_type "agent|user|session|api"
        string scope_key
        datetime window_start
        int request_count
        bool exceeded
    }
    SEQUENCE_STATES {
        uuid id PK
        uuid session_id
        string sequence_name
        string current_step
        json completed_steps
        bool is_complete
    }
    NOTIFICATIONS {
        uuid id PK
        string channel "slack|email|websocket"
        string recipient
        bool is_sent
    }
    ALERTS {
        uuid id PK
        string severity "info|warning|critical"
        string title
        bool is_acknowledged
        string correlation_id
    }
    DASHBOARD_METRICS {
        uuid id PK
        datetime timestamp
        string metric_name
        float value
        json dimensions
    }

    USERS ||--o{ SESSIONS : "has"
    AGENTS ||--o{ AGENT_PERMISSIONS : "granted"
    AGENTS ||--o{ TOOL_EXECUTIONS : "performs"
    AGENTS ||--o{ RULE_VIOLATIONS : "triggers"
    AGENTS ||--o{ AUDIT_LOGS : "generates"
    RULES ||--o{ RULE_VIOLATIONS : "matched by"
    TOOL_EXECUTIONS ||--o{ RULE_VIOLATIONS : "flagged during"
    SESSIONS ||--o{ SEQUENCE_STATES : "tracks"
    RULE_VIOLATIONS }o--|| ALERTS : "may raise (via correlation_id)"
```

Notes on relationships not enforced by a literal foreign key in the current schema (e.g.
`tool_permissions` ↔ `agent_permissions` are correlated by `tool_name`/`action_type` rather than an FK,
and `alerts`/`audit_logs` are correlated by `correlation_id` rather than an FK) are intentional: they let
the rule/audit layers stay decoupled from a specific permission-grant row while still being joinable for
investigation.

## 3. Component responsibilities

| Module | Responsibility | Key classes / functions |
|---|---|---|
| `app/api/routes/` | HTTP/WebSocket surface: auth, agent registration, execute, rules, policies, dashboard, audit, health | `auth.py`, `dashboard.py`, `rules.py`, `websocket_routes.py` |
| `app/auth/` | Password/API-key hashing, JWT issuance/verification, role-based dependencies | `security.py` (`hash_password`, `create_access_token`), `dependencies.py` (`get_current_user`, `require_roles`, `get_current_agent`) |
| `app/config/` | Typed, environment-driven settings (DB/Redis URLs, JWT config, rules path, thresholds) | `settings.py::Settings`, `get_settings()` |
| `app/database/models/` | SQLAlchemy ORM models for all 15 tables | `User`, `Agent`, `Session`, `Policy`, `Rule`, `RuleViolation`, `AuditLog`, `ToolExecution`, `ToolPermission`, `AgentPermission`, `RateLimit`, `SequenceState`, `Notification`, `Alert`, `DashboardMetric` |
| `app/database/repositories/` | Data-access layer between routes/services and the ORM | repository classes per aggregate |
| `app/rules/config/` | The YAML policy source of truth | `rules.yaml` |
| `app/rules/engine/` | Policy loading/hot-reload, rule evaluation orchestration, rate limiting, sequence enforcement, tool allow/deny | `PolicyStore` (`policy_loader.py`), `RuleEngine` (`rule_engine.py`), `SlidingWindowRateLimiter` (`rate_limiter.py`), `SequenceEngine` (`sequence.py`), `tool_rules.py` |
| `app/rules/validators/` | Pattern/keyword injection scanning, data-scope limit checks | `InjectionValidator` (`injection.py`), `ScopeValidator` (`scope.py`) |
| `app/risk/` | Weighted risk scoring, agent/tool permission checks | `RiskEngine` (`risk_engine.py`), `check_agent_permission` (`permission_checker.py`) |
| `app/policy/` | Final allow/confirm/block decision, applying hard-block precedence over score thresholds | `DecisionEngine` (`decision_engine.py`) |
| `app/logger/audit/` | Persists audit trail rows, emits structured JSON logs, maintains realtime Redis counters | `AuditLogger` (`audit_logger.py`), `DashboardUpdater` (`dashboard_updater.py`) |
| `app/monitoring/` | Liveness/readiness checks, Prometheus metrics endpoint | `health_checker.py`, `prometheus_metrics.py` |
| `app/websocket/` | Tracks WebSocket subscribers per channel, periodic dashboard broadcast | `ConnectionManager` (`connection_manager.py`), `start_dashboard_broadcaster` (`dashboard_broadcaster.py`), `events.py` |
| `app/services/tools/` | Tool abstraction layer: one interface, one implementation per external system, registry lookup | `BaseTool`/`ToolResult` (`base.py`), `DatabaseTool`, `FilesystemTool`, `RestApiTool`, `EmailTool`, `CrmTool`, `SlackTool`, `GitHubTool`, `AwsTool`, `MockTool`, `get_tool`/`execute_tool` (`registry.py`) |
| `app/schemas/` | Pydantic request/response contracts, decoupled from ORM models | `execution.py`, `auth.py`, `agent.py`, `audit.py`, `policy.py`, `dashboard.py`, `common.py` |
| `app/tests/` | Unit, integration, and security test suites | see `docs/TESTING.md` |

## 4. Design decisions

### Why a YAML-driven, hot-reloadable policy engine

Security policy changes faster than release cycles — a new injection pattern discovered in production,
a department that needs a tool blocked immediately, a rate limit that needs tightening during an
incident. Encoding policy in `rules.yaml` and loading it through a single `PolicyStore` means:

- Security officers can change behavior via `POST /api/v1/rules/reload` (recomputing a SHA-256
  `version_hash` of the file) without a deployment, a restart, or code review of Python.
- The policy is diffable, versionable, and can be validated/linted independently of application code.
- Database-backed `Policy`/`Rule` rows exist alongside the YAML so that policy history, authorship, and
  per-rule enable/disable state can be tracked and exposed over the API even though the YAML remains the
  engine's live source of truth.

The tradeoff — a YAML file is not itself atomic across a multi-instance deployment — is accepted because
reload is explicit and idempotent (each instance reloads and hashes independently); a future iteration
could move the source of truth into Postgres with a Redis pub/sub reload signal without changing the
`PolicyStore` interface.

### Why default-deny agent permissions

`check_agent_permission` (`app/risk/permission_checker.py`) requires an explicit `AgentPermission` row
naming the tool and the action before any call is allowed — the absence of a grant is a denial, not a
fallback to "allowed unless blocked." For a system whose entire purpose is bounding what autonomous
software can do, default-allow would mean every newly registered agent starts with the same blast radius
as a fully-trusted one until someone remembers to restrict it. Default-deny means a misconfigured or
newly onboarded agent fails closed: it simply can't do anything until a security officer deliberately
grants it a tool and an action list, which is the direction you want the failure mode to point in a
security gateway.

### Why sliding-window (not fixed-window) rate limiting

`SlidingWindowRateLimiter` uses a Redis sorted set per scope key, removing expired entries and counting
the remainder on every check (`ZREMRANGEBYSCORE` + `ZADD` + `ZCARD` in one pipeline). A fixed window
(e.g. "reset the counter every 60 seconds on the clock") lets a caller send its full quota in the last
second of one window and its full quota again in the first second of the next — up to 2x the intended
rate in a short burst straddling the boundary. The sliding window counts exactly the requests in the
trailing N seconds at all times, so the configured limit is the actual maximum sustained rate, not a
number that can be gamed by timing requests around window edges. The cost is a slightly more expensive
per-request Redis round trip, which is acceptable given Redis's sub-millisecond latency for sorted-set
operations at this scale.

### Why risk-based tiered decisions instead of binary allow/block

A binary gateway forces an uncomfortable choice on every borderline case: block too aggressively and
legitimate agent workflows grind to a halt on false positives; block too leniently and the gateway is
theater. Agent WAF instead computes a 0-100 risk score from the action's inherent risk (e.g. `delete_all`
is weighted far higher than `read`), the severity-weighted sum of matched rule violations, and the
agent's trust score/history, then maps that score into three tiers:

- **`< 30` (auto-allow)** — low-risk, routine actions proceed without added latency.
- **`30–60` (require confirmation)** — genuinely ambiguous cases (a `delete` from a trusted agent, a
  `create` that tripped one low-severity heuristic) are paused for a human decision instead of being
  silently allowed or reflexively blocked.
- **`>= 60` (block)** — high-risk actions are stopped outright.

This mirrors how real security operations work: most traffic is unambiguous, but the gray area is where
human judgment adds the most value, and a tiered model routes exactly that gray area to a human instead
of forcing an automated system to guess. Hard-block conditions (disallowed tool, sequence violation,
missing permission, rate limit exceeded) always short-circuit to `block` regardless of score, because
those are policy violations, not risk estimates — no risk score should be able to override an explicit
denial.
