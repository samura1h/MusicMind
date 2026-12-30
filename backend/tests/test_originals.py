"""Remasters from Deezer get the title and the year of the original album."""

import respx
from sqlalchemy import select

from app.core.db import Session
from app.models import Album
from app.services import external, originals

APPLE = "https://itunes.apple.com"


def record(title, date):
    return {"wrapperType": "collection", "collectionName": title, "releaseDate": f"{date}T07:00:00Z"}


def test_first_date():
    records = [record("Weezer", "2001-05-15"), record("Weezer", "1994-05-10"), record("Weezer (Live)", "1990-01-01")]

    def date(title, year):
        return originals.first_date(Album(title=title, release_year=year), records)

    assert date("Weezer", 2001) == "2001-05-15"
    assert date("Weezer (Deluxe Edition)", 2001) == "1994-05-10" == date("Weezer", 2016)
    assert date("Pinkerton", 1996) is None


@respx.mock
async def test_remaster_becomes_the_original():
    async with Session() as db:
        for title, date in (("Nevermind (Remastered)", "2011-09-27"), ("In Utero", "2013-09-24"),
                            ("Unknown (Deluxe)", "2015-01-01")):
            await external.add_album(db, artist="Nirvana", title=title, cover_url=None, release_date=date)
    search = respx.get(f"{APPLE}/search").respond(400)
    respx.get(f"{APPLE}/lookup", params={"id": "1"}).respond(json={"results": []})
    respx.get(f"{APPLE}/lookup", params={"id": "2"}).respond(json={"results": [
        record("Nevermind (Super Deluxe Edition)", "1991-09-24"), record("In Utero", "1993-09-21")]})
    async with Session() as db:
        assert await originals.check_missing(db) == 0  # a failure is not remembered
        search.respond(json={"results": [{"artistName": "Nirvana", "artistId": 1}, {"artistName": "Nirvana UK"},
                                         {"artistName": "Nirvana", "artistId": 2}]})
        assert await originals.check_missing(db) == 3
        assert await originals.check_missing(db) == 0
    async with Session() as db:
        rows = {a.title: a.first_release_date for a in await db.scalars(select(Album))}
        assert rows == {"Nevermind": "1991-09-24", "In Utero": "1993-09-21", "Unknown": "2015-01-01"}
        # the same remaster found again joins the original
        again = await external.add_album(db, artist="Nirvana", title="Nevermind (Remastered)", cover_url=None,
                                         release_date="2011-09-27")
        assert (again.title, again.release_year) == ("Nevermind", 1991)
