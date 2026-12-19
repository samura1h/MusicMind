"""MusicBrainz, Last.fm and Spotify are replaced with recorded-style responses: no network."""

from urllib.parse import parse_qs, urlparse

import respx
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import Session
from app.models import ExternalAccount, Listen
from app.services import imports
from tests.conftest import sign_up

API = "/api/v1"
MBID = "11111111-1111-1111-1111-111111111111"
ARTIST_MBID = "22222222-2222-2222-2222-222222222222"
CREDIT = [{"artist": {"id": ARTIST_MBID, "name": "Portishead"}, "joinphrase": ""}]
GROUP = {"id": MBID, "title": "Dummy", "primary-type": "Album", "first-release-date": "1994-08-22",
         "artist-credit": CREDIT, "score": 100, "genres": [{"name": "trip hop", "count": 10}]}
MB = "https://musicbrainz.org/ws/2"


def mock_musicbrainz(router):
    router.get(f"{MB}/release-group/{MBID}").respond(json=GROUP)
    router.get(f"{MB}/release-group").respond(json={"release-groups": [GROUP]})
    router.get(f"{MB}/release").respond(json={"releases": [{"date": "1994", "media": [
        {"position": 1, "tracks": [{"position": 1, "title": "Mysterons", "length": 302000}]}]}]})
    router.get(f"{MB}/artist/{ARTIST_MBID}").respond(json={"type": "Group", "country": "GB",
                                                           "genres": [{"name": "trip hop", "count": 5}]})


@respx.mock
async def test_search_and_lazy_ingest(client, jobs):
    mock_musicbrainz(respx)
    found = (await client.get(f"{API}/search?q=dummy")).json()
    assert found["remote"][0]["mbid"] == MBID and found["results"] == []
    page = (await client.get(f"{API}/albums/mbid/{MBID}")).json()
    assert page["title"] == "Dummy" and page["year"] == 1994 and page["tracks"][0]["title"] == "Mysterons"
    assert page["tags"] == [{"tag": "trip hop", "weight": 100}]
    calls = respx.calls.call_count
    assert (await client.get(f"{API}/albums/{page['id']}")).status_code == 200
    assert respx.calls.call_count == calls  # served from the database
    assert (await client.get(f"{API}/search?q=dummy")).json()["results"][0]["id"] == page["id"]
    agent = respx.calls[0].request.headers["user-agent"]
    assert agent == get_settings().mb_user_agent


@respx.mock
async def test_musicbrainz_down(client):
    route = respx.get(f"{MB}/release-group").respond(503)
    result = await client.get(f"{API}/search?q=dummy")
    assert result.status_code == 200 and "musicbrainz" in result.json()["warning"]
    assert route.call_count == 4  # 1 request + 3 retries


async def test_lastfm_without_key(client):
    user = await sign_up(client, "anna")
    response = await client.post(f"{API}/integrations/lastfm", json={"username": "anna"}, headers=user["headers"])
    assert response.status_code == 503 and response.json()["error"]["code"] == "lastfm_disabled"


@respx.mock
async def test_spotify_connect_and_import(client, jobs):
    mock_musicbrainz(respx)
    track = {"name": "Roads", "artists": [{"name": "Portishead"}], "album": {"name": "Dummy", "album_type": "album"}}
    respx.post("https://accounts.spotify.com/api/token").respond(
        json={"access_token": "AT", "refresh_token": "RT", "expires_in": 3600})
    respx.get("https://api.spotify.com/v1/me").respond(json={"id": "u1", "display_name": "Anna"})
    respx.get("https://api.spotify.com/v1/me/player/recently-played").respond(
        json={"items": [{"track": track, "played_at": "2026-12-01T10:00:00.000Z"}]})
    respx.get("https://api.spotify.com/v1/me/top/tracks").respond(json={"items": [track]})

    user = await sign_up(client, "anna")
    url = (await client.get(f"{API}/integrations/spotify/authorize", headers=user["headers"])).json()["url"]
    query = parse_qs(urlparse(url).query)
    assert query["code_challenge_method"] == ["S256"] and query["client_id"] == ["test-client"]

    callback = f"{API}/integrations/spotify/callback?code=abc&state={query['state'][0]}"
    done = await client.get(callback)
    assert done.status_code == 303 and "spotify=connected" in done.headers["location"]
    name, args = jobs[-1]
    assert name == "run_import"
    await imports.run_import(args[0])

    job = (await client.get(f"{API}/import-jobs/{args[0]}", headers=user["headers"])).json()
    assert job["status"] == "done", job
    await imports.run_import(args[0])  # repeated import must not duplicate anything
    async with Session() as db:
        assert await db.scalar(select(func.count()).select_from(Listen)) == 2
        account = await db.scalar(select(ExternalAccount))
        assert "AT" not in account.access_token_enc  # stored encrypted
    profile = (await client.get(f"{API}/analytics/me/profile", headers=user["headers"])).json()
    assert profile["totalPlays"] == 2 and profile["topTags"][0][0] == "trip hop"
    assert (await client.delete(f"{API}/integrations/spotify", headers=user["headers"])).status_code == 204
    async with Session() as db:
        assert await db.scalar(select(func.count()).select_from(Listen)) == 0


async def test_spotify_callback_rejects_foreign_state(client):
    response = await client.get(f"{API}/integrations/spotify/callback?code=abc&state=forged")
    assert response.status_code == 303 and "spotify=error" in response.headers["location"]
