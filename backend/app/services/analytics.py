"""Algorithm A4 and the analytics built on formulas (2.1)-(2.7)."""

from collections import Counter
from datetime import UTC, datetime
from math import floor
from typing import NamedTuple

from sqlalchemy import extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Album, AlbumTag, Artist, ArtistTag, Rating, TasteProfile
from app.repositories import catalog as catalog_repo
from app.repositories import ratings as ratings_repo
from app.services import math_model as mm
from app.services import popularity
from app.services.families import main_family


async def album_tag_pairs(db: AsyncSession) -> dict[str, list[tuple[str, int]]]:
    tags = await catalog_repo.tags_of(db, AlbumTag, "album_id")
    return {k: [(t["tag"], t["weight"]) for t in v] for k, v in tags.items()}


async def listener_range(db: AsyncSession) -> tuple[int, int]:
    listeners = Album.deezer_fans
    low, high = (await db.execute(select(func.min(listeners), func.max(listeners)).where(listeners > 0))).one()
    return low or 0, high or 0


def artist_weights(artists: dict[str, list[Artist]], scores: dict[str, float]) -> Counter:
    weights: Counter = Counter()
    for album_id, names in artists.items():
        weights[(names[0].id, names[0].name)] += scores.get(album_id, 0)
    return weights


async def picked_genres(db: AsyncSession, user_id: str) -> dict[str, list[tuple[str, int]]]:
    picked = [a.id for a in await catalog_repo.picked_artists(db, user_id)]
    genres = await catalog_repo.tags_of(db, ArtistTag, "artist_id", picked) if picked else {}
    return {i: [(t["tag"], t["weight"]) for t in genres.get(i, [])] for i in picked}


