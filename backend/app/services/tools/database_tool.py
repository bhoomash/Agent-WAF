"""Simulated relational database tool.

Backed by an in-memory dict-of-lists "table" store. Not persistent, not
shared across processes -- purely for exercising the tool-execution
pipeline in a safe, self-contained way.
"""

from __future__ import annotations

import itertools
from typing import Any

from app.services.tools.base import BaseTool, ToolResult

# module-level in-memory store: table name -> list of row dicts
_STORE: dict[str, list[dict[str, Any]]] = {}
_ID_COUNTER = itertools.count(1)


def _matches(row: dict[str, Any], filters: dict[str, Any]) -> bool:
    return all(row.get(key) == value for key, value in filters.items())


class DatabaseTool(BaseTool):
    """Simulates read/create/update/delete against an in-memory table store."""

    name = "database"

    async def execute(self, action_type: str, parameters: dict) -> ToolResult:
        table = parameters.get("table")
        if not table:
            return ToolResult(
                success=False,
                data=None,
                error="Missing required parameter 'table'.",
                metadata={"action_type": action_type},
            )

        # Last-resort safety net: refuse raw unscoped drops.
        if action_type in ("delete_all", "drop", "truncate"):
            return ToolResult(
                success=False,
                data=None,
                error=(
                    f"Refusing unscoped destructive action '{action_type}'. "
                    "Use 'delete' with explicit 'filters' instead."
                ),
                metadata={"action_type": action_type, "table": table},
            )

        if action_type == "delete" and not parameters.get("filters"):
            return ToolResult(
                success=False,
                data=None,
                error="Refusing 'delete' without scoping 'filters'.",
                metadata={"action_type": action_type, "table": table},
            )

        rows = _STORE.setdefault(table, [])

        if action_type == "read":
            filters = parameters.get("filters", {}) or {}
            limit = parameters.get("limit")
            results = [row for row in rows if _matches(row, filters)]
            if isinstance(limit, int) and limit >= 0:
                results = results[:limit]
            return ToolResult(
                success=True,
                data={"rows": results, "count": len(results)},
                error=None,
                metadata={"action_type": action_type, "table": table},
            )

        if action_type == "create":
            new_row = dict(parameters.get("data", {}) or {})
            new_row.setdefault("id", next(_ID_COUNTER))
            rows.append(new_row)
            return ToolResult(
                success=True,
                data={"row": new_row},
                error=None,
                metadata={"action_type": action_type, "table": table},
            )

        if action_type == "update":
            filters = parameters.get("filters", {}) or {}
            if not filters:
                return ToolResult(
                    success=False,
                    data=None,
                    error="Refusing 'update' without scoping 'filters'.",
                    metadata={"action_type": action_type, "table": table},
                )
            update_data = parameters.get("data", {}) or {}
            updated: list[dict[str, Any]] = []
            for row in rows:
                if _matches(row, filters):
                    row.update(update_data)
                    updated.append(row)
            return ToolResult(
                success=True,
                data={"rows": updated, "count": len(updated)},
                error=None,
                metadata={"action_type": action_type, "table": table},
            )

        if action_type == "delete":
            filters = parameters.get("filters", {}) or {}
            remaining = [row for row in rows if not _matches(row, filters)]
            deleted_count = len(rows) - len(remaining)
            _STORE[table] = remaining
            return ToolResult(
                success=True,
                data={"deleted_count": deleted_count},
                error=None,
                metadata={"action_type": action_type, "table": table},
            )

        return ToolResult(
            success=False,
            data=None,
            error=f"Unsupported action_type '{action_type}' for DatabaseTool.",
            metadata={"action_type": action_type, "table": table},
        )
