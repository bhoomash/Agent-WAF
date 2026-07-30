# Developer Guide

This guide covers running Agent WAF locally without Docker, the coding standards the codebase follows,
and the two most common extension points: adding a policy rule and adding a new tool integration.

## 1. Local development setup (no Docker)

You'll still need PostgreSQL and Redis reachable somewhere (a local install, or `docker compose up -d
postgres redis` if you want to containerize just the stateful services while running the app itself
natively).

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp ../.env.example ../.env        # if not already done; edit DATABASE_URL/REDIS_URL for your local setup
alembic upgrade head              # apply migrations

uvicorn app.main:app --reload --port 8000
```

- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/api/v1/health
- `--reload` watches `backend/app` and restarts the process on change — do not use it in production
  (the Dockerfile instead runs Gunicorn with Uvicorn workers).

Run linting the same way CI does:

```bash
ruff check app --config ruff.toml
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

- Dev server: http://localhost:5173
- The dev server proxies/points at `VITE_API_BASE_URL` (default `/api`); set it in a `frontend/.env`
  file if your backend isn't at the default location assumed by `vite.config.ts`.
- `npm run build` produces the static bundle `frontend/Dockerfile` copies into the Nginx image.

## 2. Coding standards

The backend follows a Clean Architecture-style layering, enforced by convention (module boundaries) more
than by tooling:

```
routes (app/api/routes/)
   │  validate input via Pydantic schemas, call services, shape the HTTP response
   ▼
services / engines (app/rules, app/risk, app/policy, app/services/tools, app/logger)
   │  business logic: rule evaluation, risk scoring, decisions, tool execution
   ▼
repositories / models (app/database/repositories, app/database/models)
   │  persistence: SQLAlchemy models and query logic
