"""Every 4 hours there are new albums to rate on the main page, and a notification says so.

The rounds start at 0, 4, 8... o'clock UTC. The site counts them the same way: frontend/src/lib/rounds.ts.
"""

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Listen, Notification, User, new_id
from app.repositories import ratings as ratings_repo
from app.services import analytics

HOURS = 4


async def _has_albums(db: AsyncSession, user_id: str) -> bool:
    """The same choice as on the page: the listening history, or the recommendations when there is none."""
    heard = set(await db.scalars(select(Listen.album_id).where(
        Listen.user_id == user_id, Listen.album_id.is_not(None)).distinct()))
    if heard:
        return bool(heard - set(await ratings_repo.album_scores(db, user_id)))
    return bool(await analytics.recommendations(db, user_id, limit=1))


async def announce(db: AsyncSession) -> int:
    """One notification per person: a new round replaces the previous one."""
    told = 0
    for user_id in list(await db.scalars(select(User.id).where(User.is_blocked.is_(False)))):
        if not await _has_albums(db, user_id):
            continue
        await db.execute(insert(Notification).values(id=new_id(), user_id=user_id, kind="round")
                         .on_conflict_do_update(constraint="uq_notification",
                                                set_={"created_at": func.now(), "read_at": None}))
        await db.commit()
        told += 1
    return told
