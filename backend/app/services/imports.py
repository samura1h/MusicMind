"""Algorithms A2 (Last.fm) and A3 (Spotify): listening history import."""

import logging
from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import Session
from app.core.errors import AppError
from app.core.security import decrypt, encrypt
from app.integrations import lastfm, spotify
from app.models import Artist, ExternalAccount, ImportJob, Listen, ListenGap, User, new_id
from app.repositories import catalog as repo
from app.services import analytics, catalog, external
from app.workers import queue

log = logging.getLogger("imports")
RECENT_LIMIT = 50  # Spotify never returns more
MAX_PAGES = 25  # 5000 scrobbles
MAX_NEW_ALBUMS = 40  # each new album costs several MusicBrainz requests at 1 req/s


async def save_listens(db: AsyncSession, job: ImportJob, items: list[dict]) -> int:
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
            meta = next((i.get("meta") for i in items
                         if i["artist"] == artist_name and i["album"] == title and i.get("meta")), None)
            if meta:  # Spotify sends cover and id: no MusicBrainz lookup needed
                album_id = (await external.add_album(db, **meta)).id
            elif existing:
                album_id = existing.main_album_id or existing.id
            elif lookups < MAX_NEW_ALBUMS:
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


async def collect_lastfm(account: ExternalAccount) -> list[dict]:
    since = int((datetime.now(UTC) - timedelta(days=365)).timestamp())
    items, page, pages = [], 1, 1
    while page <= min(pages, MAX_PAGES):
        tracks, pages = await lastfm.recent_tracks(account.external_username, page, since)
        for t in tracks:
            items.append({"artist": t["artist"].get("#text") or t["artist"].get("name", ""),
                          "album": t.get("album", {}).get("#text", ""), "track": t["name"],
                          "played_at": datetime.fromtimestamp(int(t["date"]["uts"]), UTC),
                          "source": "lastfm"})
        page += 1
    return [i for i in items if i["artist"]]


async def spotify_token(db: AsyncSession, account: ExternalAccount) -> str:
    if account.expires_at and account.expires_at > datetime.now(UTC) + timedelta(minutes=1):
        return decrypt(account.access_token_enc)
    # Spotify may replace the refresh token on use: the API and the worker must not spend it twice
    await db.refresh(account, with_for_update=True)
    if account.expires_at and account.expires_at > datetime.now(UTC) + timedelta(minutes=1):
        token = decrypt(account.access_token_enc)
        await db.commit()
        return token
    data = await spotify.refresh(decrypt(account.refresh_token_enc))
    account.access_token_enc = encrypt(data["access_token"])
    if data.get("refresh_token"):
        account.refresh_token_enc = encrypt(data["refresh_token"])
    account.expires_at = datetime.now(UTC) + timedelta(seconds=data.get("expires_in", 3600))
    await db.commit()
    return data["access_token"]


def _named(track: dict | None) -> bool:
    """Local files and removed tracks come without an artist."""
    return bool(track and track.get("name") and track.get("artists") and track["artists"][0].get("name"))


def _spotify_item(track: dict, played_at: datetime, source: str) -> dict:
    album = track.get("album") or {}
    return {"artist": track["artists"][0]["name"],
            "album": "" if album.get("album_type") == "single" else album.get("name", ""),
            "track": track["name"], "played_at": played_at, "source": source,
            "duration_ms": track.get("duration_ms"),
            "meta": external.from_spotify(album) if album.get("id") and album.get("album_type") != "single" else None}


async def _recently_played(token: str) -> list[dict]:
    recent = await spotify.get(token, "me/player/recently-played", limit=RECENT_LIMIT)
    return [_spotify_item(x["track"], datetime.fromisoformat(x["played_at"].replace("Z", "+00:00")), "spotify")
            for x in recent.get("items", []) if _named(x.get("track"))]


async def note_gap(db: AsyncSession, account: ExternalAccount, plays: list[dict]) -> None:
    """A full answer that starts after the previous sync means that plays between them are lost."""
    if account.last_sync_at is None or len(plays) < RECENT_LIMIT:
        return
    first = min(p["played_at"] for p in plays)
    known = await db.scalar(select(func.max(Listen.played_at)).where(
        Listen.user_id == account.user_id, Listen.source == "spotify", Listen.played_at < first))
    if first > account.last_sync_at and first - account.last_sync_at > timedelta(minutes=10):
        db.add(ListenGap(user_id=account.user_id, started_at=max(known or account.last_sync_at, account.last_sync_at),
                         ended_at=first))
        await db.commit()


async def sync_recent(db: AsyncSession, account: ExternalAccount) -> None:
    """Light periodic sync that keeps the friends activity fresh."""
    items = await _recently_played(await spotify_token(db, account))
    await note_gap(db, account, items)
    if items:  # the job only carries the user id and progress; it is never stored
        await save_listens(db, ImportJob(user_id=account.user_id, provider="spotify"), items)
        await db.refresh(account)  # a failed album lookup rolls back and expires it
    now = datetime.now(UTC)
    first_today = account.last_sync_at is None or account.last_sync_at.date() < now.date()
    account.last_sync_at = now
    await db.commit()
    if first_today:  # pictures rarely change, so once a day is enough
        await sync_photo(db, account)


async def sync_photo(db: AsyncSession, account: ExternalAccount) -> None:
    profile = await spotify.get(await spotify_token(db, account), "me")
    (await db.get(User, account.user_id)).avatar_url = spotify.photo(profile)
    await db.commit()


async def collect_spotify(db: AsyncSession, account: ExternalAccount) -> list[dict]:
    token = await spotify_token(db, account)
    now = datetime.now(UTC).replace(microsecond=0)
    items = await _recently_played(token)
    await note_gap(db, account, items)
    # Recent plays alone are too narrow for a genre profile: add the favourites of all three
    # periods and the saved albums. They carry no play times: a snapshot, replaced on every import.
    tracks: dict[tuple[str, str], dict] = {}
    for period in ("short_term", "medium_term", "long_term"):
        top = await spotify.get(token, "me/top/tracks", time_range=period, limit=50)
        for t in filter(_named, top.get("items", [])):
            tracks.setdefault((t["artists"][0]["name"], t["name"]), t)
    snapshot = [_spotify_item(t, now, "spotify_top") for t in tracks.values()]
    saved = await spotify.get(token, "me/albums", limit=50)
    snapshot += [_spotify_item({"name": x["album"]["name"], "artists": x["album"]["artists"], "album": x["album"]},
                               now, "spotify_top")
                 for x in saved.get("items", []) if x.get("album", {}).get("album_type") != "single"]
    for rank, item in enumerate(snapshot, start=1):
        item["played_at"] = now - timedelta(seconds=rank)
    items += snapshot
    return items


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
            if job.provider == "lastfm":
                items = await collect_lastfm(account)
            else:
                items = await collect_spotify(db, account)
                await db.execute(delete(Listen).where(Listen.user_id == job.user_id,
                                                      Listen.source == "spotify_top"))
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


__all__ = ["run_import", "save_listens", "spotify_token"]
