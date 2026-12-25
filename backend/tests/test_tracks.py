"""Track lists loaded on demand and ratings of single tracks."""

import httpx
import pytest
import respx
from sqlalchemy import select, text

from app.core.db import Session
from app.models import Album, Track
from app.repositories import ratings as ratings_repo
from app.services import analytics, catalog
from app.services import math_model as mm
from tests.conftest import sign_up
from tests.test_listening import connect

API = "/api/v1"
DEEZER = "https://api.deezer.com"


@respx.mock
async def test_tracks_from_deezer_are_saved_once(client, album):
    me = await sign_up(client, "anna")
    search = respx.get(f"{DEEZER}/search/album").respond(json={"data": [
        {"id": 1, "title": "Souvlaki", "artist": {"name": "Tribute Band"}},
        {"id": 2, "title": "Souvlaki", "artist": {"name": "Slowdive"}}]})
    respx.get(f"{DEEZER}/album/2/tracks").respond(json={"data": [
        {"title": "Alison", "track_position": 1, "disk_number": 1, "duration": 231},
        {"title": "Machine Gun", "track_position": 2, "disk_number": 1, "duration": 268}]})
    assert (await client.post(f"{API}/albums/{album}/tracks")).status_code == 401
    for _ in range(2):
        tracks = (await client.post(f"{API}/albums/{album}/tracks", headers=me["headers"])).json()
        assert [(t["position"], t["title"]) for t in tracks] == [(1, "Alison"), (2, "Machine Gun")]
    assert search.call_count == 1
    assert (await client.post(f"{API}/albums/none/tracks", headers=me["headers"])).status_code == 404


@respx.mock
async def test_tracks_from_spotify_come_page_by_page(client, album):
    me = await sign_up(client, "anna")
    await connect(me["id"])
    async with Session() as db:
        (await db.get(Album, album)).spotify_id = "s" * 22
        await db.commit()

    def page(route_request):
        start = int(route_request.url.params["offset"])
        items = [{"name": f"T{n}", "track_number": n + 1, "disc_number": 1, "duration_ms": 1000}
                 for n in range(start, min(start + 50, 60))]
        return httpx.Response(200, json={"items": items, "next": "more" if start == 0 else None})

    respx.get(f"https://api.spotify.com/v1/albums/{'s' * 22}/tracks").mock(side_effect=page)
    tracks = (await client.post(f"{API}/albums/{album}/tracks", headers=me["headers"])).json()
    assert len(tracks) == 60 and tracks[-1]["title"] == "T59"


@respx.mock
async def test_album_without_tracks_anywhere(client, album):
    me = await sign_up(client, "anna")
    respx.get(f"{DEEZER}/search/album").respond(500)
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
                        "releases_of": [{"media": media}], "release_links": [], "artist": {}}.items():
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
        """The same numbers in the snapshot, on the album page, in the chart and in the database view."""
        given = [x for x in (mine, others) if x is not None]
        mean = sum(given) / len(given)
        data = (await client.get(f"{API}/snapshot")).json()
        assert sorted(r["value"] for r in data["ratings"]) == pytest.approx(sorted(given))
        assert (await client.get(f"{API}/albums/{album}")).json()["stats"]["avg"] == pytest.approx(mean)
        row = (await client.get(f"{API}/charts")).json()[0]
        assert (row["count"], row["avg"], row["weighted"]) == (len(given), pytest.approx(mean), pytest.approx(mean))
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
