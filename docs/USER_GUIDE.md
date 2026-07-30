# User Guide

This guide is for the people operating Agent WAF day to day — security officers, administrators, and
auditors watching the dashboard, reviewing violations, and deciding what agents are allowed to do. It
assumes the stack is already running (see `docs/DEPLOYMENT.md`) and you have a dashboard login.

## 1. Registering an agent and issuing API keys

Every AI agent that will call `POST /api/v1/execute` must first be registered:

1. In the dashboard, go to **Agents → Register Agent** (or call `POST /api/v1/agent/register` directly
   — this endpoint requires the `admin` or `security_officer` role).
2. Provide a unique **name**, an optional **description**, and the agent's **department** (e.g. `finance`,
   `hr`, `marketing`) — department drives the department-level tool blocklists configured in
   `rules.yaml`.
3. On success, the API returns a **plaintext API key exactly once**. Copy it immediately and store it in
   your secrets manager or the agent's own configuration — Agent WAF only stores a hash of it
   (`api_key_hash`) and cannot show it to you again. If it's lost, you'll need to issue a new one (no key
   "recovery" is possible, by design — this is the same reasoning as password hashing).
4. The agent authenticates by exchanging its name + API key for a short-lived JWT via
   `POST /api/v1/agent/login`, or by presenting `X-Agent-Id`/`X-Api-Key` headers directly, depending on
   how your agent runtime is configured.
5. New agents start with `status: active` and `trust_score: 100`, but — importantly — **no tool access
   at all** until you grant it (see below). Registering an agent identifies it; it does not authorize
   it to do anything.

## 2. Setting agent permissions

Agent WAF is default-deny: an agent can call a tool/action only if there is an explicit permission grant
for that exact tool and action.

1. Go to **Agents → \[agent name\] → Permissions**, or call
   `POST /api/v1/agents/{agent_id}/permissions`.
2. Choose the **tool** (e.g. `read_database`, `email`, `slack`) and the **allowed actions** for that tool
   (`read`, `create`, `update`, `delete`, `delete_all`, `execute`) — grant only what the agent's actual
   job requires. A reporting agent, for example, should get `read_database` → `["read"]` and nothing
   else, not a blanket grant to every action.
3. Optionally set a **scope** (e.g. restrict a database tool to specific tables) — this is stored as
   free-form JSON alongside the grant and can be enforced by your data-scope rules
   (`data_scope_rules` in `rules.yaml`: max rows per query, max records per batch, max file size, max
   batch operations).
4. Revoke access at any time by setting `is_allowed: false` on the grant rather than deleting it — this
   preserves the audit trail of what was once granted.
5. Remember that a tool being globally allow-listed in `rules.yaml` (`tools.allowed`) is a separate,
   coarser gate than an agent's own permission grant — both must pass for a call to succeed. Department
   restrictions (`permission_rules.department_restrictions` in `rules.yaml`) are a third, independent
   gate: e.g. agents in the `hr` or `marketing` department are blocked from `finance_api` and
   `payroll_database` regardless of any per-agent grant.

## 3. Understanding the dashboard

The dashboard (`GET /api/v1/dashboard`, live-updated over the `/ws/dashboard` WebSocket channel) is
organized around these tiles and charts:

- **Total requests** — every call that hit `/execute`, regardless of outcome.
- **Allowed / Blocked / Confirmations required** — the three decision outcomes, counted separately, so
  you can see at a glance whether your policy is mostly transparent (high allow rate) or mostly
  intervening (high confirm/block rate).
- **Threats detected** — requests that were blocked or that tripped at least one injection-detection
  rule, a coarser "something bad was attempted" signal distinct from the raw block count.
- **Rate-limit violations** — requests rejected purely for exceeding a sliding-window limit (agent,
  user, session, or API-wide), independent of risk scoring.
- **Injection attempts** — requests where the parameter scanner matched a SQLi/prompt-injection/command-
  injection/XSS/directory-traversal/dangerous-keyword pattern.
- **Average response time** — mean pipeline latency in milliseconds; a sustained increase here is often
  the first sign of a Redis or Postgres slowdown.
- **Active sessions** — count of non-revoked, non-expired user sessions.
- **Policy hits** — requests where at least one rule matched, whether or not that request was ultimately
  allowed (a low-severity match can still result in `allow` once weighed into the overall risk score).
- **Top agents / Top tools** — highest-volume agents and tools, useful for spotting a runaway agent or an
  unexpectedly popular (and possibly risky) tool.
