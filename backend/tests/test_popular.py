"""Advice starts from what is popular in the person's genres. Deezer answers are replaced: no network."""

import pytest
import respx
from sqlalchemy import select, update

from app.core.db import Session
from app.models import Album, AlbumArtist
from app.services import analytics, popularity
from tests.conftest import sign_up
from tests.test_personal_advice import advised, catalogue, rate

DEEZER = "https://api.deezer.com"


async def listeners(**numbers: int) -> None:
    async with Session() as db:
        for title, n in numbers.items():
            await db.execute(update(Album).where(Album.title == title.replace("_", " ")).values(deezer_fans=n))
        await db.commit()


async def test_popular_albums_of_the_genre_come_first(client):
    albums, me = await catalogue(metal=5, jazz=3), await sign_up(client, "anna")
    await listeners(metal_1=5_000, metal_2=900_000, metal_4=60_000, jazz_1=4_000_000)
    await rate(client, me, {albums["metal"][0]: 5, albums["jazz"][0]: 1})
    items = await advised(client, me)
    # the most popular album of all is from a genre this person does not like; metal 3 has no data: rather unknown
    assert [x["title"] for x in items] == ["metal 2", "metal 4", "metal 3", "metal 1"]


@respx.mock
async def test_fans_on_deezer_are_the_popularity(client, album):
    me = await sign_up(client, "anna")
    await rate(client, me, {album: 4})
    async with Session() as db:
        assert (await analytics.taste(db, me["id"]))["mainstream"] is None  # nothing is measured yet
    respx.get(f"{DEEZER}/search/artist").respond(json={"data": [{"id": 7, "name": "Slowdive", "nb_fan": 5}]})
    route = respx.get(f"{DEEZER}/artist/7/albums").respond(json={"data": [
        {"id": 1, "title": "Souvlaki", "fans": 300}, {"id": 2, "title": "Souvlaki (Deluxe Edition)", "fans": 9000},
        {"id": 3, "title": "Souvlaki (Live)", "fans": 90_000}]})
    async with Session() as db:
        artist = await db.scalar(select(AlbumArtist.artist_id).where(AlbumArtist.album_id == album))
        db.add_all([Album(id="small", title="Small", deezer_fans=9),
                    Album(id="huge", title="Huge", deezer_fans=9_000_000),
                    Album(id="lost", title="Lost")])
        db.add(AlbumArtist(album_id="lost", artist_id=artist, position=0))
        await db.commit()
        assert await popularity.load_missing(db) == 1
        assert (await db.get(Album, album)).deezer_fans == 9000  # the best known edition, not the concert
        assert await popularity.load_missing(db) == 0
        assert route.call_count == 1
        assert (await analytics.taste(db, me["id"]))["mainstream"] == pytest.approx(0.5)
