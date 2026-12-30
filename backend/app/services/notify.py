"""Events a person is told about: a new follower and a new round of albums to rate (services/rounds.py)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Notification, User, new_id

KINDS = ("follow", "round")  # rows of other kinds were written by older versions and are not shown
SHOWN = 30
KEEP = timedelta(days=90)


def _shown(user_id: str) -> tuple:
    return (Notification.user_id == user_id, Notification.kind.in_(KINDS),
            Notification.created_at > datetime.now(UTC) - KEEP)


async def followed(db: AsyncSession, actor: User, user_id: str) -> None:
    """Told once: following again after a change of mind is not news."""
    await db.execute(insert(Notification).values(id=new_id(), user_id=user_id, kind="follow", actor_id=actor.id)
                     .on_conflict_do_nothing())


async def latest(db: AsyncSession, user_id: str) -> dict:
    rows = await db.execute(select(Notification, User).outerjoin(User, User.id == Notification.actor_id)
                            .where(*_shown(user_id))
                            .order_by(Notification.created_at.desc(), Notification.id).limit(SHOWN))
    items = [{"id": note.id, "kind": note.kind, "date": note.created_at.isoformat(), "read": note.read_at is not None,
              "actor": {"username": who.username, "displayName": who.display_name} if who else None}
             for note, who in rows]
    unread = await db.scalar(select(func.count()).select_from(Notification).where(
        *_shown(user_id), Notification.read_at.is_(None)))
    return {"unread": unread, "items": items}


async def mark_read(db: AsyncSession, user_id: str) -> None:
    await db.execute(update(Notification).where(Notification.user_id == user_id, Notification.read_at.is_(None))
                     .values(read_at=func.now()))
    await db.commit()
