"""Generic passthrough tool.

Used for undeclared/demo tool names and in tests. Echoes the given
parameters back to the caller after a fixed simulated latency, so
callers exercising the orchestration pipeline get a realistic async
round-trip without depending on any real external system.
"""

from __future__ import annotations

import asyncio

from app.services.tools.base import BaseTool, ToolResult

_SIMULATED_LATENCY_SECONDS = 0.05


class MockTool(BaseTool):
    """Echoes parameters back after a simulated latency."""

    name = "mock"

    async def execute(self, action_type: str, parameters: dict) -> ToolResult:
        await asyncio.sleep(_SIMULATED_LATENCY_SECONDS)
        return ToolResult(
            success=True,
            data={"action_type": action_type, "echo": dict(parameters)},
            error=None,
            metadata={"mock": True, "simulated_latency_seconds": _SIMULATED_LATENCY_SECONDS},
        )
