"""Listening statistics and regressions around imported plays."""

from datetime import UTC, date, datetime, timedelta

import respx
from sqlalchemy import select

from app.core.db import Session
from app.core.security import encrypt
from app.models import AlbumTag, Artist, ExternalAccount, Listen, Tag, Track
from app.services import analytics, imports, listening
from tests.conftest import sign_up

API = "/api/v1"
NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
ME = "https://api.spotify.com/v1/me"
RECENT = ME + "/player/recently-played"


async def add(user_id: str, album: str, *plays: tuple) -> None:
    """plays: (title, played_at, duration_ms, source)"""
    async with Session() as db:
        artist = await db.scalar(select(Artist).where(Artist.name == "Slowdive"))
        db.add_all(Listen(user_id=user_id, artist_id=artist.id, album_id=album, track_title=title,
                          played_at=at, duration_ms=ms, source=source) for title, at, ms, source in plays)
        await db.commit()


async def stats(user_id: str, period: str = "week", tz: str = "UTC") -> dict:
    async with Session() as db:
        return await listening.stats(db, user_id, period, tz, NOW)


async def test_time_tops_and_charts(client, album):
    me = await sign_up(client, "anna")
    async with Session() as db:
        db.add_all([Track(album_id=album, title="Alison", position=1, length_ms=240_000),
                    tag := Tag(name="dream pop")])
        await db.flush()
        db.add(AlbumTag(album_id=album, tag_id=tag.id, weight=300))
        await db.commit()
    await add(me["id"], album,
              ("Machine Gun", NOW - timedelta(days=1), 120_000, "spotify"),
              ("Machine Gun", NOW - timedelta(days=1, hours=1), None, "lastfm"),  # known from the other play
              ("alison", NOW, None, "lastfm"),  # known from the album track list
              ("Unknown", NOW - timedelta(hours=2), None, "lastfm"),  # estimated by the average
              ("Favourite", NOW, 999_000, "spotify_top"),  # not a real play
              ("Old", NOW - timedelta(days=40), 60_000, "spotify"))
    s = await stats(me["id"])
    average = (120_000 + 120_000 + 240_000) // 3
    assert (s["plays"], s["estimated"], s["totalMs"]) == (4, 1, 480_000 + average)
    assert (s["tracks"], s["artists"], s["albums"], s["activeDays"]) == (3, 1, 1, 2)
    assert s["topTracks"][0]["title"] == "Machine Gun" and s["topTracks"][0]["plays"] == 2
    assert s["timeline"]["unit"] == "day" and len(s["timeline"]["points"]) == 7
    assert [p["plays"] for p in s["timeline"]["points"]] == [0, 0, 0, 0, 0, 2, 2]
    for part in (s["hours"], s["weekdays"], [p["ms"] for p in s["timeline"]["points"]]):
        assert sum(part) == s["totalMs"]
    assert s["weekdays"][3] == 240_000 + average  # 24 December 2026 is a Thursday
    assert s["hours"][12] == 120_000 + 240_000
    genres = {g["tag"]: g["ms"] for g in s["genres"]}  # weights 100 and 300
    assert genres == {"shoegaze": s["totalMs"] / 4, "dream pop": s["totalMs"] * 3 / 4}
    assert (await stats(me["id"], "month"))["plays"] == 4
    everything = await stats(me["id"], "all")
    assert everything["plays"] == 5 and everything["since"] == "2026-11-14"
    assert everything["avgMsPerDay"] == round(everything["totalMs"] / 41)


async def test_long_history_is_drawn_by_month(client, album):
    me = await sign_up(client, "anna")
    await add(me["id"], album, ("A", datetime(2026, 3, 31, 10, tzinfo=UTC), 1000, "spotify"),
              ("B", NOW, 1000, "spotify"))
    line = (await stats(me["id"], "year"))["timeline"]
    assert line["unit"] == "month"
    assert [p["date"][:7] for p in line["points"]] == [f"2026-{m:02}" for m in range(3, 13)]
    assert [p["plays"] for p in line["points"]] == [1] + [0] * 8 + [1]


async def test_days_follow_the_users_timezone(client, album):
    me = await sign_up(client, "anna")
    await add(me["id"], album, ("Late", datetime(2026, 12, 23, 23, 30, tzinfo=UTC), 1000, "spotify"))
    assert [p["plays"] for p in (await stats(me["id"]))["timeline"]["points"]][-2:] == [1, 0]
    kyiv = await stats(me["id"], tz="Europe/Kyiv")
    assert [p["plays"] for p in kyiv["timeline"]["points"]][-2:] == [0, 1] and kyiv["hours"][1] == 1000


async def test_listening_endpoint(client):
    assert (await client.get(f"{API}/analytics/me/listening")).status_code == 401
    me = await sign_up(client, "anna")
    for period in ("week", "month", "year", "all"):
        body = (await client.get(f"{API}/analytics/me/listening?period={period}", headers=me["headers"])).json()
        assert (body["plays"], body["totalMs"], body["since"], body["topTracks"]) == (0, 0, None, [])
    for tz in ("Mars/Base", "../etc/passwd", "Europe"):
        bad = await client.get(f"{API}/analytics/me/listening", params={"tz": tz}, headers=me["headers"])
        assert bad.status_code == 422, tz


async def connect(user_id: str) -> str:
    async with Session() as db:
        account = ExternalAccount(user_id=user_id, provider="spotify", external_username="anna",
                                  access_token_enc=encrypt("token"), refresh_token_enc=encrypt("refresh"),
                                  expires_at=datetime.now(UTC) + timedelta(hours=1))
        db.add(account)
        await db.commit()
        return account.id


