"""Formulas (2.1)-(2.7) as pure functions. They mirror frontend/src/lib/model.ts."""

from math import log, log10, sqrt

MIN_VOTES = 5
LISTEN_WEIGHT = 0.5


def mean(values) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def weighted_rating(avg: float, votes: int, global_avg: float, m: int = MIN_VOTES) -> float:
    """Formula (2.1): Bayesian average."""
    if votes == 0:
        return global_avg
    return votes / (votes + m) * avg + m / (votes + m) * global_avg


def personal_weight(score: float | None, user_avg: float, plays: int, max_plays: int,
                    beta: float = LISTEN_WEIGHT) -> float:
    """Formula (2.2): rating relative to the user's own mean plus listening share."""
    rating_part = 0.0 if score is None else (score - user_avg) / 2.5
    listen_part = beta * log(1 + plays) / log(1 + max_plays) if max_plays > 0 else 0.0
    return rating_part + listen_part


def taste_vector(scores: dict[str, float], plays: dict[str, int],
                 album_tags: dict[str, list[tuple[str, int]]]) -> dict[str, float]:
    """Formula (2.3): sum of personal weights times tag weights."""
    user_avg = mean(scores.values())
    max_plays = max(plays.values(), default=0)
    vector: dict[str, float] = {}
    for album in scores.keys() | plays.keys():
        q = personal_weight(scores.get(album), user_avg, plays.get(album, 0), max_plays)
        for tag, weight in album_tags.get(album, []):
            vector[tag] = vector.get(tag, 0.0) + q * weight / 100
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


def mainstream(listeners: list[int], min_listeners: int, max_listeners: int) -> float:
    """Formula (2.5): mean log-popularity, normalised between the least and most popular album."""
    if min_listeners <= 0 or max_listeners <= 0:
        return 0.0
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


def recommendation_score(genre_similarity: float, artist_similarity: float, weighted: float) -> float:
    """Formula (2.7)."""
    return 0.5 * max(0.0, genre_similarity) + 0.3 * artist_similarity + 0.2 * weighted / 5
