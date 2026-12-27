"""Formulas (2.1)-(2.8) as pure functions. They mirror frontend/src/lib/model.ts."""

from math import floor, log, log10, sqrt

MIN_VOTES = 5
LISTEN_WEIGHT = 0.5
PICKED_ARTIST = 5.0  # a picked artist counts like an album rated 5
PICKED_GENRES = 0.5
UNPOPULAR = 0.1
NOT_MEASURED = 0.3  # popularity of an album Last.fm has not told about
NEUTRAL = 2.5  # the middle of the scale: such an album is neither liked nor disliked
USUAL = 3.5  # C of (2.7): an album without votes of like-minded people; not the mean of the site, which others move
REPEAT = 0.85  # each next advice for the same reason is worth less
SPREAD_TOP = 60  # how many places of the list are mixed
TRACKS_ENOUGH = 0.8  # share of rated songs that is enough to rate the album itself
TRACKS_WEIGHT = 0.5  # share of the songs when every song of the album is rated


def mean(values) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def album_score(score: float, rated: int, total: int, tracks_mean: float) -> float:
    """Formula (2.8): the album rating moved towards the mean of its rated songs. Unrated songs change nothing."""
    if not rated or not total:
        return score
    return score + TRACKS_WEIGHT * rated / total * (tracks_mean - score)


def score_from_tracks(rated: int, total: int, tracks_mean: float) -> float | None:
    """Album rating implied by its songs once at least 80 % of them are rated, on the 0.5 scale."""
    if not total or rated / total < TRACKS_ENOUGH:
        return None
    return floor(tracks_mean * 2 + 0.5) / 2


def weighted_rating(avg: float, votes: int, global_avg: float, m: int = MIN_VOTES) -> float:
    """Formula (2.1): Bayesian average."""
    if votes == 0:
        return global_avg
    return votes / (votes + m) * avg + m / (votes + m) * global_avg


def personal_weight(score: float | None, plays: int, max_plays: int,
                    beta: float = LISTEN_WEIGHT) -> float:
    """Formula (2.2): rating relative to the middle of the scale plus listening share.
    Not to the person's own mean: a 4 of somebody who rates high is still a liked album."""
    rating_part = 0.0 if score is None else (score - NEUTRAL) / NEUTRAL
    listen_part = beta * log(1 + plays) / log(1 + max_plays) if max_plays > 0 else 0.0
    return rating_part + listen_part


def shares(tags: list[tuple[str, int]]) -> list[tuple[str, float]]:
    """Weights of genres relative to the main one, so an album with a single rough genre counts as much as others."""
    top = max((weight for _, weight in tags), default=0)
    return [(tag, weight / top) for tag, weight in tags] if top > 0 else []


def taste_vector(scores: dict[str, float], plays: dict[str, int],
                 album_tags: dict[str, list[tuple[str, int]]]) -> dict[str, float]:
    """Formula (2.3): sum of personal weights times tag weights."""
    max_plays = max(plays.values(), default=0)
    vector: dict[str, float] = {}
    for album in scores.keys() | plays.keys():
        q = personal_weight(scores.get(album), plays.get(album, 0), max_plays)
        for tag, share in shares(album_tags.get(album, [])):
            vector[tag] = vector.get(tag, 0.0) + q * share
    return vector


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    norm_a, norm_b = sqrt(sum(x * x for x in a.values())), sqrt(sum(x * x for x in b.values()))
    if not norm_a or not norm_b:
        return 0.0
    return sum(value * b[key] for key, value in a.items() if key in b) / (norm_a * norm_b)


def positive(vector: dict[str, float]) -> dict[str, float]:
    return {k: v for k, v in vector.items() if v > 0}


def diversity(vector: dict[str, float]) -> float:
    """Formula (2.4): normalised Shannon entropy of the positive components."""
    values = list(positive(vector).values())
    if len(values) < 2:
        return 0.0
    total = sum(values)
    return -sum(v / total * log(v / total) for v in values) / log(len(values))


def mainstream(listeners: list[int], min_listeners: int, max_listeners: int) -> float | None:
    """Formula (2.5): mean log-popularity, normalised between the least and most popular album.
    None while no album of the person is measured: that is not the same as the underground."""
    if min_listeners <= 0 or max_listeners <= 0 or not any(x > 0 for x in listeners):
        return None
    low, high = log10(min_listeners), log10(max_listeners)
    return mean((log10(x) - low) / (high - low) if high > low else 0.0 for x in listeners if x > 0)


def pearson(a: list[float], b: list[float]) -> float:
    mean_a, mean_b = mean(a), mean(b)
    num = sum((x - mean_a) * (y - mean_b) for x, y in zip(a, b, strict=True))
    den = sum((x - mean_a) ** 2 for x in a) * sum((y - mean_b) ** 2 for y in b)
    return num / sqrt(den) if den else 0.0


