"""Catalogue entries created straight from Apple / Deezer / Last.fm data, without waiting for MusicBrainz."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Album, AlbumArtist, AlbumTag, Artist, ArtistTag
from app.repositories import catalog as repo
from app.services import editions

# one-word genres of Apple and Deezer in the spelling of our tags
SPELLING = {"hip-hop/rap": "hip hop", "hip-hop": "hip hop", "rap/hip hop": "hip hop", "r&b/soul": "r&b",
            "singer/songwriter": "singer-songwriter"}
COARSE = 40  # weight of a rough one-word genre: such artists are asked again for detailed ones


def genre_name(name: str) -> str:
    name = name.strip().lower()[:80]
    return SPELLING.get(name, name)


async def add_album(db: AsyncSession, *, artist: str, title: str, cover_url: str | None,
                    release_date: str | None = None, genres: list[str] | None = None,
                    commit: bool = True) -> Album:
    """Returns the existing album (filling gaps) or creates a new one; of an edition, its main album."""
    album = await repo.album_by_names(db, artist, title)
    if album:
        album.cover_url = album.cover_url or cover_url
        await (db.commit() if commit else db.flush())
        return await editions.root(db, album)
    performer = await repo.artist_by_name(db, artist)
    if performer is None:
        performer = Artist(name=artist[:300])
        db.add(performer)
        await db.flush()
    inherited = await repo.tags_of(db, ArtistTag, "artist_id", [performer.id])
    tags = [(t["tag"], t["weight"]) for t in inherited.get(performer.id, [])]
    if not tags:
        tags = [(genre_name(g), COARSE - n) for n, g in enumerate((genres or [])[:3]) if g.lower() != "music"]
        await repo.set_tags(db, ArtistTag, "artist_id", performer.id, tags)
    year = int(release_date[:4]) if release_date and release_date[:4].isdigit() else None
    album = Album(title=title[:400], cover_url=cover_url, release_year=year,
                  first_release_date=(release_date or "")[:10] or None, fetched_at=datetime.now(UTC))
    await repo.index_album(db, album, [artist])
    db.add(album)
    await db.flush()
    db.add(AlbumArtist(album_id=album.id, artist_id=performer.id))
    await repo.set_tags(db, AlbumTag, "album_id", album.id, tags)
    album = await editions.attach(db, album)
    await (db.commit() if commit else db.flush())
    return album
