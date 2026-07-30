import asyncio
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    agent_chat,
    auth,
    dashboard,
    execute,
    permissions,
    policies,
    rules,
    websocket_routes,
)
from app.config.settings import get_settings
from app.database.redis_client import close_redis_pool
from app.logger.audit.audit_logger import configure_logging
from app.websocket.dashboard_broadcaster import start_dashboard_broadcaster

settings = get_settings()
_start_time = time.monotonic()


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings)
    broadcaster_task = asyncio.create_task(start_dashboard_broadcaster())
    try:
        yield
    finally:
        broadcaster_task.cancel()
        await close_redis_pool()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="A Production-Ready Security Gateway for AI Agents",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"

app.include_router(auth.router, prefix=API_PREFIX, tags=["auth"])
app.include_router(execute.router, prefix=API_PREFIX, tags=["execute"])
app.include_router(agent_chat.router, prefix=API_PREFIX, tags=["agent-chat"])
app.include_router(rules.router, prefix=API_PREFIX, tags=["rules"])
app.include_router(policies.router, prefix=API_PREFIX, tags=["policies"])
app.include_router(permissions.router, prefix=API_PREFIX, tags=["permissions"])
app.include_router(dashboard.router, prefix=API_PREFIX, tags=["dashboard"])
app.include_router(websocket_routes.router, tags=["websocket"])
