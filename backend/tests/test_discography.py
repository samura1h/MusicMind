"""Opening the page of an artist brings the missing albums, but no concerts."""

import pytest
import respx
from sqlalchemy import select

from app.core.db import Session
from app.core.names import is_live
from app.models import Album, AlbumArtist
from tests.conftest import sign_up

API = "/api/v1"
DEEZER = "https://api.deezer.com"


def item(title, year="1995", kind="album"):
    return {"id": hash(title), "title": title, "record_type": kind, "release_date": f"{year}-01-01",
            "cover_xl": "https://img/1.jpg", "fans": 1}


@respx.mock
async def test_missing_albums_are_added_once(client, album):
    me = await sign_up(client, "anna")
    async with Session() as db:
        artist = await db.scalar(select(AlbumArtist.artist_id).where(AlbumArtist.album_id == album))
    url = f"{API}/artists/{artist}/albums"
    assert (await client.post(url)).status_code == 401
    respx.get(f"{DEEZER}/search/artist").respond(json={"data": [{"id": 7, "name": "Slowdive", "nb_fan": 5}]})
    albums = respx.get(f"{DEEZER}/artist/7/albums").respond(500)
    respx.get(f"{DEEZER}/search/album").respond(500)
    assert (await client.post(url, headers=me["headers"])).json() == {"added": 0}  # a failure is not remembered
    albums.respond(json={"data": [
        item("Souvlaki", "1993"), item("Souvlaki (Deluxe Edition)", "2005"), item("Pygmalion"),
        item("Just for a Day", "1991"), item("Live at the BBC"), item("Pygmalion (Live)"),
        item("Morningrise", kind="ep"), item("Star Roving", kind="single"), item("Best", kind="compile"),
        item("Greatest Hits"), item("The Best Of Slowdive")]})
    assert (await client.post(url, headers=me["headers"])).json() == {"added": 2}
    calls = albums.call_count
    assert (await client.post(url, headers=me["headers"])).json() == {"added": 0}
    assert albums.call_count == calls
    async with Session() as db:
        titles = set(await db.scalars(select(Album.title).where(Album.main_album_id.is_(None))))
    assert titles == {"Souvlaki", "Pygmalion", "Just for a Day"}
    assert (await client.post(f"{API}/artists/none/albums", headers=me["headers"])).status_code == 404


@pytest.mark.parametrize(("title", "live"), [
    ("Live at Reading", True), ("MTV Unplugged in New York", True), ("Pearl Jam (Live)", True), ("Live", True),
    ("Live In Santa Barbara, CA", True), ("2003.04.09 - Birmingham, Alabama", True), ("Live Shit: Binge & Purge", True),
    ("Minutes to Midnight Live Around the World", True), ("Helping Hands…Live & Acoustic At The Masonic", True),
    ("Iowa – Live from the Tour", True), ("Best Of Live", True), ("Live and Loud", True),
    ("Live Through This", False), ("Live Forever", False), ("Alive", False), ("Long Live", False),
    ("Delivery", False), ("Live and Let Die", False), ("Olive", False)])
def test_concerts_are_told_by_title(title, live):
    assert is_live(title) is live
