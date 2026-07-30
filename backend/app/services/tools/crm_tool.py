"""Mock CRM tool.

Simulates read/create/update contact records against an in-memory store
keyed by contact id, following the same pattern as DatabaseTool but
simplified to a single "contacts" collection.
"""

from __future__ import annotations

import itertools
from typing import Any

from app.services.tools.base import BaseTool, ToolResult

_CONTACTS: dict[str, dict[str, Any]] = {}
_ID_COUNTER = itertools.count(1)


class CrmTool(BaseTool):
    """Mock CRM operations against an in-memory contact store."""

    name = "crm"

    async def execute(self, action_type: str, parameters: dict) -> ToolResult:
        if action_type == "read":
            contact_id = parameters.get("id")
            if contact_id is not None:
                contact = _CONTACTS.get(str(contact_id))
                if contact is None:
                    return ToolResult(
                        success=False,
                        data=None,
                        error=f"Contact '{contact_id}' not found.",
                        metadata={"action_type": action_type},
                    )
                return ToolResult(
                    success=True,
                    data={"contact": contact},
                    error=None,
                    metadata={"action_type": action_type},
                )
            filters = parameters.get("filters", {}) or {}
            results = [
                c
                for c in _CONTACTS.values()
                if all(c.get(k) == v for k, v in filters.items())
            ]
            return ToolResult(
                success=True,
                data={"contacts": results, "count": len(results)},
                error=None,
                metadata={"action_type": action_type},
            )

        if action_type == "create":
            data = parameters.get("data", {}) or {}
            contact_id = str(data.get("id") or next(_ID_COUNTER))
            contact = {**data, "id": contact_id}
            _CONTACTS[contact_id] = contact
            return ToolResult(
                success=True,
                data={"contact": contact},
                error=None,
                metadata={"action_type": action_type},
            )

        if action_type == "update":
            contact_id = parameters.get("id")
            if contact_id is None:
                return ToolResult(
                    success=False,
                    data=None,
                    error="Missing required parameter 'id' for update.",
                    metadata={"action_type": action_type},
                )
            contact_id = str(contact_id)
            contact = _CONTACTS.get(contact_id)
            if contact is None:
                return ToolResult(
                    success=False,
                    data=None,
                    error=f"Contact '{contact_id}' not found.",
                    metadata={"action_type": action_type},
                )
            contact.update(parameters.get("data", {}) or {})
            return ToolResult(
                success=True,
                data={"contact": contact},
                error=None,
                metadata={"action_type": action_type},
            )

        if action_type == "delete":
            contact_id = parameters.get("id")
            if contact_id is None:
                return ToolResult(
                    success=False,
                    data=None,
                    error="Missing required parameter 'id' for delete.",
                    metadata={"action_type": action_type},
                )
            contact_id = str(contact_id)
            removed = _CONTACTS.pop(contact_id, None)
            return ToolResult(
                success=removed is not None,
                data={"deleted": removed is not None},
                error=None if removed is not None else f"Contact '{contact_id}' not found.",
                metadata={"action_type": action_type},
            )

        return ToolResult(
            success=False,
            data=None,
            error=f"Unsupported action_type '{action_type}' for CrmTool.",
            metadata={"action_type": action_type},
        )
