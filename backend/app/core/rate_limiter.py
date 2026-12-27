import asyncio
import time

from app.core.redis import get_redis


async def acquire_slot(name: str, per_second: float) -> None:
    """Global limiter shared by API and worker: waits until a request slot is free."""
    if per_second <= 1:
        interval_ms = int(1000 / per_second) + 100
        key = f"rl:{name}"
        while not await get_redis().set(key, "1", nx=True, px=interval_ms):
            # Redis keeps the moment of expiry: when the computer's clock is set back, it would come hours later
            if await get_redis().pttl(key) > interval_ms:
                await get_redis().pexpire(key, interval_ms)
            await asyncio.sleep(0.1)
        return
    while True:
        key = f"rl:{name}:{int(time.time())}"
        count = await get_redis().incr(key)
        if count == 1:
            await get_redis().expire(key, 2)
        if count <= per_second:
            return
        await asyncio.sleep(0.2)


async def forget(key: str) -> None:
    await get_redis().delete(key)


async def hit(key: str, limit: int, window_seconds: int) -> bool:
    """Counts an attempt; returns False once the limit for the window is exceeded."""
    count = await get_redis().incr(key)
    if count == 1:
        await get_redis().expire(key, window_seconds)
    return count <= limit
