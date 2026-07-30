import asyncio
import uuid


async def _register_user(async_client, role="developer", password="SuperSecret123!"):
    unique = uuid.uuid4().hex[:8]
    username = f"user_{unique}"
    resp = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{username}@example.com",
            "username": username,
            "password": password,
            "full_name": "Test User",
            "role": role,
        },
    )
    assert resp.status_code == 200, resp.text
    return username, password


async def test_register_login_refresh_rotation(async_client):
    username, password = await _register_user(async_client)

    login_resp = await async_client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    assert login_resp.status_code == 200
    tokens = login_resp.json()
    assert tokens["access_token"]
    assert tokens["refresh_token"]

    # JWTs here are minted with second-resolution `iat`/`exp` claims and no
    # unique jti, so two tokens for the same subject issued within the same
    # wall-clock second are byte-identical. Sleep across the second boundary
    # so the rotation actually produces a distinguishable token pair instead
    # of flaking under fast, back-to-back test execution.
    await asyncio.sleep(1.1)

    refresh_resp = await async_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh_resp.status_code == 200
    new_tokens = refresh_resp.json()
    assert new_tokens["access_token"] != tokens["access_token"]
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    # The old (rotated-out) refresh token must now be rejected.
    reuse_resp = await async_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert reuse_resp.status_code == 401


async def test_invalid_login_rejected(async_client):
    username, password = await _register_user(async_client)
    resp = await async_client.post(
        "/api/v1/auth/login", json={"username": username, "password": "WrongPassword123"}
    )
    assert resp.status_code == 401


async def test_garbage_refresh_token_rejected(async_client):
    resp = await async_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": "not.a.valid.token"}
    )
    assert resp.status_code == 401


async def test_rbac_blocks_non_admin_from_agent_register(async_client):
    username, password = await _register_user(async_client, role="developer")
    login_resp = await async_client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    token = login_resp.json()["access_token"]

    resp = await async_client.post(
        "/api/v1/agent/register",
        json={"name": f"agent-{uuid.uuid4().hex[:8]}", "description": None, "department": None},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


async def test_rbac_allows_admin_to_register_agent(async_client):
    username, password = await _register_user(async_client, role="admin")
    login_resp = await async_client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    token = login_resp.json()["access_token"]

    resp = await async_client.post(
        "/api/v1/agent/register",
        json={"name": f"agent-{uuid.uuid4().hex[:8]}", "description": None, "department": None},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["api_key"]


async def test_no_auth_header_rejected(async_client):
    resp = await async_client.post(
        "/api/v1/agent/register",
        json={"name": f"agent-{uuid.uuid4().hex[:8]}", "description": None, "department": None},
    )
    assert resp.status_code == 401
