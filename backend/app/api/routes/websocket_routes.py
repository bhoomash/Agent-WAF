import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.websocket.connection_manager import get_connection_manager

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws/dashboard")
async def websocket_dashboard(websocket: WebSocket) -> None:
    channel = "dashboard"
    connection_manager = get_connection_manager()
    await connection_manager.connect(websocket, channel)
    await websocket.send_json({"type": "connected", "channel": channel})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connection_manager.disconnect(websocket, channel)
    except Exception:
        logger.debug("WebSocket error on channel '%s'", channel, exc_info=True)
        connection_manager.disconnect(websocket, channel)


@router.websocket("/ws/logs")
async def websocket_logs(websocket: WebSocket) -> None:
    channel = "logs"
    connection_manager = get_connection_manager()
    await connection_manager.connect(websocket, channel)
    await websocket.send_json({"type": "connected", "channel": channel})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connection_manager.disconnect(websocket, channel)
    except Exception:
        logger.debug("WebSocket error on channel '%s'", channel, exc_info=True)
        connection_manager.disconnect(websocket, channel)


@router.websocket("/ws/alerts")
async def websocket_alerts(websocket: WebSocket) -> None:
    channel = "alerts"
    connection_manager = get_connection_manager()
    await connection_manager.connect(websocket, channel)
    await websocket.send_json({"type": "connected", "channel": channel})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connection_manager.disconnect(websocket, channel)
    except Exception:
        logger.debug("WebSocket error on channel '%s'", channel, exc_info=True)
        connection_manager.disconnect(websocket, channel)
