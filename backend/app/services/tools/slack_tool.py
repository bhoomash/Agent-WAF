"""Mock/best-effort Slack posting tool.

By default this mock-logs a Slack post and returns success. If a
plausible-looking real Slack webhook URL is supplied, it makes a
best-effort attempt to actually POST to it, but any failure (network
error, bad status, etc.) is swallowed and the tool falls back to
reporting a mock success -- this tool must never hard-fail merely
because an external webhook was unreachable.
"""

from __future__ import annotations

import logging
import re
import uuid

import httpx

from app.services.tools.base import BaseTool, ToolResult

logger = logging.getLogger(__name__)

_SLACK_WEBHOOK_RE = re.compile(r"^https://hooks\.slack\.com/services/.+", re.IGNORECASE)

_POSTED_LOG: list[dict[str, str]] = []


class SlackTool(BaseTool):
    """Mock-posts (or best-effort real-posts) a message to a Slack channel."""

    name = "slack"

    async def execute(self, action_type: str, parameters: dict) -> ToolResult:
        if action_type not in ("post", "send", "create"):
            return ToolResult(
                success=False,
                data=None,
                error=f"Unsupported action_type '{action_type}' for SlackTool.",
                metadata={"action_type": action_type},
            )

        channel = parameters.get("channel")
        text = parameters.get("text")
        if not channel or not text:
            return ToolResult(
                success=False,
                data=None,
                error="Missing required parameters 'channel' and/or 'text'.",
                metadata={"action_type": action_type},
            )

        webhook_url = parameters.get("webhook_url")
        message_id = f"mock-{uuid.uuid4()}"
        delivered_real = False

        if webhook_url and _SLACK_WEBHOOK_RE.match(str(webhook_url)):
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.post(webhook_url, json={"channel": channel, "text": text})
                if response.status_code < 400:
                    delivered_real = True
            except httpx.HTTPError as exc:
                logger.warning("Slack webhook post failed, falling back to mock: %s", exc)

        record = {"message_id": message_id, "channel": channel, "text": text}
        _POSTED_LOG.append(record)
        logger.info(
            "Slack message %s: channel=%s real_delivery=%s",
            "posted" if delivered_real else "mock-posted",
            channel,
            delivered_real,
        )

        return ToolResult(
            success=True,
            data={
                "status": "posted",
                "message_id": message_id,
                "channel": channel,
                "delivered_real": delivered_real,
            },
            error=None,
            metadata={"action_type": action_type, "mock": not delivered_real},
        )
