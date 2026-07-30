from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator

import fakeredis.aioredis
import httpx
import pytest
from sqlalchemy import VARCHAR
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool

# ---------------------------------------------------------------------------
# Register sqlite-compatible DDL compilation for postgres-only column types
# (JSONB, UUID, ENUM) used throughout app/database/models. This must happen
# before Base.metadata.create_all() runs against a sqlite engine.
# ---------------------------------------------------------------------------


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):  # noqa: ANN001, ANN201
    return "JSON"


@compiles(PgUUID, "sqlite")
def _compile_uuid_sqlite(type_, compiler, **kw):  # noqa: ANN001, ANN201
    return "CHAR(36)"


@compiles(PgEnum, "sqlite")
def _compile_enum_sqlite(type_, compiler, **kw):  # noqa: ANN001, ANN201
    return compiler.visit_VARCHAR(VARCHAR(50), **kw)


import app.database.models  # noqa: E402  (import after compiler registration)
from app.auth.security import generate_api_key, hash_api_key, hash_password  # noqa: E402
from app.database.models.enums import UserRole  # noqa: E402
from app.database.models.permission import AgentPermission  # noqa: E402
from app.database.models.user import Agent, User  # noqa: E402
from app.database.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
async def test_engine():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


@pytest.fixture
async def db_session(test_engine) -> AsyncGenerator:
    connection = await test_engine.connect()
    trans = await connection.begin()

    session_factory = async_sessionmaker(
        bind=connection,
        expire_on_commit=False,
        autoflush=False,
        join_transaction_mode="create_savepoint",
    )
    session = session_factory()

    async def _override_get_db():
        yield session

    app.dependency_overrides[get_db] = _override_get_db

    try:
        yield session
    finally:
        app.dependency_overrides.pop(get_db, None)
        await session.close()
        if trans.is_active:
            await trans.rollback()
        await connection.close()


@pytest.fixture
async def redis_client(monkeypatch):
    fake = fakeredis.aioredis.FakeRedis(decode_responses=True)

    # Several modules resolve get_redis() as a module-level singleton getter
    # (not via FastAPI Depends), binding the name into their own namespace at
    # import time. Patch each call-site's imported reference and reset any
    # singleton object that was already constructed against the real client.
    import app.api.routes.dashboard as dashboard_route
    import app.api.routes.execute as execute_route
    import app.database.redis_client as redis_client_module
    import app.logger.audit.dashboard_updater as dashboard_updater_module
    import app.rules.engine.rule_engine as rule_engine_module

    def _get_fake():
        return fake

    monkeypatch.setattr(redis_client_module, "get_redis", _get_fake)
    monkeypatch.setattr(execute_route, "get_redis", _get_fake)
    monkeypatch.setattr(dashboard_route, "get_redis", _get_fake)
    monkeypatch.setattr(dashboard_updater_module, "get_redis", _get_fake)
    monkeypatch.setattr(rule_engine_module, "get_redis", _get_fake)

    # Reset singletons that may have already been built against the real
    # (unreachable) redis client so they get rebuilt using the fake one.
    monkeypatch.setattr(rule_engine_module, "_rule_engine", None)
    monkeypatch.setattr(dashboard_updater_module, "_dashboard_updater", None)

    try:
        yield fake
    finally:
        await fake.flushall()
        await fake.aclose()


@pytest.fixture(autouse=True)
def _reset_policy_singletons(monkeypatch):
    """Ensure decision/risk engine singletons are fresh for every test so
    that policy-store mutations (e.g. the rules-reload test) are visible."""
    import app.policy.decision_engine as decision_engine_module
    import app.risk.risk_engine as risk_engine_module

    monkeypatch.setattr(decision_engine_module, "_decision_engine", None)
    monkeypatch.setattr(risk_engine_module, "_risk_engine", None)
    yield


@pytest.fixture
async def async_client(db_session, redis_client) -> AsyncGenerator[httpx.AsyncClient, None]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


# ---------------------------------------------------------------------------
# Factory fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def create_user(db_session):
    async def _create(
        *,
        email: str | None = None,
        username: str | None = None,
        password: str = "SuperSecret123!",
        role: UserRole = UserRole.DEVELOPER,
        full_name: str | None = "Test User",
        is_active: bool = True,
    ) -> User:
        unique = uuid.uuid4().hex[:8]
        user = User(
            email=email or f"user-{unique}@example.com",
            username=username or f"user_{unique}",
            hashed_password=hash_password(password),
            full_name=full_name,
            role=role,
            is_active=is_active,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        user._plaintext_password = password  # type: ignore[attr-defined]
        return user

    return _create


@pytest.fixture
def create_agent(db_session):
    async def _create(
        *,
        name: str | None = None,
        department: str | None = None,
        status: str = "active",
        trust_score: int = 100,
    ) -> tuple[Agent, str]:
        unique = uuid.uuid4().hex[:8]
        api_key = generate_api_key()
        agent = Agent(
            name=name or f"agent-{unique}",
            description="test agent",
            department=department,
            api_key_hash=hash_api_key(api_key),
            status=status,
            trust_score=trust_score,
        )
        db_session.add(agent)
        await db_session.commit()
        await db_session.refresh(agent)
        return agent, api_key

    return _create


@pytest.fixture
def create_agent_permission(db_session):
    async def _create(
        *,
        agent_id,
        tool_name: str,
        allowed_actions: list[str],
        scope: dict | None = None,
        is_allowed: bool = True,
    ) -> AgentPermission:
        permission = AgentPermission(
            agent_id=agent_id,
            tool_name=tool_name,
            allowed_actions=allowed_actions,
            scope=scope or {},
            is_allowed=is_allowed,
        )
        db_session.add(permission)
        await db_session.commit()
        await db_session.refresh(permission)
        return permission

    return _create
