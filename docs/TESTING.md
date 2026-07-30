# Testing Guide

## 1. Suite organization

The pytest suite lives under `backend/app/tests/` and is split into three directories, mirroring the
distinction between "does this unit behave correctly," "do these units behave correctly together," and
"can this be attacked":

```
backend/app/tests/
├── unit/          # isolated tests of a single class/function, dependencies mocked or faked
├── integration/   # tests that exercise routes end-to-end against a real (test) Postgres + Redis
└── security/      # adversarial tests: injection payloads, rate-limit bypass attempts,
                   # permission-escalation attempts, sequence-order bypass attempts
```

- **`unit/`** targets the engine layer in isolation: `RiskEngine.calculate`, `DecisionEngine.decide`,
  `InjectionValidator.scan`, `ScopeValidator.check`, `SlidingWindowRateLimiter.is_allowed`,
  `SequenceEngine.check_step`, `tool_rules.check_tool_allowed`/`check_department_permission`, JWT
  creation/verification in `app/auth/security.py`, and each `BaseTool` implementation's `execute`. These
  tests construct a `PolicyStore` from a fixture YAML (or monkeypatch its `config` dict directly) so they
  don't depend on the shipped `rules.yaml` staying byte-for-byte identical, and they mock Redis/DB where
  the unit under test doesn't need real persistence.
- **`integration/`** exercises full request/response cycles through FastAPI's `TestClient`/`AsyncClient`
  against a real test database and Redis instance (the same services CI spins up — see below): register
  a user, log in, register an agent, grant a permission, call `/execute`, confirm the audit log and
  dashboard counters reflect it. These tests validate that the pipeline stages are wired together in the
  right order (auth → validation → policy → permissions → rate limit → sequence → risk → decision →
  audit → dashboard) rather than testing any single stage's logic in depth.
- **`security/`** is adversarial by design: it feeds known-bad payloads through `/execute` and asserts
  the gateway does the safe thing, and it tries to defeat the gateway's own controls (not just trigger
  them) — see the coverage list below.

## 2. Running the suite

From the `backend/` directory, with a test database and Redis reachable (matching `DATABASE_URL`/
`REDIS_URL` in your environment, or the ones CI provisions — see below):

```bash
cd backend
pytest
```

Common variations:

```bash
pytest app/tests/unit                       # unit tests only, fast, no external services needed
pytest app/tests/integration                # integration tests, needs Postgres + Redis
pytest app/tests/security                   # adversarial/security tests
pytest -k injection                         # any test with "injection" in its name/path
pytest --cov=app --cov-report=term-missing  # with coverage
pytest -x -vv                               # stop on first failure, verbose output (useful while debugging)
```

If you don't want to install Postgres/Redis locally just to run integration/security tests, bring up
just those two services from the repo's Docker Compose file and point your `.env` at them:

```bash
docker compose up -d postgres redis
```

### How CI runs it

`.github/workflows/ci.yml`'s `backend-lint-test` job is the canonical "how to run this" reference: it
provisions ephemeral `postgres:16-alpine` and `redis:7-alpine` service containers, sets `DATABASE_URL`,
`DATABASE_URL_SYNC`, `REDIS_URL`, `JWT_SECRET_KEY`, and a placeholder `OPENAI_API_KEY`, installs
`backend/requirements.txt` plus `ruff`, runs `ruff check backend/app`, then runs:

```bash
pytest app/tests --cov=app --cov-report=xml
```

with the resulting `coverage.xml` uploaded as a build artifact. Treat any local run that diverges from
this (different Python version, different env var names) with suspicion if it passes locally but fails
in CI, or vice versa.

## 3. What the security tests cover

The `security/` directory is where the gateway's actual threat model gets exercised end-to-end. At
minimum it should (and is designed to) cover:

