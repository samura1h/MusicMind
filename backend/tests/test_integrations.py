"""MusicBrainz, Last.fm and Spotify are replaced with recorded-style responses: no network."""

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import httpx
import respx
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import Session
from app.models import Artist, ExternalAccount, Listen
from app.services import discovery, imports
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
    respx.get("https://api.spotify.com/v1/me/albums").respond(json={"items": []})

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


@respx.mock
async def test_country_chart_and_album_import(client):
    respx.get(url__startswith="https://rss.marketingtools.apple.com/api/v2/ua/").respond(json={"feed": {"results": [
        {"id": "1", "name": "Album", "artistName": "Artist", "artworkUrl100": "https://a/100x100bb.jpg", "url": "u"}]}})
    respx.get("https://itunes.apple.com/lookup").respond(json={"results": [{
        "collectionName": "Album", "artistName": "Artist", "artworkUrl100": "https://a/100x100bb.jpg",
        "releaseDate": "2026-01-01", "primaryGenreName": "Pop"}]})
    chart = (await client.get(f"{API}/charts/country?country=ua")).json()
    assert chart[0]["coverUrl"] == "https://a/600x600bb.jpg"
    assert (await client.get(f"{API}/charts/country?country=../x")).status_code == 422
    body = {"source": "apple", "id": "1", "country": "ua"}
    assert (await client.post(f"{API}/catalog/import", json=body)).status_code == 401
    user = await sign_up(client, "anna")
    first = (await client.post(f"{API}/catalog/import", json=body, headers=user["headers"])).json()
    again = (await client.post(f"{API}/catalog/import", json=body, headers=user["headers"])).json()
    assert first == again
    page = (await client.get(f"{API}/albums/{first['id']}")).json()
    assert page["year"] == 2026 and page["tags"] == [{"tag": "pop", "weight": 40}]


@respx.mock
async def test_sign_in_with_spotify(client, jobs):
    respx.post("https://accounts.spotify.com/api/token").respond(
        json={"access_token": "AT", "refresh_token": "RT", "expires_in": 3600})
    respx.get("https://api.spotify.com/v1/me").respond(json={
        "id": "sp-42", "display_name": "Anna K", "images": [{"url": "https://i/me.jpg", "width": 300}]})
    ids = []
    for _ in range(2):  # the second sign-in must reuse the account
        url = (await client.get(f"{API}/auth/spotify/authorize")).json()["url"]
        state = parse_qs(urlparse(url).query)["state"][0]
        done = await client.get(f"{API}/integrations/spotify/callback?code=abc&state={state}")
        assert "spotify=connected" in done.headers["location"]
        session = (await client.post(f"{API}/auth/refresh")).json()
        ids.append(session["user"]["id"])
        assert session["user"]["displayName"] == "Anna K"
        assert session["user"]["avatarUrl"] == "https://i/me.jpg"
    assert ids[0] == ids[1]


@respx.mock
async def test_spotify_album_is_added_without_musicbrainz(client, jobs):
    album = {"id": "a" * 22, "name": "New One", "album_type": "album", "release_date": "2026-05-05",
             "artists": [{"name": "Someone"}], "images": [{"url": "https://i/cover.jpg"}]}
    track = {"name": "Song", "artists": [{"name": "Someone"}], "album": album}
    respx.post("https://accounts.spotify.com/api/token").respond(
        json={"access_token": "AT", "refresh_token": "RT", "expires_in": 3600})
    respx.get("https://api.spotify.com/v1/me").respond(json={"id": "sp-1", "display_name": "Anna"})
    respx.get("https://api.spotify.com/v1/me/player/recently-played").respond(json={"items": []})
    respx.get("https://api.spotify.com/v1/me/top/tracks").respond(json={"items": [track]})
    respx.get("https://api.spotify.com/v1/me/albums").respond(json={"items": [{"album": album}]})
    user = await sign_up(client, "anna")
    url = (await client.get(f"{API}/integrations/spotify/authorize", headers=user["headers"])).json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    await client.get(f"{API}/integrations/spotify/callback?code=abc&state={state}")
    await imports.run_import(jobs[-1][1][0])
    albums = (await client.get(f"{API}/snapshot")).json()["albums"]
    assert [(a["title"], a["spotifyId"], a["coverUrl"]) for a in albums] == [("New One", "a" * 22, "https://i/cover.jpg")]
    library = (await client.get(f"{API}/integrations/spotify/library", headers=user["headers"])).json()
    assert library["saved"][0]["title"] == "New One" and library["recent"] == []


@respx.mock
async def test_recommendations_follow_what_the_user_listens_to(client, album, jobs):
    user = await sign_up(client, "anna")
    async with Session() as db:
        artist = await db.scalar(select(Artist).where(Artist.name == "Slowdive"))
        db.add(Listen(user_id=user["id"], artist_id=artist.id, album_id=album, track_title="Alison",
                      played_at=datetime.now(UTC), source="spotify"))
        await db.commit()
    respx.get(f"{MB}/artist").respond(json={"artists": [{"score": 100, "tags": [{"name": "shoegaze", "count": 5}]}]})
    deezer = "https://api.deezer.com"
    respx.get(f"{deezer}/search/artist").respond(json={"data": [{"id": 1, "name": "Slowdive"}]})
    respx.get(f"{deezer}/artist/1/albums").respond(json={"data": [{"title": "Souvlaki"}]})
    respx.get(f"{deezer}/artist/1/related").respond(
        json={"data": [{"id": 1, "name": "SlowdivE*"}, {"id": 2, "name": "Ride"}]})
    respx.get(f"{deezer}/artist/2/albums").respond(json={"data": [
        {"title": "Nowhere", "record_type": "album", "fans": 9, "cover_xl": "https://i/n.jpg"}]})
    async with Session() as db:
        await discovery.refresh(db, user["id"])
    items = (await client.get(f"{API}/recommendations", headers=user["headers"])).json()["items"]
    assert [(x["artist"], x["title"]) for x in items] == [("Ride", "Nowhere")]  # not the heard Souvlaki
    assert items[0]["genre"] > 0.9 and items[0]["sim"] > 0.8


@respx.mock
async def test_online_search_and_artist_import(client):
    release = {"wrapperType": "collection", "collectionId": 7, "artistId": 5, "collectionName": "Record",
               "artistName": "Band", "artworkUrl100": "https://a/100x100bb.jpg", "releaseDate": "2020-02-02",
               "primaryGenreName": "Rock"}
    found = {"musicArtist": [{"artistId": 5, "artistName": "Band"}], "album": [release],
             "song": [release | {"trackId": 9, "trackName": "Tune"}]}
    respx.get("https://itunes.apple.com/search").mock(
        side_effect=lambda r: httpx.Response(200, json={"results": found[r.url.params["entity"]]}))
    respx.get("https://itunes.apple.com/lookup").respond(json={"results": [{"wrapperType": "artist"}, release]})
    hits = (await client.get(f"{API}/search/online?q=band")).json()
    assert hits["artists"][0]["id"] == "5" and hits["songs"][0]["albumId"] == "7"
    assert hits["albums"][0]["year"] == "2020"
    assert (await client.post(f"{API}/catalog/import-artist", json={"id": "5", "name": "Band"})).status_code == 401
    user = await sign_up(client, "anna")
    done = await client.post(f"{API}/catalog/import-artist", json={"id": "5", "name": "Band"}, headers=user["headers"])
    assert done.status_code == 200 and done.json()["id"]

