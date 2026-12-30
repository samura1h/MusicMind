"""The whole discography of an artist, loaded from Deezer when somebody opens the page of the artist."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.integrations import deezer
from app.models import Album, AlbumArtist, Artist
from app.services import external, matching

log = logging.getLogger("discography")
AGAIN = timedelta(days=30)


def _fresh(artist: Artist) -> bool:
    return artist.albums_loaded_at is not None and datetime.now(UTC) - artist.albums_loaded_at < AGAIN


async def _count(db: AsyncSession, artist_id: str) -> int:
    return await db.scalar(select(func.count()).select_from(AlbumArtist).join(Album).where(
        AlbumArtist.artist_id == artist_id, Album.main_album_id.is_(None)))


async def load(db: AsyncSession, artist: Artist) -> int:
    """Returns how many albums appeared. Concerts, singles and collections are not taken."""
    if _fresh(artist) or artist.name.casefold() == "various artists":
        return 0
    try:
        source = await matching.match(db, artist)
        albums = await deezer.studio_albums(source["id"]) if source else []
    except AppError as exc:  # not marked: the next visit tries again
        log.warning("albums of %s: %s", artist.name, exc.message)
        return 0
    # two visitors may come at once: the second one waits here and finds everything done
    await db.refresh(artist, with_for_update={"key_share": True})
    if _fresh(artist):
        await db.commit()
        return 0
    before = await _count(db, artist.id)
    for item in albums:
        await external.add_album(db, artist=artist.name, title=item["title"], cover_url=item.get("cover_xl"),
                                 release_date=item.get("release_date"), commit=False)
    artist.albums_loaded_at = datetime.now(UTC)
    added = await _count(db, artist.id) - before
    await db.commit()
    return max(added, 0)
