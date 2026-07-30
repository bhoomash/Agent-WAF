from redis.asyncio import ConnectionPool, Redis

from app.config.settings import get_settings

settings = get_settings()

_pool = ConnectionPool.from_url(
    settings.REDIS_URL,
    max_connections=settings.REDIS_MAX_CONNECTIONS,
    decode_responses=True,
)


def get_redis() -> Redis:
    return Redis(connection_pool=_pool)


async def close_redis_pool() -> None:
    await _pool.disconnect()
