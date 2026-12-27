"""Algorithm A2: listening history import from Last.fm."""

import logging
from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import Session
from app.core.errors import AppError
from app.integrations import lastfm
from app.models import Artist, ExternalAccount, ImportJob, Listen, new_id
from app.repositories import catalog as repo
from app.services import analytics, catalog
from app.workers import queue

log = logging.getLogger("imports")
MAX_PAGES = 25  # 5000 scrobbles
MAX_NEW_ALBUMS = 40  # each new album costs several MusicBrainz requests at 1 req/s
MAX_SYNC_ALBUMS = 10  # the periodic sync must end before the next one


async def save_listens(db: AsyncSession, job: ImportJob, items: list[dict], max_new: int = MAX_NEW_ALBUMS) -> int:
    """items: {artist, album, track, played_at, source}. Most played albums are matched first."""
    groups = Counter((i["artist"], i["album"] or "") for i in items)
    job.items_total, job.items_done = len(groups), 0
    await db.commit()
    album_ids: dict[tuple[str, str], str | None] = {}
    artist_ids: dict[str, str] = {}
    lookups = 0
    for (artist_name, title), _ in groups.most_common():
        album_id = None
        if title:
            existing = await repo.album_by_names(db, artist_name, title)
            if existing:
                album_id = existing.main_album_id or existing.id
            elif lookups < max_new:
                lookups += 1
                try:
                    found = await catalog.find_or_ingest(db, artist_name, title)
                    album_id = found.id if found else None
                except AppError as exc:
                    log.warning("skip %s - %s: %s", artist_name, title, exc.message)
                    await db.rollback()
                    if job in db:  # the periodic sync uses a job that is never stored
                        await db.refresh(job)
        album_ids[artist_name, title] = album_id
        if artist_name not in artist_ids:
            artist = None
            if album_id:
                artist = (await repo.artists_of(db, [album_id])).get(album_id, [None])[0]
            artist = artist or await repo.artist_by_name(db, artist_name)
            if artist is None:
                artist = Artist(name=artist_name[:300])
                db.add(artist)
                await db.flush()
            artist_ids[artist_name] = artist.id
        job.items_done += 1
        await db.commit()

    # an album met first may have become an edition of one met later
    mains = await repo.main_ids(db, [a for a in album_ids.values() if a])
    album_ids = {key: mains.get(a) for key, a in album_ids.items()}
    rows = [{"id": new_id(), "user_id": job.user_id, "artist_id": artist_ids[i["artist"]],
             "album_id": album_ids[i["artist"], i["album"] or ""], "track_title": i["track"][:500],
             "played_at": i["played_at"], "source": i["source"], "duration_ms": i.get("duration_ms")} for i in items]
    # one INSERT may not touch the same row twice
    rows = list({(r["played_at"], r["track_title"]): r for r in rows}.values())
    for start in range(0, len(rows), 500):
        stmt = insert(Listen).values(rows[start:start + 500])
        await db.execute(stmt.on_conflict_do_update(  # plays saved before lengths were stored get them now
            index_elements=["user_id", "played_at", "track_title"],
            set_={"duration_ms": func.coalesce(Listen.duration_ms, stmt.excluded.duration_ms)}))
    await db.commit()
    return len(rows)


async def collect_lastfm(account: ExternalAccount, since: datetime) -> list[dict]:
    items, page, pages = [], 1, 1
    while page <= min(pages, MAX_PAGES):
        tracks, pages = await lastfm.recent_tracks(account.external_username, page, int(since.timestamp()))
        for t in tracks:
            items.append({"artist": t["artist"].get("#text") or t["artist"].get("name", ""),
                          "album": t.get("album", {}).get("#text", ""), "track": t["name"],
                          "played_at": datetime.fromtimestamp(int(t["date"]["uts"]), UTC),
                          "source": "lastfm"})
        page += 1
    return [i for i in items if i["artist"]]


async def sync_lastfm(db: AsyncSession, account: ExternalAccount) -> None:
    """Adds plays that appeared after the last sync."""
    if account.last_sync_at is None:  # the first import has not finished yet
        return
    now = datetime.now(UTC)
    since = account.last_sync_at - timedelta(days=1)  # players without internet send plays later
    items = await collect_lastfm(account, since)
    known = {tuple(row) for row in await db.execute(select(Listen.played_at, Listen.track_title).where(
        Listen.user_id == account.user_id, Listen.source == "lastfm", Listen.played_at >= since))}
    items = [i for i in items if (i["played_at"], i["track"][:500]) not in known]
    if items:
        await save_listens(db, ImportJob(user_id=account.user_id, provider="lastfm"), items, MAX_SYNC_ALBUMS)
        await db.refresh(account)  # a failed album lookup rolls back and expires it
    account.last_sync_at = now
    await db.commit()


async def run_import(job_id: str) -> None:
    async with Session() as db:
        job = await db.get(ImportJob, job_id)
        if job is None:
            return
        job.status = "running"
        await db.commit()
        try:
            account = await db.scalar(select(ExternalAccount).where(
                ExternalAccount.user_id == job.user_id, ExternalAccount.provider == job.provider))
            if account is None:
                raise AppError(409, "not_connected", "Спершу підключіть сервіс")
            items = await collect_lastfm(account, datetime.now(UTC) - timedelta(days=365))
            await save_listens(db, job, items)
            account.last_sync_at = datetime.now(UTC)
            job.status = "done"
            await db.commit()
            await analytics.recompute_profile(db, job.user_id)
            await queue.enqueue("refresh_recommendations", job.user_id)
        except Exception as exc:
            log.exception("import %s failed", job_id)
            await db.rollback()
            job = await db.get(ImportJob, job_id)
            job.status = "failed"
            job.error = exc.message if isinstance(exc, AppError) else "Внутрішня помилка імпорту"
        job.finished_at = datetime.now(UTC)
        await db.commit()


__all__ = ["run_import", "save_listens", "sync_lastfm"]