```

Guidelines when adding or reviewing code:

- **Routes stay thin.** A route function parses/authenticates the request, calls into the relevant
  engine/service, and returns a schema instance. Business rules (e.g. "what counts as a rate-limit
  violation") belong in `app/rules`/`app/risk`/`app/policy`, not in `app/api/routes/*.py`.
- **Dependency injection via FastAPI `Depends`.** Database sessions (`get_db`), the current user/agent
  (`get_current_user`, `get_current_agent`), and role checks (`require_roles(...)`) are all injected as
  `Depends(...)` parameters rather than imported and called ad hoc inside a route body — this keeps
  routes testable by overriding dependencies in tests instead of monkeypatching modules.
- **Singletons via module-level factory functions**, not global mutable state accessed directly. Engines
  like `RiskEngine`, `DecisionEngine`, `RuleEngine`, and `PolicyStore` are constructed once and retrieved
  through a `get_x()` accessor (e.g. `get_risk_engine()`, `get_policy_store()`) that lazily creates and
  caches a single instance. This gives you a single point to swap in a test double via monkeypatching the
  module-level cache variable.
- **SOLID, pragmatically applied**:
  - *Single Responsibility* — each rule-engine submodule owns one concern (`rate_limiter.py` only knows
    about sliding windows, `sequence.py` only knows about step ordering, `tool_rules.py` only knows
    about allow/deny lists).
  - *Open/Closed* — new injection categories, tools, or sequence flows are added by extending
    `rules.yaml` / the tool registry, not by branching inside `RuleEngine.evaluate` or `DecisionEngine`.
  - *Liskov/Interface Segregation* — every tool implements the same narrow `BaseTool.execute(action_type,
    parameters) -> ToolResult` contract (see `app/services/tools/base.py`); nothing downstream needs to
    know which concrete tool it's calling.
  - *Dependency Inversion* — `RuleEngine`, `RiskEngine`, and `DecisionEngine` all depend on the
    `PolicyStore` abstraction for configuration rather than reading `rules.yaml` themselves.
- **Repository pattern** for data access: routes and services query through `app/database/repositories/`
  rather than building ad hoc SQLAlchemy queries inline wherever a row is needed, keeping query logic
  reusable and testable in isolation from HTTP concerns.
- **Schemas vs. models are separate.** `app/schemas/*.py` (Pydantic) is the wire contract; `app/database/
  models/*.py` (SQLAlchemy) is the persistence shape. Don't return ORM instances directly from a route
  without a `response_model` — FastAPI's `from_attributes = True` config on the schema base classes
  (`ORMBase`/`TimestampedORM` in `app/schemas/common.py`) handles the conversion.
- **Structured logging, not `print`.** Use `structlog.get_logger(...)` (see `AuditLogger` in
  `app/logger/audit/audit_logger.py`) so log lines are JSON and carry `correlation_id`/`agent_id`/etc. as
  structured fields, not string-interpolated text.
- **Type hints everywhere**; the codebase targets Python 3.12 and uses modern syntax (`str | None`,
  `list[dict]`) rather than `Optional`/`List` from `typing`.

## 3. Adding a new rule to `rules.yaml` and reloading it

The policy engine reads `backend/app/rules/config/rules.yaml` through `PolicyStore`
(`app/rules/engine/policy_loader.py`). To add a new parameter-level detection rule (the same shape
used for `sql_injection`, `prompt_injection`, `command_injection`, `xss`, `directory_traversal`,
`dangerous_keywords`):

1. Add an entry under `parameter_rules:` in `rules.yaml`:
   ```yaml
   parameter_rules:
     ssrf_attempt:
       enabled: true
       severity: high
       risk_weight: 55
       patterns:
         - "(?i)https?://(169\\.254\\.169\\.254|localhost|127\\.0\\.0\\.1)"
   ```
   `InjectionValidator.scan` (`app/rules/validators/injection.py`) will pick up any enabled entry under
   `parameter_rules` automatically — no Python code change is required for a pattern/keyword-based rule.
   Use `patterns` (regexes checked with `re.search` against every stringified parameter field) or
   `keywords` (case-insensitive substring match), or the special `large_payload` shape (`max_bytes`)
   for a size-based rule.
2. To add a brand-new *category* of rule that isn't pattern/keyword/size-based (e.g. a rule that needs
   custom logic), add a method to the relevant validator (`InjectionValidator` or `ScopeValidator`) or, if
   it doesn't fit either, a new validator class wired into `RuleEngine.evaluate`
   (`app/rules/engine/rule_engine.py`).
3. Reload the running policy without restarting the server:
   ```bash
   curl -X POST http://localhost:8000/api/v1/rules/reload -H "Authorization: Bearer $ADMIN_TOKEN"
   ```
   This calls `PolicyStore.reload()`, which re-reads the file, recomputes its SHA-256 `version_hash`, and
   atomically swaps in the new parsed config under an `asyncio.Lock` — in-flight requests using the old
   config finish with the old rules; new requests use the new ones.
4. Verify: `GET /api/v1/rules` reflects the database-backed `Rule` catalog (keep that table in sync if
   your organization also tracks rules there for audit purposes), and the `version_hash` returned by
   `/rules/reload` should change whenever the file's bytes change.

Other top-level sections you can extend the same way, with no code changes required for common cases:
`rate_limits` (add a new `scope`), `tools.allowed`/`tools.blocked`, `sequence_rules` (add a new named
flow with an ordered `steps` list), `permission_rules.department_restrictions`, `data_scope_rules`, and
`action_risk_scores`/`decision_thresholds`.

## 4. Adding a new tool to the tool registry

Tools live in `app/services/tools/` and are looked up by name through `app/services/tools/registry.py`.
To add, say, a Jira integration:

1. Create `app/services/tools/jira_tool.py` implementing the `BaseTool` contract:
   ```python
   from app.services.tools.base import BaseTool, ToolResult

   class JiraTool(BaseTool):
       name = "jira"

       async def execute(self, action_type: str, parameters: dict) -> ToolResult:
           # perform (or safely mock) the actual Jira call here
           ...
           return ToolResult(success=True, data={"issue_key": "ABC-123"}, error=None, metadata={})
   ```
   Tool implementations run *after* the WAF has already decided to allow/confirm the call — they should
   not re-implement authorization decisions, but they should still refuse obviously destructive raw
   operations as a last-resort safety net (see the module docstring in `base.py`).
2. Register it in `app/services/tools/registry.py`:
   ```python
   from app.services.tools.jira_tool import JiraTool

   _jira_tool = JiraTool()

   TOOL_REGISTRY: dict[str, BaseTool] = {
       ...,
       "jira": _jira_tool,
   }
   ```
3. Add `"jira"` to `tools.allowed` in `rules.yaml` (tools are default-blocked unless explicitly
   allow-listed or the allow-list is empty — see `check_tool_allowed` in
   `app/rules/engine/tool_rules.py`) and reload rules.
4. Grant specific agents access via `AgentPermission` rows (`tool_name: "jira"`, `allowed_actions: [...]`)
   — the tool being allow-listed at the policy level does not itself grant any agent access; agent
   permissions are still default-deny (see `docs/ARCHITECTURE.md`, "Why default-deny agent permissions").
5. Add unit tests under `backend/app/tests/unit/` for the tool's `execute` behavior and, if it
   introduces new parameter shapes worth scanning, security tests under `backend/app/tests/security/`
   (see `docs/TESTING.md`).

Note the registry's fallback behavior: `get_tool`/`execute_tool` never raise on an unknown tool name —
they fall back to `MockTool` — because whether a tool "exists" at the execution layer must never become
an implicit authorization decision; that decision belongs entirely to the pipeline stages upstream of
tool execution.

## 5. Running the test suite

```bash
cd backend
pytest
```

See `docs/TESTING.md` for how the suite is organized (`unit/`, `integration/`, `security/`), coverage
expectations, and what the security tests specifically probe for.
