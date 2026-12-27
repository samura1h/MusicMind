"""The catalogue shows the original album: "Nevermind (Remastered)", 2011 becomes "Nevermind", 1991.

Deezer gives the date of the reissue it sells. Apple keeps the first release date even for remasters.
"""

import logging
from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.names import is_live, name_key
from app.integrations import apple
from app.models import Album, AlbumArtist, Artist
from app.repositories import catalog as repo
from app.services import editions

log = logging.getLogger("originals")
COUNTRY = "us"  # the widest iTunes catalogue
PACE = 0.3  # requests per second: Apple allows about 20 a minute
NAMESAKES = 3


def first_date(album: Album, records: Iterable[dict]) -> str | None:
    """The original date among Apple's records of the artist, or None when the album is not there."""
    title, marked = editions.base_title(album.title)
    key = name_key(title)
    dates = sorted(r["releaseDate"][:10] for r in records if r.get("releaseDate")
                   and not is_live(r["collectionName"]) and editions.title_key(r["collectionName"]) == key)
    # different albums may have one title, like the "Weezer" of 1994 and 2001: a plain title keeps its own year
    own = [d for d in dates if not marked and d[:4] == str(album.release_year)]
    return next(iter(own or dates), None)


async def _ask(artist: str, albums: list[Album]) -> dict[str, str]:
    """album id -> the original date"""
    found: dict[str, str] = {}
    people = [p for p in await apple.search(artist, "musicArtist", COUNTRY, 10, per_second=PACE)
              if name_key(p["artistName"]) == name_key(artist)]
    for person in people[:NAMESAKES]:
        records = await apple.artist_albums(str(person["artistId"]), COUNTRY, per_second=PACE)
        for album in albums:
            if album.id not in found and (date := first_date(album, records)):
                found[album.id] = date
        if len(found) == len(albums):
            break
    return found


async def _rename(db: AsyncSession, album: Album, artist: str) -> None:
    title, marked = editions.base_title(album.title)
    if not marked or album.keep_separate:
        return
    if await repo.album_by_names(db, artist, title):  # it is there on its own, a moderator decides
        return
    album.title = title
    await repo.index_album(db, album, [a.name for a in (await repo.artists_of(db, [album.id]))[album.id]])


async def check(db: AsyncSession, artist: str, albums: list[Album]) -> None:
    """Corrects albums of one artist. The caller commits. Raises AppError when Apple does not answer."""
    dates = await _ask(artist, albums)
    for album in albums:
        if date := dates.get(album.id):
            album.first_release_date, album.release_year = date, int(date[:4])
        album.original_checked_at = datetime.now(UTC)
        if not album.main_album_id:
            await _rename(db, album, artist)
            await db.flush()
            await editions.attach(db, album)


async def check_missing(db: AsyncSession, limit: int = 15) -> int:
    """Albums nobody checked yet, a few artists at a time. MusicBrainz albums already have the first date."""
    waiting = (Album.original_checked_at.is_(None), Album.mbid.is_(None), Album.main_album_id.is_(None))
    artists = (await db.execute(select(Artist.id, Artist.name).where(Artist.id.in_(
        select(AlbumArtist.artist_id).join(Album).where(AlbumArtist.position == 0, *waiting)))
        .order_by(Artist.id).limit(limit))).all()
    done = 0
    for artist_id, name in artists:
        albums = list(await db.scalars(select(Album).join(AlbumArtist).where(
            AlbumArtist.artist_id == artist_id, AlbumArtist.position == 0, *waiting).order_by(Album.id)))
        try:
            await check(db, name, albums)
        except AppError as exc:
            log.warning("%s", exc.message)
            await db.rollback()
            break  # the next run goes on from here
        await db.commit()
        done += len(albums)
    return done
