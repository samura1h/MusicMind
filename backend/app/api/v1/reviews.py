from typing import Literal

from fastapi import APIRouter, Query
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.core.deps import DB, OptionalUser, Writer
from app.core.errors import AppError, forbidden, not_found
from app.models import Rating, Report, Review, ReviewLike, ReviewReply, User
from app.repositories import catalog as catalog_repo
from app.schemas import ReplyIn, ReportIn, ReviewIn, ReviewPatch
from app.services import notify, serialize
from app.services import reviews as reviews_service
from app.services.snapshot import is_moderator

router = APIRouter(tags=["reviews"])


async def _review(db: DB, review_id: str) -> Review:
    review = await db.get(Review, review_id)
    if review is None:
        raise not_found("Рецензію не знайдено")
    return review


async def _score(db: DB, review: Review) -> float:
    return await db.scalar(select(Rating.score).where(Rating.id == review.rating_id))


@router.get("/albums/{album_id}/reviews")
async def album_reviews(album_id: str, db: DB, sort: Literal["popular", "new"] = "popular",
                        page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=50)):
    order = Review.likes_count.desc() if sort == "popular" else Review.created_at.desc()
    album_id = (await catalog_repo.main_ids(db, [album_id])).get(album_id, album_id)
    rows = await db.execute(select(Review, Rating.score).join(Rating, Rating.id == Review.rating_id)
                            .where(Review.album_id == album_id, Review.is_hidden.is_(False))
                            .order_by(order, Review.id).offset((page - 1) * size).limit(size))
    return [serialize.review(review, score) for review, score in rows]


@router.post("/reviews", status_code=201)
async def create_review(data: ReviewIn, user: Writer, db: DB):
    data.album_id = (await catalog_repo.main_ids(db, [data.album_id])).get(data.album_id, data.album_id)
    rating = await db.scalar(select(Rating).where(
        Rating.user_id == user.id, Rating.target_type == "album", Rating.target_id == data.album_id))
    if rating is None:
        raise AppError(409, "rating_required", "Спершу поставте оцінку альбому")
    score = rating.score
    review = Review(user_id=user.id, album_id=data.album_id, rating_id=rating.id, title=data.title, body=data.body)
    db.add(review)
    try:
        await db.commit()
    except IntegrityError:
        raise AppError(409, "review_exists", "Ви вже написали рецензію на цей альбом") from None
    await db.refresh(review)
    return serialize.review(review, score)


@router.patch("/reviews/{review_id}")
async def edit_review(review_id: str, data: ReviewPatch, user: Writer, db: DB):
    review = await _review(db, review_id)
    if review.user_id != user.id:
        raise forbidden("Чужу рецензію змінити не можна")
    review.title, review.body = data.title, data.body
    await db.commit()
    return serialize.review(review, await _score(db, review))


@router.delete("/reviews/{review_id}", status_code=204)
async def delete_review(review_id: str, user: Writer, db: DB):
    review = await _review(db, review_id)
    if review.user_id != user.id:
        raise forbidden("Чужу рецензію видалити не можна")
    await db.delete(review)
    await db.commit()


@router.post("/reviews/{review_id}/like")
async def like_review(review_id: str, user: Writer, db: DB):
    """Toggles the like."""
    await _review(db, review_id)
    like = await db.get(ReviewLike, (user.id, review_id))
    if like:
        await db.delete(like)
    else:
        db.add(ReviewLike(user_id=user.id, review_id=review_id))
    likes = await db.scalar(update(Review).where(Review.id == review_id)
                            .values(likes_count=Review.likes_count + (-1 if like else 1))
                            .returning(Review.likes_count))
    await db.commit()
    return {"liked": like is None, "likes": likes}


@router.post("/reviews/{review_id}/report", status_code=201)
async def report_review(review_id: str, data: ReportIn, user: Writer, db: DB):
    await _review(db, review_id)
    if not await db.scalar(select(Report.id).where(Report.review_id == review_id, Report.reporter_id == user.id,
                                                   Report.reply_id.is_(None), Report.status == "open")):
        db.add(Report(review_id=review_id, reporter_id=user.id, reason=data.reason))
        await db.commit()
    return {"ok": True}


@router.get("/users/{username}/reviews")
async def user_reviews(username: str, db: DB, me: OptionalUser):
    user = await db.scalar(select(User).where(User.username == username))
    if user is None:
        raise not_found("Такого користувача немає")
    return await reviews_service.of_user(db, user.id, me)


async def _visible(db: DB, review_id: str, user: User | None) -> Review:
    review = await _review(db, review_id)
    if review.is_hidden and not is_moderator(user):
        raise not_found("Рецензію не знайдено")
    return review


@router.get("/reviews/{review_id}/replies")
async def replies(review_id: str, db: DB, me: OptionalUser):
    await _visible(db, review_id, me)
    stmt = select(ReviewReply).where(ReviewReply.review_id == review_id)
    if not is_moderator(me):
        stmt = stmt.where(ReviewReply.is_hidden.is_(False))
    return [serialize.reply(r) for r in await db.scalars(stmt.order_by(ReviewReply.created_at, ReviewReply.id))]


@router.post("/reviews/{review_id}/replies", status_code=201)
async def add_reply(review_id: str, data: ReplyIn, user: Writer, db: DB):
    review = await _visible(db, review_id, user)
    reply = ReviewReply(review_id=review_id, user_id=user.id, body=data.body)
    db.add(reply)
    await db.flush()
    await notify.replied(db, review, reply)
    await db.commit()
    await db.refresh(reply)
    return serialize.reply(reply)


async def _reply(db: DB, reply_id: str) -> ReviewReply:
    reply = await db.get(ReviewReply, reply_id)
    if reply is None:
        raise not_found("Відповідь не знайдено")
    return reply


@router.delete("/replies/{reply_id}", status_code=204)
async def delete_reply(reply_id: str, user: Writer, db: DB):
    reply = await _reply(db, reply_id)
    if reply.user_id != user.id:
        raise forbidden("Чужу відповідь видалити не можна")
    await db.delete(reply)
    await db.commit()


@router.post("/replies/{reply_id}/report", status_code=201)
async def report_reply(reply_id: str, data: ReportIn, user: Writer, db: DB):
    reply = await _reply(db, reply_id)
    if not await db.scalar(select(Report.id).where(Report.reply_id == reply_id, Report.reporter_id == user.id,
                                                   Report.status == "open")):
        db.add(Report(review_id=reply.review_id, reply_id=reply_id, reporter_id=user.id, reason=data.reason))
        await db.commit()
    return {"ok": True}
