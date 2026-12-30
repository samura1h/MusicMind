"""Accounts of a public site:

python -m app.accounts lock-demo         nobody can sign in to the made-up accounts any more
python -m app.accounts moderator NAME    gives an account the right to moderate
python -m app.accounts reset-link EMAIL  prints a link for a new password, for a site without a mail server
"""

import asyncio
import secrets
import sys

from sqlalchemy import func, select, update

from app.core.db import Session
from app.core.security import hash_password
from app.models import RefreshToken, Role, User
from app.services import accounts


async def lock_demo() -> int:
    """Demo and test accounts have addresses at example.com. Their ratings stay, their passwords stop working."""
    async with Session() as db:
        users = list(await db.scalars(select(User).where(User.email.like("%@example.com"))))
        unknown = hash_password(secrets.token_urlsafe(32))
        for user in users:
            user.password_hash, user.role = unknown, Role.user
        await db.execute(update(RefreshToken).where(RefreshToken.user_id.in_([u.id for u in users]))
                         .values(revoked=True))
        await db.commit()
        return len(users)


async def make_moderator(username: str) -> bool:
    async with Session() as db:
        user = await db.scalar(select(User).where(User.username == username))
        if user is None:
            return False
        user.role = Role.moderator
        await db.commit()
        return True


async def reset_link(email: str) -> str | None:
    async with Session() as db:
        user_id = await db.scalar(select(User.id).where(func.lower(User.email) == email.lower()))
        return await accounts.reset_link(user_id) if user_id else None


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["lock-demo"]:
            print("locked accounts:", asyncio.run(lock_demo()))
        case ["moderator", name]:
            print("done" if asyncio.run(make_moderator(name)) else "there is no such user")
        case ["reset-link", email]:
            print(asyncio.run(reset_link(email)) or "there is no such user")
        case _:
            print(__doc__)
