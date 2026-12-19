"""ARQ worker: imports, profile recalculation, album_stats refresh."""

from datetime import UTC, datetime, timedelta

from arq import cron, func
from arq.connections import RedisSettings
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import Session
from app.models import Album
from app.repositories import ratings as ratings_repo
from app.services import analytics, catalog, discovery, imports


async def run_import(ctx, job_id: str):
    await imports.run_import(job_id)


async def refresh_recommendations(ctx, user_id: str):
    async with Session() as db:
        await discovery.refresh(db, user_id)
        await analytics.recompute_profile(db, user_id)


async def recompute_profile(ctx, user_id: str):
    async with Session() as db:
        await analytics.recompute_profile(db, user_id)


async def refresh_stats(ctx):
    async with Session() as db:
        await ratings_repo.refresh_album_stats(db)


async def refresh_album(ctx, album_id: str):
    async with Session() as db:
        album = await db.get(Album, album_id)
        if album and album.mbid:
            await catalog.ingest_album(db, album.mbid, existing=album)


async def refresh_stale_albums(ctx):
    async with Session() as db:
        limit = datetime.now(UTC) - timedelta(days=30)
        ids = await db.scalars(select(Album.id).where(Album.mbid.is_not(None), Album.fetched_at < limit).limit(20))
        for album_id in list(ids):
            await ctx["redis"].enqueue_job("refresh_album", album_id)


class WorkerSettings:
    functions = [func(run_import, timeout=1800, max_tries=1), func(refresh_recommendations, timeout=1800),
                 recompute_profile, refresh_stats, refresh_album]
    cron_jobs = [cron(refresh_stats, minute=set(range(0, 60, 10))), cron(refresh_stale_albums, hour={3}, minute={0})]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
