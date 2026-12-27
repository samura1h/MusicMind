"""One test per bug found in review."""

import asyncio

from sqlalchemy import select

from app.core.db import Session
from app.models import Rating
from app.workers.tasks import WorkerSettings
from tests.conftest import sign_up

API = "/api/v1"


async def test_successful_logins_are_not_limited(client):
    await sign_up(client, "olena")
    good = {"email": "olena@example.com", "password": "password123"}
    assert [(await client.post(f"{API}/auth/login", json=good)).status_code for _ in range(7)] == [200] * 7


async def test_profile_can_be_recomputed_again_at_once():
    job = next(f for f in WorkerSettings.functions if getattr(f, "name", "") == "recompute_profile")
    assert job.keep_result_s == 0


async def test_double_click_does_not_break_rating(client, album):
    me = await sign_up(client, "anna")
    body = {"target_id": album, "score": 4}
    done = await asyncio.gather(*(client.put(f"{API}/ratings", json=body, headers=me["headers"]) for _ in range(5)))
    assert {r.status_code for r in done} <= {200, 409} and 200 in {r.status_code for r in done}
    async with Session() as db:
        assert len(list(await db.scalars(select(Rating)))) == 1


async def test_search_takes_wildcards_literally(client, album):
    for kind in ("artist", "track"):
        assert (await client.get(f"{API}/search", params={"q": "%", "type": kind})).json()["results"] == []
