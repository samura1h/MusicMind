from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Album, AlbumArtist, AlbumTag, Artist, ArtistTag, SimilarArtist, Tag, Track


async def album_by_mbid(db: AsyncSession, mbid: str) -> Album | None:
    return await db.scalar(select(Album).where(Album.mbid == mbid))


async def album_by_names(db: AsyncSession, artist: str, title: str) -> Album | None:
    return await db.scalar(
        select(Album).join(AlbumArtist).join(Artist)
        .where(func.lower(Album.title) == title.lower(), func.lower(Artist.name) == artist.lower()).limit(1))


async def artist_by_name(db: AsyncSession, name: str) -> Artist | None:
    return await db.scalar(select(Artist).where(func.lower(Artist.name) == name.lower()).limit(1))


async def artist_by_mbid(db: AsyncSession, mbid: str) -> Artist | None:
    return await db.scalar(select(Artist).where(Artist.mbid == mbid))


async def search_albums(db: AsyncSession, query: str, limit: int = 20) -> list[Album]:
    ts = func.plainto_tsquery("simple", query)
    stmt = select(Album).where(or_(Album.search_vector.op("@@")(ts), Album.title.icontains(query, autoescape=True)))
    return list(await db.scalars(stmt.order_by(Album.lastfm_listeners.desc()).limit(limit)))


async def index_album(db: AsyncSession, album: Album, artist_names: list[str]) -> None:
    album.search_vector = func.to_tsvector("simple", " ".join([album.title, *artist_names]))


async def _tag(db: AsyncSession, name: str) -> Tag:
    tag = await db.scalar(select(Tag).where(Tag.name == name))
    if tag is None:
        tag = Tag(name=name)
        db.add(tag)
        await db.flush()
    return tag


async def set_tags(db: AsyncSession, model, key: str, owner_id: str, tags: list[tuple[str, int]]) -> None:
    for name, weight in tags:
        tag = await _tag(db, name)
        await db.merge(model(**{key: owner_id, "tag_id": tag.id, "weight": weight}))


async def artists_of(db: AsyncSession, album_ids: list[str]) -> dict[str, list[Artist]]:
    rows = await db.execute(
        select(AlbumArtist.album_id, Artist).join(Artist).where(AlbumArtist.album_id.in_(album_ids))
        .order_by(AlbumArtist.position))
    result: dict[str, list[Artist]] = {}
    for album_id, artist in rows:
        result.setdefault(album_id, []).append(artist)
    return result


async def tags_of(db: AsyncSession, model, key: str, ids: list[str] | None = None) -> dict[str, list[dict]]:
    column = getattr(model, key)
    stmt = select(column, Tag.name, model.weight).join(Tag, Tag.id == model.tag_id)
    if ids is not None:
        stmt = stmt.where(column.in_(ids))
    result: dict[str, list[dict]] = {}
    for owner, name, weight in await db.execute(stmt.order_by(model.weight.desc(), Tag.name)):
        result.setdefault(owner, []).append({"tag": name, "weight": weight})
    return result


async def similar_of(db: AsyncSession, ids: list[str] | None = None) -> dict[str, list[dict]]:
    stmt = select(SimilarArtist).order_by(SimilarArtist.match.desc())
    if ids is not None:
        stmt = stmt.where(SimilarArtist.artist_id.in_(ids))
    result: dict[str, list[dict]] = {}
    for row in await db.scalars(stmt):
        result.setdefault(row.artist_id, []).append({"artistId": row.similar_id, "match": row.match})
    return result


async def tracks_of(db: AsyncSession, album_ids: list[str] | None = None) -> dict[str, list[Track]]:
    stmt = select(Track).order_by(Track.disc_number, Track.position)
    if album_ids is not None:
        stmt = stmt.where(Track.album_id.in_(album_ids))
    result: dict[str, list[Track]] = {}
    for track in await db.scalars(stmt):
        result.setdefault(track.album_id, []).append(track)
    return result


__all__ = ["AlbumTag", "ArtistTag"]
