"""Track lists loaded on demand and ratings of single tracks."""

import pytest
import respx
from sqlalchemy import select, text

from app.core.db import Session
from app.models import Album, Track
from app.repositories import ratings as ratings_repo
from app.services import analytics, catalog, tracklist
from app.services import math_model as mm
from tests.conftest import sign_up

API = "/api/v1"
DEEZER = "https://api.deezer.com"
ITUNES = "https://itunes.apple.com"


@respx.mock
async def test_tracks_from_deezer_are_saved_once(client, album):
    me = await sign_up(client, "anna")
    search = respx.get(f"{DEEZER}/search/album").respond(json={"data": [
        {"id": 1, "title": "Souvlaki", "artist": {"id": 10, "name": "Tribute Band"}},
        {"id": 2, "title": "Souvlaki", "artist": {"id": 11, "name": "Slowdive"}}]})
    respx.get(f"{DEEZER}/search/artist").respond(json={"data": []})
    respx.get(f"{DEEZER}/album/2/tracks").respond(json={"data": [
        {"title": "Alison", "track_position": 1, "disk_number": 1, "duration": 231},
        {"title": "Machine Gun", "track_position": 2, "disk_number": 1, "duration": 268}]})
    assert (await client.post(f"{API}/albums/{album}/tracks")).status_code == 401
    for _ in range(2):
        tracks = (await client.post(f"{API}/albums/{album}/tracks", headers=me["headers"])).json()
        assert [(t["position"], t["title"]) for t in tracks] == [(1, "Alison"), (2, "Machine Gun")]
    assert search.call_count == 3  # by fields, freely and for the artist, only the first time
    assert (await client.post(f"{API}/albums/none/tracks", headers=me["headers"])).status_code == 404


@respx.mock
async def test_album_missed_by_the_field_search(client, album):
    me = await sign_up(client, "anna")
    respx.get(f"{DEEZER}/search/album", params={"q": 'artist:"Slowdive" album:"Souvlaki"'}).respond(json={"data": []})
    respx.get(f"{DEEZER}/search/album", params={"q": 'album:"Souvlaki"'}).respond(json={"data": []})
    respx.get(f"{DEEZER}/search/album", params={"q": "Slowdive Souvlaki"}).respond(json={"data": [
        {"id": 5, "title": "Souvlaki Space Station", "nb_tracks": 1, "artist": {"id": 11, "name": "Slowdive"}},
        {"id": 6, "title": "Souvlaki (Deluxe Edition)", "nb_tracks": 30, "artist": {"id": 11, "name": "Slowdive"}},
        {"id": 7, "title": "Souvlaki", "nb_tracks": 10, "artist": {"id": 11, "name": "Slowdive"}}]})
    respx.get(f"{DEEZER}/search/artist").respond(json={"data": []})
    respx.get(f"{DEEZER}/album/7/tracks").respond(json={"data": [{"title": "Alison"}]})
    tracks = (await client.post(f"{API}/albums/{album}/tracks", headers=me["headers"])).json()
    assert [t["title"] for t in tracks] == ["Alison"]


@respx.mock
async def test_tracks_from_itunes_when_deezer_has_none(client, album):
    me = await sign_up(client, "anna")
    respx.get(url__startswith=DEEZER).respond(json={"data": []})
    respx.get(f"{ITUNES}/search").respond(json={"results": [
        {"collectionId": 1, "collectionName": "Souvlaki", "artistName": "Somebody Else", "trackCount": 9},
        {"collectionId": 2, "collectionName": "Souvlaki", "artistName": "Slowdive", "trackCount": 10}]})
    respx.get(f"{ITUNES}/lookup", params={"id": "2"}).respond(json={"results": [
        {"wrapperType": "collection"},
        {"wrapperType": "track", "trackName": "Alison", "trackNumber": 1, "discNumber": 1, "trackTimeMillis": 231000}]})
    tracks = (await client.post(f"{API}/albums/{album}/tracks", headers=me["headers"])).json()
    assert [t["title"] for t in tracks] == ["Alison"]


@respx.mock
async def test_album_without_tracks_anywhere(client, album):
    me = await sign_up(client, "anna")
    respx.get(f"{DEEZER}/search/album").respond(500)
    respx.get(f"{ITUNES}/search").respond(json={"results": []})
    answer = await client.post(f"{API}/albums/{album}/tracks", headers=me["headers"])
    assert answer.status_code == 200 and answer.json() == []


