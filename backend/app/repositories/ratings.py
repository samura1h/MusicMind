from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Listen, Rating


async def album_scores(db: AsyncSession, user_id: str) -> dict[str, float]:
    rows = await db.execute(select(Rating.target_id, Rating.score)
                            .where(Rating.user_id == user_id, Rating.target_type == "album"))
    return dict(rows.all())


async def album_plays(db: AsyncSession, user_id: str) -> dict[str, int]:
    rows = await db.execute(select(Listen.album_id, func.count())
                            .where(Listen.user_id == user_id, Listen.album_id.is_not(None))
                            .group_by(Listen.album_id))
    return dict(rows.all())


async def stats(db: AsyncSession, album_id: str) -> dict:
    """Live values for one album page (the materialized view serves charts)."""
    rows = await db.execute(select(Rating.score, func.count())
                            .where(Rating.target_type == "album", Rating.target_id == album_id)
                            .group_by(Rating.score))
    distribution = [0] * 10
    for score, count in rows:
        distribution[round(score * 2) - 1] = count
    votes = sum(distribution)
    total = sum(c * (i + 1) / 2 for i, c in enumerate(distribution))
    global_avg = await db.scalar(select(func.coalesce(func.avg(Rating.score), 0))
                                 .where(Rating.target_type == "album"))
    return {"avg": total / votes if votes else 0, "count": votes, "distribution": distribution,
            "global_avg": float(global_avg)}


async def refresh_album_stats(db: AsyncSession) -> None:
    await db.execute(text("REFRESH MATERIALIZED VIEW CONCURRENTLY album_stats"))
    await db.commit()