- **Top violations** — most frequently matched rule types, aggregated from `rule_violations` — a quick
  way to see whether your agents are mostly tripping `sql_injection` heuristics, `data_scope` limits, or
  something else.
- **Requests timeseries** — a rolling window of recent requests (decision + risk score per point), the
  raw feed the charts are built from.

## 4. Reading audit logs and violations

- **Audit logs** (`GET /api/v1/audit`, dashboard "Audit Logs" page) — one row per `/execute` call: who
  (agent/user/session), what (tool, action, parameters), the decision made, the risk score, which rules
  matched, and timing. Filter by `agent_id` or `decision` to investigate a specific agent or to review
  every block/confirm in a time range. Every audit row carries a `correlation_id` that ties it to the
  same request's `tool_executions` and `rule_violations` rows — use it to pull the complete picture of
  one call across all three tables.
- **Violations** (`GET /api/v1/violations`, dashboard "Violations" page) — one row per matched rule
  (a single request can produce multiple violation rows if it trips more than one rule). Each row shows
  the rule name/type, severity, the matched field and snippet, and the `agent_id` involved. This is the
  view to use when you want to know "what exactly did the injection scanner catch," as opposed to the
  audit log's "what was the overall outcome."
- **Tool execution log** (`GET /api/v1/logs`) — the lowest-level record, including attempts that were
  blocked before a tool ever ran (`status: blocked`) alongside ones that executed successfully or failed
  at the tool layer itself (`status: failed`, with `error_message` populated).

## 5. What each decision means, and handling a "confirm" request

Every `/execute` call resolves to exactly one of three decisions:

- **`allow`** — the risk score was below the auto-allow threshold (default `30`) and no hard-block
  condition (disallowed tool, sequence violation, missing permission, rate limit) applied. The tool ran
  immediately; no action is needed from you unless you're auditing after the fact.
- **`confirm`** (`awaiting_confirmation`) — the risk score fell in the confirmation band (default
  `30`–`60`). The call is paused — the tool has **not** run yet — pending a human decision. This is the
  system's way of routing genuinely ambiguous cases to a person instead of guessing. To resolve one:
  1. Find it in the dashboard's pending-confirmations view (or query `/execute` responses with
     `status: awaiting_confirmation` / cross-reference `/logs`).
  2. Review the request: which agent, which tool/action, what parameters, what risk score and which
     rules (if any) contributed to it.
  3. Approve or deny via `POST /api/v1/execute/confirm` with `{"correlation_id": "...", "approved":
     true|false, "approver_id": "<your user id>"}`. Approving executes the tool and returns its result;
     denying finalizes it as `blocked`.
  4. Treat repeated confirmations from the same agent for the same tool as a signal to either grant it
     an explicit permission (if the behavior is legitimate and expected) or lower its trust score /
     investigate it (if it isn't).
- **`block`** — either a hard-block condition applied (disallowed tool, out-of-order sequence step,
  missing agent permission, exceeded rate limit) or the risk score reached the block threshold (default
  `60`). The tool never ran. The response's `message` field states the specific reason. No action is
  required to "resolve" a block — it's a terminal outcome — but a spike in blocks from one agent
  warrants investigation (see Top Violations / Top Agents on the dashboard).

## 6. Configuring alerts

- **Alerts** (`alerts` table, pushed live over the `/ws/alerts` WebSocket channel) are raised for
  higher-signal events — e.g. a `critical`-severity rule violation, a sustained spike in blocks from one
  agent, or a rate-limit exhaustion pattern consistent with abuse — distinct from the routine
  audit-log/violation stream.
- Each alert has a **severity** (`info`, `warning`, `critical`), a **title/message**, a **source**
  (which subsystem raised it), and an optional `correlation_id` linking it back to the triggering
  request.
- Acknowledge an alert once it's been triaged so it stops showing as outstanding in the dashboard's
  alerts panel; acknowledgment records which user (`acknowledged_by`) handled it, preserving
  accountability.
- Notification delivery (`notifications` table) fans alerts out to configured channels — `slack`,
  `email`, or `websocket` — so critical events reach you even if you aren't actively watching the
  dashboard. Configure which severities route to which channel/recipient in your deployment's
  notification configuration (e.g. route `critical` alerts to both Slack and email, `warning` to Slack
  only, `info` to the dashboard/WebSocket feed only).
