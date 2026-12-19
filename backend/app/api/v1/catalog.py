from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.core.deps import DB
from app.core.errors import not_found
from app.models import Album, AlbumArtist, AlbumTag, Artist, ArtistTag, Rating, Tag, Track
from app.repositories import catalog as repo
from app.repositories import ratings as ratings_repo
from app.services import catalog, serialize
from app.services import math_model as mm
from app.workers import queue

router = APIRouter(tags=["catalog"])


async def album_payloads(db: DB, albums: list[Album]) -> list[dict]:
    ids = [a.id for a in albums]
    artists = await repo.artists_of(db, ids)
    tags = await repo.tags_of(db, AlbumTag, "album_id", ids)
    tracks = await repo.tracks_of(db, ids)
    return [serialize.album(a, artists.get(a.id, []), tags.get(a.id, []), tracks.get(a.id, [])) for a in albums]


async def get_or_404(db: DB, model, key: str):
    row = await db.get(model, key)
    if row is None:
        raise not_found()
    return row


async def _album_page(db: DB, album: Album) -> dict:
    if album.mbid and album.fetched_at and datetime.now(UTC) - album.fetched_at > catalog.STALE_AFTER:
        await queue.enqueue("refresh_album", album.id)  # show old data, refresh in background
    stats = await ratings_repo.stats(db, album.id)
    stats["weighted"] = mm.weighted_rating(stats["avg"], stats["count"], stats.pop("global_avg"))
    return (await album_payloads(db, [album]))[0] | {"stats": stats}


@router.get("/search")
async def search(db: DB, q: str = Query(min_length=1, max_length=100),
                 type: Literal["album", "artist", "track"] = "album"):
    if type == "artist":
        rows = await db.scalars(select(Artist).where(Artist.name.ilike(f"%{q}%")).limit(20))
        return {"results": [{"id": a.id, "name": a.name} for a in rows], "remote": [], "warning": None}
    if type == "track":
        rows = await db.scalars(select(Track).where(Track.title.ilike(f"%{q}%")).limit(20))
        return {"results": [{"id": t.id, "title": t.title, "albumId": t.album_id} for t in rows],
                "remote": [], "warning": None}
    local, remote, warning = await catalog.search(db, q.strip())
    return {"results": await album_payloads(db, local), "remote": remote, "warning": warning}


@router.get("/albums/mbid/{mbid}")
async def album_by_mbid(mbid: str, db: DB):
    album = await repo.album_by_mbid(db, mbid) or await catalog.ingest_album(db, mbid)
    return await _album_page(db, album)


@router.get("/albums/{album_id}")
async def album_page(album_id: str, db: DB):
    return await _album_page(db, await get_or_404(db, Album, album_id))


@router.get("/albums/{album_id}/tracks")
async def album_tracks(album_id: str, db: DB):
    await get_or_404(db, Album, album_id)
    return [{"position": t.position, "disc": t.disc_number, "title": t.title, "lengthMs": t.length_ms}
            for t in (await repo.tracks_of(db, [album_id])).get(album_id, [])]


@router.get("/artists/{artist_id}")
async def artist_page(artist_id: str, db: DB):
    artist = await get_or_404(db, Artist, artist_id)
    tags = await repo.tags_of(db, ArtistTag, "artist_id", [artist_id])
    similar = await repo.similar_of(db, [artist_id])
    return serialize.artist(artist, tags.get(artist_id, []), similar.get(artist_id, []))


@router.get("/artists/{artist_id}/albums")
async def artist_albums(artist_id: str, db: DB):
    await get_or_404(db, Artist, artist_id)
    albums = list(await db.scalars(select(Album).join(AlbumArtist).where(AlbumArtist.artist_id == artist_id)
                                   .order_by(Album.release_year)))
    return await album_payloads(db, albums)


@router.get("/artists/{artist_id}/similar")
async def artist_similar(artist_id: str, db: DB):
    await get_or_404(db, Artist, artist_id)
    similar = (await repo.similar_of(db, [artist_id])).get(artist_id, [])
    names = dict((await db.execute(select(Artist.id, Artist.name)
                                   .where(Artist.id.in_([s["artistId"] for s in similar])))).all())
    return [s | {"name": names.get(s["artistId"])} for s in similar]


@router.get("/charts")
async def charts(db: DB, period: Literal["all", "year", "month"] = "all", genre: str | None = None,
                 year: int | None = None, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=50)):
    """Chart by the weighted rating, formula (2.1)."""
    where = [Rating.target_type == "album"]
    if period != "all":
        where.append(Rating.updated_at >= datetime.now(UTC) - timedelta(days=365 if period == "year" else 30))
    votes, avg = func.count(Rating.id), func.avg(Rating.score)
    global_avg = float(await db.scalar(select(func.coalesce(avg, 0)).where(*where)))
    weighted = (func.sum(Rating.score) + mm.MIN_VOTES * global_avg) / (votes + mm.MIN_VOTES)
    stmt = (select(Album, votes, avg, weighted).join(Rating, Rating.target_id == Album.id).where(*where)
            .group_by(Album.id).order_by(weighted.desc(), votes.desc(), Album.title))
    if genre:
        stmt = stmt.where(Album.id.in_(select(AlbumTag.album_id).join(Tag)
                                       .where(Tag.name == genre.lower(), AlbumTag.weight >= 50)))
    if year:
        stmt = stmt.where(Album.release_year == year)
    rows = (await db.execute(stmt.offset((page - 1) * size).limit(size))).all()
    albums = await album_payloads(db, [r[0] for r in rows])
    return [{"album": a, "count": r[1], "avg": float(r[2]), "weighted": float(r[3])}
            for a, r in zip(albums, rows, strict=True)]
