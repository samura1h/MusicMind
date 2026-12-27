"""New albums of favourite artists, looked up in Deezer once a day."""

import logging
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.integrations import deezer
from app.integrations.base import DAY
from app.models import Artist, User
from app.services import analytics, editions, external, matching, notify, originals

log = logging.getLogger("releases")
FAVOURITES = 10
FRESH = timedelta(days=14)


def _day(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value or "")
    except ValueError:  # Deezer writes 0000-00-00 when it does not know
        return None


async def check(db: AsyncSession, today: date | None = None) -> int:
    today = today or datetime.now(UTC).date()
    fans: dict[str, list[str]] = {}
    for user_id in list(await db.scalars(select(User.id).where(User.is_blocked.is_(False)))):
        for artist in (await analytics.taste(db, user_id))["topArtists"][:FAVOURITES]:
            fans.setdefault(artist["id"], []).append(user_id)
    found = 0
    for artist_id, users in fans.items():
        artist = await db.get(Artist, artist_id)
        if artist.name.casefold() == "various artists":
            continue
        try:
            source = await matching.match(db, artist)
            albums = await deezer.studio_albums(source["id"], cache_ttl=DAY // 2) if source else []
        except AppError as exc:
            log.warning("releases of %s: %s", artist.name, exc.message)
            continue
        for item in albums:
            released = _day(item.get("release_date"))
            if not released or not today - FRESH <= released <= today:
                continue
            album = await external.add_album(db, artist=artist.name, title=item["title"],
                                             cover_url=item.get("cover_xl"), release_date=item["release_date"])
            if album.original_checked_at is None and album.mbid is None:
                try:
                    await originals.check(db, artist.name, [album])
                except AppError as exc:
                    log.warning("first date of %s: %s", album.title, exc.message)
                album = await editions.root(db, album)
            # a reissue joins an old album or has an old first date: that is not news
            if (_day(album.first_release_date) or date.min) >= today - FRESH:
                await notify.add(db, users, "release", album.id)
                found += 1
            await db.commit()
    return found
