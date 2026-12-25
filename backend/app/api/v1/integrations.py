import json
import logging
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Cookie, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select

from app.api.v1 import auth
from app.core.config import get_settings
from app.core.deps import DB, CurrentUser, Writer
from app.core.errors import AppError, not_found
from app.core.redis import get_redis
from app.core.security import encrypt, hash_password
from app.integrations import lastfm, spotify
from app.models import ExternalAccount, ImportJob, Listen, User
from app.schemas import HistoryIn, LastfmIn
from app.services import analytics, history
from app.workers import queue

router = APIRouter(tags=["integrations"])
log = logging.getLogger("integrations")
Provider = Literal["lastfm", "spotify"]
STATE_COOKIE = "mm_spotify_state"
COOKIE_PATH = "/api/v1"
NO_PASSWORD = "@spotify.invalid"  # email domain of accounts created by "sign in with Spotify"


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


async def _new_user(db: DB, profile: dict) -> User:
    """An account without a password: it can only be entered through Spotify."""
    name = (profile.get("display_name") or "spotify")[:80]
    username = await auth.free_username(db, re.sub(r"\W", "", name.lower()) + "@spotify")
    user = User(email=f"{username}{NO_PASSWORD}", username=username, display_name=name,
                password_hash=hash_password(secrets.token_urlsafe(32)))
    db.add(user)
    await db.flush()
    return user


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


async def _authorize(user_id: str | None, response: Response) -> dict:
    """user_id=None means "sign in with Spotify"."""
    if not get_settings().spotify_ready:
        raise AppError(503, "spotify_disabled", "Spotify не налаштовано: додайте SPOTIFY_CLIENT_ID у файл .env")
    state = secrets.token_urlsafe(24)
    verifier, challenge = spotify.new_pkce()
    await get_redis().set(f"spotify:{state}", json.dumps({"user": user_id, "verifier": verifier}), ex=600)
    # The cookie binds the callback to the browser that started the flow (CSRF protection).
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax", path=COOKIE_PATH)
    return {"url": spotify.authorize_url(state, challenge)}


@router.get("/integrations/spotify/authorize")
async def spotify_authorize(me: Writer, response: Response):
    return await _authorize(me.id, response)


@router.get("/auth/spotify/authorize")
async def spotify_sign_in(response: Response):
    return await _authorize(None, response)


def _back(page: str = "settings", **params) -> RedirectResponse:
    response = RedirectResponse(f"{get_settings().frontend_url}/{page}?{urlencode(params)}", status_code=303)
    response.delete_cookie(STATE_COOKIE, path=COOKIE_PATH)
    return response


@router.get("/integrations/spotify/callback")
async def spotify_callback(db: DB, request: Request, state: str = "", code: str = "", error: str = "",
                           mm_spotify_state: str | None = Cookie(None)):
    if not state or state != mm_spotify_state:
        return _back(spotify="error", reason="Сесія входу не збігається. Відкрийте сайт за адресою 127.0.0.1")
    raw = await get_redis().getdel(f"spotify:{state}")
    if error or not code or not raw:
        return _back(spotify="error", reason="Доступ не надано або час вийшов")
    saved = json.loads(raw)
    signing_in = saved["user"] is None
    try:
        tokens = await spotify.exchange_code(code, saved["verifier"])
        profile = await spotify.get(tokens["access_token"], "me")
    except AppError as exc:
        log.warning("spotify callback: %s", exc.message)
        return _back("login" if signing_in else "settings", spotify="error", reason=exc.message)
    spotify_id = str(profile.get("id") or "")
    linked = await db.scalar(select(ExternalAccount).where(
        ExternalAccount.provider == "spotify", ExternalAccount.external_id == spotify_id))
    if signing_in:
        if not spotify_id:
            return _back("login", spotify="error", reason="Spotify не повернув ідентифікатор акаунта")
        user = await db.get(User, linked.user_id) if linked else await _new_user(db, profile)
        saved["user"] = user.id
    elif linked and linked.user_id != saved["user"]:
        return _back(spotify="error", reason="Цей Spotify уже підключений до іншого акаунта MusicMind")
    account = await _account(db, saved["user"], "spotify")
    if account is None:
        account = ExternalAccount(user_id=saved["user"], provider="spotify")
        db.add(account)
    account.external_id = spotify_id or None
    account.external_username = profile.get("display_name") or profile.get("id", "spotify")
    account.access_token_enc = encrypt(tokens["access_token"])
    account.refresh_token_enc = encrypt(tokens["refresh_token"])
    account.expires_at = datetime.now(UTC) + timedelta(seconds=tokens.get("expires_in", 3600))
    (await db.get(User, saved["user"])).avatar_url = spotify.photo(profile)
    await db.commit()
    job = await _start_import(db, saved["user"], "spotify")
    response = _back(spotify="connected", job=job.id)
    if signing_in:
        await auth.open_session(db, await db.get(User, saved["user"]), request, response)
    return response


@router.post("/integrations/{provider}/import", status_code=202)
async def start_import(provider: Provider, me: Writer, db: DB):
    if await _account(db, me.id, provider) is None:
        raise AppError(409, "not_connected", "Спершу підключіть сервіс")
    return _job(await _start_import(db, me.id, provider))


@router.post("/integrations/spotify/history")
async def upload_history(data: HistoryIn, me: Writer, db: DB):
    """Plays read by the browser from the files of the Spotify data export, sent in parts."""
    added = await history.save(db, me.id, data.plays)
    if data.last:
        await analytics.recompute_profile(db, me.id)
        await queue.enqueue("refresh_recommendations", me.id)
    return {"added": added}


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
    if account and provider == "spotify" and me.email.endswith(NO_PASSWORD):
        raise AppError(409, "only_sign_in", "Spotify — єдиний спосіб входу в цей акаунт, тому відключити його не можна")
    if account:
        await db.delete(account)
        if provider == "spotify":
            me.avatar_url = None
    sources = ["lastfm"] if provider == "lastfm" else ["spotify", "spotify_top", history.SOURCE]
    await db.execute(delete(Listen).where(Listen.user_id == me.id, Listen.source.in_(sources)))
    await db.commit()
    await analytics.recompute_profile(db, me.id)
