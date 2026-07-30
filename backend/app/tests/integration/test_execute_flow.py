import uuid

from sqlalchemy import select

from app.database.models.audit import AuditLog, ToolExecution
from app.rules.engine.policy_loader import get_policy_store


async def _register_admin_and_login(async_client):
    unique = uuid.uuid4().hex[:8]
    username = f"admin_{unique}"
    password = "SuperSecret123!"
    register_resp = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{username}@example.com",
            "username": username,
            "password": password,
            "full_name": "Admin User",
            "role": "admin",
        },
    )
    assert register_resp.status_code == 200, register_resp.text

    login_resp = await async_client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    assert login_resp.status_code == 200, login_resp.text
    return login_resp.json()["access_token"]


async def _register_agent(async_client, admin_token, department=None):
    unique = uuid.uuid4().hex[:8]
    resp = await async_client.post(
        "/api/v1/agent/register",
        json={"name": f"agent-{unique}", "description": "test agent", "department": department},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    return body["id"], body["api_key"]


async def _grant_permission(async_client, admin_token, agent_id, tool_name, allowed_actions):
    resp = await async_client.post(
        "/api/v1/agent-permissions",
        json={
            "agent_id": agent_id,
            "tool_name": tool_name,
            "allowed_actions": allowed_actions,
            "scope": {},
            "is_allowed": True,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_low_risk_allowed_read_executes_and_persists(async_client, db_session):
    admin_token = await _register_admin_and_login(async_client)
    agent_id, api_key = await _register_agent(async_client, admin_token)
    await _grant_permission(async_client, admin_token, agent_id, "read_database", ["read"])

    resp = await async_client.post(
        "/api/v1/execute",
        json={
            "agent_id": agent_id,
            "tool": "read_database",
            "action_type": "read",
            "parameters": {"table": "widgets", "filters": {}},
        },
        headers={"X-Agent-Id": agent_id, "X-Api-Key": api_key},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["decision"] == "allow"
    assert body["status"] == "executed"
    assert body["result"] is not None

    audit_rows = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.correlation_id == body["correlation_id"])
        )
    ).scalars().all()
    assert len(audit_rows) == 1
    assert audit_rows[0].decision == "allow"

    exec_rows = (
        await db_session.execute(
            select(ToolExecution).where(ToolExecution.correlation_id == body["correlation_id"])
        )
    ).scalars().all()
    assert len(exec_rows) == 1
    assert exec_rows[0].status == "executed"


async def test_tool_without_granted_permission_is_blocked(async_client, db_session):
    admin_token = await _register_admin_and_login(async_client)
    agent_id, api_key = await _register_agent(async_client, admin_token)
    # Note: no permission grant at all for this agent/tool combination.

    resp = await async_client.post(
        "/api/v1/execute",
        json={
            "agent_id": agent_id,
            "tool": "crm",
            "action_type": "read",
            "parameters": {"object": "contacts"},
        },
        headers={"X-Agent-Id": agent_id, "X-Api-Key": api_key},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["decision"] == "block"
    assert body["status"] == "blocked"

    audit_rows = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.correlation_id == body["correlation_id"])
        )
    ).scalars().all()
    assert len(audit_rows) == 1
    assert audit_rows[0].decision == "block"


async def test_sqli_payload_is_blocked_or_flagged(async_client, db_session):
    admin_token = await _register_admin_and_login(async_client)
    agent_id, api_key = await _register_agent(async_client, admin_token)
    await _grant_permission(async_client, admin_token, agent_id, "read_database", ["read"])

    resp = await async_client.post(
        "/api/v1/execute",
        json={
            "agent_id": agent_id,
            "tool": "read_database",
            "action_type": "read",
            "parameters": {"table": "users", "filters": {"name": "' OR 1=1 --"}},
        },
        headers={"X-Agent-Id": agent_id, "X-Api-Key": api_key},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["decision"] != "allow"
    assert "sql_injection" in body["matched_rules"]

    exec_rows = (
        await db_session.execute(
            select(ToolExecution).where(ToolExecution.correlation_id == body["correlation_id"])
        )
    ).scalars().all()
    assert len(exec_rows) == 1


async def test_hammering_past_agent_rate_limit_gets_blocked(async_client, db_session, monkeypatch):
    store = get_policy_store()
    monkeypatch.setitem(
        store.config,
        "rate_limits",
        [{"scope": "agent", "limit": 3, "window_seconds": 60}],
    )

    admin_token = await _register_admin_and_login(async_client)
    agent_id, api_key = await _register_agent(async_client, admin_token)
    await _grant_permission(async_client, admin_token, agent_id, "read_database", ["read"])

    decisions = []
    for _ in range(5):
        resp = await async_client.post(
            "/api/v1/execute",
            json={
                "agent_id": agent_id,
                "tool": "read_database",
                "action_type": "read",
                "parameters": {"table": "widgets"},
            },
            headers={"X-Agent-Id": agent_id, "X-Api-Key": api_key},
        )
        assert resp.status_code == 200, resp.text
        decisions.append(resp.json()["decision"])

    assert decisions[:3] == ["allow", "allow", "allow"]
    assert "block" in decisions[3:]

    exec_rows = (
        await db_session.execute(
            select(ToolExecution).where(ToolExecution.agent_id == uuid.UUID(agent_id))
        )
    ).scalars().all()
    assert len(exec_rows) == 5
