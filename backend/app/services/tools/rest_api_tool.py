"""Generic outbound REST API tool with a basic SSRF guard.

Resolves the target host and rejects requests aimed at private,
loopback, link-local, or otherwise non-global IP ranges. This is a
defense-in-depth measure -- the primary authorization decision (whether
this call should happen at all) is made by the WAF before this tool is
ever invoked.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

import httpx

from app.services.tools.base import BaseTool, ToolResult

_ALLOWED_SCHEMES = {"http", "https"}
_TIMEOUT_SECONDS = 10.0


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True  # unparseable -> treat as unsafe
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _resolve_host_blocked(host: str) -> tuple[bool, str | None]:
    """Return (blocked, reason)."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        return True, f"Could not resolve host '{host}': {exc}"

    for info in infos:
        sockaddr = info[4]
        ip_str = sockaddr[0]
        if _is_blocked_ip(ip_str):
            return True, f"Host '{host}' resolves to non-public address '{ip_str}'."
    return False, None


class RestApiTool(BaseTool):
    """Executes outbound HTTP requests on behalf of an agent tool call."""

    name = "rest_api"

    async def execute(self, action_type: str, parameters: dict) -> ToolResult:
        url = parameters.get("url")
        if not url:
            return ToolResult(
                success=False,
                data=None,
                error="Missing required parameter 'url'.",
                metadata={"action_type": action_type},
            )

        parsed = urlparse(url)
        if parsed.scheme not in _ALLOWED_SCHEMES:
            return ToolResult(
                success=False,
                data=None,
                error=f"URL scheme '{parsed.scheme}' is not allowed; only http/https permitted.",
                metadata={"action_type": action_type, "url": url},
            )

        if not parsed.hostname:
            return ToolResult(
                success=False,
                data=None,
                error="URL has no resolvable hostname.",
                metadata={"action_type": action_type, "url": url},
            )

        blocked, reason = _resolve_host_blocked(parsed.hostname)
        if blocked:
            return ToolResult(
                success=False,
                data=None,
                error=f"Refusing request: {reason}",
                metadata={"action_type": action_type, "url": url},
            )

        method = str(parameters.get("method", "GET")).upper()
        headers = parameters.get("headers")
        json_body = parameters.get("json")

        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
                response = await client.request(
                    method,
                    url,
                    headers=headers,
                    json=json_body,
                )
        except httpx.HTTPError as exc:
            return ToolResult(
                success=False,
                data=None,
                error=f"HTTP request failed: {exc}",
                metadata={"action_type": action_type, "url": url, "method": method},
            )

        try:
            response_body: object = response.json()
        except ValueError:
            response_body = response.text

        return ToolResult(
            success=response.status_code < 400,
            data={
                "status_code": response.status_code,
                "headers": dict(response.headers),
                "body": response_body,
            },
            error=None if response.status_code < 400 else f"HTTP {response.status_code}",
            metadata={"action_type": action_type, "url": url, "method": method},
        )
