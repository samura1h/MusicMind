from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select, update

from app.core.config import get_settings
from app.core.deps import DB, Moderator
from app.core.errors import AppError, forbidden, not_found
from app.integrations import lastfm
from app.models import Album, ApiRequestLog, Rating, RefreshToken, Report, Review, Role, User
from app.schemas import Flag, ReportDecision

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/reports")
async def reports(mod: Moderator, db: DB, status: str | None = None):
    stmt = select(Report).order_by(Report.created_at.desc())
    if status:
        stmt = stmt.where(Report.status == status)
    return [{"id": r.id, "reviewId": r.review_id, "reason": r.reason, "status": r.status}
            for r in await db.scalars(stmt)]


@router.patch("/reports/{report_id}")
async def decide(report_id: str, data: ReportDecision, mod: Moderator, db: DB):
    report = await db.get(Report, report_id)
    if report is None:
        raise not_found()
    report.status, report.resolved_by = data.status, mod.id
    await db.commit()
    return {"id": report.id, "status": report.status}


@router.patch("/reviews/{review_id}/hide")
async def hide(review_id: str, data: Flag, mod: Moderator, db: DB):
    review = await db.get(Review, review_id)
    if review is None:
        raise not_found()
    review.is_hidden = data.value
    await db.commit()
    return {"id": review.id, "hidden": review.is_hidden}


@router.patch("/users/{user_id}/block")
async def block(user_id: str, data: Flag, mod: Moderator, db: DB):
    user = await db.get(User, user_id)
    if user is None:
        raise not_found()
    if user.id == mod.id:
        raise AppError(422, "self_block", "Не можна заблокувати себе")
    if user.role == Role.admin or (user.role == Role.moderator and mod.role != Role.admin):
        raise forbidden()
    user.is_blocked = data.value
    if data.value:
        await db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id).values(revoked=True))
    await db.commit()
    return {"id": user.id, "blocked": user.is_blocked}


@router.get("/stats")
async def stats(mod: Moderator, db: DB):
    return {name: await db.scalar(select(func.count()).select_from(model))
            for name, model in [("users", User), ("albums", Album), ("ratings", Rating), ("reviews", Review)]}


@router.get("/api-health")
async def api_health(mod: Moderator, db: DB):
    since = datetime.now(UTC) - timedelta(days=1)
    log = ApiRequestLog
    rows = await db.execute(select(
        log.provider, func.count(),
        func.percentile_cont(0.5).within_group(log.duration_ms).filter(log.from_cache.is_(False)),
        func.count().filter(log.from_cache),
        func.count().filter((log.status_code >= 400) | (log.status_code == 0)),
    ).where(log.created_at >= since).group_by(log.provider))
    data = {p: {"requests": n, "p50": None if p50 is None else round(p50), "cache": hits / n, "errors": err / n}
            for p, n, p50, hits, err in rows}
    s = get_settings()
    enabled = {"musicbrainz": True, "lastfm": lastfm.enabled(), "spotify": s.spotify_ready}
    empty = {"requests": 0, "p50": None, "cache": None, "errors": None}
    return [{"provider": name, "enabled": on, **data.get(name, empty)} for name, on in enabled.items()]
