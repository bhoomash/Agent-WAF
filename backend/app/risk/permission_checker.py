from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.permission import AgentPermission, ToolPermission


async def check_agent_permission(
    db: AsyncSession, agent_id: str, tool: str, action_type: str
) -> tuple[bool, str | None]:
    tool_permission_result = await db.execute(
        select(ToolPermission).where(
            ToolPermission.tool_name == tool,
            ToolPermission.action_type == action_type,
        )
    )
    tool_permission = tool_permission_result.scalar_one_or_none()
    if tool_permission is not None and not tool_permission.is_allowed:
        return False, f"tool '{tool}' action '{action_type}' is globally disabled"

    agent_permission_result = await db.execute(
        select(AgentPermission).where(
            AgentPermission.agent_id == agent_id,
            AgentPermission.tool_name == tool,
        )
    )
    agent_permission = agent_permission_result.scalar_one_or_none()

    if agent_permission is None:
        return False, "no permission grant for this agent/tool"

    if not agent_permission.is_allowed:
        return False, f"agent permission for tool '{tool}' is revoked"

    if action_type not in (agent_permission.allowed_actions or []):
        return False, f"action '{action_type}' is not in the allowed actions for tool '{tool}'"

    return True, None
