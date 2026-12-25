"""Which Deezer artist is ours: namesakes are told apart by an album, romanised names are found by one."""

from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.names import name_key
from app.integrations import deezer
from app.models import Album, AlbumArtist, Artist
from app.services.editions import base_title, title_key

NAMESAKES = 4  # how many artists with the same name are checked
ALBUMS = 3  # how many of our albums are searched by title
CLOSE = 0.7  # "Skryabin" and "Skriabin"


async def titles_of(db: AsyncSession, artist: Artist) -> list[str]:
    return list(await db.scalars(
        select(Album.title).join(AlbumArtist).where(AlbumArtist.artist_id == artist.id, Album.main_album_id.is_(None))
        .order_by(Album.lastfm_listeners.desc(), Album.title)))


def close(a: str, b: str) -> bool:
    return SequenceMatcher(None, name_key(a), name_key(b)).ratio() >= CLOSE


async def find_artist(name: str, titles: list[str]) -> dict | None:
    """`titles` are albums of the artist in our catalogue; without them the best known namesake is taken."""
    found = await deezer.search_artists(name)
    same = sorted((a for a in found if name_key(a["name"]) == name_key(name)), key=lambda a: -a.get("nb_fan", 0))
    if not titles:
        return same[0] if same else None
    ours = {title_key(t) for t in titles}
    for candidate in same[:NAMESAKES]:
        if ours & {title_key(a["title"]) for a in await deezer.artist_albums(candidate["id"])}:
            return candidate
    for title in titles[:ALBUMS]:
        for album in await deezer.search_albums(base_title(title)[0]):
            if title_key(album["title"]) == title_key(title) and close(album["artist"]["name"], name):
                artist = album["artist"]
                return next((a for a in same if a["id"] == artist["id"]), artist)
    return None


async def match(db: AsyncSession, artist: Artist) -> dict | None:
    return await find_artist(artist.name, await titles_of(db, artist))
