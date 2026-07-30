"""Mock GitHub tool.

Simulates repo info reads, issue creation, and issue listing against an
in-memory store keyed by repository full_name (e.g. "org/repo"). Follows
the same read/create/update pattern as DatabaseTool.
"""

from __future__ import annotations

import itertools
from datetime import datetime, timezone
from typing import Any

from app.services.tools.base import BaseTool, ToolResult

# full_name -> repo record, with issues nested under "issues"
_REPOS: dict[str, dict[str, Any]] = {}
_ISSUE_ID_COUNTER = itertools.count(1)


def _get_or_create_repo(full_name: str) -> dict[str, Any]:
    return _REPOS.setdefault(
        full_name,
        {"full_name": full_name, "issues": [], "created_at": datetime.now(timezone.utc).isoformat()},
    )


class GitHubTool(BaseTool):
    """Mock GitHub operations: repo info, create issue, list issues."""

    name = "github"

    async def execute(self, action_type: str, parameters: dict) -> ToolResult:
        full_name = parameters.get("repo")
        if not full_name:
            return ToolResult(
                success=False,
                data=None,
                error="Missing required parameter 'repo' (expected 'org/repo').",
                metadata={"action_type": action_type},
            )

        if action_type in ("read", "read_repo", "get_repo"):
            repo = _get_or_create_repo(full_name)
            return ToolResult(
                success=True,
                data={"repo": {"full_name": repo["full_name"], "created_at": repo["created_at"],
                                "open_issue_count": len(repo["issues"])}},
                error=None,
                metadata={"action_type": action_type, "repo": full_name},
            )

        if action_type in ("create_issue", "create"):
            title = parameters.get("title")
            if not title:
                return ToolResult(
                    success=False,
                    data=None,
                    error="Missing required parameter 'title' for create_issue.",
                    metadata={"action_type": action_type, "repo": full_name},
                )
            repo = _get_or_create_repo(full_name)
            issue = {
                "number": next(_ISSUE_ID_COUNTER),
                "title": title,
                "body": parameters.get("body", ""),
                "state": "open",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            repo["issues"].append(issue)
            return ToolResult(
                success=True,
                data={"issue": issue},
                error=None,
                metadata={"action_type": action_type, "repo": full_name},
            )

        if action_type in ("list_issues", "list", "read_issues"):
            repo = _get_or_create_repo(full_name)
            state_filter = parameters.get("state")
            issues = repo["issues"]
            if state_filter:
                issues = [i for i in issues if i["state"] == state_filter]
            return ToolResult(
                success=True,
                data={"issues": issues, "count": len(issues)},
                error=None,
                metadata={"action_type": action_type, "repo": full_name},
            )

        if action_type in ("update_issue", "update"):
            number = parameters.get("number")
            if number is None:
                return ToolResult(
                    success=False,
                    data=None,
                    error="Missing required parameter 'number' for update_issue.",
                    metadata={"action_type": action_type, "repo": full_name},
                )
            repo = _get_or_create_repo(full_name)
            for issue in repo["issues"]:
                if issue["number"] == number:
                    issue.update(parameters.get("data", {}) or {})
                    return ToolResult(
                        success=True,
                        data={"issue": issue},
                        error=None,
                        metadata={"action_type": action_type, "repo": full_name},
                    )
            return ToolResult(
                success=False,
                data=None,
                error=f"Issue #{number} not found in '{full_name}'.",
                metadata={"action_type": action_type, "repo": full_name},
            )

        return ToolResult(
            success=False,
            data=None,
            error=f"Unsupported action_type '{action_type}' for GitHubTool.",
            metadata={"action_type": action_type, "repo": full_name},
        )
