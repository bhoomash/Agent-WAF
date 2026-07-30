"""Sandboxed filesystem tool.

All operations are confined to a sandbox root directory under this
package. Every resolved path is verified (via ``os.path.realpath``) to
remain inside the sandbox root before any I/O happens, defending against
directory traversal even if a malicious path slipped past upstream
checks. This is a last-resort safety net, not the primary authorization
layer.
"""

from __future__ import annotations

import asyncio
import os

from app.services.tools.base import BaseTool, ToolResult

_SANDBOX_ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "_sandbox"))


def _ensure_sandbox_root() -> None:
    os.makedirs(_SANDBOX_ROOT, exist_ok=True)


def _resolve_within_sandbox(relative_path: str) -> str | None:
    """Resolve ``relative_path`` under the sandbox root.

    Returns the resolved absolute path if it stays inside the sandbox
    root, otherwise None.
    """
    _ensure_sandbox_root()
    # Strip leading slashes so os.path.join can't escape to an absolute path.
    cleaned = relative_path.lstrip("/\\")
    candidate = os.path.join(_SANDBOX_ROOT, cleaned)
    resolved = os.path.realpath(candidate)
    if resolved != _SANDBOX_ROOT and not resolved.startswith(_SANDBOX_ROOT + os.sep):
        return None
    return resolved


class FilesystemTool(BaseTool):
    """Read/create/update/delete files confined to a sandbox directory."""

    name = "filesystem"

    async def execute(self, action_type: str, parameters: dict) -> ToolResult:
        raw_path = parameters.get("path")
        if not raw_path:
            return ToolResult(
                success=False,
                data=None,
                error="Missing required parameter 'path'.",
                metadata={"action_type": action_type},
            )

        resolved = _resolve_within_sandbox(raw_path)
        if resolved is None:
            return ToolResult(
                success=False,
                data=None,
                error=f"Path '{raw_path}' escapes the sandbox root; refusing.",
                metadata={"action_type": action_type, "path": raw_path},
            )

        max_bytes = parameters.get("max_bytes", 10_000_000)

        try:
            if action_type == "read":
                return await asyncio.to_thread(self._read, resolved, raw_path, action_type)

            if action_type == "create":
                content = parameters.get("content", "")
                return await asyncio.to_thread(
                    self._write, resolved, raw_path, action_type, content, "create", max_bytes
                )

            if action_type == "update":
                content = parameters.get("content", "")
                mode = parameters.get("mode", "overwrite")  # "append" or "overwrite"
                return await asyncio.to_thread(
                    self._write, resolved, raw_path, action_type, content, mode, max_bytes
                )

            if action_type == "delete":
                return await asyncio.to_thread(self._delete, resolved, raw_path, action_type)

            return ToolResult(
                success=False,
                data=None,
                error=f"Unsupported action_type '{action_type}' for FilesystemTool.",
                metadata={"action_type": action_type, "path": raw_path},
            )
        except OSError as exc:
            return ToolResult(
                success=False,
                data=None,
                error=str(exc),
                metadata={"action_type": action_type, "path": raw_path},
            )

    @staticmethod
    def _read(resolved: str, raw_path: str, action_type: str) -> ToolResult:
        if not os.path.isfile(resolved):
            return ToolResult(
                success=False,
                data=None,
                error=f"File '{raw_path}' does not exist.",
                metadata={"action_type": action_type, "path": raw_path},
            )
        with open(resolved, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read()
        return ToolResult(
            success=True,
            data={"path": raw_path, "content": content, "size": len(content.encode("utf-8"))},
            error=None,
            metadata={"action_type": action_type, "path": raw_path},
        )

    @staticmethod
    def _write(
        resolved: str,
        raw_path: str,
        action_type: str,
        content: str,
        mode: str,
        max_bytes: int,
    ) -> ToolResult:
        content_size = len(content.encode("utf-8"))
        existing_size = os.path.getsize(resolved) if os.path.isfile(resolved) else 0
        projected_size = content_size + existing_size if mode == "append" else content_size
        if projected_size > max_bytes:
            return ToolResult(
                success=False,
                data=None,
                error=(
                    f"Write of {projected_size} bytes exceeds max_bytes limit of {max_bytes}."
                ),
                metadata={"action_type": action_type, "path": raw_path},
            )

        os.makedirs(os.path.dirname(resolved), exist_ok=True)
        file_mode = "a" if mode == "append" else "w"
        with open(resolved, file_mode, encoding="utf-8") as fh:
            fh.write(content)

        final_size = os.path.getsize(resolved)
        return ToolResult(
            success=True,
            data={"path": raw_path, "bytes_written": content_size, "total_size": final_size},
            error=None,
            metadata={"action_type": action_type, "path": raw_path, "mode": mode},
        )

    @staticmethod
    def _delete(resolved: str, raw_path: str, action_type: str) -> ToolResult:
        if not os.path.isfile(resolved):
            return ToolResult(
                success=False,
                data=None,
                error=f"File '{raw_path}' does not exist.",
                metadata={"action_type": action_type, "path": raw_path},
            )
        os.remove(resolved)
        return ToolResult(
            success=True,
            data={"path": raw_path, "deleted": True},
            error=None,
            metadata={"action_type": action_type, "path": raw_path},
        )
