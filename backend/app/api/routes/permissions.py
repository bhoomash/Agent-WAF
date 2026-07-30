from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_roles
from app.database.models.enums import UserRole
from app.database.models.permission import AgentPermission
from app.database.session import get_db
from app.schemas.agent import AgentPermissionCreate, AgentPermissionResponse

router = APIRouter()


@router.get(
    "/agent-permissions",
    response_model=list[AgentPermissionResponse],
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.SECURITY_OFFICER, UserRole.AUDITOR))],
)
async def list_agent_permissions(db: AsyncSession = Depends(get_db)) -> list[AgentPermission]:
    result = await db.execute(select(AgentPermission).order_by(AgentPermission.created_at.desc()))
    return list(result.scalars().all())


@router.post(
    "/agent-permissions",
    response_model=AgentPermissionResponse,
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.SECURITY_OFFICER))],
)
async def grant_agent_permission(
    payload: AgentPermissionCreate, db: AsyncSession = Depends(get_db)
) -> AgentPermission:
    permission = AgentPermission(
        agent_id=payload.agent_id,
        tool_name=payload.tool_name,
        allowed_actions=payload.allowed_actions,
        scope=payload.scope,
        is_allowed=payload.is_allowed,
    )
    db.add(permission)
    await db.commit()
    await db.refresh(permission)
    return permission
