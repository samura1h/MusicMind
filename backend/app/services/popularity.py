"""How many people listen to an album: L of formulas (2.5) and (2.7) is the number of its fans on Deezer."""

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.names import is_live
from app.core.redis import get_redis
from app.integrations import deezer
from app.integrations.base import DAY
from app.models import Album, AlbumArtist, Artist
from app.services import matching
from app.services.editions import title_key

log = logging.getLogger("popularity")
ASK_AGAIN = 7 * DAY  # for albums Deezer does not know


def of(album: Album) -> int:
    return album.deezer_fans


async def load_missing(db: AsyncSession, limit: int = 60) -> int:
    """Albums come without the number of fans. One request gives the whole discography, so they are measured
    artist by artist."""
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
