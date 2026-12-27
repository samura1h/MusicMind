"""Feeds the recommendations (2.7) with data about what this user actually listens to:
genres of their artists, popular albums of those genres and similar artists."""

import logging
import math
from collections import Counter
from itertools import zip_longest

from sqlalchemy import delete, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.names import is_collection, is_live
from app.core.redis import get_redis
from app.integrations import apple, deezer, lastfm, musicbrainz
from app.models import AlbumArtist, AlbumTag, Artist, ArtistTag, Listen, Rating, SimilarArtist
from app.repositories import catalog as repo
from app.repositories import ratings as ratings_repo
from app.services import analytics, catalog, external, matching, popularity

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
    return [(external.genre_name(genre), COARSE)] if genre else []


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


async def load_genres(db: AsyncSession, limit: int = 15) -> int:
    """Refreshing the advice may be cut off half way, so albums left without genres are looked after here.
    Without a genre an album is missing from the taste profile. Rated albums go first."""
    without = (select(AlbumArtist.album_id, AlbumArtist.artist_id).where(
        AlbumArtist.position == 0, ~exists().where(AlbumTag.album_id == AlbumArtist.album_id))).subquery()
    rated = func.count(Rating.id)
    artists = list(await db.scalars(
        select(Artist).join(without, without.c.artist_id == Artist.id)
        .outerjoin(Rating, (Rating.target_id == without.c.album_id) & (Rating.target_type == "album"))
        .group_by(Artist.id).order_by(rated.desc(), Artist.name)))
    if not artists:
        return 0
    known = await repo.tags_of(db, ArtistTag, "artist_id", [a.id for a in artists])
    asked = found = 0
    for artist in artists:
        key = f"no-genre:{artist.id}"
        if asked == limit or artist.id in known or await get_redis().exists(key):
            continue
        asked += 1
        try:
            tags = await rough_genre(artist.name)
        except AppError as exc:
            log.warning("genre of %s: %s", artist.name, exc.message)
            break  # the next run goes on from here
        if tags:
            await repo.set_tags(db, ArtistTag, "artist_id", artist.id, tags)
            await db.commit()
            found += 1
        else:
            await get_redis().set(key, 1, ex=7 * 86400)
    if found or known:
        await inherit_album_tags(db)
    return found


async def favourite_artists(db: AsyncSession, user_id: str) -> list[Artist]:
    rows = await db.execute(
        select(Artist, func.count()).join(Listen, Listen.artist_id == Artist.id)
        .where(Listen.user_id == user_id, func.lower(Artist.name) != "various artists")
        .group_by(Artist.id).order_by(func.count().desc(), Artist.name))
    listened = [artist for artist, _ in rows.all()]
    picked = await repo.picked_artists(db, user_id)
    weights = await analytics.favourite_weights(db, await ratings_repo.album_scores(db, user_id), {})
    by_id = {a.id: a for a in await db.scalars(select(Artist).where(Artist.id.in_(weights)))}
    liked = [by_id[i] for i in sorted(weights, key=lambda i: (-(weights[i] or 0), by_id[i].name)) if weights[i]]
    hated = {i for i, weight in weights.items() if weight is None} - {a.id for a in picked}
    return [a for a in in_turn(picked, listened, liked) if a.id not in hated]


def in_turn(*lists: list) -> list:
    """One from each list at a time, without repeats: no source is left out of the first places."""
    mixed = [x for row in zip_longest(*lists) for x in row if x is not None]
    return list({getattr(x, "id", x): x for x in mixed}.values())


async def add_picked_albums(db: AsyncSession, user_id: str) -> None:
    """Artists picked by hand may be new here: the best known album of each is added."""
    picked = await repo.picked_artists(db, user_id)
    present = set(await db.scalars(select(AlbumArtist.artist_id).where(
        AlbumArtist.artist_id.in_([a.id for a in picked]))))
    for artist in picked:
        if artist.id in present:
            continue
        try:
            source = await matching.match(db, artist)
            item = await deezer.top_album(source["id"]) if source else None
        except AppError as exc:
            log.warning("album of %s: %s", artist.name, exc.message)
            continue
        if item:
            await external.add_album(db, artist=artist.name, title=item["title"], cover_url=item.get("cover_xl"),
                                     release_date=item.get("release_date"))


