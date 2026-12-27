import re
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Cookie, Request, Response
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.deps import DB, CurrentUser
from app.core.errors import AppError
from app.core.rate_limiter import forget, hit
from app.core.security import (
    REFRESH_TTL,
    create_access_token,
    hash_password,
    new_refresh_token,
    token_hash,
    verify_password,
)
from app.models import RefreshToken, User
from app.schemas import Forgot, Login, Register, Reset
from app.services import accounts, serialize
from app.workers import queue

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE = "mm_refresh"


async def open_session(db: DB, user: User, request: Request, response: Response) -> dict:
    token = new_refresh_token()
    db.add(RefreshToken(user_id=user.id, token_hash=token_hash(token), expires_at=datetime.now(UTC) + REFRESH_TTL))
    await db.commit()
    response.set_cookie(COOKIE, token, max_age=int(REFRESH_TTL.total_seconds()), httponly=True, samesite="lax",
                        secure=request.url.scheme == "https", path="/api/v1/auth")
    return {"access_token": create_access_token(user.id), "token_type": "bearer",
            "user": serialize.me(user)}


async def free_username(db: DB, email: str) -> str:
    base = re.sub(r"[^a-z0-9_]", "", email.split("@")[0].lower())[:24] or "user"
    name = base if len(base) >= 3 else f"{base}_mm"
    while await db.scalar(select(User.id).where(User.username == name)):
        name = f"{base}_{secrets.token_hex(2)}"
    return name


@router.post("/register", status_code=201)
async def register(data: Register, db: DB, request: Request, response: Response):
    email = data.email.lower()
    if await db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise AppError(409, "email_taken", "Цей email уже зареєстрований")
    if data.username and await db.scalar(select(User.id).where(User.username == data.username)):
        raise AppError(409, "username_taken", "Такий нікнейм уже зайнятий")
    username = data.username or await free_username(db, email)
    user = User(email=email, username=username, password_hash=hash_password(data.password),
                display_name=(data.display_name or "").strip() or username, birth_date=data.birth_date)
    db.add(user)
    await db.flush()
    return await open_session(db, user, request, response)


@router.post("/login")
async def login(data: Login, db: DB, request: Request, response: Response):
    email = data.email.lower()
    client = request.client.host if request.client else "?"
    attempts = f"login:{client}:{email}"
    if not await hit(attempts, 5, 15 * 60):
        raise AppError(429, "too_many_attempts", "Забагато спроб входу. Спробуйте за 15 хвилин")
    user = await db.scalar(select(User).where(func.lower(User.email) == email))
    if not user or not verify_password(data.password, user.password_hash):
        raise AppError(401, "bad_credentials", "Неправильний email або пароль")
    await forget(attempts)  # only failed attempts count
    return await open_session(db, user, request, response)


@router.post("/forgot", status_code=204)
async def forgot(data: Forgot):
    """Always the same answer: it must not tell whether the address has an account."""
    if not get_settings().smtp_host:
        raise AppError(503, "no_mail", "Сайт поки не може надсилати листи. Зверніться до адміністратора")
    email = data.email.lower()
    if await hit(f"forgot:{email}", 3, 60 * 60):
        await queue.enqueue("send_reset_link", email)


@router.post("/reset")
async def reset(data: Reset, db: DB, request: Request, response: Response):
    user = await accounts.set_password(db, data.token, data.password)
    return await open_session(db, user, request, response)


@router.post("/refresh")
async def refresh(db: DB, request: Request, response: Response, mm_refresh: str | None = Cookie(None)):
    row = mm_refresh and await db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash(mm_refresh)).with_for_update())
    if not row or row.revoked or row.expires_at < datetime.now(UTC):
        raise AppError(401, "no_session", "Увійдіть ще раз")
    row.revoked = True  # rotation: a refresh token works once
    return await open_session(db, await db.get(User, row.user_id), request, response)


@router.post("/logout", status_code=204)
async def logout(db: DB, response: Response, mm_refresh: str | None = Cookie(None)):
    if mm_refresh:
        row = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash(mm_refresh)))
        if row:
            row.revoked = True
            await db.commit()
    response.delete_cookie(COOKIE, path="/api/v1/auth")


@router.get("/me")
async def me(user: CurrentUser):
    return serialize.me(user)
