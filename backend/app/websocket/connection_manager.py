import logging
from typing import Dict, List

from fastapi import WebSocket

logger = logging.getLogger(__name__)

CHANNELS = ("dashboard", "logs", "alerts")


class ConnectionManager:
    """Tracks active WebSocket connections grouped by channel."""

    def __init__(self) -> None:
        self._connections: Dict[str, List[WebSocket]] = {channel: [] for channel in CHANNELS}

    async def connect(self, websocket: WebSocket, channel: str) -> None:
        await websocket.accept()
        self._connections.setdefault(channel, []).append(websocket)
        logger.debug("WebSocket connected to channel '%s' (%d active)", channel, len(self._connections[channel]))

    def disconnect(self, websocket: WebSocket, channel: str) -> None:
        connections = self._connections.get(channel)
        if connections and websocket in connections:
            connections.remove(websocket)
            logger.debug("WebSocket disconnected from channel '%s' (%d active)", channel, len(connections))

    async def broadcast(self, channel: str, message: dict) -> None:
        connections = self._connections.get(channel, [])
        if not connections:
            return

        dead_connections: List[WebSocket] = []
        for websocket in list(connections):
            try:
                await websocket.send_json(message)
            except Exception:
                logger.debug("Failed to send message on channel '%s'; dropping connection", channel, exc_info=True)
                dead_connections.append(websocket)

        for websocket in dead_connections:
            self.disconnect(websocket, channel)


_connection_manager: ConnectionManager | None = None


def get_connection_manager() -> ConnectionManager:
    global _connection_manager
    if _connection_manager is None:
        _connection_manager = ConnectionManager()
    return _connection_manager
