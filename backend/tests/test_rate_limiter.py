import asyncio

from app.core.rate_limiter import acquire_slot
from app.core.redis import get_redis


async def test_clock_set_back_does_not_stop_requests():
    await get_redis().set("rl:apple", "1", px=3_600_000)  # what is left after the clock went an hour back
    await asyncio.wait_for(acquire_slot("apple", 1), timeout=5)
    assert await get_redis().pttl("rl:apple") <= 1100
