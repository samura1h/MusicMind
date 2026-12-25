"""Artist photos from Deezer."""

import respx
from sqlalchemy import select

from app.core.db import Session
from app.models import Album, AlbumArtist, Artist, Role
from app.services import matching, photos
from tests.conftest import sign_up

SEARCH = "https://api.deezer.com/search/artist"
CDN = "https://cdn-images.dzcdn.net/images/artist"


@respx.mock
async def test_stylised_names_are_the_same_artist():
    for ours, theirs in (("Korn", "KoЯn"), ("✝✝✝ (Crosses)", "††† (Crosses)")):
        respx.get(SEARCH, params={"q": ours}).respond(json={"data": [{"name": theirs, "nb_fan": 5}]})
        assert (await matching.find_artist(ours, []))["name"] == theirs
    respx.get(SEARCH, params={"q": "!!!"}).respond(json={"data": [{"name": "???", "nb_fan": 5}]})
    assert await matching.find_artist("!!!", []) is None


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


@respx.mock
async def test_namesake_is_told_apart_by_an_album(client):
    api = "https://api.deezer.com"
    async with Session() as db:
        band = Artist(name="Boombox")
        db.add_all([band, album := Album(title="Меломанія (Deluxe Edition)")])
        await db.flush()
        db.add(AlbumArtist(album_id=album.id, artist_id=band.id))
        await db.commit()
    respx.get(SEARCH).respond(json={"data": [
        {"id": 1, "name": "Boombox", "nb_fan": 900, "picture_big": f"{CDN}/wrong/500x500.jpg"},
        {"id": 2, "name": "BoomBox", "nb_fan": 5, "picture_big": f"{CDN}/right/500x500.jpg"}]})
    respx.get(f"{api}/artist/1/albums").respond(json={"data": [{"title": "Party"}]})
    respx.get(f"{api}/artist/2/albums").respond(json={"data": [{"title": "Melomaniia"}]})
    async with Session() as db:
        await photos.load_missing(db)
        assert (await db.get(Artist, band.id)).image_url == f"{CDN}/right/500x500.jpg"
    # a moderator replaces the photo, others may not
    user, mod = await sign_up(client, "anna"), await sign_up(client, "marta", Role.moderator)
    url = f"/api/v1/admin/artists/{band.id}/photo"
    assert (await client.put(url, json={"deezer_id": 1}, headers=user["headers"])).status_code == 403
    answer = await client.put(url, json={"deezer_id": 1}, headers=mod["headers"])
    assert answer.json() == {"imageUrl": f"{CDN}/wrong/500x500.jpg"}
    assert (await client.put(url, json={"url": "javascript:alert(1)"}, headers=mod["headers"])).status_code == 422
    assert (await client.put(url, json={}, headers=mod["headers"])).json() == {"imageUrl": None}
    found = await client.get(f"{url}s", headers=mod["headers"])
    assert [p["id"] for p in found.json()] == [1, 2]


@respx.mock
async def test_other_alphabet_is_found_by_the_album():
    respx.get(SEARCH, params={"q": "Океан Ельзи"}).respond(json={"data": [{"id": 7, "name": "Okean Elzy"}]})
    respx.get("https://api.deezer.com/artist/7/albums").respond(json={"data": [{"title": "Модель"}]})
    assert (await matching.find_artist("Океан Ельзи", ["Модель"]))["id"] == 7
    respx.get(SEARCH, params={"q": "Скрябін"}).respond(json={"data": []})
    respx.get("https://api.deezer.com/search/album").respond(json={"data": [
        {"title": "Стриптиз", "artist": {"id": 1, "name": "Somebody"}},
        {"title": "Стриптиз", "artist": {"id": 2, "name": "Skryabin"}}]})
    assert (await matching.find_artist("Скрябін", ["Стриптиз"]))["id"] == 2
