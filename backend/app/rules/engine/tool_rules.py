from app.rules.engine.policy_loader import PolicyStore


def check_tool_allowed(policy_store: PolicyStore, tool: str) -> tuple[bool, str | None]:
    blocked = policy_store.blocked_tools()
    if tool in blocked:
        return False, f"Tool '{tool}' is explicitly blocked"

    allowed = policy_store.allowed_tools()
    if allowed and tool not in allowed:
        return False, f"Tool '{tool}' is not in the allowed tools list"

    return True, None


def check_department_permission(
    policy_store: PolicyStore, department: str | None, tool: str
) -> tuple[bool, str | None]:
    if not department:
        return True, None

    restrictions = policy_store.department_restrictions()
    dept_cfg = restrictions.get(department)
    if not dept_cfg:
        return True, None

    blocked_tools = dept_cfg.get("blocked_tools", []) or []
    if tool in blocked_tools:
        return False, f"Tool '{tool}' is blocked for department '{department}'"

    return True, None
