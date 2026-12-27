"""Profile photos: any upload is decoded and saved again as a small square WebP."""

import asyncio
import hashlib
import io

from PIL import Image, ImageOps
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Avatar, User

MAX_BYTES = 1_000_000
MAX_PIXELS = 25_000_000
SIDE = 512
FORMATS = ("JPEG", "PNG", "WEBP")


def convert(data: bytes) -> bytes:
    """Saving again drops the metadata (a phone writes the place there) and anything that is not a picture."""
    try:
        with Image.open(io.BytesIO(data), formats=FORMATS) as image:
            if image.width * image.height > MAX_PIXELS:  # checked before decoding
                raise AppError(413, "too_large", "Зображення завелике")
            square = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGBA"), (SIDE, SIDE))
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise AppError(422, "bad_image", "Не вдалося відкрити фото. Спробуйте JPG, PNG або WebP") from e
    out = io.BytesIO()
    square.save(out, "WEBP", quality=85)
    return out.getvalue()


async def save(db: AsyncSession, user: User, data: bytes) -> None:
    image = await asyncio.to_thread(convert, data)
    await db.merge(Avatar(user_id=user.id, image=image))
    # the address changes with the picture, so browsers may cache it forever
    user.avatar_url = f"/api/v1/users/{user.id}/avatar?v={hashlib.sha256(image).hexdigest()[:12]}"
    await db.commit()


async def remove(db: AsyncSession, user: User) -> None:
    if saved := await db.get(Avatar, user.id):
        await db.delete(saved)
    user.avatar_url = None
    await db.commit()
