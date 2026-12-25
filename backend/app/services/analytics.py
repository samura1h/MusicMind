"""Algorithm A4 and the analytics built on formulas (2.1)-(2.7)."""

from collections import Counter
from datetime import UTC, datetime
from math import log

from sqlalchemy import extract, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations import lastfm
from app.integrations.base import ProviderError
from app.models import Album, AlbumTag, Artist, Listen, Rating, TasteProfile
from app.repositories import catalog as catalog_repo
from app.repositories import ratings as ratings_repo
from app.services import math_model as mm


async def album_tag_pairs(db: AsyncSession) -> dict[str, list[tuple[str, int]]]:
    tags = await catalog_repo.tags_of(db, AlbumTag, "album_id")
    return {k: [(t["tag"], t["weight"]) for t in v] for k, v in tags.items()}


async def listener_range(db: AsyncSession) -> tuple[int, int]:
    low, high = (await db.execute(select(func.min(Album.lastfm_listeners), func.max(Album.lastfm_listeners))
                                  .where(Album.lastfm_listeners > 0))).one()
    return low or 0, high or 0


async def taste(db: AsyncSession, user_id: str) -> dict:
    scores = await ratings_repo.album_scores(db, user_id)
    plays = await ratings_repo.album_plays(db, user_id)
    vector = mm.taste_vector(scores, plays, await album_tag_pairs(db))
    ids = list(scores.keys() | plays.keys())
    albums = list(await db.scalars(select(Album).where(Album.id.in_(ids))))
    artists = await catalog_repo.artists_of(db, ids)

    weights: Counter = Counter()
    for album_id, names in artists.items():
        weights[(names[0].id, names[0].name)] += scores.get(album_id, 0) + log(1 + plays.get(album_id, 0))
    low, high = await listener_range(db)
    buckets = [0] * 10
    for score in (await ratings_repo.own_scores(db, user_id)).values():
        buckets[round(score * 2) - 1] += 1
    return {
        "vector": vector,
        "topTags": sorted(mm.positive(vector).items(), key=lambda x: -x[1]),
        "diversity": mm.diversity(vector),
        "mainstream": mm.mainstream([a.lastfm_listeners for a in albums], low, high),
        "avgScore": mm.mean(scores.values()),
        "ratingsCount": len(scores),
        "distribution": buckets,
        "decades": sorted(Counter(a.release_year // 10 * 10 for a in albums if a.release_year).items()),
        "topArtists": [{"id": i, "name": n, "weight": w} for (i, n), w in weights.most_common(10)],
        "totalPlays": sum(plays.values()),
    }


async def recompute_profile(db: AsyncSession, user_id: str) -> None:
    data = await taste(db, user_id)
    await db.merge(TasteProfile(
        user_id=user_id, tag_vector=data["vector"], diversity_index=data["diversity"],
        mainstream_score=data["mainstream"], avg_score=data["avgScore"],
        ratings_count=data["ratingsCount"], computed_at=datetime.now(UTC)))
    await db.commit()


async def compat(db: AsyncSession, a: str, b: str) -> dict:
    tags = await album_tag_pairs(db)
    scores_a, scores_b = [await ratings_repo.album_scores(db, u) for u in (a, b)]
    vector_a = mm.taste_vector(scores_a, await ratings_repo.album_plays(db, a), tags)
    vector_b = mm.taste_vector(scores_b, await ratings_repo.album_plays(db, b), tags)
    return mm.compatibility(vector_a, vector_b, scores_a, scores_b)


async def recommendations(db: AsyncSession, user_id: str, limit: int = 20) -> list[dict]:
    """Ranks catalogue albums the user has not rated; at most two per artist."""
    profile = await taste(db, user_id)
    rated = await ratings_repo.album_scores(db, user_id)
    tags = await album_tag_pairs(db)
    heard = rated.keys() | (await ratings_repo.album_plays(db, user_id)).keys()
    albums = [a for a in await db.scalars(select(Album)) if a.id not in heard and a.main_album_id is None]
    artists = await catalog_repo.artists_of(db, [a.id for a in albums])
    favourites = {a["id"]: a["weight"] for a in profile["topArtists"]}
    matches: dict[str, dict[str, float]] = {}
    for favourite, links in (await catalog_repo.similar_of(db, list(favourites))).items():
        for link in links:
            matches.setdefault(link["artistId"], {})[favourite] = link["match"]
    rarity = mm.tag_rarity(tags)
    weighted = dict((await db.execute(text("SELECT album_id, weighted FROM album_stats"))).all())

    result = []
    for album in albums:
        if not artists.get(album.id):
            continue
        artist = artists[album.id][0]
        sim = mm.artist_similarity(matches.get(artist.id, {}), favourites)
        genre = mm.genre_similarity(profile["vector"], tags.get(album.id, []), rarity)
        if genre <= 0 and not sim:
            continue
        result.append({"albumId": album.id, "title": album.title, "artist": artist.name,
                       "artistId": artist.id, "genre": genre, "sim": sim,
                       "score": mm.recommendation_score(genre, sim, weighted.get(album.id, 0.0))})
    per_artist: Counter = Counter()
    top = []
    for item in sorted(result, key=lambda x: -x["score"]):
        per_artist[item["artistId"]] += 1
        if per_artist[item["artistId"]] <= 2:
            top.append(item)
    return top[:limit]


async def discover_candidates(db: AsyncSession, user_id: str) -> list[dict]:
    """Albums for the 5 favourite genres from Last.fm that are not in the catalogue yet."""
    if not lastfm.enabled():
        return []
    profile = await taste(db, user_id)
    found: dict[tuple[str, str], dict] = {}
    for tag, _ in profile["topTags"][:5]:
        try:
            for album in await lastfm.tag_top_albums(tag):
                key = (album["artist"]["name"], album["name"])
                if not await catalog_repo.album_by_names(db, *key):
                    found.setdefault(key, {"artist": key[0], "title": key[1], "tag": tag})
        except ProviderError:
            break
    return list(found.values())[:20]


async def year_stats(db: AsyncSession, user_id: str, year: int) -> dict:
    """Numbers for the "My music year" report."""
    ratings = list(await db.scalars(ratings_repo.shown_ratings(Rating).where(
        Rating.user_id == user_id, extract("year", Rating.updated_at) == year)))
    listens = (await db.execute(
        select(extract("month", Listen.played_at), func.count())
        # "spotify_top" rows are favourites without a real play time
        .where(Listen.user_id == user_id, Listen.source != "spotify_top", extract("year", Listen.played_at) == year)
        .group_by(extract("month", Listen.played_at)))).all()
    ids = [r.target_id for r in ratings]
    albums = {a.id: a for a in await db.scalars(select(Album).where(Album.id.in_(ids)))}
    artists = await catalog_repo.artists_of(db, ids)
    rows = [{"title": albums[r.target_id].title,
             "artist": ", ".join(a.name for a in artists.get(r.target_id, [])),
             "year": albums[r.target_id].release_year, "score": r.score,
             "date": r.updated_at.date().isoformat()}
            for r in ratings if r.target_id in albums]
    months = [0] * 12
    for month, count in listens:
        months[int(month) - 1] = count
    return {"year": year, "ratings": sorted(rows, key=lambda x: (-x["score"], x["title"])),
            "avgScore": mm.mean(r.score for r in ratings), "listensByMonth": months,
            "totalListens": sum(months)}


async def year_summary(db: AsyncSession, user_id: str, year: int) -> dict:
    """Album, artist, genre and mean score of the year for the picture cards."""
    values = await ratings_repo.album_scores(db, user_id)
    rated = {a: at for a, at in await db.execute(
        ratings_repo.shown_ratings(Rating.target_id, Rating.updated_at)
        .where(Rating.user_id == user_id, extract("year", Rating.updated_at) == year))}
    scores = {a: values[a] for a in rated}
    heard = (Listen.user_id == user_id, Listen.source != "spotify_top", extract("year", Listen.played_at) == year)
    plays = dict((await db.execute(select(Listen.album_id, func.count()).where(*heard, Listen.album_id.is_not(None))
                                   .group_by(Listen.album_id))).all())
    ids = list(scores.keys() | plays.keys())
    albums = {a.id: a for a in await db.scalars(select(Album).where(Album.id.in_(ids)))}
    artists = await catalog_repo.artists_of(db, ids)

    def card(album_id: str) -> dict:
        album = albums[album_id]
        return {"id": album.id, "title": album.title, "coverUrl": album.cover_url, "score": scores.get(album_id),
                "plays": plays.get(album_id, 0), "artist": artists[album_id][0].name if artists.get(album_id) else ""}

    best = sorted(scores, key=lambda a: (-scores[a], -plays.get(a, 0), albums[a].title))
    # who was played most; without plays, whose albums were rated highest
    by_plays = dict((await db.execute(select(Listen.artist_id, func.count()).where(*heard)
                                      .group_by(Listen.artist_id))).all())
    weights: Counter = Counter()
    for album_id in ids:
        if artists.get(album_id):
            weights[artists[album_id][0].id] += scores.get(album_id, 0)
    order = sorted(by_plays.keys() | weights.keys(), key=lambda a: (-by_plays.get(a, 0), -weights[a], a))[:5]
    known = {a.id: a for a in await db.scalars(select(Artist).where(Artist.id.in_(order)))}
    vector = mm.positive(mm.taste_vector(scores, plays, await album_tag_pairs(db)))
    total = sum(vector.values())
    genres = sorted(vector.items(), key=lambda x: (-x[1], x[0]))[:5]
    return {
        "year": year, "ratings": len(scores), "avgScore": mm.mean(scores.values()), "plays": sum(by_plays.values()),
        "albums": [card(a) for a in best[:5]],
        "artists": [{"id": a, "name": known[a].name, "imageUrl": known[a].image_url or None,
                     "plays": by_plays.get(a, 0)} for a in order],
        "genres": [{"tag": tag, "share": value / total} for tag, value in genres],
    }
