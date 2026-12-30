"""A forgotten password and removal of an account."""

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import Session
from app.models import Rating, RefreshToken, Review, ReviewLike, User
from app.services import accounts
from tests.conftest import sign_up

API = "/api/v1"


@pytest.fixture
def letters(monkeypatch):
    sent = []
    monkeypatch.setattr(accounts, "_deliver", sent.append)
    monkeypatch.setattr(get_settings(), "smtp_host", "smtp.test")
    monkeypatch.setattr(get_settings(), "smtp_user", "site@test")
    return sent


async def login(client, password):
    body = {"email": "anna@example.com", "password": password}
    return (await client.post(f"{API}/auth/login", json=body)).status_code


async def test_forgotten_password(client, jobs, letters):
    await sign_up(client, "anna")
    for email in ("Anna@example.com", "nobody@example.com"):  # the answer does not tell who has an account
        assert (await client.post(f"{API}/auth/forgot", json={"email": email})).status_code == 204
    asked = [args[0] for name, args in jobs if name == "send_reset_link"]
    async with Session() as db:
        for email in [*asked, "anna@example.com"]:
            await accounts.send_reset_link(db, email)
    assert [m["To"] for m in letters] == ["anna@example.com"] * 2
    old, new = [m.get_content().split("/reset#")[1].split()[0] for m in letters]

    async def reset(token, password="new-password"):
        return (await client.post(f"{API}/auth/reset", json={"token": token, "password": password})).status_code

    assert await reset(old) == 410  # replaced by the newer link
    assert await reset(new, "short") == 422
    assert await reset(new) == 200
    assert await reset(new) == 410  # works once
    assert (await login(client, "password123"), await login(client, "new-password")) == (401, 200)
    async with Session() as db:
        assert await db.scalar(select(func.count()).select_from(RefreshToken).where(RefreshToken.revoked)) == 1


async def test_letters_are_limited_and_need_a_mail_server(client, jobs, letters, monkeypatch):
    for _ in range(5):
        assert (await client.post(f"{API}/auth/forgot", json={"email": "anna@example.com"})).status_code == 204
    assert len([name for name, _ in jobs if name == "send_reset_link"]) == 3
    monkeypatch.setattr(get_settings(), "smtp_host", "")
    assert (await client.post(f"{API}/auth/forgot", json={"email": "anna@example.com"})).status_code == 503


async def test_account_is_removed_with_everything(client, album):
    anna, boris = await sign_up(client, "anna"), await sign_up(client, "boris")
    for who in (anna, boris):
        await client.put(f"{API}/ratings", json={"target_id": album, "score": 4}, headers=who["headers"])
    text = {"album_id": album, "body": "A long enough opinion about this album"}
    review = (await client.post(f"{API}/reviews", json=text, headers=boris["headers"])).json()["id"]
    await client.post(f"{API}/reviews", json=text, headers=anna["headers"])
    await client.post(f"{API}/reviews/{review}/like", headers=anna["headers"])

    async def remove(password):
        return (await client.request("DELETE", f"{API}/users/me", json={"password": password},
                                     headers=anna["headers"])).status_code

    assert await remove("wrong-password") == 403
    assert await remove("password123") == 204
    assert (await client.get(f"{API}/auth/me", headers=anna["headers"])).status_code == 401
    assert await login(client, "password123") == 401
    async with Session() as db:
        assert list(await db.scalars(select(User.username))) == ["boris"]
        assert list(await db.scalars(select(Rating.user_id))) == [boris["id"]]
        assert list(await db.scalars(select(Review.likes_count))) == [0]
        assert not list(await db.scalars(select(ReviewLike)))
