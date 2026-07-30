"""Base types for the tool execution layer.

Every concrete tool (database, filesystem, rest api, email, crm, slack,
github, aws, mock, ...) implements ``BaseTool`` and returns a
``ToolResult`` from ``execute``. This layer is invoked only after the WAF
has already allowed/confirmed the request; it performs (or safely mocks)
the actual action and must not re-implement security/authorization
decisions. It should, however, refuse obviously destructive raw
operations as a last-resort safety net.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ToolResult:
    """Structured result returned by every tool execution."""

    success: bool
    data: dict | None
    error: str | None
    metadata: dict = field(default_factory=dict)


class BaseTool(ABC):
    """Abstract base class for all tool implementations."""

    name: str

    @abstractmethod
    async def execute(self, action_type: str, parameters: dict) -> ToolResult:
        """Execute ``action_type`` with ``parameters`` and return a ToolResult."""
        raise NotImplementedError
