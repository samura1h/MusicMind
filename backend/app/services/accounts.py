"""Forgotten passwords and removal of accounts."""

import asyncio
import logging
import secrets
import smtplib
from email.message import EmailMessage

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.redis import get_redis
from app.core.security import hash_password, token_hash
from app.models import RefreshToken, Review, ReviewLike, User

log = logging.getLogger("accounts")
LINK_TTL = 3600


async def reset_link(user_id: str) -> str:
    """A link that works once within an hour; a newer one replaces it. Only a hash of the token is stored."""
    token = secrets.token_urlsafe(32)
    redis = get_redis()
    if old := await redis.get(f"reset-of:{user_id}"):
        await redis.delete(f"reset:{old}")
    await redis.set(f"reset:{token_hash(token)}", user_id, ex=LINK_TTL)
    await redis.set(f"reset-of:{user_id}", token_hash(token), ex=LINK_TTL)
    # after "#" the token stays in the browser: it is in no server log
    return f"{get_settings().frontend_url.rstrip('/')}/reset#{token}"


def _deliver(message: EmailMessage) -> None:
    s = get_settings()
    secure = s.smtp_port == 465
    with (smtplib.SMTP_SSL if secure else smtplib.SMTP)(s.smtp_host, s.smtp_port, timeout=20) as server:
        if not secure:
            server.starttls()
        if s.smtp_user:
            server.login(s.smtp_user, s.smtp_password)
        server.send_message(message)


async def send_reset_link(db: AsyncSession, email: str) -> None:
    user = await db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        return
    message = EmailMessage()
    message["Subject"] = "Новий пароль для MusicMind"
    message["From"] = get_settings().smtp_from or get_settings().smtp_user
    message["To"] = user.email
    message.set_content(
        f"Вітаємо, {user.display_name}!\n\nЩоб задати новий пароль, відкрийте посилання. "
        f"Воно діє одну годину й лише один раз:\n\n{await reset_link(user.id)}\n\n"
        "Якщо ви цього не просили, нічого не робіть: пароль лишиться старим.\n")
    await asyncio.to_thread(_deliver, message)


async def set_password(db: AsyncSession, token: str, password: str) -> User:
    """Uses the link up and signs the account out everywhere. The caller commits."""
    user_id = await get_redis().getdel(f"reset:{token_hash(token)}")
    user = await db.get(User, user_id) if user_id else None
    if user is None:
        raise AppError(410, "bad_link", "Посилання вже не діє. Попросіть нове")
    user.password_hash = hash_password(password)
    await db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id).values(revoked=True))
    return user


async def remove(db: AsyncSession, user: User) -> None:
    """Deletes the account with everything it has written; the database cascades do the rest."""
    liked = select(ReviewLike.review_id).where(ReviewLike.user_id == user.id)
    await db.execute(update(Review).where(Review.id.in_(liked)).values(likes_count=Review.likes_count - 1),
                     execution_options={"synchronize_session": False})
    await db.delete(user)
    await db.commit()
