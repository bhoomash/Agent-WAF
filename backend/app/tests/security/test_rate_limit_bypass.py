import uuid

from app.rules.engine.policy_loader import get_policy_store


async def _admin_token(async_client):
    unique = uuid.uuid4().hex[:8]
    username = f"rlbadmin_{unique}"
    password = "SuperSecret123!"
    await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{username}@example.com",
            "username": username,
            "password": password,
            "full_name": "RL Admin",
            "role": "admin",
        },
    )
    login_resp = await async_client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    return login_resp.json()["access_token"]


async def test_varying_session_id_does_not_bypass_agent_scoped_limit(
    async_client, db_session, monkeypatch
):
    """An agent-scoped rate limit must hold even if the caller varies
    session_id on every request to try to dodge session-scoped limiting."""
    store = get_policy_store()
    monkeypatch.setitem(
        store.config,
        "rate_limits",
        [
            {"scope": "agent", "limit": 3, "window_seconds": 60},
            {"scope": "session", "limit": 1000, "window_seconds": 60},
        ],
    )

    admin_token = await _admin_token(async_client)
    unique = uuid.uuid4().hex[:8]
    resp = await async_client.post(
        "/api/v1/agent/register",
        json={"name": f"rlb-agent-{unique}", "description": None, "department": None},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    body = resp.json()
    agent_id, api_key = body["id"], body["api_key"]

    await async_client.post(
        "/api/v1/agent-permissions",
        json={
            "agent_id": agent_id,
            "tool_name": "read_database",
            "allowed_actions": ["read"],
            "scope": {},
            "is_allowed": True,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    decisions = []
    for _ in range(5):
        # A fresh, never-before-seen session_id on every single call.
        session_id = str(uuid.uuid4())
        resp = await async_client.post(
            "/api/v1/execute",
            json={
                "agent_id": agent_id,
                "session_id": session_id,
                "tool": "read_database",
                "action_type": "read",
                "parameters": {"table": "widgets"},
            },
            headers={"X-Agent-Id": agent_id, "X-Api-Key": api_key},
        )
        assert resp.status_code == 200
        decisions.append(resp.json()["decision"])

    assert decisions[:3] == ["allow", "allow", "allow"]
    assert all(d == "block" for d in decisions[3:]), decisions


async def test_two_agents_have_independent_rate_limit_buckets(async_client, monkeypatch):
    """Sanity check: the agent-scoped limiter buckets by agent id, so a
    second, distinct agent must not inherit an exhausted limit."""
    store = get_policy_store()
    monkeypatch.setitem(
        store.config,
        "rate_limits",
        [{"scope": "agent", "limit": 2, "window_seconds": 60}],
    )

    admin_token = await _admin_token(async_client)

    async def _make_agent():
        unique = uuid.uuid4().hex[:8]
        resp = await async_client.post(
            "/api/v1/agent/register",
            json={"name": f"rlb2-agent-{unique}", "description": None, "department": None},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        body = resp.json()
        agent_id, api_key = body["id"], body["api_key"]
        await async_client.post(
            "/api/v1/agent-permissions",
            json={
                "agent_id": agent_id,
                "tool_name": "read_database",
                "allowed_actions": ["read"],
                "scope": {},
                "is_allowed": True,
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        return agent_id, api_key

    agent_a_id, agent_a_key = await _make_agent()
    agent_b_id, agent_b_key = await _make_agent()

    async def _call(agent_id, api_key):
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
        return resp.json()["decision"]

    # Exhaust agent A's limit.
    assert await _call(agent_a_id, agent_a_key) == "allow"
    assert await _call(agent_a_id, agent_a_key) == "allow"
    assert await _call(agent_a_id, agent_a_key) == "block"

    # Agent B must still have its own fresh bucket.
    assert await _call(agent_b_id, agent_b_key) == "allow"
