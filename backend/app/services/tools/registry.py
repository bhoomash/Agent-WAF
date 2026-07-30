"""Tool registry and execution entrypoint for the tool execution layer.

This module is the single call-site the request-orchestration route
should use. Unknown tool names never raise -- they fall back to
``MockTool`` so that whether a tool is "available" never overrides the
WAF's block/allow decision, which is made upstream of this layer.
"""

from __future__ import annotations

from app.services.tools.aws_tool import AwsTool
from app.services.tools.base import BaseTool, ToolResult
from app.services.tools.crm_tool import CrmTool
from app.services.tools.database_tool import DatabaseTool
from app.services.tools.email_tool import EmailTool
from app.services.tools.filesystem_tool import FilesystemTool
from app.services.tools.github_tool import GitHubTool
from app.services.tools.mock_tool import MockTool
from app.services.tools.rest_api_tool import RestApiTool
from app.services.tools.slack_tool import SlackTool

_database_tool = DatabaseTool()
_filesystem_tool = FilesystemTool()
_rest_api_tool = RestApiTool()
_email_tool = EmailTool()
_crm_tool = CrmTool()
_slack_tool = SlackTool()
_github_tool = GitHubTool()
_aws_tool = AwsTool()
_mock_tool = MockTool()

TOOL_REGISTRY: dict[str, BaseTool] = {
    "database": _database_tool,
    "read_database": _database_tool,
    "filesystem": _filesystem_tool,
    "read_filesystem": _filesystem_tool,
    "rest_api": _rest_api_tool,
    "email": _email_tool,
    "crm": _crm_tool,
    "slack": _slack_tool,
    "github": _github_tool,
    "aws": _aws_tool,
    "search": _mock_tool,
}


def get_tool(name: str) -> BaseTool:
    """Look up a tool by name, falling back to MockTool for unknown names.

    Never raises: an unrecognized tool name must not become an
    authorization decision. The WAF is responsible for deciding whether
    a call should happen at all; this layer only decides how to perform it.
    """
    return TOOL_REGISTRY.get(name, _mock_tool)


async def execute_tool(name: str, action_type: str, parameters: dict) -> ToolResult:
    """Look up and execute a tool, converting any exception into a ToolResult.

    Convenience wrapper for the request-orchestration route: it should
    never need to catch tool-implementation exceptions itself.
    """
    tool = get_tool(name)
    try:
        return await tool.execute(action_type, parameters)
    except Exception as exc:  # noqa: BLE001 - deliberately broad: last line of defense
        return ToolResult(success=False, data=None, error=str(exc), metadata={})
