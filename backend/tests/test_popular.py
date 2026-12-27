"""Advice starts from what is popular in the person's genres. Last.fm answers are replaced: no network."""

import httpx
import pytest
import respx
from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.db import Session
from app.models import Album
from app.services import discovery, popularity
from tests.conftest import sign_up
from tests.test_personal_advice import advised, catalogue, rate

WS = "https://ws.audioscrobbler.com/2.0/"
STAR = "https://lastfm.freetls.fastly.net/i/u/300x300/2a96cbd8b46e442fc41c2b86b821562f.png"


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setattr(get_settings(), "lastfm_api_key", "KEY")


async def listeners(**numbers: int) -> None:
    async with Session() as db:
        for title, n in numbers.items():
            await db.execute(update(Album).where(Album.title == title.replace("_", " ")).values(lastfm_listeners=n))
        await db.commit()


async def test_popular_albums_of_the_genre_come_first(client):
    albums, me = await catalogue(metal=5, jazz=3), await sign_up(client, "anna")
    await listeners(metal_1=5_000, metal_2=900_000, metal_4=60_000, jazz_1=4_000_000)
    await rate(client, me, {albums["metal"][0]: 5, albums["jazz"][0]: 1})
    items = await advised(client, me)
    # the most popular album of all is from a genre this person does not like; metal 3 has no data: rather unknown
    assert [x["title"] for x in items] == ["metal 2", "metal 4", "metal 3", "metal 1"]


@respx.mock
async def test_popular_albums_are_added_from_lastfm(client, key):
    albums, me = await catalogue(metal=2, jazz=1), await sign_up(client, "anna")
    await rate(client, me, {albums["metal"][0]: 5, albums["jazz"][0]: 1})

    def answer(request):
        q = request.url.params
        match q["method"]:
            case "tag.getTopAlbums":
                assert q["tag"] == "metal"
                items = [("Metallica", "Metallica", "https://i/m.png"), ("Metallica", "(null)", STAR),
                         ("Various Artists", "Best of Metal", STAR), ("metal 1", "metal 1", STAR),
                         ("Slayer", "Reign in Blood", STAR)]
                top = [{"name": t, "artist": {"name": a}, "image": [{"#text": u}]} for a, t, u in items]
                return httpx.Response(200, json={"albums": {"album": top}})
            case "album.getTopTags":
                return httpx.Response(200, json={"toptags": {"tag": [{"name": "Thrash Metal", "count": 100}]}})
            case "album.getInfo" if q["artist"] == "Metallica":
                return httpx.Response(200, json={"album": {"listeners": "3000000"}})
        return httpx.Response(200, json={"error": 6, "message": "Album not found"})

    respx.get(WS).mock(side_effect=answer)
    async with Session() as db:
        added = await discovery.add_popular(db, me["id"])
        assert [a.name for a in added] == ["Metallica", "Slayer"]
        found = {a.title: a for a in await db.scalars(select(Album))}
        assert len(found) == 5
        assert (found["Metallica"].cover_url, found["Metallica"].lastfm_listeners) == ("https://i/m.png", 3_000_000)
        assert found["Reign in Blood"].cover_url is None
    assert [x["title"] for x in await advised(client, me)][0] == "Metallica"


@respx.mock
async def test_unknown_album_is_not_asked_again_at_once(key):
    await catalogue(metal=2)
    route = respx.get(WS).mock(side_effect=lambda r: httpx.Response(200, json=(
        {"album": {"listeners": "7"}} if r.url.params["album"] == "metal 0" else {"error": 6, "message": "no"})))
    async with Session() as db:
        assert await popularity.load_missing(db) == 1
        assert await popularity.load_missing(db) == 0
    assert route.call_count == 2


async def test_without_the_key_nothing_is_asked(client):
    me = await sign_up(client, "anna")
    async with Session() as db:
        assert await discovery.add_popular(db, me["id"]) == [] and await popularity.load_missing(db) == 0
