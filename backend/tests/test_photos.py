"""Artist photos from Deezer."""

import respx
from sqlalchemy import select

from app.core.db import Session
from app.integrations import deezer
from app.models import Artist
from app.services import photos

SEARCH = "https://api.deezer.com/search/artist"
CDN = "https://cdn-images.dzcdn.net/images/artist"


@respx.mock
async def test_stylised_names_are_the_same_artist():
    for ours, theirs in (("Korn", "KoЯn"), ("✝✝✝ (Crosses)", "††† (Crosses)")):
        respx.get(SEARCH, params={"q": ours}).respond(json={"data": [{"name": theirs, "nb_fan": 5}]})
        assert (await deezer.find_artist(ours))["name"] == theirs
    respx.get(SEARCH, params={"q": "!!!"}).respond(json={"data": [{"name": "???", "nb_fan": 5}]})
    assert await deezer.find_artist("!!!") is None


@respx.mock
async def test_photos_are_asked_once_and_survive_a_failure(client):
    def found(*rows):
        return {"json": {"data": [{"name": n, "nb_fan": fans, "picture_big": url} for n, fans, url in rows]}}

    async def urls():
        async with Session() as db:
            await photos.load_missing(db)
            return dict((await db.execute(select(Artist.name, Artist.image_url))).all())

    async with Session() as db:
        db.add_all(Artist(name=n) for n in ("Live", "Nobody", "Blank"))
        await db.commit()
    respx.get(SEARCH, params={"q": "Live"}).respond(**found(
        ("Live", 3, f"{CDN}/wrong/500x500.jpg"), ("LIVE", 900, f"{CDN}/band/500x500.jpg"),
        ("Live Aid", 9999, f"{CDN}/other/500x500.jpg")))
    respx.get(SEARCH, params={"q": "Nobody"}).respond(**found(("Somebody", 5, f"{CDN}/x/500x500.jpg")))
    blank = respx.get(SEARCH, params={"q": "Blank"}).respond(400)
    assert (await urls())["Blank"] is None  # an error is tried again later
    blank.respond(**found(("Blank", 1, f"{CDN}//500x500.jpg")))
    assert await urls() == {"Live": f"{CDN}/band/500x500.jpg", "Nobody": "", "Blank": ""}
    calls = respx.calls.call_count
    await urls()
    assert respx.calls.call_count == calls
    shown = {a["name"]: a["imageUrl"] for a in (await client.get("/api/v1/snapshot")).json()["artists"]}
    assert shown == {"Live": f"{CDN}/band/500x500.jpg", "Nobody": None, "Blank": None}
