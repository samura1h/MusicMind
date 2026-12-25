import importlib.util
import os
from pathlib import Path

TEST_DB = "postgresql+asyncpg://musicmind:musicmind@127.0.0.1:55432/musicmind_test"
os.environ.update(
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL", TEST_DB), SECRET_KEY="test-secret-key-0123456789-abcdefgh",
    LASTFM_API_KEY="", SPOTIFY_ENABLED="true", SPOTIFY_CLIENT_ID="test-client", SPOTIFY_CLIENT_SECRET="",
    FRONTEND_URL="http://test", SPOTIFY_REDIRECT_URI="http://test/api/v1/integrations/spotify/callback",
)

import pytest  # noqa: E402
from fakeredis import FakeAsyncRedis  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core import redis as redis_module  # noqa: E402
from app.core import security  # noqa: E402
from app.core.db import Session, engine  # noqa: E402
from app.integrations import base  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Album, AlbumArtist, AlbumTag, Artist, Base, Role, Tag, User  # noqa: E402
from app.workers import queue  # noqa: E402

# the tested view is the one the migration creates
_path = Path(__file__).parents[1] / "alembic/versions/0008_album_editions.py"
_spec = importlib.util.spec_from_file_location("migration_0008", _path)
migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migration)


CHEAP_SALT = security.bcrypt.gensalt(4)  # hashing is slow on purpose, tests need not wait


@pytest.fixture(scope="session", autouse=True)
async def schema():
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(text(migration.VIEW))
        await conn.execute(text(migration.INDEX))
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean(monkeypatch):
    jobs = []

    async def fake_enqueue(name, *args, **options):
        jobs.append((name, args))

    async def no_wait(*args):
        return None

    monkeypatch.setattr(queue, "enqueue", fake_enqueue)
    monkeypatch.setattr(security.bcrypt, "gensalt", lambda: CHEAP_SALT)
    monkeypatch.setattr(base, "acquire_slot", no_wait)
    monkeypatch.setattr(base, "RETRY_DELAY", 0)
    redis_module.set_redis(FakeAsyncRedis(decode_responses=True))
    async with engine.begin() as conn:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        await conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    yield jobs


@pytest.fixture
def jobs(clean):
    return clean


def make_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.fixture
async def client():
    async with make_client() as c:
        yield c


async def sign_up(client: AsyncClient, name: str, role: Role | None = None) -> dict:
    response = await client.post("/api/v1/auth/register",
                                 json={"email": f"{name}@example.com", "password": "password123", "username": name})
    assert response.status_code == 201, response.text
    data = response.json()
    if role:
        async with Session() as db:
            (await db.get(User, data["user"]["id"])).role = role
            await db.commit()
    return {"id": data["user"]["id"], "headers": {"Authorization": f"Bearer {data['access_token']}"}}


@pytest.fixture
async def album():
    async with Session() as db:
        artist, item, tag = Artist(name="Slowdive"), Album(title="Souvlaki", release_year=1993), Tag(name="shoegaze")
        db.add_all([artist, item, tag])
        await db.flush()
        db.add_all([AlbumArtist(album_id=item.id, artist_id=artist.id),
                    AlbumTag(album_id=item.id, tag_id=tag.id, weight=100)])
        await db.commit()
        return item.id