async def taste(db: AsyncSession, user_id: str) -> dict:
    scores = await ratings_repo.album_scores(db, user_id)
    vector = mm.taste_vector(scores, await album_tag_pairs(db))
    ids = list(scores)
    albums = list(await db.scalars(select(Album).where(Album.id.in_(ids))))
    artists = await catalog_repo.artists_of(db, ids)

    weights = artist_weights(artists, scores)
    # the profile on the page also knows the artists picked by hand; `vector` is for comparing people
    shown, _ = mm.with_picked(vector, {}, await picked_genres(db, user_id))
    low, high = await listener_range(db)
    buckets = [0] * 10
    for score in (await ratings_repo.own_scores(db, user_id)).values():
        buckets[round(score * 2) - 1] += 1
    return {
        "vector": vector,
        "topTags": sorted(mm.positive(shown).items(), key=lambda x: -x[1]),
        "diversity": mm.diversity(shown),
        "mainstream": mm.mainstream([popularity.of(a) for a in albums], low, high),
        "avgScore": mm.mean(scores.values()),
        "ratingsCount": len(scores),
        "distribution": buckets,
        "decades": sorted(Counter(a.release_year // 10 * 10 for a in albums if a.release_year).items()),
        "topArtists": [{"id": i, "name": n, "weight": w} for (i, n), w in weights.most_common(10)],
    }


async def recompute_profile(db: AsyncSession, user_id: str) -> None:
    data = await taste(db, user_id)
    await db.merge(TasteProfile(
        user_id=user_id, tag_vector=data["vector"], diversity_index=data["diversity"],
        mainstream_score=data["mainstream"] or 0, avg_score=data["avgScore"],
        ratings_count=data["ratingsCount"], computed_at=datetime.now(UTC)))
    await db.commit()


async def compat(db: AsyncSession, a: str, b: str) -> dict:
    tags = await album_tag_pairs(db)
    scores_a, scores_b = [await ratings_repo.album_scores(db, u) for u in (a, b)]
    return mm.compatibility(mm.taste_vector(scores_a, tags), mm.taste_vector(scores_b, tags), scores_a, scores_b)


async def favourite_weights(db: AsyncSession, scores: dict[str, float]) -> dict[str, float | None]:
    """artist -> w of formula (2.7); None marks artists the person does not like."""
    own: dict[str, list[float]] = {}
    for album_id, names in (await catalog_repo.artists_of(db, list(scores))).items():
        own.setdefault(names[0].id, []).append(scores[album_id])
    return {artist: None if mm.mean(rated) < mm.NEUTRAL else mm.favourite_weight(rated)
            for artist, rated in own.items()}


async def _votes(db: AsyncSession, user_id: str, vector: dict[str, float], tags: dict) -> dict:
    """album -> [(closeness of the voter's taste, score)]"""
    by_user: dict[str, dict[str, float]] = {}
    values = await ratings_repo.all_values(db)
    for (voter, album_id), score in values.items():
        by_user.setdefault(voter, {})[album_id] = score
    votes: dict[str, list[tuple[float, float]]] = {}
    for voter, scores in by_user.items():
        if voter == user_id:
            continue
        theirs = mm.taste_vector(scores, tags)
        near = max(0.0, mm.cosine(mm.positive(vector), mm.positive(theirs)))
        for album_id, score in scores.items():
            votes.setdefault(album_id, []).append((near, score))
    return votes


class Person(NamedTuple):
    """What formula (2.7) knows about somebody."""
    rated: set[str]
    vector: dict[str, float]  # T
    weights: dict[str, float]  # w of the favourite artists
    disliked: set[str]


async def _person(db: AsyncSession, user_id: str, tags: dict[str, list[tuple[str, int]]]) -> Person:
    rated = await ratings_repo.album_scores(db, user_id)
    known = await favourite_weights(db, rated)
    picked = await picked_genres(db, user_id)
    vector, weights = mm.with_picked(
        mm.taste_vector(rated, tags), {artist: w for artist, w in known.items() if w}, picked)
    disliked = {artist for artist, weight in known.items() if weight is None} - set(picked)
    return Person(set(rated), vector, weights, disliked)


async def chosen_families(db: AsyncSession, user_id: str) -> tuple[Counter, dict[str, list[str]]]:
    """Groups of genres of the picked artists (or else of the liked albums) and unrated albums of every group."""
    tags = await album_tag_pairs(db)
    person = await _person(db, user_id, tags)
    picked = [a.id for a in await catalog_repo.picked_artists(db, user_id)]
    if picked:
        genres = await catalog_repo.tags_of(db, ArtistTag, "artist_id", picked)
        liked = Counter(main_family((t["tag"], t["weight"]) for t in genres.get(i, [])) for i in picked)
    else:
        scores = await ratings_repo.album_scores(db, user_id)
        liked = Counter(main_family(tags.get(a, [])) for a, score in scores.items() if score >= mm.NEUTRAL)
    del liked[None]
    albums: dict[str, list[str]] = {}
    for album_id, names in (await catalog_repo.artists_of(db, list(tags.keys() - person.rated))).items():
        if names[0].id not in person.disliked and (family := main_family(tags[album_id])) in liked:
            albums.setdefault(family, []).append(album_id)
    return liked, albums


async def top_genres(db: AsyncSession, user_id: str, limit: int = 5) -> list[str]:
    """Genres whose popular albums are worth adding for this person."""
    tags = await album_tag_pairs(db)
    vector = (await _person(db, user_id, tags)).vector
    rarity = mm.tag_rarity(tags)
    loved = {tag: x * rarity.get(tag, 1.0) for tag, x in vector.items() if x > 0}
    return sorted(loved, key=lambda tag: (-loved[tag], tag))[:limit]


async def recommendations(db: AsyncSession, user_id: str, limit: int = 20) -> list[dict]:
    """Popular albums of the person's genres first, without those they know: see formula (2.7).
    Rarity of genres and the scale of popularity are also counted on the person's own albums."""
    tags = await album_tag_pairs(db)
    person = await _person(db, user_id, tags)
    shown = list(await db.scalars(select(Album).where(Album.main_album_id.is_(None))))
    if own := await catalog_repo.advised_albums(db, user_id):
        shown = [a for a in shown if a.id in own or a.id in person.rated]
    measured = [n for a in shown if (n := popularity.of(a)) > 0]
    low, high = min(measured, default=0), max(measured, default=0)
    albums = [a for a in shown if a.id not in person.rated]
    artists = await catalog_repo.artists_of(db, [a.id for a in albums])
    favourites = dict(Counter(person.weights).most_common(10))
    matches: dict[str, dict[str, float]] = {}
    for favourite, links in (await catalog_repo.similar_of(db, list(favourites))).items():
        for link in links:
            matches.setdefault(link["artistId"], {})[favourite] = link["match"]
    rarity = mm.tag_rarity({a.id: tags[a.id] for a in shown if a.id in tags})
    votes = await _votes(db, user_id, person.vector, tags)

    result = []
    for album in albums:
        if not artists.get(album.id) or artists[album.id][0].id in person.disliked:
            continue
        artist = artists[album.id][0]
        near = {f: m * favourites[f] for f, m in matches.get(artist.id, {}).items()}
        sim = mm.artist_similarity(matches.get(artist.id, {}), favourites)
        genre, tag = mm.genre_match(person.vector, tags.get(album.id, []), rarity)
        if genre <= 0 and sim <= 0:
            continue
        popular = mm.popularity(popularity.of(album), low, high)
        parts = mm.recommendation_parts(genre, popular, sim, mm.personal_rating(votes.get(album.id, []), mm.USUAL))
        result.append({"reason": max(near, key=near.get) if parts[1] > parts[0] else tag,
                       "albumId": album.id, "title": album.title, "artist": artist.name, "artistId": artist.id,
                       "genre": genre, "popularity": popular, "sim": sim, "score": sum(parts)})
    result.sort(key=lambda x: (-x["score"], x["albumId"]))
    order = mm.spread([(x["score"], x["reason"], x["artistId"]) for x in result])
    return [{k: v for k, v in result[i].items() if k != "reason"} for i in order[:limit]]


async def year_stats(db: AsyncSession, user_id: str, year: int) -> dict:
    """Numbers for the "My music year" report; the scores are the ones the site shows, with songs (2.8)."""
    values = await ratings_repo.album_scores(db, user_id)
    ratings = list(await db.scalars(ratings_repo.shown_ratings(Rating).where(
        Rating.user_id == user_id, extract("year", Rating.updated_at) == year)))
    ids = [r.target_id for r in ratings]
    albums = {a.id: a for a in await db.scalars(select(Album).where(Album.id.in_(ids)))}
    artists = await catalog_repo.artists_of(db, ids)
    rows = [{"title": albums[r.target_id].title,
             "artist": ", ".join(a.name for a in artists.get(r.target_id, [])),
             "year": albums[r.target_id].release_year, "score": floor(values[r.target_id] * 10 + 0.5) / 10,
             "date": r.updated_at.date().isoformat()}
            for r in ratings if r.target_id in albums]
    return {"year": year, "ratings": sorted(rows, key=lambda x: (-x["score"], x["title"])),
            "avgScore": mm.mean(values[i] for i in ids)}


async def year_summary(db: AsyncSession, user_id: str, year: int) -> dict:
    """Album, artist, genre and mean score of the year for the picture cards."""
    values = await ratings_repo.album_scores(db, user_id)
    rated = {a: at for a, at in await db.execute(
        ratings_repo.shown_ratings(Rating.target_id, Rating.updated_at)
        .where(Rating.user_id == user_id, extract("year", Rating.updated_at) == year))}
    scores = {a: values[a] for a in rated}
    ids = list(scores)
    albums = {a.id: a for a in await db.scalars(select(Album).where(Album.id.in_(ids)))}
    artists = await catalog_repo.artists_of(db, ids)

    def card(album_id: str) -> dict:
        album = albums[album_id]
        return {"id": album.id, "title": album.title, "coverUrl": album.cover_url, "score": scores[album_id],
                "artist": artists[album_id][0].name if artists.get(album_id) else ""}

    best = sorted(scores, key=lambda a: (-scores[a], albums[a].title))
    weights: Counter = Counter()
    for album_id in ids:
        if artists.get(album_id):
            weights[artists[album_id][0].id] += scores[album_id]
    order = sorted(weights, key=lambda a: (-weights[a], a))[:5]
    known = {a.id: a for a in await db.scalars(select(Artist).where(Artist.id.in_(order)))}
    vector = mm.positive(mm.taste_vector(scores, await album_tag_pairs(db)))
    total = sum(vector.values())
    genres = sorted(vector.items(), key=lambda x: (-x[1], x[0]))[:5]
    return {
        "year": year, "ratings": len(scores), "avgScore": mm.mean(scores.values()),
        "albums": [card(a) for a in best[:5]],
        "artists": [{"id": a, "name": known[a].name, "imageUrl": known[a].image_url or None} for a in order],
        "genres": [{"tag": tag, "share": value / total} for tag, value in genres],
    }
