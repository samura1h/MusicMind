"""Artist photos from Deezer."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations import deezer
from app.integrations.base import ProviderError
from app.models import Artist
from app.services import matching


async def load_missing(db: AsyncSession, limit: int = 50) -> None:
    """Fill `image_url`: NULL means not asked yet, an empty string means Deezer has no photo."""
    for artist in list(await db.scalars(select(Artist).where(Artist.image_url.is_(None)).limit(limit))):
        try:
            found = await matching.match(db, artist)
        except ProviderError:
            break  # the next run goes on from here
        artist.image_url = (deezer.picture(found) if found else None) or ""
        await db.commit()
