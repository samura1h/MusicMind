"""Album of the week: one album that everybody rates and discusses."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import WeeklyAlbum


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


async def current(db: AsyncSession, now: datetime | None = None) -> dict | None:
    """The first request of the week makes the choice."""
    week = monday(now)
    album_id = await db.scalar(select(WeeklyAlbum.album_id).where(WeeklyAlbum.week == week))
    if album_id is None:
        if (chosen := await choose(db)) is None:
            return None
        await db.execute(insert(WeeklyAlbum).values(week=week, album_id=chosen).on_conflict_do_nothing())
        await db.commit()
        album_id = await db.scalar(select(WeeklyAlbum.album_id).where(WeeklyAlbum.week == week))
    return {"albumId": album_id, "since": week.isoformat()}


async def put(db: AsyncSession, album_id: str) -> None:
    """A moderator replaces the choice of this week."""
    await db.merge(WeeklyAlbum(week=monday(), album_id=album_id))
    await db.commit()
