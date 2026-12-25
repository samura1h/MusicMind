"""Reviews with the numbers a page shows next to them."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Album, Rating, Review, ReviewLike, ReviewReply, User
from app.services import serialize
from app.services.snapshot import is_moderator


async def _payload(db: AsyncSession, me: User | None, *where) -> list[dict]:
    stmt = (select(Review, Rating.score).join(Rating, Rating.id == Review.rating_id)
            .join(Album, Album.id == Review.album_id).where(Album.main_album_id.is_(None), *where))
    if not is_moderator(me):
        stmt = stmt.where(Review.is_hidden.is_(False))
    rows = (await db.execute(stmt.order_by(Review.created_at.desc(), Review.id))).all()
    ids = [r.id for r, _ in rows]
    replies = dict((await db.execute(select(ReviewReply.review_id, func.count()).group_by(ReviewReply.review_id)
                                     .where(ReviewReply.review_id.in_(ids), ReviewReply.is_hidden.is_(False)))).all())
    liked = set(await db.scalars(select(ReviewLike.review_id).where(
        ReviewLike.user_id == me.id, ReviewLike.review_id.in_(ids)))) if me else set()
    return [serialize.review(r, score) | {"replies": replies.get(r.id, 0), "liked": r.id in liked}
            for r, score in rows]


async def of_album(db: AsyncSession, album_id: str, me: User | None) -> list[dict]:
    return await _payload(db, me, Review.album_id == album_id)


async def of_user(db: AsyncSession, user_id: str, me: User | None) -> list[dict]:
    return await _payload(db, me, Review.user_id == user_id)
