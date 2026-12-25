"""Feeds the recommendations (2.7) with data about what this user actually listens to:
genres of their artists, similar artists and albums they have not heard yet."""

import logging
import math
from collections import Counter

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.integrations import apple, deezer, musicbrainz, spotify
from app.models import AlbumArtist, AlbumTag, Artist, ArtistTag, ExternalAccount, Listen, SimilarArtist
from app.repositories import catalog as repo
from app.services import catalog, external, matching

log = logging.getLogger("discovery")
COARSE = external.COARSE
TOP_ARTISTS = 12
NEW_ARTISTS = 30


async def genres_from_musicbrainz(name: str) -> list[tuple[str, int]]:
    found = (await musicbrainz._get("artist", "artist?query", query=f"artist:{musicbrainz.quote(name)}",
                                    limit=1)).get("artists", [])
    if not found or int(found[0].get("score", 0)) < 90:
        return []
    return catalog.clean_tags(found[0].get("tags", []))


async def rough_genre(name: str) -> list[tuple[str, int]]:
    data = await apple.request_json(
        "apple", "https://itunes.apple.com/search", endpoint="search/artist", cache_ttl=apple.DAY, per_second=0.3,
        params={"term": name, "entity": "musicArtist", "limit": 1})
    genre = next((r.get("primaryGenreName") for r in data.get("results", [])), None)
    return [(genre.lower(), COARSE)] if genre else []


async def tag_artist(db: AsyncSession, artist: Artist) -> None:
    current = (await repo.tags_of(db, ArtistTag, "artist_id", [artist.id])).get(artist.id, [])
    if current and current[0]["weight"] != COARSE:
        return
    tags: list[tuple[str, int]] = []
    for source in (genres_from_musicbrainz, rough_genre):
        if tags or (source is rough_genre and current):
            break
        try:
            tags = await source(artist.name)
        except AppError as exc:
            log.warning("genres for %s: %s", artist.name, exc.message)
    if tags:
        await db.execute(delete(ArtistTag).where(ArtistTag.artist_id == artist.id))
        await repo.set_tags(db, ArtistTag, "artist_id", artist.id, tags)
    await db.commit()


async def inherit_album_tags(db: AsyncSession) -> None:
    """Albums without their own genres take the genres of the main artist."""
    album_tags = await repo.tags_of(db, AlbumTag, "album_id")
    artist_tags = await repo.tags_of(db, ArtistTag, "artist_id")
    rows = await db.execute(select(AlbumArtist.album_id, AlbumArtist.artist_id).where(AlbumArtist.position == 0))
    for album_id, artist_id in rows.all():
        own = album_tags.get(album_id, [])
        new = [(t["tag"], t["weight"]) for t in artist_tags.get(artist_id, [])]
        if new and (not own or own[0]["weight"] == COARSE):
            await db.execute(delete(AlbumTag).where(AlbumTag.album_id == album_id))
            await repo.set_tags(db, AlbumTag, "album_id", album_id, new)
    await db.commit()


async def favourite_artists(db: AsyncSession, user_id: str) -> list[Artist]:
    rows = await db.execute(
        select(Artist, func.count()).join(Listen, Listen.artist_id == Artist.id)
        .where(Listen.user_id == user_id, func.lower(Artist.name) != "various artists")
        .group_by(Artist.id).order_by(func.count().desc(), Artist.name))
    return [artist for artist, _ in rows.all()]


async def find_spotify_id(token: str | None, artist: str, title: str) -> str | None:
    if not token:
        return None
    try:
        data = await spotify.get(token, "search", q=f"album:{title} artist:{artist}", type="album", limit=1)
    except AppError:
        return None
    return next((a["id"] for a in data.get("albums", {}).get("items", [])
                 if a["artists"][0]["name"].casefold() == artist.casefold()), None)


async def user_token(db: AsyncSession, user_id: str) -> str | None:
    from app.services import imports  # imports calls this module after an import

    account = await db.scalar(select(ExternalAccount).where(
        ExternalAccount.user_id == user_id, ExternalAccount.provider == "spotify"))
    try:
        return await imports.spotify_token(db, account) if account else None
    except AppError:
        return None


async def add_similar(db: AsyncSession, user_id: str) -> list[Artist]:
    """New artists close to several favourites come first; one album is added for each."""
    listened = await favourite_artists(db, user_id)
    known = {a.name.casefold() for a in listened}
    votes: Counter = Counter()
    links: dict[str, list[tuple[str, float]]] = {}
    found: dict[str, dict] = {}
    own_ids: set[int] = set()  # Deezer may spell a favourite differently (Korn is "KoЯn" among related artists)
    for place, artist in enumerate(listened[:TOP_ARTISTS]):
        try:
            source = await matching.match(db, artist)
            if not source:
                continue
            own_ids.add(source["id"])
            for rank, other in enumerate(await deezer.related(source["id"])):
                name = other["name"].casefold()
                if name in known:
                    continue
                match = 0.95 - 0.07 * rank
                votes[name] += match / math.log2(place + 2)
                links.setdefault(name, []).append((artist.id, match))
                found[name] = other
        except AppError as exc:
            log.warning("related to %s: %s", artist.name, exc.message)

    token = await user_token(db, user_id)
    added: list[Artist] = []
    fresh = [name for name, _ in votes.most_common() if found[name]["id"] not in own_ids]
    for name in fresh[:NEW_ARTISTS]:
        try:
            item = await deezer.top_album(found[name]["id"])
        except AppError as exc:
            log.warning("albums of %s: %s", name, exc.message)
            continue
        if not item:
            continue
        artist_name = found[name]["name"]
        album = await external.add_album(
            db, artist=artist_name, title=item["title"], cover_url=item.get("cover_xl"),
            release_date=item.get("release_date"), spotify_id=await find_spotify_id(token, artist_name, item["title"]))
        performer = (await repo.artists_of(db, [album.id]))[album.id][0]
        for source_id, match in links[name]:
            await db.merge(SimilarArtist(artist_id=source_id, similar_id=performer.id, match=match))
            await db.merge(SimilarArtist(artist_id=performer.id, similar_id=source_id, match=match))
        await db.commit()
        added.append(performer)
    return added


async def refresh(db: AsyncSession, user_id: str) -> None:
    """Similar albums go first: until they arrive the user only sees what other people imported."""
    added = await add_similar(db, user_id)
    listened = await favourite_artists(db, user_id)
    queue = {a.id: a for a in [*listened[:TOP_ARTISTS], *added, *listened]}
    for n, artist in enumerate(queue.values(), start=1):
        await tag_artist(db, artist)
        if n % 10 == 0:  # MusicBrainz is slow: show genres as they arrive
            await inherit_album_tags(db)
    await inherit_album_tags(db)
    log.info("recommendations for %s: %s similar albums", user_id, len(added))


