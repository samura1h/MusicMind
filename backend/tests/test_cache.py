"""Stored results: used while nothing changes, never after a write."""

from sqlalchemy import select

from app.core.cache import unchanged
from app.core.db import Session
from app.models import Artist


async def test_result_is_kept_until_the_database_changes(client):
    calls = []

    async def names():
        calls.append(1)
        async with Session() as reader:
            return list(await reader.scalars(select(Artist.name).order_by(Artist.name)))

    async with Session() as db:
        assert await unchanged(db, ("t",), names) == await unchanged(db, ("t",), names) == []
        assert len(calls) == 1
        async with Session() as writer:
            writer.add(Artist(name="Slowdive"))
            await writer.flush()
            await writer.commit()
        assert await unchanged(db, ("t",), names) == ["Slowdive"]
        assert len(calls) == 2


async def test_own_uncommitted_changes_are_not_stored(client):
    async with Session() as db:
        async def names():
            return list(await db.scalars(select(Artist.name)))

        db.add(Artist(name="Ride"))
        await db.flush()
        assert await unchanged(db, ("own",), names) == ["Ride"]
        await db.rollback()
    async with Session() as db:
        async def after():
            return list(await db.scalars(select(Artist.name)))

        assert await unchanged(db, ("own",), after) == []
