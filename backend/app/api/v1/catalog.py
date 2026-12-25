from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.core.cache import unchanged
from app.core.deps import DB, OptionalUser
from app.core.errors import not_found
from app.models import Album, AlbumArtist, AlbumTag, Artist, ArtistTag, Rating, RatingHistory, Tag, Track
from app.repositories import catalog as repo
from app.repositories import ratings as ratings_repo
from app.services import catalog, editions, serialize
from app.services import math_model as mm
from app.services import reviews as reviews_service
from app.workers import queue

router = APIRouter(tags=["catalog"])


async def album_payloads(db: DB, albums: list[Album]) -> list[dict]:
    ids = [a.id for a in albums]
    artists = await repo.artists_of(db, ids)
    tags = await repo.tags_of(db, AlbumTag, "album_id", ids)
    tracks = await repo.tracks_of(db, ids)
    others = await repo.editions_of(db)
    return [serialize.album(a, artists.get(a.id, []), tags.get(a.id, []), len(tracks.get(a.id, [])),
                            others.get(a.id)) | {"tracks": serialize.track_list(tracks.get(a.id, []))} for a in albums]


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
        rows = await db.scalars(select(Artist).where(Artist.name.icontains(q, autoescape=True)).limit(20))
        return {"results": [{"id": a.id, "name": a.name} for a in rows], "remote": [], "warning": None}
    if type == "track":
        rows = await db.scalars(select(Track).where(Track.title.icontains(q, autoescape=True)).limit(20))
        return {"results": [{"id": t.id, "title": t.title, "albumId": t.album_id} for t in rows],
                "remote": [], "warning": None}
    local, remote, warning = await catalog.search(db, q.strip())
    return {"results": await album_payloads(db, local), "remote": remote, "warning": warning}


@router.get("/albums/mbid/{mbid}")
async def album_by_mbid(mbid: str, db: DB):
    album = await repo.album_by_mbid(db, mbid) or await catalog.ingest_album(db, mbid)
    return await _album_page(db, await editions.root(db, album))


@router.get("/albums/{album_id}")
async def album_page(album_id: str, db: DB):
    """An address of an edition answers with the main album."""
    return await _album_page(db, await editions.root(db, await get_or_404(db, Album, album_id)))


@router.get("/albums/{album_id}/details")
async def album_details(album_id: str, db: DB, me: OptionalUser):
    """What the snapshot leaves out: tracks, reviews and how my own rating changed."""
    album = await editions.root(db, await get_or_404(db, Album, album_id))
    history = await db.execute(
        select(RatingHistory.score, RatingHistory.rated_at).order_by(RatingHistory.rated_at)
        .where(RatingHistory.user_id == me.id, RatingHistory.album_id == album.id)) if me else []
    return {"id": album.id, "tracks": serialize.track_list((await repo.tracks_of(db, [album.id])).get(album.id, [])),
            "reviews": await reviews_service.of_album(db, album.id, me),
            "history": [{"score": score, "date": at.date().isoformat()} for score, at in history]}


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
    albums = list(await db.scalars(select(Album).join(AlbumArtist).where(AlbumArtist.artist_id == artist_id,
                                                                              Album.main_album_id.is_(None))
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
    key = ("chart", period, genre, year, page, size, datetime.now(UTC).date())
    return Response(await unchanged(db, key, lambda: _chart(db, period, genre, year, page, size)),
                    media_type="application/json")


async def _chart(db: DB, period: str, genre: str | None, year: int | None, page: int, size: int) -> bytes:
    where = []
    if period != "all":
        where.append(Rating.updated_at >= datetime.now(UTC) - timedelta(days=365 if period == "year" else 30))
    values = await ratings_repo.all_values(db)
    scores: dict[str, list[float]] = {}
    for user_id, album_id in await db.execute(
            ratings_repo.shown_ratings(Rating.user_id, Rating.target_id).where(*where)):
        scores.setdefault(album_id, []).append(values[user_id, album_id])
    global_avg = mm.mean(v for own in scores.values() for v in own)
    stmt = select(Album).where(Album.id.in_(scores))
    if genre:
        stmt = stmt.where(Album.id.in_(select(AlbumTag.album_id).join(Tag)
                                       .where(Tag.name == genre.lower(), AlbumTag.weight >= 50)))
    if year:
        stmt = stmt.where(Album.release_year == year)
    rows = []
    for album in await db.scalars(stmt):
        own = scores[album.id]
        rows.append((album, len(own), mm.mean(own), mm.weighted_rating(mm.mean(own), len(own), global_avg)))
    rows.sort(key=lambda r: (-r[3], -r[1], r[0].title))
    rows = rows[(page - 1) * size:page * size]
    albums = await album_payloads(db, [r[0] for r in rows])
    return JSONResponse([{"album": a, "count": r[1], "avg": r[2], "weighted": r[3]}
                         for a, r in zip(albums, rows, strict=True)]).body
