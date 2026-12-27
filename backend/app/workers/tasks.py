"""ARQ worker: imports, profile recalculation, album_stats refresh."""

import logging
from datetime import UTC, datetime, timedelta

from arq import cron, func
from arq.connections import RedisSettings
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import Session
from app.integrations import lastfm
from app.models import Album, ExternalAccount, User
from app.repositories import ratings as ratings_repo
from app.services import (
    accounts,
    analytics,
    catalog,
    discovery,
    imports,
    originals,
    photos,
    popularity,
    releases,
    rounds,
)

log = logging.getLogger("worker")


async def run_import(ctx, job_id: str):
    await imports.run_import(job_id)


async def send_reset_link(ctx, email: str):
    async with Session() as db:
        await accounts.send_reset_link(db, email)


async def refresh_recommendations(ctx, user_id: str):
    async with Session() as db:
        if await db.get(User, user_id) is None:  # the account has been removed meanwhile
            return
        await discovery.refresh(db, user_id)
        await analytics.recompute_profile(db, user_id)


async def recompute_profile(ctx, user_id: str):
    async with Session() as db:
        if await db.get(User, user_id) is None:
            return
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


async def sync_lastfm_plays(ctx):
    if not lastfm.enabled():
        return
    async with Session() as db:
        ids = list(await db.scalars(select(ExternalAccount.id)))
    for account_id in ids:
        async with Session() as db:  # one broken account must not stop the others
            try:
                await imports.sync_lastfm(db, await db.get(ExternalAccount, account_id))
            except Exception:
                log.exception("recent plays of account %s", account_id)


async def load_artist_photos(ctx):
    async with Session() as db:
        await photos.load_missing(db)


async def load_popularity(ctx):
    async with Session() as db:
        log.info("albums with a new number of listeners: %s", await popularity.load_missing(db))


async def load_original_dates(ctx):
    async with Session() as db:
        if done := await originals.check_missing(db):
            log.info("albums with a checked first date: %s", done)


async def load_genres(ctx):
    async with Session() as db:
        if done := await discovery.load_genres(db):
            log.info("artists with a new genre: %s", done)


async def check_releases(ctx):
    async with Session() as db:
        log.info("new releases: %s", await releases.check(db))


async def start_round(ctx):
    async with Session() as db:
        log.info("people told about new albums to rate: %s", await rounds.announce(db))


class WorkerSettings:
    functions = [func(run_import, timeout=1800, max_tries=1), func(send_reset_link, max_tries=2, keep_result=0),
                 func(refresh_recommendations, timeout=1800, keep_result=0),
                 # a kept result would block the same job id (taste:<user>) for an hour
                 func(recompute_profile, keep_result=0), refresh_stats, refresh_album]
    cron_jobs = [cron(load_artist_photos, second=30),  # every minute; costs one query when nothing is missing
                 cron(load_popularity, minute=set(range(1, 60, 10))),
                 # Apple is asked slowly, so a run may take more than a minute
                 cron(load_original_dates, minute=set(range(0, 60, 2))),
                 cron(load_genres, minute=set(range(1, 60, 2))),  # between the runs above: Apple is asked here too
                 cron(refresh_stats, minute=set(range(0, 60, 10))),
                 cron(sync_lastfm_plays, minute=set(range(4, 60, 5))), cron(refresh_stale_albums, hour={3}, minute={0}),
                 cron(check_releases, hour={9}, minute={0}, timeout=1800),
                 cron(start_round, hour=set(range(0, 24, rounds.HOURS)), minute={0}, timeout=1800)]
    timezone = UTC  # the rounds are counted in UTC
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
