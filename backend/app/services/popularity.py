"""How many people listen to an album: L of formulas (2.5) and (2.7).

Listeners on Last.fm, or fans on Deezer when the site has no Last.fm key. The two are never on one scale.
"""

import logging

from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.names import is_live
from app.core.redis import get_redis
from app.integrations import deezer, lastfm
from app.integrations.base import DAY, ProviderError
from app.models import Album, AlbumArtist, Artist
from app.repositories import catalog as repo
from app.services import matching
from app.services.editions import title_key
from app.services.tracklist import clean_title

log = logging.getLogger("popularity")
ASK_AGAIN = 7 * DAY  # for albums Last.fm does not know


def of(album: Album) -> int:
    if lastfm.enabled():
        return album.lastfm_listeners
    return album.deezer_fans or album.lastfm_listeners  # the demo data has listeners without a key


def column():
    if lastfm.enabled():
        return Album.lastfm_listeners
    return case((Album.deezer_fans > 0, Album.deezer_fans), else_=Album.lastfm_listeners)


async def measure(album: Album, artist: str) -> None:
    info = await lastfm.album_info(artist, clean_title(album.title))
    album.lastfm_listeners = int(info.get("listeners") or 0)


async def load_missing(db: AsyncSession, limit: int = 200) -> int:
    """Albums from Apple and Deezer come without the number of listeners."""
    if not lastfm.enabled():
        return await _load_fans(db)
    albums = list(await db.scalars(select(Album).where(Album.lastfm_listeners == 0, Album.main_album_id.is_(None))
                                   .order_by(Album.id)))
    artists = await repo.artists_of(db, [a.id for a in albums])
    asked = found = 0
    for album in albums:
        key = f"no-listeners:{album.id}"
        if asked >= limit:
            break
        if not artists.get(album.id) or await get_redis().exists(key):
            continue
        asked += 1
        try:
            await measure(album, artists[album.id][0].name)
        except ProviderError as exc:
            if exc.upstream != 404:
                log.warning("%s", exc.message)
                break  # the next run goes on from here
        if album.lastfm_listeners:
            found += 1
            await db.commit()
        else:
            await get_redis().set(key, 1, ex=ASK_AGAIN)
    return found


async def _load_fans(db: AsyncSession, limit: int = 60) -> int:
    """One request gives the whole discography, so albums are measured artist by artist."""
    rows = await db.execute(select(Artist, Album).join(AlbumArtist, AlbumArtist.artist_id == Artist.id)
                            .join(Album, Album.id == AlbumArtist.album_id)
                            .where(AlbumArtist.position == 0, Album.deezer_fans == 0, Album.main_album_id.is_(None))
                            .order_by(Artist.id, Album.id))
    waiting: dict[Artist, list[Album]] = {}
    for artist, album in rows:
        if not await get_redis().exists(f"no-fans:{album.id}"):
            waiting.setdefault(artist, []).append(album)
    found = failures = 0
    for artist, albums in list(waiting.items())[:limit]:
        try:
            source = await matching.match(db, artist)
            records = await deezer.artist_albums(source["id"]) if source else []
        except AppError as exc:
            log.warning("%s", exc.message)
            failures += 1
            if failures == 3:  # Deezer is down; the next run goes on from here
                break
            continue  # one bad answer must not stop the others
        for album in albums:
            key, live = title_key(album.title), is_live(album.title)
            # editions have fans of their own: the best known one speaks for the album
            album.deezer_fans = max((r.get("fans") or 0 for r in records
                                     if title_key(r["title"]) == key and is_live(r["title"]) == live), default=0)
            if album.deezer_fans:
                found += 1
            else:
                await get_redis().set(f"no-fans:{album.id}", 1, ex=ASK_AGAIN)
        await db.commit()
    return found
