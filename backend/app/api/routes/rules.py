from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.policy import Rule
from app.database.session import get_db
from app.rules.engine.policy_loader import get_policy_store
from app.schemas.policy import RuleResponse, RulesReloadResponse

router = APIRouter()


@router.get("/rules", response_model=list[RuleResponse])
async def list_rules(db: AsyncSession = Depends(get_db)) -> list[Rule]:
    result = await db.execute(select(Rule))
    return list(result.scalars().all())


@router.post("/rules/reload", response_model=RulesReloadResponse)
async def reload_rules() -> RulesReloadResponse:
    store = get_policy_store()
    await store.reload()
    rule_count = len(store.parameter_rules()) + len(store.sequence_rules())
    return RulesReloadResponse(
        reloaded=True,
        rule_count=rule_count,
        version_hash=store.version_hash,
    )