async def advise_favourites(db: AsyncSession, user_id: str) -> None:
    """Every album we have by the favourite artists."""
    favourites = [a.id for a in await favourite_artists(db, user_id)]
    await repo.advise(db, user_id, await db.scalars(select(AlbumArtist.album_id).where(
        AlbumArtist.position == 0, AlbumArtist.artist_id.in_(favourites))))
    await db.commit()


async def add_popular(db: AsyncSession, user_id: str) -> list[Artist]:
    """The most popular albums of the person's genres by Last.fm: the main source of advice."""
    if not lastfm.enabled():
        return []
    added: dict[str, Artist] = {}
    for genre in await analytics.top_genres(db, user_id):
        try:
            top = await lastfm.tag_top_albums(genre)
        except AppError as exc:
            log.warning("popular in %s: %s", genre, exc.message)
            continue
        for item in top:
            name, title = item["artist"]["name"], item["name"]
            if title == "(null)" or is_live(title) or is_collection(title) or name.lower() == "various artists":
                continue
            if known := await repo.album_by_names(db, name, title):
                await repo.advise(db, user_id, [known.id])
                continue
            album = await external.add_album(db, artist=name, title=title, cover_url=lastfm.cover(item))
            await repo.advise(db, user_id, [album.id])
            performer = (await repo.artists_of(db, [album.id]))[album.id][0]
            added[performer.id] = performer
            if album.title != title[:400]:  # it became an edition of an album with its own genres
                continue
            tags: dict[str, int] = {}
            try:
                tags = dict(catalog.clean_tags(await lastfm.album_top_tags(name, title)))
                await popularity.measure(album, name)
            except AppError as exc:
                log.warning("%s - %s: %s", name, title, exc.message)
            await db.execute(delete(AlbumTag).where(AlbumTag.album_id == album.id))
            await repo.set_tags(db, AlbumTag, "album_id", album.id, list(({genre: 100} | tags).items()))
            await db.commit()
    return list(added.values())


async def add_similar(db: AsyncSession, user_id: str) -> list[Artist]:
    """New artists close to the favourites; one album is added for each."""
    listened = await favourite_artists(db, user_id)
    known = {a.name.casefold() for a in listened}
    rated = await repo.artists_of(db, list(await ratings_repo.album_scores(db, user_id)))
    known |= {a.name.casefold() for names in rated.values() for a in names}  # the disliked ones too
    votes: Counter = Counter()
    links: dict[str, list[tuple[str, float]]] = {}
    near: dict[str, list[str]] = {}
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
                near.setdefault(artist.id, []).append(name)
        except AppError as exc:
            log.warning("related to %s: %s", artist.name, exc.message)

    added: list[Artist] = []
    # every favourite brings somebody: by votes alone a few artists of one genre would take all places
    turns = in_turn(*(sorted(names, key=lambda n: -votes[n]) for names in near.values()))
    fresh = [name for name in turns if found[name]["id"] not in own_ids]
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
            release_date=item.get("release_date"))
        await repo.advise(db, user_id, [album.id])
        performer = (await repo.artists_of(db, [album.id]))[album.id][0]
        for source_id, match in links[name]:
            await db.merge(SimilarArtist(artist_id=source_id, similar_id=performer.id, match=match))
            await db.merge(SimilarArtist(artist_id=performer.id, similar_id=source_id, match=match))
        await db.commit()
        added.append(performer)
    return added


async def refresh(db: AsyncSession, user_id: str) -> None:
    """New albums go first: until they arrive the user sees what other people imported."""
    await add_picked_albums(db, user_id)
    popular = await add_popular(db, user_id)
    added = await add_similar(db, user_id)
    await advise_favourites(db, user_id)
    listened = await favourite_artists(db, user_id)
    queue = {a.id: a for a in [*listened[:TOP_ARTISTS], *added, *popular, *listened]}
    for n, artist in enumerate(queue.values(), start=1):
        await tag_artist(db, artist)
        if n % 10 == 0:  # MusicBrainz is slow: show genres as they arrive
            await inherit_album_tags(db)
    await inherit_album_tags(db)
    if not popular:  # the genres of a new listener have only become known now
        popular = await add_popular(db, user_id)
    log.info("recommendations for %s: %s popular artists, %s similar", user_id, len(popular), len(added))


