"""Import from Last.fm by name and the periodic sync of plays. Last.fm answers are replaced: no network."""

from datetime import UTC, datetime, timedelta

import pytest
import respx
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import Session
from app.models import Artist, ExternalAccount, Listen
from app.services import imports
from tests.conftest import sign_up

API = "/api/v1"
WS = "https://ws.audioscrobbler.com/2.0/"
NOW = datetime.now(UTC).replace(microsecond=0)


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setattr(get_settings(), "lastfm_api_key", "KEY")


def plays(*items: tuple[str, datetime]):
    tracks = [{"artist": {"#text": "Slowdive"}, "album": {"#text": ""}, "name": name,
               "date": {"uts": str(int(at.timestamp()))}} for name, at in items]
    return respx.get(WS, params={"method": "user.getRecentTracks"}).respond(
        json={"recenttracks": {"track": tracks, "@attr": {"totalPages": "1"}}})


async def titles(user_id: str) -> list[str]:
    async with Session() as db:
        return list(await db.scalars(select(Listen.track_title).where(Listen.user_id == user_id)
                                     .order_by(Listen.played_at)))


async def sync(user_id: str):
    async with Session() as db:
        account = await db.scalar(select(ExternalAccount).where(
            ExternalAccount.user_id == user_id, ExternalAccount.provider == "lastfm"))
        await imports.sync_lastfm(db, account)


async def test_there_is_no_sign_in_through_lastfm(client):
    for path in ("auth/lastfm/authorize", "integrations/lastfm/authorize", "integrations/lastfm/callback/x"):
        assert (await client.get(f"{API}/{path}")).status_code in (404, 405), path
    assert (await client.get(f"{API}/snapshot")).json()["integrations"] == {"lastfm": {"enabled": True}}


@respx.mock
async def test_another_name_replaces_the_history(client):
    user = await sign_up(client, "anna")
    for name, left in (("anna", ["Alison"]), ("ANNA", ["Alison"]), ("other", [])):
        respx.get(WS, params={"method": "user.getInfo"}).respond(json={"user": {"name": name}})
        done = await client.post(f"{API}/integrations/lastfm", json={"username": name}, headers=user["headers"])
        assert done.status_code == 202
        if name == "anna":
            async with Session() as db:
                artist = Artist(name="Slowdive")
                db.add(artist)
                await db.flush()
                db.add(Listen(user_id=user["id"], artist_id=artist.id, track_title="Alison", source="lastfm",
                              played_at=NOW))
                await db.commit()
        assert await titles(user["id"]) == left
    assert (await client.delete(f"{API}/integrations/lastfm", headers=user["headers"])).status_code == 204


@respx.mock
async def test_sync_adds_only_new_plays(client):
    user = await sign_up(client, "anna")
    async with Session() as db:
        db.add(ExternalAccount(user_id=user["id"], provider="lastfm", external_username="anna"))
        await db.commit()
    route = plays(("Alison", NOW - timedelta(minutes=30)), ("Dagger", NOW - timedelta(minutes=5)))
    await sync(user["id"])
    assert route.call_count == 0  # waits for the first import
    async with Session() as db:
        (await db.scalar(select(ExternalAccount))).last_sync_at = NOW - timedelta(hours=1)
        await db.commit()
    for _ in range(2):
        await sync(user["id"])
        assert await titles(user["id"]) == ["Alison", "Dagger"]


@respx.mock
async def test_hidden_history_is_explained(client, jobs):
    respx.get(WS, params={"method": "user.getInfo"}).respond(json={"user": {"name": "anna"}})
    respx.get(WS, params={"method": "user.getRecentTracks"}).respond(403, json={"error": 17})
    user = await sign_up(client, "anna")
    job = (await client.post(f"{API}/integrations/lastfm", json={"username": "anna"}, headers=user["headers"])).json()
    await imports.run_import(job["id"])
    result = (await client.get(f"{API}/import-jobs/{job['id']}", headers=user["headers"])).json()
    assert result["status"] == "failed" and "Hide recent listening" in result["error"]
