from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select, update

from app.core.config import get_settings
from app.core.deps import DB, Moderator
from app.core.errors import AppError, forbidden, not_found
from app.integrations import deezer, lastfm
from app.models import (
    Album,
    ApiRequestLog,
    Artist,
    Rating,
    RefreshToken,
    Report,
    Review,
    ReviewReply,
    Role,
    User,
)
from app.schemas import Flag, MergeIn, PhotoIn, ReportDecision, WeeklyIn
from app.services import editions, weekly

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


@router.patch("/replies/{reply_id}/hide")
async def hide_reply(reply_id: str, data: Flag, mod: Moderator, db: DB):
    reply = await db.get(ReviewReply, reply_id)
    if reply is None:
        raise not_found()
    reply.is_hidden = data.value
    await db.commit()
    return {"id": reply.id, "hidden": reply.is_hidden}


async def _album(db: DB, album_id: str) -> Album:
    album = await db.get(Album, album_id)
    if album is None:
        raise not_found("Альбом не знайдено")
    return album


@router.post("/albums/{album_id}/merge")
async def merge_album(album_id: str, data: MergeIn, mod: Moderator, db: DB):
    """Makes the album an edition of another one, for pairs that were not recognised."""
    main = await editions.root(db, await _album(db, data.into))
    await editions.merge(db, await _album(db, album_id), main)
    await db.commit()
    await editions.recalculate(db, [main.id])
    return {"id": main.id}


@router.post("/albums/{album_id}/split")
async def split_album(album_id: str, mod: Moderator, db: DB):
    main = await editions.split(db, await _album(db, album_id))
    await db.commit()
    await editions.recalculate(db, [main.id, album_id])
    return {"id": album_id}


@router.put("/weekly")
async def put_weekly(data: WeeklyIn, mod: Moderator, db: DB):
    album = await editions.root(db, await _album(db, data.album_id))
    await weekly.put(db, album.id)
    return {"albumId": album.id}


async def _artist(db: DB, artist_id: str) -> Artist:
    artist = await db.get(Artist, artist_id)
    if artist is None:
        raise not_found("Артиста не знайдено")
    return artist


@router.get("/artists/{artist_id}/photos")
async def photo_candidates(artist_id: str, mod: Moderator, db: DB):
    artist = await _artist(db, artist_id)
    return [{"id": a["id"], "name": a["name"], "fans": a.get("nb_fan", 0), "imageUrl": deezer.picture(a)}
            for a in await deezer.search_artists(artist.name) if deezer.picture(a)]


@router.put("/artists/{artist_id}/photo")
async def put_photo(artist_id: str, data: PhotoIn, mod: Moderator, db: DB):
    artist = await _artist(db, artist_id)
    url = data.url
    if data.deezer_id:
        found = await deezer.search_artists(artist.name)
        url = next((deezer.picture(a) for a in found if a["id"] == data.deezer_id), None)
        if not url:
            raise not_found("Такого фото немає")
    artist.image_url = url or ""  # an empty string is never looked up again
    await db.commit()
    return {"imageUrl": artist.image_url or None}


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
