"""Albums left without genres get them from Apple later. No network."""

import respx
from sqlalchemy import select

from app.core.db import Session
from app.models import Album, AlbumArtist, AlbumTag, Artist, Tag
from app.services import discovery, external


async def genres_of(db, album_id: str) -> list[str]:
    return list(await db.scalars(select(Tag.name).join(AlbumTag).where(AlbumTag.album_id == album_id)))


@respx.mock
async def test_missing_genres_are_loaded_once():
    async with Session() as db:
        for key, name in (("rap", "2Pac"), ("odd", "Nobody")):
            db.add_all([Artist(id=key, name=name), Album(id=key, title=name)])
            await db.flush()
            db.add(AlbumArtist(album_id=key, artist_id=key, position=0))
        await db.commit()
        route = respx.get("https://itunes.apple.com/search")
        route.side_effect = lambda request: respx.MockResponse(json={"results": (
            [{"primaryGenreName": "Hip-Hop/Rap"}] if request.url.params["term"] == "2Pac" else [])})
        assert await discovery.load_genres(db) == 1
        assert await genres_of(db, "rap") == ["hip hop"] and await genres_of(db, "odd") == []
        assert await discovery.load_genres(db) == 0
        assert route.call_count == 2  # an unknown artist is not asked again at once


def test_spelling():
    assert [external.genre_name(x) for x in ("Hip-Hop/Rap", "R&B/Soul", "Pop")] == ["hip hop", "r&b", "pop"]
