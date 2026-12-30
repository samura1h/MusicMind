from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.names import plain_name
from app.models import (
    AdvisedAlbum,
    Album,
    AlbumArtist,
    AlbumTag,
    Artist,
    ArtistTag,
    FavouriteAlbum,
    FavouriteArtist,
    SimilarArtist,
    Tag,
    Track,
    WantedAlbum,
)


async def picked_artists(db: AsyncSession, user_id: str) -> list[Artist]:
    """Favourite artists the person chose, in the order of choosing."""
    return list(await db.scalars(select(Artist).join(FavouriteArtist, FavouriteArtist.artist_id == Artist.id)
                                 .where(FavouriteArtist.user_id == user_id).order_by(FavouriteArtist.position)))


async def loved_albums(db: AsyncSession) -> dict[str, list[str]]:
    """user -> albums with a heart, the latest first; an edition counts as its main album."""
    result: dict[str, list[str]] = {}
    for user_id, album_id in await db.execute(
            select(FavouriteAlbum.user_id, func.coalesce(Album.main_album_id, Album.id))
            .join(Album, Album.id == FavouriteAlbum.album_id)
            .order_by(FavouriteAlbum.created_at.desc(), Album.id)):
        if album_id not in result.setdefault(user_id, []):
            result[user_id].append(album_id)
    return result


async def wanted_albums(db: AsyncSession, user_id: str) -> list[str]:
    """Albums the person wants to listen to, the latest first; an edition counts as its main album."""
    rows = await db.scalars(select(func.coalesce(Album.main_album_id, Album.id))
                            .join(WantedAlbum, WantedAlbum.album_id == Album.id)
                            .where(WantedAlbum.user_id == user_id)
                            .order_by(WantedAlbum.created_at.desc(), Album.id))
    return list(dict.fromkeys(rows))


async def advised_albums(db: AsyncSession, user_id: str) -> set[str]:
    """Albums found for this person. Empty until the first search: then the whole catalogue is used."""
    return set(await db.scalars(select(func.coalesce(Album.main_album_id, Album.id))
                                .join(AdvisedAlbum, AdvisedAlbum.album_id == Album.id)
                                .where(AdvisedAlbum.user_id == user_id)))


async def advise(db: AsyncSession, user_id: str, album_ids) -> None:
    if rows := [{"user_id": user_id, "album_id": a} for a in set(album_ids)]:
        await db.execute(insert(AdvisedAlbum).values(rows).on_conflict_do_nothing())


async def album_by_mbid(db: AsyncSession, mbid: str) -> Album | None:
    return await db.scalar(select(Album).where(Album.mbid == mbid))


async def album_by_names(db: AsyncSession, artist: str, title: str) -> Album | None:
    names = {artist.lower(), plain_name(artist).lower()}
    return await db.scalar(
        select(Album).join(AlbumArtist).join(Artist)
        .where(func.lower(Album.title) == title.lower(), func.lower(Artist.name).in_(names))
        .order_by(Album.main_album_id.is_not(None)).limit(1))


async def main_ids(db: AsyncSession, album_ids) -> dict[str, str]:
    """album -> the main edition of it (the album itself for most albums)"""
    rows = await db.execute(select(Album.id, func.coalesce(Album.main_album_id, Album.id))
                            .where(Album.id.in_(set(album_ids))))
    return dict(rows.all())


async def main_albums(db: AsyncSession, albums: list[Album]) -> list[Album]:
    """Editions are replaced with their main albums, without repeats."""
    ids = {a.main_album_id for a in albums if a.main_album_id}
    mains = {a.id: a for a in await db.scalars(select(Album).where(Album.id.in_(ids)))} if ids else {}
    return list({x.id: x for x in (mains.get(a.main_album_id, a) for a in albums)}.values())


async def editions_of(db: AsyncSession, album_id: str | None = None) -> dict[str, list[Album]]:
    stmt = select(Album).where(Album.main_album_id == album_id if album_id else Album.main_album_id.is_not(None))
    result: dict[str, list[Album]] = {}
    for album in await db.scalars(stmt.order_by(Album.release_year, Album.title)):
        result.setdefault(album.main_album_id, []).append(album)
    return result


async def artist_by_name(db: AsyncSession, name: str) -> Artist | None:
    names = {name.lower(), plain_name(name).lower()}  # "KoЯn" from Deezer is our "Korn"
    return await db.scalar(select(Artist).where(func.lower(Artist.name).in_(names))
                           .order_by(func.lower(Artist.name) != name.lower()).limit(1))


async def artist_by_mbid(db: AsyncSession, mbid: str) -> Artist | None:
    return await db.scalar(select(Artist).where(Artist.mbid == mbid))


async def search_albums(db: AsyncSession, query: str, limit: int = 20) -> list[Album]:
    ts = func.plainto_tsquery("simple", query)
    stmt = select(Album).where(or_(Album.search_vector.op("@@")(ts), Album.title.icontains(query, autoescape=True)))
    return await main_albums(db, list(await db.scalars(stmt.order_by(Album.deezer_fans.desc()).limit(limit))))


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