def compatibility(vector_a, vector_b, scores_a: dict[str, float], scores_b: dict[str, float]) -> dict:
    """Formula (2.6). Pearson is used only with at least 5 commonly rated albums."""
    cos = max(0.0, cosine(positive(vector_a), positive(vector_b)))
    common = sorted(scores_a.keys() & scores_b.keys())
    if len(common) < 5:
        return {"score": cos, "cosine": cos, "pearson": None, "common": len(common)}
    r = pearson([scores_a[x] for x in common], [scores_b[x] for x in common])
    return {"score": 0.6 * cos + 0.4 * (1 + r) / 2, "cosine": cos, "pearson": r, "common": len(common)}


def tag_rarity(album_tags: dict[str, list[tuple[str, int]]]) -> dict[str, float]:
    """Inverse document frequency: a genre found on every other album says little about a person's taste."""
    counts: dict[str, int] = {}
    for tags in album_tags.values():
        for tag, _ in tags:
            counts[tag] = counts.get(tag, 0) + 1
    total = sum(1 for tags in album_tags.values() if tags)
    return {tag: log(1 + total / n) for tag, n in counts.items()}


def genre_match(vector: dict[str, float], tags: list[tuple[str, int]],
                rarity: dict[str, float]) -> tuple[float, str]:
    """G of formula (2.7) and the genre behind it: how much the person loves the best suited genre of the album."""
    loved = {t: x * rarity.get(t, 1.0) for t, x in vector.items() if x > 0}
    top, best, genre = max(loved.values(), default=0.0), 0.0, ""
    for tag, weight in tags:
        part = loved.get(tag, 0.0) / top * min(1.0, weight / 100) if top else 0.0
        if part > best:
            best, genre = part, tag
    return best, genre


def popularity(listeners: int, min_listeners: int, max_listeners: int) -> float:
    """P of formula (2.7): the scale of (2.5) from 0.1 to 1."""
    if listeners <= 0 or max_listeners <= 0:
        return NOT_MEASURED
    low, high = log10(min_listeners), log10(max_listeners)
    return UNPOPULAR + (1 - UNPOPULAR) * ((log10(listeners) - low) / (high - low) if high > low else 1.0)


def artist_similarity(matches: dict[str, float], favourites: dict[str, float]) -> float:
    """Sim of formula (2.7): grows with every favourite the artist is close to and with how loved they are."""
    top = max(favourites.values(), default=0.0)
    if top <= 0:
        return 0.0
    miss = 1.0
    for artist, weight in favourites.items():
        miss *= 1 - matches.get(artist, 0.0) * weight / top
    return 1 - miss


def favourite_weight(scores: list[float], plays: list[int]) -> float:
    """w of formula (2.7): what the person liked, so many low ratings do not make a favourite."""
    return sum(max(0.0, 2 * (s - NEUTRAL)) for s in scores) + sum(log(1 + n) for n in plays)


def personal_rating(votes: list[tuple[float, float]], global_avg: float) -> float:
    """WR of formula (2.7): formula (2.1) where a vote counts as much as its author's taste is close to the person's.
    votes: (similarity, score)"""
    total = sum(similarity for similarity, _ in votes)
    if total <= 0:
        return global_avg
    return weighted_rating(sum(similarity * score for similarity, score in votes) / total, total, global_avg)


def spread(items: list[tuple[float, str, str]]) -> list[int]:
    """Order of advice: (score, reason, artist), best first. One loud genre or favourite must not take every place,
    and an artist appears at most twice."""
    left, order = list(range(len(items))), []
    reasons: dict[str, int] = {}
    artists: dict[str, int] = {}
    while left:
        left = [i for i in left if artists.get(items[i][2], 0) < 2]
        if not left:
            break
        if len(order) < SPREAD_TOP:
            best = max(left, key=lambda i: items[i][0] * REPEAT ** (
                reasons.get(items[i][1], 0) + artists.get(items[i][2], 0)))
        else:
            best = left[0]
        left.remove(best)
        order.append(best)
        _, reason, artist = items[best]
        reasons[reason] = reasons.get(reason, 0) + 1
        artists[artist] = artists.get(artist, 0) + 1
    return order


def with_picked(vector: dict[str, float], favourites: dict[str, float],
                picked: dict[str, list[tuple[str, int]]]) -> tuple[dict[str, float], dict[str, float]]:
    """T and w of formula (2.7) with the artists the person picked by hand: artist -> genres."""
    vector, favourites = dict(vector), dict(favourites)
    for artist, tags in picked.items():
        favourites[artist] = favourites.get(artist, 0.0) + PICKED_ARTIST
        for tag, share in shares(tags):
            vector[tag] = vector.get(tag, 0.0) + PICKED_GENRES * share
    return vector, favourites


def recommendation_parts(genre: float, popular: float, artist_similarity: float, weighted: float
                         ) -> tuple[float, float, float]:
    """Formula (2.7): what is popular in the person's genres, similar artists, ratings of like-minded people."""
    return 0.6 * genre * popular, 0.2 * artist_similarity, 0.2 * weighted / 5
