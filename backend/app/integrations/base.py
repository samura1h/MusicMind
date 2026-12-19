"""Shared HTTP behaviour: timeout, retries, Redis cache, rate limit, request log."""

import asyncio
import hashlib
import json
import logging
import time

import httpx

from app.core.db import Session
from app.core.errors import AppError
from app.core.rate_limiter import acquire_slot
from app.core.redis import get_redis
from app.models import ApiRequestLog

log = logging.getLogger("integrations")
RETRY_DELAY = 1.0
DAY = 86_400


class ProviderError(AppError):
    def __init__(self, provider: str, message: str, upstream: int = 0):
        super().__init__(502, "provider_error", f"{provider}: {message}")
        self.upstream = upstream


async def _log(provider: str, endpoint: str, status: int, started: float, cached: bool) -> None:
    try:
        async with Session() as db:
            db.add(ApiRequestLog(provider=provider, endpoint=endpoint[:120], status_code=status,
                                 duration_ms=int((time.perf_counter() - started) * 1000), from_cache=cached))
            await db.commit()
    except Exception:  # the log must never break the request itself
        log.exception("api_request_log write failed")


async def request_json(provider: str, url: str, *, endpoint: str, params: dict | None = None,
                       headers: dict | None = None, per_second: float | None = None,
                       cache_ttl: int = 0, is_rate_error=lambda data: False) -> dict:
    started = time.perf_counter()
    key = None
    if cache_ttl:
        public = {k: v for k, v in (params or {}).items() if k != "api_key"}
        raw = json.dumps([url, public], sort_keys=True)
        key = f"cache:{provider}:{hashlib.sha256(raw.encode()).hexdigest()}"
        if (hit := await get_redis().get(key)) is not None:
            await _log(provider, endpoint, 200, started, True)
            return json.loads(hit)

    status, message = 0, "немає відповіді"
    for attempt in range(4):  # 1 request + 3 retries
        if attempt:
            await asyncio.sleep(RETRY_DELAY * 2 ** (attempt - 1))
        if per_second:
            await acquire_slot(provider, per_second)
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params, headers=headers)
        except httpx.HTTPError as exc:
            status, message = 0, type(exc).__name__
            continue
        status = response.status_code
        if status in (429, 503):
            message = f"перевищено ліміт ({status})"
            continue
        if status == 204:
            await _log(provider, endpoint, status, started, False)
            return {}
        try:
            data = response.json()
        except ValueError:
            data = {}
        if is_rate_error(data):
            message = "перевищено частоту запитів"
            continue
        if status >= 400:
            message = f"помилка {status}"
            break
        await _log(provider, endpoint, status, started, False)
        if key:
            await get_redis().set(key, json.dumps(data), ex=cache_ttl)
        return data
    await _log(provider, endpoint, status, started, False)
    raise ProviderError(provider, message, status)