async def test_track_rating_is_private_and_separate_from_the_album(client, album):
    me, other = await sign_up(client, "anna"), await sign_up(client, "boris")
    async with Session() as db:
        db.add_all([track := Track(album_id=album, title="Alison", position=1),
                    Track(album_id=album, title="Machine Gun", position=2)])
        await db.commit()
    body = {"target_type": "track", "target_id": track.id, "score": 4.5}
    rating = (await client.put(f"{API}/ratings", json=body, headers=me["headers"])).json()
    mine = (await client.get(f"{API}/snapshot", headers=me["headers"])).json()
    assert mine["trackRatings"] == [{"id": rating["id"], "trackId": track.id, "albumId": album, "score": 4.5}]
    assert mine["ratings"] == [] and mine["albums"][0]["trackCount"] == 2
    assert (await client.get(f"{API}/snapshot", headers=other["headers"])).json()["trackRatings"] == []
    await client.delete(f"{API}/ratings/{rating['id']}", headers=me["headers"])
    assert (await client.get(f"{API}/snapshot", headers=me["headers"])).json()["trackRatings"] == []


async def test_album_refresh_keeps_track_ids(client, album, monkeypatch):
    mbid = "0" * 8 + "-0000-0000-0000-" + "0" * 12
    artist = {"id": mbid, "name": "Slowdive"}
    tracks = [{"title": "ALISON", "position": 1, "length": 5}, {"title": "New", "position": 2}]
    media = [{"position": 1, "tracks": tracks}]

    def answer(value):
        async def call(*args, **kwargs):
            return value
        return call

    for name, value in {"release_group": {"title": "Souvlaki", "artist-credit": [{"artist": artist}]},
                        "releases_of": [{"media": media}], "artist": {}}.items():
        monkeypatch.setattr(catalog.musicbrainz, name, answer(value))
    async with Session() as db:
        db.add_all([old := Track(album_id=album, title="Alison", position=7),
                    Track(album_id=album, title="Gone", position=8)])
        await db.commit()
        await catalog.ingest_album(db, mbid, existing=await db.get(Album, album))
    async with Session() as db:
        rows = {t.title: t for t in await db.scalars(select(Track))}
        assert set(rows) == {"Alison", "New"}
        assert (rows["Alison"].id, rows["Alison"].position) == (old.id, 1)


async def test_rated_songs_move_the_album_score(client, album):
    me, other = await sign_up(client, "anna"), await sign_up(client, "boris")
    async with Session() as db:
        db.add_all(tracks := [Track(album_id=album, title=f"T{n}", position=n) for n in range(4)])
        await db.commit()

    async def rate(who, kind, target, score):
        body = {"target_type": kind, "target_id": target, "score": score}
        return (await client.put(f"{API}/ratings", json=body, headers=who["headers"])).json()["id"]

    async def check(mine: float | None, others: float | None = 4):
        """The rating of the site is the mean of the same scores people see on their own scale."""
        given = [x for x in (mine, others) if x is not None]
        mean = sum(given) / len(given)
        data = (await client.get(f"{API}/snapshot")).json()
        assert sorted(r["value"] for r in data["ratings"]) == pytest.approx(sorted(given))
        assert (await client.get(f"{API}/albums/{album}")).json()["stats"]["avg"] == pytest.approx(mean)
        row = (await client.get(f"{API}/charts")).json()[0]
        assert (row["count"], row["avg"]) == (len(given), pytest.approx(mean))
        async with Session() as db:
            await ratings_repo.refresh_album_stats(db)
            view = (await db.execute(text("SELECT ratings_count, avg_score, weighted FROM album_stats"))).one()
            assert tuple(view) == (len(given), pytest.approx(mean), pytest.approx(mean))
            if mine is not None:
                taste = await analytics.taste(db, me["id"])
                assert taste["avgScore"] == pytest.approx(mine) and taste["distribution"][5] == 1

    await rate(other, "album", album, 4)
    song = await rate(me, "track", tracks[0].id, 5)
    await check(None)  # a few songs do not rate the album
    await rate(me, "album", album, 3)
    await check(3 + 0.5 * 1 / 4 * (5 - 3))
    for t in tracks[1:]:
        await rate(me, "track", t.id, 5)
    await check(4)
    await client.delete(f"{API}/ratings/{song}", headers=me["headers"])
    await check(3 + 0.5 * 3 / 4 * (5 - 3))


