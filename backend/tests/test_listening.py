"""Listening statistics."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.core.db import Session
from app.models import AlbumTag, Artist, Listen, Tag, Track
from app.services import listening
from tests.conftest import sign_up

API = "/api/v1"
NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)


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
              ("Machine Gun", NOW - timedelta(days=1), 120_000, "lastfm"),
              ("Machine Gun", NOW - timedelta(days=1, hours=1), None, "lastfm"),  # known from the other play
              ("alison", NOW, None, "lastfm"),  # known from the album track list
              ("Unknown", NOW - timedelta(hours=2), None, "lastfm"),  # estimated by the average
              ("Old", NOW - timedelta(days=40), 60_000, "lastfm"))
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
    await add(me["id"], album, ("A", datetime(2026, 3, 31, 10, tzinfo=UTC), 1000, "lastfm"),
              ("B", NOW, 1000, "lastfm"))
    line = (await stats(me["id"], "year"))["timeline"]
    assert line["unit"] == "month"
    assert [p["date"][:7] for p in line["points"]] == [f"2026-{m:02}" for m in range(3, 13)]
    assert [p["plays"] for p in line["points"]] == [1] + [0] * 8 + [1]


async def test_days_follow_the_users_timezone(client, album):
    me = await sign_up(client, "anna")
    await add(me["id"], album, ("Late", datetime(2026, 12, 23, 23, 30, tzinfo=UTC), 1000, "lastfm"))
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


async def test_one_day(client, album):
    me = await sign_up(client, "anna")
    late = datetime(2026, 12, 22, 22, 30, tzinfo=UTC)  # already December 23 in Kyiv
    await add(me["id"], album, ("Alison", late, 60_000, "lastfm"), ("Alison", NOW, 60_000, "lastfm"),
              ("Dagger", NOW - timedelta(hours=1), 90_000, "lastfm"))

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
