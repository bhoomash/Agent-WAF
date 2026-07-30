import logging

from app.websocket.connection_manager import get_connection_manager

logger = logging.getLogger(__name__)


async def broadcast_dashboard_update(summary: dict) -> None:
    """Push a dashboard summary update to all "dashboard" channel subscribers.

    Fire-and-forget safe: any error is logged and swallowed so callers on the
    request path are never disrupted by a broadcast failure.
    """
    try:
        await get_connection_manager().broadcast("dashboard", {"type": "dashboard_update", "data": summary})
    except Exception:
        logger.debug("Failed to broadcast dashboard update", exc_info=True)


async def broadcast_log_entry(entry: dict) -> None:
    """Push a new log entry to all "logs" channel subscribers.

    Fire-and-forget safe: any error is logged and swallowed so callers on the
    request path are never disrupted by a broadcast failure.
    """
    try:
        await get_connection_manager().broadcast("logs", {"type": "log_entry", "data": entry})
    except Exception:
        logger.debug("Failed to broadcast log entry", exc_info=True)


async def broadcast_alert(alert: dict) -> None:
    """Push an alert to all "alerts" channel subscribers.

    Fire-and-forget safe: any error is logged and swallowed so callers on the
    request path are never disrupted by a broadcast failure.
    """
    try:
        await get_connection_manager().broadcast("alerts", {"type": "alert", "data": alert})
    except Exception:
        logger.debug("Failed to broadcast alert", exc_info=True)
