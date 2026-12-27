"""Album of the day: everybody gets an own one by the genres they chose.

Guests and people whose genres are not known yet see the shared album, which a moderator may replace.
"""

import random
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DailyAlbum, PersonalDaily
from app.services import analytics

GOOD = 3.5  # lower rated albums are offered only when nothing better is left
RARE = 0.25  # a genre liked so much less often than the main one is not used
BEST = 12  # the day's album is one of so many best rated ones, so people of the same genres get different albums
RESTS = (60, 7, 1, 0)  # days before an album may come back; a small catalogue makes them shorter


def today(now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(ZoneInfo("Europe/Kyiv")).date()


async def choose(db: AsyncSession, day: date) -> str | None:
    """The best rated album at least two people know and that has not been chosen lately."""
    for rest in RESTS:
        if album_id := await _choose(db, day - timedelta(days=rest)):
            return album_id
    return None


async def _choose(db: AsyncSession, since: date) -> str | None:
    return await db.scalar(text("""
        SELECT s.album_id FROM album_stats s JOIN albums a ON a.id = s.album_id
        WHERE a.main_album_id IS NULL AND s.album_id NOT IN (SELECT album_id FROM daily_albums WHERE day >= :since)
          AND EXISTS (SELECT 1 FROM album_artists x WHERE x.album_id = a.id)
        ORDER BY s.ratings_count >= 2 DESC, a.cover_url IS NOT NULL DESC, s.weighted DESC, a.id LIMIT 1"""),
        {"since": since})


async def shared(db: AsyncSession, now: datetime | None = None) -> dict | None:
    """The first request of the day makes the choice."""
    day = today(now)
    album_id = await db.scalar(select(DailyAlbum.album_id).where(DailyAlbum.day == day))
    if album_id is None:
        if (chosen := await choose(db, day)) is None:
            return None
        await db.execute(insert(DailyAlbum).values(day=day, album_id=chosen).on_conflict_do_nothing())
        await db.commit()
        album_id = await db.scalar(select(DailyAlbum.album_id).where(DailyAlbum.day == day))
    return {"albumId": album_id, "since": day.isoformat(), "personal": False}


async def _best(db: AsyncSession, ids: list[str]) -> list[str]:
    rows = (await db.execute(text("""
        SELECT s.album_id, s.ratings_count >= 2 AS known, s.weighted
        FROM album_stats s JOIN albums a ON a.id = s.album_id
        WHERE a.main_album_id IS NULL AND s.album_id = ANY(:ids)
        ORDER BY s.ratings_count >= 2 DESC, a.cover_url IS NOT NULL DESC, s.weighted DESC, a.id LIMIT :best"""),
        {"ids": ids, "best": BEST})).all()
    known = [r for r in rows if r.known]
    return [r.album_id for r in [r for r in known if r.weighted >= GOOD] or known or rows]


async def choose_for(db: AsyncSession, user_id: str, day: date) -> str | None:
    """One of the best rated albums of a genre the person chose, not heard and not offered lately."""
    liked, albums = await analytics.chosen_families(db, user_id)
    best: dict[str, list[str]] = {}
    for rest in RESTS:
        offered = set(await db.scalars(select(PersonalDaily.album_id).where(
            PersonalDaily.user_id == user_id, PersonalDaily.day >= day - timedelta(days=rest))))
        best = {family: await _best(db, [a for a in ids if a not in offered])
                for family, ids in sorted(albums.items())}
        best = {family: ids for family, ids in best.items() if ids}
        if best:
            break
    main = max((liked[f] for f in best), default=0)
    best = {family: ids for family, ids in best.items() if liked[family] >= RARE * main}
    if not best:
        return None
    rng = random.Random(f"{user_id}/{day}")  # a favourite genre comes up more often
    return rng.choice(best[rng.choices(list(best), [liked[f] for f in best])[0]])


async def current(db: AsyncSession, user_id: str | None = None, now: datetime | None = None) -> dict | None:
    if user_id is None:
        return await shared(db, now)
    day = today(now)
    mine = select(PersonalDaily.album_id).where(PersonalDaily.user_id == user_id, PersonalDaily.day == day)
    album_id = await db.scalar(mine)
    if album_id is None:
        if (chosen := await choose_for(db, user_id, day)) is None:
            return await shared(db, now)
        await db.execute(insert(PersonalDaily).values(user_id=user_id, day=day, album_id=chosen)
                         .on_conflict_do_nothing())
        await db.commit()
        album_id = await db.scalar(mine)
    return {"albumId": album_id, "since": day.isoformat(), "personal": True}


async def forget(db: AsyncSession, user_id: str) -> None:
    """Other genres were chosen, so today's album is chosen again. The caller commits."""
    await db.execute(delete(PersonalDaily).where(PersonalDaily.user_id == user_id, PersonalDaily.day == today()))


async def put(db: AsyncSession, album_id: str) -> None:
    """A moderator replaces the shared choice of today."""
    await db.merge(DailyAlbum(day=today(), album_id=album_id))
    await db.commit()
