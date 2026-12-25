from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Query, Response
from sqlalchemy import select

from app.core.deps import DB, CurrentUser
from app.core.errors import not_found
from app.models import User
from app.services import analytics, listening, report

router = APIRouter(tags=["analytics"])


@router.get("/analytics/me/profile")
async def my_profile(me: CurrentUser, db: DB):
    return await analytics.taste(db, me.id)


@router.get("/analytics/me/stats")
async def my_stats(me: CurrentUser, db: DB, year: int | None = Query(None, ge=1900, le=2100)):
    return await analytics.year_stats(db, me.id, year or datetime.now(UTC).year)


@router.get("/analytics/me/listening")
async def my_listening(me: CurrentUser, db: DB, period: Literal["day", "week", "month", "year", "all"] = "month",
                       tz: str = Query("Europe/Kyiv", max_length=64), day: date | None = None):
    return await listening.stats(db, me.id, period, tz, day=day)


@router.get("/analytics/me/streak")
async def my_streak(me: CurrentUser, db: DB, tz: str = Query("Europe/Kyiv", max_length=64)):
    return await listening.streak(db, me.id, tz)


@router.get("/analytics/me/year")
async def my_year(me: CurrentUser, db: DB, year: int | None = Query(None, ge=1900, le=2100)):
    return await analytics.year_summary(db, me.id, year or datetime.now(UTC).year)


@router.get("/analytics/compatibility/{username}")
async def compatibility(username: str, me: CurrentUser, db: DB):
    other = await db.scalar(select(User).where(User.username == username))
    if other is None:
        raise not_found("Такого користувача немає")
    return await analytics.compat(db, me.id, other.id)


@router.get("/recommendations")
async def recommendations(me: CurrentUser, db: DB):
    return {"items": await analytics.recommendations(db, me.id),
            "discover": await analytics.discover_candidates(db, me.id)}


@router.get("/analytics/me/report", tags=["reports"])
async def my_report(me: CurrentUser, db: DB, year: int | None = Query(None, ge=1900, le=2100),
                    format: Literal["pdf", "csv"] = "pdf"):
    stats = await analytics.year_stats(db, me.id, year or datetime.now(UTC).year)
    if format == "csv":
        body, mime = report.to_csv(stats), "text/csv; charset=utf-8"
    else:
        body, mime = report.to_pdf(me.display_name, stats, await analytics.taste(db, me.id)), "application/pdf"
    name = f"musicmind-{stats['year']}.{format}"
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})
