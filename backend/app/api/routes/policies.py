from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_roles
from app.database.models.enums import UserRole
from app.database.models.policy import Policy
from app.database.session import get_db
from app.schemas.policy import PolicyCreate, PolicyResponse

router = APIRouter()


@router.get("/policies", response_model=list[PolicyResponse], dependencies=[Depends(get_current_user)])
async def list_policies(db: AsyncSession = Depends(get_db)) -> list[Policy]:
    result = await db.execute(select(Policy).order_by(Policy.created_at.desc()))
    return list(result.scalars().all())


@router.post(
    "/policies",
    response_model=PolicyResponse,
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.SECURITY_OFFICER))],
)
async def create_policy(payload: PolicyCreate, db: AsyncSession = Depends(get_db)) -> Policy:
    policy = Policy(
        name=payload.name,
        description=payload.description,
        definition=payload.definition,
        is_active=payload.is_active,
    )
    db.add(policy)
    await db.commit()
    await db.refresh(policy)
    return policy
