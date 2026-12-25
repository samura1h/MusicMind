"""Plays uploaded from the Spotify data export."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.core.db import Session
from app.models import Artist, Listen, Track
from tests.conftest import sign_up
from tests.test_listening import add

URL = "/api/v1/integrations/spotify/history"
AT = datetime(2026, 1, 5, 10, 22, 40, tzinfo=UTC)


def play(track: str, at: datetime = AT, artist: str = "Slowdive", album: str | None = None, ms: int = 100_000) -> dict:
    return {"artist": artist, "track": track, "album": album, "at": at.isoformat(), "ms": ms}


async def send(client, me, *plays, last=False) -> int:
    answer = await client.post(URL, json={"plays": plays, "last": last}, headers=me["headers"])
    assert answer.status_code == 200, answer.text
    return answer.json()["added"]


async def test_history_fills_the_year_and_is_added_once(client, album, jobs):
    me = await sign_up(client, "anna")
    async with Session() as db:
        db.add(Track(album_id=album, title="Alison", position=1))
        await db.commit()
    plays = [play("Machine Gun", album="souvlaki"), play("ALISON", AT + timedelta(hours=1)),
             play("Alison", AT + timedelta(hours=1, minutes=4)), play("Other", artist="New Band"),
             play("Future", datetime(2090, 1, 1, tzinfo=UTC))]
    assert await send(client, me, *plays, last=True) == 4
    assert await send(client, me, *plays) == 0
    # the short export has the same plays without seconds
    assert await send(client, me, play("Machine Gun", AT.replace(second=0))) == 0
    assert "refresh_recommendations" in [j[0] for j in jobs]
    async with Session() as db:
        rows = list(await db.scalars(select(Listen)))
        assert {(r.track_title, r.album_id == album) for r in rows} == {
            ("Machine Gun", True), ("ALISON", True), ("Alison", True), ("Other", False)}
        same = select(func.count()).select_from(Artist).where(func.lower(Artist.name) == "slowdive")
        assert await db.scalar(same) == 1
    stats = (await client.get("/api/v1/analytics/me/listening?period=all", headers=me["headers"])).json()
    assert (stats["plays"], stats["totalMs"], stats["since"]) == (4, 400_000, "2026-01-05")


async def test_plays_known_from_the_api_are_not_doubled(client, album):
    me = await sign_up(client, "anna")
    await add(me["id"], album, ("Alison", AT, 230_000, "spotify"))
    again, later = play("alison", AT + timedelta(minutes=4)), play("Alison", AT + timedelta(hours=2))
    assert await send(client, me, again, later) == 1


async def test_upload_is_checked(client, album):
    assert (await client.post(URL, json={"plays": []})).status_code == 401
    me = await sign_up(client, "anna")
    for bad in (play("x", ms=5), play(" "), play("x") | {"at": "2026-01-05T10:00:00"}, play("x", artist="")):
        assert (await client.post(URL, json={"plays": [bad]}, headers=me["headers"])).status_code == 422
    too_many = [play("x")] * 2001
    assert (await client.post(URL, json={"plays": too_many}, headers=me["headers"])).status_code == 422
    assert await send(client, me) == 0


async def test_disconnecting_removes_the_uploaded_history(client, album):
    me, other = await sign_up(client, "anna"), await sign_up(client, "boris")
    await send(client, me, play("Alison"))
    await send(client, other, play("Alison"))
    await client.delete("/api/v1/integrations/spotify", headers=me["headers"])
    async with Session() as db:
        assert [x.user_id for x in await db.scalars(select(Listen))] == [other["id"]]
