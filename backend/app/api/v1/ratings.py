from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.core.deps import DB, Writer
from app.core.errors import forbidden, not_found
from app.models import Album, Rating, Track, User
from app.repositories import ratings as ratings_repo
from app.schemas import RatingIn
from app.services import serialize
from app.workers import queue

router = APIRouter(tags=["ratings"])


async def after_rating(user_id: str) -> None:
    """Algorithm A5: refresh aggregates, recompute the profile once per 30 s burst."""
    await queue.enqueue("refresh_stats")
    await queue.enqueue("recompute_profile", user_id, _defer_by=30, _job_id=f"taste:{user_id}")


@router.put("/ratings")
async def put_rating(data: RatingIn, user: Writer, db: DB):
    target = Album if data.target_type == "album" else Track
    subject = await db.get(target, data.target_id)
    if subject is None:
        raise not_found("Такого об'єкта немає")
    rating = await db.scalar(select(Rating).where(
        Rating.user_id == user.id, Rating.target_type == data.target_type, Rating.target_id == data.target_id))
    if rating is None:
        rating = Rating(user_id=user.id, target_type=data.target_type, target_id=data.target_id)
        db.add(rating)
    rating.score = data.score
    rating.updated_at = func.now()
    if isinstance(subject, Track):
        await db.flush()
        await ratings_repo.rate_by_tracks(db, user.id, subject.album_id)
    await db.commit()
    await db.refresh(rating)
    await after_rating(user.id)
    return serialize.rating(rating)


@router.delete("/ratings/{rating_id}", status_code=204)
async def delete_rating(rating_id: str, user: Writer, db: DB):
    rating = await db.get(Rating, rating_id)
    if rating is None:
        raise not_found()
    if rating.user_id != user.id:
        raise forbidden()
    await db.delete(rating)  # the review, if any, is removed by cascade
    await db.commit()
    await after_rating(user.id)


@router.get("/users/{username}/ratings")
async def user_ratings(username: str, db: DB, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=50)):
    user = await db.scalar(select(User).where(User.username == username))
    if user is None:
        raise not_found("Такого користувача немає")
    rows = await db.scalars(select(Rating).where(Rating.user_id == user.id, Rating.target_type == "album")
                            .order_by(Rating.updated_at.desc()).offset((page - 1) * size).limit(size))
    return [serialize.rating(r) for r in rows]
