import json
import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Cookie, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.deps import DB, CurrentUser, Writer
from app.core.errors import AppError, not_found
from app.core.redis import get_redis
from app.core.security import encrypt
from app.integrations import lastfm, spotify
from app.models import ExternalAccount, ImportJob, Listen
from app.schemas import LastfmIn
from app.services import analytics
from app.workers import queue

router = APIRouter(tags=["integrations"])
log = logging.getLogger("integrations")
Provider = Literal["lastfm", "spotify"]
STATE_COOKIE = "mm_spotify_state"
COOKIE_PATH = "/api/v1/integrations/spotify"


async def _account(db: DB, user_id: str, provider: str) -> ExternalAccount | None:
    return await db.scalar(select(ExternalAccount).where(
        ExternalAccount.user_id == user_id, ExternalAccount.provider == provider))


async def _start_import(db: DB, user_id: str, provider: str) -> ImportJob:
    fresh = datetime.now(UTC) - timedelta(minutes=30)  # an older unfinished job is considered dead
    job = await db.scalar(select(ImportJob).where(
        ImportJob.user_id == user_id, ImportJob.provider == provider,
        ImportJob.status.in_(["queued", "running"]), ImportJob.started_at > fresh))
    if job is None:
        job = ImportJob(user_id=user_id, provider=provider)
        db.add(job)
        await db.commit()
        await db.refresh(job)
        await queue.enqueue("run_import", job.id)
    return job


def _job(job: ImportJob) -> dict:
    return {"id": job.id, "provider": job.provider, "status": job.status, "total": job.items_total,
            "done": job.items_done, "error": job.error}


@router.post("/integrations/lastfm", status_code=202)
async def connect_lastfm(data: LastfmIn, me: Writer, db: DB):
    info = await lastfm.user_info(data.username)
    account = await _account(db, me.id, "lastfm")
    if account is None:
        account = ExternalAccount(user_id=me.id, provider="lastfm")
        db.add(account)
    elif account.external_username.lower() != data.username.lower():
        await db.execute(delete(Listen).where(Listen.user_id == me.id, Listen.source == "lastfm"))
    account.external_username = info.get("name") or data.username
    await db.commit()
    return _job(await _start_import(db, me.id, "lastfm"))


@router.get("/integrations/spotify/authorize")
async def spotify_authorize(me: Writer, response: Response):
    if not get_settings().spotify_ready:
        raise AppError(503, "spotify_disabled", "Spotify не налаштовано: додайте SPOTIFY_CLIENT_ID у файл .env")
    state = secrets.token_urlsafe(24)
    verifier, challenge = spotify.new_pkce()
    await get_redis().set(f"spotify:{state}", json.dumps({"user": me.id, "verifier": verifier}), ex=600)
    # The cookie binds the callback to the browser that started the flow (CSRF protection).
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax", path=COOKIE_PATH)
    return {"url": spotify.authorize_url(state, challenge)}


def _back(**params) -> RedirectResponse:
    response = RedirectResponse(f"{get_settings().frontend_url}/settings?{urlencode(params)}", status_code=303)
    response.delete_cookie(STATE_COOKIE, path=COOKIE_PATH)
    return response


@router.get("/integrations/spotify/callback")
async def spotify_callback(db: DB, state: str = "", code: str = "", error: str = "",
                           mm_spotify_state: str | None = Cookie(None)):
    if not state or state != mm_spotify_state:
        return _back(spotify="error", reason="Сесія входу не збігається. Відкрийте сайт за адресою 127.0.0.1")
    raw = await get_redis().getdel(f"spotify:{state}")
    if error or not code or not raw:
        return _back(spotify="error", reason="Доступ не надано або час вийшов")
    saved = json.loads(raw)
    try:
        tokens = await spotify.exchange_code(code, saved["verifier"])
        profile = await spotify.get(tokens["access_token"], "me")
    except AppError as exc:
        log.warning("spotify callback: %s", exc.message)
        return _back(spotify="error", reason=exc.message)
    account = await _account(db, saved["user"], "spotify")
    if account is None:
        account = ExternalAccount(user_id=saved["user"], provider="spotify")
        db.add(account)
    account.external_username = profile.get("display_name") or profile.get("id", "spotify")
    account.access_token_enc = encrypt(tokens["access_token"])
    account.refresh_token_enc = encrypt(tokens["refresh_token"])
    account.expires_at = datetime.now(UTC) + timedelta(seconds=tokens.get("expires_in", 3600))
    await db.commit()
    job = await _start_import(db, saved["user"], "spotify")
    return _back(spotify="connected", job=job.id)


@router.post("/integrations/{provider}/import", status_code=202)
async def start_import(provider: Provider, me: Writer, db: DB):
    if await _account(db, me.id, provider) is None:
        raise AppError(409, "not_connected", "Спершу підключіть сервіс")
    return _job(await _start_import(db, me.id, provider))


@router.get("/import-jobs/{job_id}")
async def import_job(job_id: str, me: CurrentUser, db: DB):
    job = await db.get(ImportJob, job_id)
    if job is None or job.user_id != me.id:
        raise not_found()
    return _job(job)


@router.delete("/integrations/{provider}", status_code=204)
async def disconnect(provider: Provider, me: Writer, db: DB):
    """Removes the tokens and the imported history."""
    account = await _account(db, me.id, provider)
    if account:
        await db.delete(account)
    sources = ["lastfm"] if provider == "lastfm" else ["spotify", "spotify_top"]
    await db.execute(delete(Listen).where(Listen.user_id == me.id, Listen.source.in_(sources)))
    await db.commit()
    await analytics.recompute_profile(db, me.id)
