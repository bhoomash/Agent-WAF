"""Mock email-sending tool.

Never actually delivers email -- logs the send and returns a structured
"sent" result with a generated message id. Validates the recipient
address syntactically before "sending" as a basic sanity check.
"""

from __future__ import annotations

import logging
import re
import uuid

from app.services.tools.base import BaseTool, ToolResult

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# in-memory record of "sent" emails, useful for tests/inspection
_SENT_LOG: list[dict[str, str]] = []


class EmailTool(BaseTool):
    """Mock-sends an email and records it in an in-memory outbox."""

    name = "email"

    async def execute(self, action_type: str, parameters: dict) -> ToolResult:
        if action_type not in ("send", "create"):
            return ToolResult(
                success=False,
                data=None,
                error=f"Unsupported action_type '{action_type}' for EmailTool.",
                metadata={"action_type": action_type},
            )

        to = parameters.get("to")
        subject = parameters.get("subject", "")
        body = parameters.get("body", "")

        if not to or not isinstance(to, str):
            return ToolResult(
                success=False,
                data=None,
                error="Missing required parameter 'to'.",
                metadata={"action_type": action_type},
            )

        if not _EMAIL_RE.match(to.strip()):
            return ToolResult(
                success=False,
                data=None,
                error=f"'{to}' is not a syntactically valid email address.",
                metadata={"action_type": action_type, "to": to},
            )

        message_id = f"<{uuid.uuid4()}@agent-waf.local>"
        record = {"message_id": message_id, "to": to, "subject": subject, "body": body}
        _SENT_LOG.append(record)
        logger.info("Mock email sent: to=%s subject=%r message_id=%s", to, subject, message_id)

        return ToolResult(
            success=True,
            data={
                "status": "sent",
                "message_id": message_id,
                "to": to,
                "subject": subject,
            },
            error=None,
            metadata={"action_type": action_type, "mock": True},
        )
