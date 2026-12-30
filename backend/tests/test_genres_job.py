"""Albums left without genres get them from Apple later. No network."""

import respx
from sqlalchemy import select

from app.core.db import Session
from app.models import Album, AlbumArtist, AlbumTag, Artist, ArtistTag, Tag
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


@respx.mock
async def test_rough_genres_get_subgenres_when_musicbrainz_answers():
    async with Session() as db:
        db.add(tag := Tag(name="hip hop"))
        for name in ("50 Cent", "Snoop Dogg"):
            db.add_all([Artist(id=name, name=name), Album(id=name, title=name)])
            await db.flush()
            db.add_all([AlbumArtist(album_id=name, artist_id=name, position=0),
                        AlbumTag(album_id=name, tag_id=tag.id, weight=external.COARSE),
                        ArtistTag(artist_id=name, tag_id=tag.id, weight=external.COARSE)])
        await db.commit()
        tags = [{"name": "hip hop", "count": 9}, {"name": "g-funk", "count": 6}]
        answer = {"artists": [{"score": 100, "tags": tags}]}
        route = respx.get("https://musicbrainz.org/ws/2/artist")
        route.side_effect = lambda request: (
            respx.MockResponse(json=answer) if "Snoop" in request.url.params["query"] else respx.MockResponse(503))
        assert await discovery.refine_genres(db) == 1
        assert set(await genres_of(db, "Snoop Dogg")) == {"hip hop", "g-funk"}
        assert await genres_of(db, "50 Cent") == ["hip hop"]  # the rough genre stays until there is a better one
        calls = route.call_count
        assert await discovery.refine_genres(db) == 0 and route.call_count == calls  # not asked again at once


def test_spelling():
    assert [external.genre_name(x) for x in ("Hip-Hop/Rap", "R&B/Soul", "Pop")] == ["hip hop", "r&b", "pop"]
