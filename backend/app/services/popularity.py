"""How many people listen to an album on Last.fm: P of formula (2.7)."""

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import get_redis
from app.integrations import lastfm
from app.integrations.base import DAY, ProviderError
from app.models import Album
from app.repositories import catalog as repo
from app.services.tracklist import clean_title

log = logging.getLogger("popularity")
ASK_AGAIN = 7 * DAY  # for albums Last.fm does not know


async def measure(album: Album, artist: str) -> None:
    info = await lastfm.album_info(artist, clean_title(album.title))
    album.lastfm_listeners = int(info.get("listeners") or 0)


async def load_missing(db: AsyncSession, limit: int = 200) -> int:
    """Albums from Apple and Deezer come without the number of listeners."""
    if not lastfm.enabled():
        return 0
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
