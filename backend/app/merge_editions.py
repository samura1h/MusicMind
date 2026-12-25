"""Joins editions of albums and spellings of artists that are already in the catalogue.

python -m app.merge_editions          prints what would be joined and changes nothing
python -m app.merge_editions --apply  does it (make a backup first)
"""

import asyncio
import logging
import sys

from sqlalchemy import func, select

from app.core.db import Session
from app.core.names import name_key, plain_name
from app.models import Album, AlbumArtist, Artist, Rating
from app.repositories import ratings as ratings_repo
from app.services import analytics, editions

log = logging.getLogger("editions")


async def join_artists(db) -> list[str]:
    """Only stylised spellings ("KoЯn"): equal names with different MBIDs are namesakes."""
    lines = []
    artists = list(await db.scalars(select(Artist).order_by(Artist.name)))
    for old in [a for a in artists if plain_name(a.name) != a.name]:
        new = next((a for a in artists if a is not old and name_key(a.name) == name_key(old.name)
                    and (not a.mbid or not old.mbid or a.mbid == old.mbid)), None)
        if new:
            await editions.merge_artists(db, old, new)
            lines.append(f"{old.name} -> {new.name}")
    return lines


async def join_albums(db) -> tuple[list[str], list[str]]:
    counts = dict((await db.execute(select(Rating.target_id, func.count()).group_by(Rating.target_id))).all())
    rows = (await db.execute(select(Album, Artist.name).join(AlbumArtist, AlbumArtist.album_id == Album.id)
                             .join(Artist, Artist.id == AlbumArtist.artist_id)
                             .where(AlbumArtist.position == 0, Album.main_album_id.is_(None))
                             .order_by(Artist.name, Album.title))).all()
    for album, _ in rows:
        await editions.attach(db, album)
    names = {album.id: (artist, album.title) for album, artist in rows}
    groups: dict[str, list[str]] = {}
    for album, _ in rows:
        if album.main_album_id:
            groups.setdefault(album.main_album_id, []).append(album.id)

    def label(album_id: str) -> str:
        return f"{names[album_id][1]} [{counts.get(album_id, 0)}]"

    lines = [f"{names[main][0]}: {label(main)} <- {' | '.join(map(label, found))}" for main, found in groups.items()]
    return lines, list(groups)


async def run(apply: bool) -> None:
    async with Session() as db:
        artists = await join_artists(db)
        albums, mains = await join_albums(db)
        log.info("artists: %s\n%s\n\nalbums: %s (ratings in brackets)\n%s", len(artists), "\n".join(artists),
                 len(albums), "\n".join(albums))
        if not apply:
            await db.rollback()
            log.info("\nnothing was changed; add --apply to do it")
            return
        await db.commit()
        await ratings_repo.refresh_album_stats(db)
        for user_id in await editions.listeners(db, mains):
            await analytics.recompute_profile(db, user_id)
        log.info("\ndone")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    asyncio.run(run("--apply" in sys.argv))
