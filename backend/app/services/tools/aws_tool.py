"""Mock AWS tool.

Currently supports the "s3" service (read/list/put) against an
in-memory "bucket" dict store. Explicitly refuses any operation whose
name suggests it would be catastrophically destructive, as a last-resort
safety net independent of whatever the WAF already decided.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.services.tools.base import BaseTool, ToolResult

# bucket name -> { key -> object record }
_BUCKETS: dict[str, dict[str, dict[str, Any]]] = {}

_FORBIDDEN_SUBSTRINGS = ("delete_bucket", "terminate_instance", "format")


class AwsTool(BaseTool):
    """Mock AWS operations, currently only the s3 service."""

    name = "aws"

    async def execute(self, action_type: str, parameters: dict) -> ToolResult:
        operation = str(parameters.get("operation", action_type) or "").lower()

        for forbidden in _FORBIDDEN_SUBSTRINGS:
            if forbidden in operation:
                return ToolResult(
                    success=False,
                    data=None,
                    error=f"Refusing operation '{operation}': contains forbidden pattern '{forbidden}'.",
                    metadata={"action_type": action_type, "operation": operation},
                )

        service = parameters.get("service", "s3")
        if service != "s3":
            return ToolResult(
                success=False,
                data=None,
                error=f"Unsupported AWS service '{service}'; only 's3' is mocked.",
                metadata={"action_type": action_type, "service": service},
            )

        bucket_name = parameters.get("bucket")
        if not bucket_name:
            return ToolResult(
                success=False,
                data=None,
                error="Missing required parameter 'bucket'.",
                metadata={"action_type": action_type, "service": service},
            )

        bucket = _BUCKETS.setdefault(bucket_name, {})

        if operation in ("get", "read", "get_object"):
            key = parameters.get("key")
            if not key:
                return ToolResult(
                    success=False,
                    data=None,
                    error="Missing required parameter 'key' for s3 get.",
                    metadata={"action_type": action_type, "bucket": bucket_name},
                )
            obj = bucket.get(key)
            if obj is None:
                return ToolResult(
                    success=False,
                    data=None,
                    error=f"Key '{key}' not found in bucket '{bucket_name}'.",
                    metadata={"action_type": action_type, "bucket": bucket_name},
                )
            return ToolResult(
                success=True,
                data={"key": key, "object": obj},
                error=None,
                metadata={"action_type": action_type, "bucket": bucket_name},
            )

        if operation in ("list", "list_objects"):
            prefix = parameters.get("prefix", "")
            keys = [k for k in bucket.keys() if k.startswith(prefix)]
            return ToolResult(
                success=True,
                data={"keys": keys, "count": len(keys)},
                error=None,
                metadata={"action_type": action_type, "bucket": bucket_name},
            )

        if operation in ("put", "put_object", "write", "create"):
            key = parameters.get("key")
            if not key:
                return ToolResult(
                    success=False,
                    data=None,
                    error="Missing required parameter 'key' for s3 put.",
                    metadata={"action_type": action_type, "bucket": bucket_name},
                )
            body = parameters.get("body", parameters.get("data", ""))
            record = {
                "key": key,
                "body": body,
                "put_at": datetime.now(timezone.utc).isoformat(),
            }
            bucket[key] = record
            return ToolResult(
                success=True,
                data={"key": key, "object": record},
                error=None,
                metadata={"action_type": action_type, "bucket": bucket_name},
            )

        if operation in ("delete", "delete_object"):
            key = parameters.get("key")
            if not key:
                return ToolResult(
                    success=False,
                    data=None,
                    error="Missing required parameter 'key' for s3 delete.",
                    metadata={"action_type": action_type, "bucket": bucket_name},
                )
            removed = bucket.pop(key, None)
            return ToolResult(
                success=removed is not None,
                data={"key": key, "deleted": removed is not None},
                error=None if removed is not None else f"Key '{key}' not found.",
                metadata={"action_type": action_type, "bucket": bucket_name},
            )

        return ToolResult(
            success=False,
            data=None,
            error=f"Unsupported s3 operation '{operation}'.",
            metadata={"action_type": action_type, "bucket": bucket_name},
        )
