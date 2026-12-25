"""One test per bug found in review."""

import asyncio

import respx
from sqlalchemy import select

from app.core.db import Session
from app.models import ExternalAccount, Rating, User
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


async def test_spotify_only_account_keeps_its_sign_in(client):
    me = await sign_up(client, "anna")
    async with Session() as db:
        (await db.get(User, me["id"])).email = "anna@spotify.invalid"
        db.add(ExternalAccount(user_id=me["id"], provider="spotify", external_username="anna"))
        await db.commit()
    gone = await client.delete(f"{API}/integrations/spotify", headers=me["headers"])
    assert gone.status_code == 409 and gone.json()["error"]["code"] == "only_sign_in"


@respx.mock
async def test_refused_sign_in_returns_to_the_login_page(client):
    respx.post("https://accounts.spotify.com/api/token").respond(
        json={"access_token": "a", "refresh_token": "r", "expires_in": 3600})
    respx.get("https://api.spotify.com/v1/me").respond(403)
    url = (await client.get(f"{API}/auth/spotify/authorize")).json()["url"]
    state = url.split("state=")[1].split("&")[0]
    back = await client.get(f"{API}/integrations/spotify/callback?code=abc&state={state}")
    assert "/login?spotify=error" in back.headers["location"]
