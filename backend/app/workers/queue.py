from arq import create_pool
from arq.connections import RedisSettings

from app.core.config import get_settings

_pool = None


async def enqueue(function: str, *args, **options) -> None:
    global _pool
    if _pool is None:
        _pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    await _pool.enqueue_job(function, *args, **options)
