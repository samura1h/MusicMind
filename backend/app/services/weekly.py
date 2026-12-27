"""Album of the week: everybody gets an own one by the genres they chose.

Guests and people whose genres are not known yet see the shared album, which a moderator may replace.
"""

import random
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PersonalWeekly, WeeklyAlbum
from app.services import analytics

GOOD = 3.5  # lower rated albums are offered only when nothing better is left
RARE = 0.25  # a genre liked so much less often than the main one is not used
BEST = 12  # the week's album is one of so many best rated ones, so people of the same genres get different albums


def monday(now: datetime | None = None) -> date:
    today = (now or datetime.now(UTC)).astimezone(ZoneInfo("Europe/Kyiv")).date()
    return today - timedelta(days=today.weekday())


async def choose(db: AsyncSession) -> str | None:
    """The best rated album at least two people know and that has not been chosen before."""
    return await db.scalar(text("""
        SELECT s.album_id FROM album_stats s JOIN albums a ON a.id = s.album_id
        WHERE a.main_album_id IS NULL AND s.album_id NOT IN (SELECT album_id FROM weekly_albums)
          AND EXISTS (SELECT 1 FROM album_artists x WHERE x.album_id = a.id)
        ORDER BY s.ratings_count >= 2 DESC, a.cover_url IS NOT NULL DESC, s.weighted DESC, a.id LIMIT 1"""))


async def shared(db: AsyncSession, now: datetime | None = None) -> dict | None:
    """The first request of the week makes the choice."""
    week = monday(now)
    album_id = await db.scalar(select(WeeklyAlbum.album_id).where(WeeklyAlbum.week == week))
    if album_id is None:
        if (chosen := await choose(db)) is None:
            return None
        await db.execute(insert(WeeklyAlbum).values(week=week, album_id=chosen).on_conflict_do_nothing())
        await db.commit()
        album_id = await db.scalar(select(WeeklyAlbum.album_id).where(WeeklyAlbum.week == week))
    return {"albumId": album_id, "since": week.isoformat(), "personal": False}


async def _best(db: AsyncSession, ids: list[str]) -> list[str]:
    rows = (await db.execute(text("""
        SELECT s.album_id, s.ratings_count >= 2 AS known, s.weighted
        FROM album_stats s JOIN albums a ON a.id = s.album_id
        WHERE a.main_album_id IS NULL AND s.album_id = ANY(:ids)
        ORDER BY s.ratings_count >= 2 DESC, a.cover_url IS NOT NULL DESC, s.weighted DESC, a.id LIMIT :best"""),
        {"ids": ids, "best": BEST})).all()
    known = [r for r in rows if r.known]
    return [r.album_id for r in [r for r in known if r.weighted >= GOOD] or known or rows]


async def choose_for(db: AsyncSession, user_id: str, week: date) -> str | None:
    """One of the best rated albums of a genre the person chose, not heard and not offered before."""
    liked, albums = await analytics.chosen_families(db, user_id)
    offered = set(await db.scalars(select(PersonalWeekly.album_id).where(PersonalWeekly.user_id == user_id)))
    best = {family: await _best(db, [a for a in ids if a not in offered]) for family, ids in sorted(albums.items())}
    best = {family: ids for family, ids in best.items() if ids}
    main = max((liked[f] for f in best), default=0)
    best = {family: ids for family, ids in best.items() if liked[family] >= RARE * main}
    if not best:
        return None
    rng = random.Random(f"{user_id}/{week}")  # a favourite genre comes up more often
    return rng.choice(best[rng.choices(list(best), [liked[f] for f in best])[0]])


async def current(db: AsyncSession, user_id: str | None = None, now: datetime | None = None) -> dict | None:
    if user_id is None:
        return await shared(db, now)
    week = monday(now)
    mine = select(PersonalWeekly.album_id).where(PersonalWeekly.user_id == user_id, PersonalWeekly.week == week)
    album_id = await db.scalar(mine)
    if album_id is None:
        if (chosen := await choose_for(db, user_id, week)) is None:
            return await shared(db, now)
        await db.execute(insert(PersonalWeekly).values(user_id=user_id, week=week, album_id=chosen)
                         .on_conflict_do_nothing())
        await db.commit()
        album_id = await db.scalar(mine)
    return {"albumId": album_id, "since": week.isoformat(), "personal": True}


async def forget(db: AsyncSession, user_id: str) -> None:
    """Other genres were chosen, so this week's album is chosen again. The caller commits."""
    await db.execute(delete(PersonalWeekly).where(PersonalWeekly.user_id == user_id, PersonalWeekly.week == monday()))


async def put(db: AsyncSession, album_id: str) -> None:
    """A moderator replaces the shared choice of this week."""
    await db.merge(WeeklyAlbum(week=monday(), album_id=album_id))
    await db.commit()
