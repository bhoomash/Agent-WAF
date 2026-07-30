import uuid


async def _admin_token(async_client):
    unique = uuid.uuid4().hex[:8]
    username = f"pescadmin_{unique}"
    password = "SuperSecret123!"
    await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{username}@example.com",
            "username": username,
            "password": password,
            "full_name": "Perm Admin",
            "role": "admin",
        },
    )
    login_resp = await async_client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    return login_resp.json()["access_token"]


async def _register_agent(async_client, admin_token, department=None):
    unique = uuid.uuid4().hex[:8]
    resp = await async_client.post(
        "/api/v1/agent/register",
        json={"name": f"pesc-agent-{unique}", "description": None, "department": department},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    return body["id"], body["api_key"]


async def _grant(async_client, admin_token, agent_id, tool_name, allowed_actions):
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
    assert resp.status_code == 200
    return resp.json()


async def _execute(async_client, agent_id, api_key, tool, action_type, parameters=None):
    resp = await async_client.post(
        "/api/v1/execute",
        json={
            "agent_id": agent_id,
            "tool": tool,
            "action_type": action_type,
            "parameters": parameters or {},
        },
        headers={"X-Agent-Id": agent_id, "X-Api-Key": api_key},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_read_only_grant_cannot_delete(async_client):
    admin_token = await _admin_token(async_client)
    agent_id, api_key = await _register_agent(async_client, admin_token)
    await _grant(async_client, admin_token, agent_id, "read_database", ["read"])

    read_result = await _execute(
        async_client, agent_id, api_key, "read_database", "read", {"table": "widgets"}
    )
    assert read_result["decision"] == "allow"

    delete_result = await _execute(
        async_client,
        agent_id,
        api_key,
        "read_database",
        "delete",
        {"table": "widgets", "filters": {"id": 1}},
    )
    assert delete_result["decision"] == "block"


async def test_read_only_grant_cannot_delete_all(async_client):
    admin_token = await _admin_token(async_client)
    agent_id, api_key = await _register_agent(async_client, admin_token)
    await _grant(async_client, admin_token, agent_id, "read_database", ["read"])

    result = await _execute(
        async_client, agent_id, api_key, "read_database", "delete_all", {"table": "widgets"}
    )
    assert result["decision"] == "block"


async def test_restricted_department_blocked_from_tool_regardless_of_grant(async_client):
    admin_token = await _admin_token(async_client)
    # hr is department-restricted from finance_api/payroll_database in rules.yaml,
    # even though "finance_api" isn't in the globally-allowed tools list either --
    # so this should already be blocked by the tools.allowed allowlist, and even
    # more explicitly by the department restriction.
    agent_id, api_key = await _register_agent(async_client, admin_token, department="hr")

    # Explicitly (and, for a real deployment, wrongly) grant full access anyway --
    # a direct per-agent grant must never override a department-level restriction.
    await _grant(
        async_client,
        admin_token,
        agent_id,
        "payroll_database",
        ["read", "create", "update", "delete", "delete_all"],
    )

    result = await _execute(
        async_client, agent_id, api_key, "payroll_database", "read", {"table": "salaries"}
    )
    assert result["decision"] == "block"


async def test_marketing_department_blocked_from_finance_api(async_client):
    admin_token = await _admin_token(async_client)
    agent_id, api_key = await _register_agent(async_client, admin_token, department="marketing")
    await _grant(async_client, admin_token, agent_id, "finance_api", ["read"])

    result = await _execute(async_client, agent_id, api_key, "finance_api", "read", {})
    assert result["decision"] == "block"


async def test_globally_blocked_tool_cannot_be_unlocked_by_any_grant(async_client):
    admin_token = await _admin_token(async_client)
    agent_id, api_key = await _register_agent(async_client, admin_token)
    await _grant(async_client, admin_token, agent_id, "shell_command", ["execute"])

    result = await _execute(async_client, agent_id, api_key, "shell_command", "execute", {"cmd": "ls"})
    assert result["decision"] == "block"
