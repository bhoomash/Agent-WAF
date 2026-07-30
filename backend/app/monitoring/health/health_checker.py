import time
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.schemas.dashboard import HealthResponse


async def check_database(engine: AsyncEngine) -> str:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return "healthy"
    except Exception:
        return "unhealthy"


async def check_redis(redis: Redis) -> str:
    try:
        pong = await redis.ping()
        return "healthy" if pong else "unhealthy"
    except Exception:
        return "unhealthy"


async def check_llm(settings: Any) -> str:
    return "configured" if bool(getattr(settings, "OPENAI_API_KEY", "")) else "not_configured"


async def get_health(
    engine: AsyncEngine,
    redis: Redis,
    settings: Any,
    start_time: float,
) -> HealthResponse:
    database_status = await check_database(engine)
    redis_status = await check_redis(redis)
    llm_status = await check_llm(settings)

    overall_status = "healthy" if database_status == "healthy" and redis_status == "healthy" else "unhealthy"

    return HealthResponse(
        status=overall_status,
        database=database_status,
        redis=redis_status,
        llm=llm_status,
        version=settings.APP_VERSION,
        build=settings.BUILD_SHA,
        uptime_seconds=time.monotonic() - start_time,
    )