async def test_most_songs_rate_an_unrated_album(client, album):
    me = await sign_up(client, "anna")
    async with Session() as db:
        db.add_all(tracks := [Track(album_id=album, title=f"T{n}", position=n) for n in range(5)])
        await db.commit()

    async def rate(track, score):
        body = {"target_type": "track", "target_id": track.id, "score": score}
        assert (await client.put(f"{API}/ratings", json=body, headers=me["headers"])).status_code == 200
        return (await client.get(f"{API}/snapshot", headers=me["headers"])).json()["ratings"]

    for track, score in zip(tracks[:3], (5, 5, 4), strict=True):
        assert await rate(track, score) == []  # 60 % is not enough
    ratings = await rate(tracks[3], 4.5)  # 4 of 5, mean 4.625
    assert [r["score"] for r in ratings] == [4.5]
    # An own rating is never overwritten
    own = {"target_type": "album", "target_id": album, "score": 3}
    await client.put(f"{API}/ratings", json=own, headers=me["headers"])
    assert [r["score"] for r in await rate(tracks[4], 5)] == [3]


def test_score_from_tracks():
    assert mm.score_from_tracks(7, 9, 5) is None
    assert mm.score_from_tracks(8, 10, 4.25) == 4.5
    assert mm.score_from_tracks(11, 11, 4.68) == 4.5
    assert mm.score_from_tracks(0, 0, 0) is None


def record(title, count, kind="album"):
    return {"title": title, "count": count, "kind": kind}


@pytest.mark.parametrize(("title", "records", "count"), [
    # a namesake EP or single is not the album
    ("Slipknot", [record("Slipknot", 6, "ep"), record("Slipknot", 15), record("Slipknot (Deluxe Edition)", 25)], 15),
    ("Mutter", [record("Mutter", 4, "ep"), record("Mutter", 11)], 11),
    ("Everytime - EP", [record("Everytime", 4, "ep"), record("Everytime", 1, "single")], 4),
    # another album of the same artist is never taken
    ("Led Zeppelin (Remaster)", [record("Led Zeppelin IV (Remaster)", 8), record("Led Zeppelin (Remaster)", 9)], 9),
    ("Glory (Deluxe)", [record("...Baby One More Time", 16)], None),
    ("Till the World Ends (The Remixes)", [record("Till the World Ends", 1, "single")], None),
    ("Stone Temple Pilots (2018)", [record("Stone Temple Pilots", 13)], None),
    # the edition we have, else the usual one without bonus discs, else an incomplete copy does not win
    ("Glory (Deluxe)", [record("Glory", 12), record("Glory (Deluxe)", 17)], 17),
    ("The Joshua Tree", [record("The Joshua Tree", 25), record("The Joshua Tree", 11)], 11),
    ("Skid Row", [record("Skid Row", 9), record("Skid Row", 11)], 11),
    ("Iowa", [record("Iowa (10th Anniversary Edition)", 33)], 33),
])
def test_right_record_is_picked(title, records, count):
    found = tracklist.pick(records, title)
    assert (found and found["count"]) == count


async def test_report_shows_the_scores_of_the_site(client, album):
    me = await sign_up(client, "anna")
    async with Session() as db:
        db.add_all(songs := [Track(album_id=album, title=f"Song {n}", position=n) for n in range(4)])
        await db.commit()
        ids = [s.id for s in songs]
    for kind, target, score in (("album", album, 5), ("track", ids[0], 3)):
        body = {"target_type": kind, "target_id": target, "score": score}
        assert (await client.put(f"{API}/ratings", json=body, headers=me["headers"])).status_code == 200
    stats = (await client.get(f"{API}/analytics/me/stats", headers=me["headers"])).json()
    # 5 + 0.5 * 1/4 * (3 - 5) = 4.75
    assert stats["avgScore"] == 4.75 and [r["score"] for r in stats["ratings"]] == [4.8]
