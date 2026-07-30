import asyncio
import logging

from app.websocket.events import broadcast_dashboard_update

logger = logging.getLogger(__name__)


async def start_dashboard_broadcaster(interval_seconds: float = 3.0) -> None:
    """Periodically fetch the dashboard summary and broadcast it to subscribers.

    Intended to be launched as a background asyncio task (e.g. from an app
    startup event in main.py). This function never returns on its own; a
    failure in a single iteration is logged and swallowed so the loop keeps
    running.
    """
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            from app.logger.audit.dashboard_updater import get_dashboard_updater

            dashboard_updater = get_dashboard_updater()
            summary = await dashboard_updater.get_summary()
            await broadcast_dashboard_update(summary)
        except Exception:
            logger.debug("Dashboard broadcaster iteration failed", exc_info=True)
