"""Made-up listeners whose scores follow the real mean scores."""

import statistics
from collections import Counter

import respx
from httpx import Response
from sqlalchemy import func, select

from app import crowd
from app.core.db import Session
from app.models import Rating, User
from app.services.tracklist import clean_title
from tests.conftest import sign_up


def test_data_has_25_albums_of_each_genre():
    data = crowd.load()
    assert Counter(a["genre"] for a in data) == dict.fromkeys(crowd.LABELS, 25)
    assert all(0.5 <= a["score"] <= 5 and a["votes"] for a in data)


def test_popular_songs_are_liked_more():
    low, middle, high = crowd.appeal([100, 200, 300])
    assert low < middle == 0 < high
    assert crowd.appeal([5, 5]) == [0, 0] and crowd.appeal([]) == []


@respx.mock
async def test_create_and_remove(client):
    await sign_up(client, "real")
    respx.get("https://api.deezer.com/search/album").mock(side_effect=lambda r: Response(200,
        json={"data": [{"id": 1, "title": a["title"], "artist": {"id": 1, "name": a["artist"]}} for a in data
                       if clean_title(a["title"]) in r.url.params["q"]]}))
    respx.get("https://api.deezer.com/search/artist").respond(json={"data": []})
    respx.get("https://api.deezer.com/album/1/tracks").respond(json={"data": [
        {"title": "Hit", "rank": 900}, {"title": "Filler", "rank": 100}]})
    everything = crowd.load()
    data = [a for g in crowd.LABELS for a in sorted((x for x in everything if x["genre"] == g),
                                                    key=lambda x: x["score"])[::24]]
    async with Session() as db:
        assert await crowd.create(db, data, per_genre=5) == 20
        assert await crowd.create(db, data, per_genre=5) == 0
        means = dict((await db.execute(select(Rating.target_id, func.avg(Rating.score)).where(
            Rating.target_type == "album").group_by(Rating.target_id))).all())
        assert len(means) == len(data)
        assert statistics.pstdev(float(m) for m in means.values()) > 0.3
        assert await db.scalar(select(func.count()).where(Rating.target_type == "track")) > 0
        assert await crowd.remove(db) == 20
        assert list(await db.scalars(select(User.username))) == ["real"]
        assert await db.scalar(select(func.count()).select_from(Rating)) == 0
