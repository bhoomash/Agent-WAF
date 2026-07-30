from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_roles
from app.auth.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_api_key,
    hash_api_key,
    hash_password,
    hash_token,
    verify_api_key,
    verify_password,
    verify_token_hash,
)
from app.config.settings import get_settings
from app.database.models.enums import UserRole
from app.database.models.session import Session as SessionModel
from app.database.models.user import Agent, User
from app.database.session import get_db
from app.schemas.agent import AgentResponse
from app.schemas.auth import (
    AgentLoginRequest,
    AgentRegisterRequest,
    AgentRegisterResponse,
    RefreshTokenRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from jose import JWTError

router = APIRouter()

settings = get_settings()


async def _issue_token_pair(user: User, request: Request, db: AsyncSession) -> TokenResponse:
    access_token = create_access_token(subject=str(user.id), role=user.role.value)
    refresh_token = create_refresh_token(subject=str(user.id))

    session = SessionModel(
        user_id=user.id,
        refresh_token_hash=hash_token(refresh_token),
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
        revoked=False,
    )
    db.add(session)
    await db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/auth/register", response_model=UserResponse)
async def register(payload: UserRegisterRequest, db: AsyncSession = Depends(get_db)) -> User:
    result = await db.execute(
        select(User).where((User.email == payload.email) | (User.username == payload.username))
    )
    if result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email or username already exists",
        )

    user = User(
        email=payload.email,
        username=payload.username,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role=payload.role,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.post("/auth/login", response_model=TokenResponse)
async def login(payload: UserLoginRequest, request: Request, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    result = await db.execute(select(User).where(User.username == payload.username))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive user")

    return await _issue_token_pair(user, request, db)


@router.post("/auth/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshTokenRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> TokenResponse:
    invalid_token_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token"
    )

    try:
        decoded = decode_token(payload.refresh_token)
    except JWTError:
        raise invalid_token_exception

    if decoded.get("type") != "refresh":
        raise invalid_token_exception

    subject = decoded.get("sub")
    if subject is None:
        raise invalid_token_exception

    try:
        user_id = UUID(subject)
    except ValueError:
        raise invalid_token_exception

    result = await db.execute(
        select(SessionModel).where(
            SessionModel.user_id == user_id,
            SessionModel.revoked.is_(False),
        )
    )
    sessions = result.scalars().all()

    matching_session = next(
        (s for s in sessions if verify_token_hash(payload.refresh_token, s.refresh_token_hash)),
        None,
    )
    if matching_session is None:
        raise invalid_token_exception

    expires_at = matching_session.expires_at
    if expires_at.tzinfo is None:
        # Some backends (e.g. sqlite) don't preserve timezone info on
        # round-trip even for a DateTime(timezone=True) column; the value
        # is always written in UTC, so treat a naive value as UTC.
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        raise invalid_token_exception

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise invalid_token_exception

    matching_session.revoked = True
    db.add(matching_session)

    return await _issue_token_pair(user, request, db)


@router.post(
    "/agent/register",
    response_model=AgentRegisterResponse,
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.SECURITY_OFFICER))],
)
async def register_agent(payload: AgentRegisterRequest, db: AsyncSession = Depends(get_db)) -> AgentRegisterResponse:
    result = await db.execute(select(Agent).where(Agent.name == payload.name))
    if result.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="An agent with this name already exists")

    api_key = generate_api_key()
    agent = Agent(
        name=payload.name,
        description=payload.description,
        department=payload.department,
        api_key_hash=hash_api_key(api_key),
    )
    db.add(agent)
    await db.commit()
    await db.refresh(agent)

    return AgentRegisterResponse(id=agent.id, name=agent.name, api_key=api_key)


@router.post("/agent/login", response_model=TokenResponse)
async def login_agent(payload: AgentLoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    result = await db.execute(select(Agent).where(Agent.name == payload.name))
    agent = result.scalar_one_or_none()

    if agent is None or not verify_api_key(payload.api_key, agent.api_key_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid agent name or API key")
    if agent.status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Agent is not active")

    access_token = create_access_token(subject=str(agent.id), role=UserRole.AGENT.value)
    refresh_token = create_refresh_token(subject=str(agent.id))

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/agents", response_model=list[AgentResponse])
async def list_agents(
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> list[Agent]:
    result = await db.execute(select(Agent))
    return list(result.scalars().all())
