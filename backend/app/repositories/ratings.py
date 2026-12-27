from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import unchanged
from app.models import Album, Listen, Rating, Track
from app.services import math_model as mm


def shown_ratings(*columns):
    """Album ratings that count. The older of two ratings of one album stays with its hidden edition."""
    return (select(*columns).join(Album, Album.id == Rating.target_id)
            .where(Rating.target_type == "album", Album.main_album_id.is_(None)))


async def score_values(db: AsyncSession, user_id: str | None = None) -> dict[tuple[str, str], float]:
    """(user, album) -> the album score corrected by the user's song ratings, formula (2.8)."""
    albums = shown_ratings(Rating.user_id, Rating.target_id, Rating.score)
    songs = (select(Rating.user_id, Track.album_id, func.count(), func.avg(Rating.score))
             .join(Track, Track.id == Rating.target_id).where(Rating.target_type == "track")
             .group_by(Rating.user_id, Track.album_id))
    if user_id:
        albums, songs = albums.where(Rating.user_id == user_id), songs.where(Rating.user_id == user_id)
    by_album = {(u, a): (rated, float(mean)) for u, a, rated, mean in await db.execute(songs)}
    sizes = dict((await db.execute(select(Track.album_id, func.count()).group_by(Track.album_id)
                                   .where(Track.album_id.in_({a for _, a in by_album})))).all())
    values = {}
    for u, a, score in await db.execute(albums):
        rated, mean = by_album.get((u, a), (0, 0.0))
        values[u, a] = mm.album_score(score, rated, sizes.get(a, 0), mean)
    return values


async def all_values(db: AsyncSession) -> dict[tuple[str, str], float]:
    """score_values of everybody, counted again only after the database has changed."""
    return await unchanged(db, ("score_values",), lambda: score_values(db))


async def album_scores(db: AsyncSession, user_id: str) -> dict[str, float]:
    """Scores for the formulas; `own_scores` are the ones the user has set."""
    return {album: value for (_, album), value in (await score_values(db, user_id)).items()}


async def own_scores(db: AsyncSession, user_id: str) -> dict[str, float]:
    rows = await db.execute(shown_ratings(Rating.target_id, Rating.score).where(Rating.user_id == user_id))
    return dict(rows.all())


async def rate_by_tracks(db: AsyncSession, user_id: str, album_id: str) -> None:
    """Rate an album the user has not rated yet when enough of its songs are rated."""
    total = await db.scalar(select(func.count()).where(Track.album_id == album_id))
    rated, mean = (await db.execute(
        select(func.count(), func.avg(Rating.score)).join(Track, Track.id == Rating.target_id)
        .where(Rating.target_type == "track", Rating.user_id == user_id, Track.album_id == album_id))).one()
    score = mm.score_from_tracks(rated, total, float(mean or 0))
    if score is not None:
        await db.execute(insert(Rating).values(user_id=user_id, target_type="album", target_id=album_id, score=score)
                         .on_conflict_do_nothing())


async def album_plays(db: AsyncSession, user_id: str) -> dict[str, int]:
    rows = await db.execute(select(Listen.album_id, func.count())
                            .where(Listen.user_id == user_id, Listen.album_id.is_not(None))
                            .group_by(Listen.album_id))
    return dict(rows.all())


async def plays_of_everybody(db: AsyncSession) -> dict[str, dict[str, int]]:
    async def load() -> dict[str, dict[str, int]]:
        result: dict[str, dict[str, int]] = {}
        for user, album, plays in await db.execute(select(Listen.user_id, Listen.album_id, func.count()).where(
                Listen.album_id.is_not(None)).group_by(Listen.user_id, Listen.album_id)):
            result.setdefault(user, {})[album] = plays
        return result
    return await unchanged(db, ("plays",), load)


async def stats(db: AsyncSession, album_id: str) -> dict:
    """Live values for one album page (the materialized view serves charts)."""
    rows = await db.execute(select(Rating.score, func.count())
                            .where(Rating.target_type == "album", Rating.target_id == album_id)
                            .group_by(Rating.score))
    distribution = [0] * 10
    for score, count in rows:
        distribution[round(score * 2) - 1] = count
    values = await all_values(db)
    return {"avg": mm.mean(v for (_, album), v in values.items() if album == album_id), "count": sum(distribution),
            "distribution": distribution, "global_avg": mm.mean(values.values())}


async def refresh_album_stats(db: AsyncSession) -> None:
    await db.execute(text("REFRESH MATERIALIZED VIEW CONCURRENTLY album_stats"))
    await db.commit()