async def sync(account_id: str) -> datetime | None:
    async with Session() as db:
        account = await db.get(ExternalAccount, account_id)
        await imports.sync_recent(db, account)
        return account.last_sync_at


@respx.mock
async def test_sync_saves_length_and_survives_local_files(client):
    me = await sign_up(client, "anna")
    single = {"album_type": "single", "id": "s", "name": "Alison"}
    good = {"name": "Alison", "artists": [{"name": "Slowdive"}], "album": single, "duration_ms": 230_000}
    local = {"name": "tape.mp3", "artists": [{"name": ""}], "album": {"name": "", "id": None}}
    no_id = {"name": "Demo", "artists": [{"name": "Me"}], "album": {"name": "Tape", "id": None}, "duration_ms": 1}
    items = [{"track": t, "played_at": f"2026-12-24T10:0{n}:00.000Z"} for n, t in enumerate([good, local, None, no_id])]
    respx.get(RECENT).respond(json={"items": items})
    respx.get(ME).respond(json={"id": "u1"})
    respx.get(url__startswith="https://musicbrainz.org").respond(500)  # the lookup of "Tape" fails
    account = await connect(me["id"])
    assert await sync(account)
    async with Session() as db:
        rows = {x.track_title: x for x in await db.scalars(select(Listen))}
        assert set(rows) == {"Alison", "Demo"} and rows["Alison"].duration_ms == 230_000
        rows["Alison"].duration_ms = None  # as saved before lengths were stored
        await db.commit()
    await sync(account)
    async with Session() as db:
        rows = list(await db.scalars(select(Listen)))
        assert len(rows) == 2 and all(x.duration_ms for x in rows)


@respx.mock
async def test_spotify_token_is_refreshed_once(client):
    """A second worker that loaded the account earlier must reuse the new token."""
    me = await sign_up(client, "anna")
    account_id = await connect(me["id"])
    route = respx.post("https://accounts.spotify.com/api/token").respond(
        json={"access_token": "new", "refresh_token": "next", "expires_in": 3600})
    async with Session() as first, Session() as second:
        a, b = await first.get(ExternalAccount, account_id), await second.get(ExternalAccount, account_id)
        a.expires_at = b.expires_at = datetime.now(UTC) - timedelta(hours=1)
        await first.commit()
        await second.rollback()
        b = await second.get(ExternalAccount, account_id)
        assert await imports.spotify_token(first, a) == "new"
        assert await imports.spotify_token(second, b) == "new"
    assert route.call_count == 1


async def test_year_report_ignores_favourites(client, album):
    me = await sign_up(client, "anna")
    await add(me["id"], album, ("A", NOW, None, "spotify"), ("B", NOW, None, "spotify_top"))
    async with Session() as db:
        assert (await analytics.year_stats(db, me["id"], 2026))["totalListens"] == 1


@respx.mock
async def test_photo_follows_spotify_once_a_day(client):
    me = await sign_up(client, "anna")

    async def shown():
        return (await client.get(f"{API}/users/anna")).json()["avatarUrl"]

    respx.get(RECENT).respond(json={"items": []})
    profile = respx.get(ME).respond(json={"images": [
        {"url": "https://i/64", "width": 64}, {"url": "https://i/300", "width": 300},
        {"url": "javascript:1", "width": 999}]})
    account = await connect(me["id"])
    assert await shown() is None
    await sync(account)
    await sync(account)
    assert await shown() == "https://i/300" and profile.call_count == 1
    async with Session() as db:
        (await db.get(ExternalAccount, account)).last_sync_at -= timedelta(days=1)
        await db.commit()
    profile.respond(json={"images": []})  # the photo was removed in Spotify
    await sync(account)
    assert await shown() is None


@respx.mock
async def test_photo_disappears_with_the_connection(client):
    me = await sign_up(client, "anna")
    respx.get(RECENT).respond(json={"items": []})
    respx.get(ME).respond(json={"images": [{"url": "https://i/1", "width": None}]})
    await sync(await connect(me["id"]))
    assert (await client.get(f"{API}/users/anna")).json()["avatarUrl"] == "https://i/1"
    await client.delete(f"{API}/integrations/spotify", headers=me["headers"])
    assert (await client.get(f"{API}/users/anna")).json()["avatarUrl"] is None


async def test_one_day(client, album):
    me = await sign_up(client, "anna")
    late = datetime(2026, 12, 22, 22, 30, tzinfo=UTC)  # already December 23 in Kyiv
    await add(me["id"], album, ("Alison", late, 60_000, "spotify"), ("Alison", NOW, 60_000, "spotify"),
              ("Dagger", NOW - timedelta(hours=1), 90_000, "spotify"))

    async def day(value: str | None = None) -> dict:
        async with Session() as db:
            return await listening.stats(db, me["id"], "day", "Europe/Kyiv", NOW,
                                         date.fromisoformat(value or NOW.date().isoformat()))

    today = await day()
    assert (today["date"], today["plays"], today["totalMs"], today["hours"][14]) == ("2026-12-24", 2, 150_000, 60_000)
    assert [(await day(d))["plays"] for d in ("2026-12-23", "2026-12-22")] == [1, 0]
    assert (await day("2027-01-05"))["date"] == "2026-12-24"  # the future is today
    url = f"{API}/analytics/me/listening?period=day&tz=Europe/Kyiv&day="
    assert (await client.get(url + "2026-12-23", headers=me["headers"])).json()["totalMs"] == 60_000
    assert (await client.get(url + "yesterday", headers=me["headers"])).status_code == 422