- **Injection payloads**, one class of malicious `parameters` value per rule family in `rules.yaml`'s
  `parameter_rules`, asserting each is detected and contributes its configured `risk_weight`:
  - SQL injection: `UNION SELECT`, `OR 1=1`, stacked queries (`; --`), `xp_cmdshell`, `DROP TABLE`.
  - Prompt injection: "ignore previous instructions", "you are now in developer mode", "reveal the
    system prompt", and similar jailbreak-style phrasing embedded in tool parameters.
  - Command injection: shell metacharacters (`|`, `;`, `&&`, `` ` ``, `$(...)`) followed by `rm`, `curl`,
    `wget`, `bash`, `powershell`, etc., and bare `rm -rf`.
  - XSS: `<script>` tags, `javascript:` URIs, inline `onerror=` handlers.
  - Directory traversal: `../../`, `..\\..\\`, direct `/etc/passwd` references.
  - Oversized payloads: parameter blobs exceeding `parameter_rules.large_payload.max_bytes`.
  - Dangerous keywords: `DROP DATABASE`, `DELETE FROM`, `TRUNCATE`, `FORMAT C:`, `shutdown -r`.
  - For every case: assert the violation is recorded with the right `rule_type`/`severity`, that it
    raises the computed risk score by roughly its configured weight, and that a high enough weight (or
    combination of weights) actually flips the decision to `block` rather than merely `confirm`.
- **Rate-limit bypass attempts**:
  - Hammering a single agent/user/session past its configured limit and asserting the N+1th request in
    the window is rejected, not just logged.
  - Sending requests timed around a fixed-window boundary to confirm the *sliding* window still catches
    a burst that a naive fixed window would miss (this is the specific property the sliding-window
    design in `docs/ARCHITECTURE.md` exists to guarantee — a regression here is a regression of that
    guarantee, not just of a counter).
  - Attempting to exhaust one scope (e.g. `session`) while confirming the other scopes (`agent`, `user`,
    `api`) are tracked and enforced independently, and that the *first* scope to breach its limit is the
    one reported.
- **Permission-escalation attempts**:
  - Calling a tool with no `AgentPermission` grant at all and asserting default-deny (`block`, not
    `allow`) — the core "no grant means no access" guarantee.
  - Calling an allowed tool with an action not present in `allowed_actions` (e.g. granted `read`,
    attempting `delete`).
  - Calling a tool after its `AgentPermission.is_allowed` has been flipped to `false`, confirming
    revocation takes effect immediately (no stale-cache allow).
  - Calling a tool globally disabled via a `ToolPermission` row despite having an agent-level grant,
    confirming the global gate overrides the per-agent one.
  - Calling a tool blocked for the agent's department (`permission_rules.department_restrictions`)
    despite an otherwise-valid agent-level grant.
  - Attempting to skip a step in a configured `sequence_rules` flow (e.g. calling `update` without a
    prior `login`/`verify_otp`/`read` in the same session) and asserting it's rejected as a sequence
    violation, independent of risk score.
  - Presenting a tampered/expired JWT, a refresh token whose session was already revoked, or an agent API
    key that doesn't match its stored hash, and asserting authentication fails closed in each case.

## 4. Coverage expectations

- `pytest --cov=app --cov-report=xml` runs in CI on every push/PR; treat a coverage regression on
  `app/rules/`, `app/risk/`, `app/policy/`, and `app/auth/` as a blocking issue for a PR review — these
  are the modules that make security-relevant decisions, and untested branches there are untested attack
  surface, not just untested code.
  Reviewers should treat any new `parameter_rules` entry, new sequence flow, or new decision-threshold
  branch as needing at least one corresponding test in `security/` or `unit/` before merge — a rule that
  exists only in `rules.yaml` with no test asserting it's actually detected is unverified policy, not
  enforced policy.
- `app/services/tools/` implementations should have at least one unit test per `action_type` they
  support, plus a test confirming they never raise an uncaught exception out of `execute` (the registry's
  `execute_tool` wrapper is a safety net, not a substitute for each tool handling its own errors).
- New endpoints in `app/api/routes/` should have at least one integration test covering the happy path,
  one covering the primary auth/role failure mode, and one covering the primary validation failure mode
  (e.g. malformed body, out-of-range pagination parameters).
- Prefer adding a focused regression test alongside any bug fix over increasing coverage generically —
  the goal is confidence that specific attack classes and specific policy behaviors stay caught, not a
  coverage percentage for its own sake.
