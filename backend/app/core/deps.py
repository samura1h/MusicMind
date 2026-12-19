from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.errors import AppError, forbidden
from app.core.security import read_access_token
from app.models import Role, User

DB = Annotated[AsyncSession, Depends(get_db)]


async def get_optional_user(db: DB, authorization: str | None = Header(None)) -> User | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    user_id = read_access_token(authorization[7:])
    user = await db.get(User, user_id) if user_id else None
    if user is None:
        raise AppError(401, "invalid_token", "Сесія закінчилась, увійдіть ще раз")
    return user


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


async def get_current_user(user: OptionalUser) -> User:
    if user is None:
        raise AppError(401, "unauthorized", "Увійдіть, щоб це зробити")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_writer(user: CurrentUser) -> User:
    if user.is_blocked:
        raise forbidden("Ваш акаунт заблоковано")
    return user


Writer = Annotated[User, Depends(get_writer)]


def require_role(*roles: Role):
    async def check(user: CurrentUser) -> User:
        if user.role not in roles or user.is_blocked:
            raise forbidden()
        return user

    return check


Moderator = Annotated[User, Depends(require_role(Role.moderator, Role.admin))]
