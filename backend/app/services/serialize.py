"""Database objects -> JSON in the shape the frontend uses (src/api/types.ts)."""

import zlib

from app.models import Album, Artist, User
from app.services import popularity

PALETTES = [("#c9d6df", "#3d5a73", "#f2f2ee"), ("#2a2622", "#d8cdb8", "#6a5c49"), ("#b8423c", "#1f1b2e", "#e7c9a8"),
            ("#e0408a", "#7a1e52", "#f5a3c7"), ("#1b1d3a", "#e5c04a", "#8b8fd6"), ("#5a3a6a", "#d7b8a0", "#2a1b2e"),
            ("#7fa89a", "#e8d9a8", "#3b5a50"), ("#a33b2f", "#efe4d0", "#2b2420"), ("#d9a25a", "#3a2c45", "#f0d8b8")]
PATTERNS = ["rings", "bands", "grid", "bloom", "split"]


def _hash(value: str) -> int:
    return zlib.crc32(value.encode())


def track_list(tracks: list) -> list[dict]:
    return [{"id": t.id, "position": i, "title": t.title} for i, t in enumerate(tracks, start=1)]


def album(a: Album, artists: list[Artist], tags: list[dict], track_count: int = 0,
          editions: list | None = None) -> dict:
    h = _hash(a.id)
    return {"id": a.id, "mbid": a.mbid, "title": a.title, "artistId": artists[0].id if artists else None,
            "year": a.release_year or 0, "primaryType": a.primary_type, "coverUrl": a.cover_url,
            "palette": PALETTES[h % len(PALETTES)], "pattern": PATTERNS[h % len(PATTERNS)], "tags": tags,
            "trackCount": track_count,
            "editions": [{"id": e.id, "title": e.title, "year": e.release_year or 0} for e in editions or []],
            "listeners": popularity.of(a)}


def artist(a: Artist, tags: list[dict], similar: list[dict]) -> dict:
    return {"id": a.id, "mbid": a.mbid, "name": a.name, "country": a.country, "type": a.type,
            "imageUrl": a.image_url or None, "beginYear": a.begin_year, "tags": tags, "similar": similar}


def user(u: User, favorites: list[str] | None = None) -> dict:
    """Public profile: never includes email or password hash."""
    return {"id": u.id, "username": u.username, "displayName": u.display_name, "avatarUrl": u.avatar_url,
            "top": {"albums": [], "songs": []} | (u.top or {}), "bio": u.bio,
            "role": u.role.value, "joined": u.created_at.date().isoformat(), "hue": _hash(u.id) % 360,
            "favorites": favorites or [], "blocked": u.is_blocked}


def me(u: User, favorites: list[str] | None = None) -> dict:
    """The person's own profile, with what nobody else may see."""
    return user(u, favorites) | {"email": u.email, "genres": u.genres,
                                 "birthDate": u.birth_date.isoformat() if u.birth_date else None}


def rating(r) -> dict:
    return {"id": r.id, "userId": r.user_id, "albumId": r.target_id, "score": r.score,
            "date": r.updated_at.date().isoformat()}


def review(r, score: float) -> dict:
    return {"id": r.id, "userId": r.user_id, "albumId": r.album_id, "score": score, "title": r.title,
            "body": r.body, "likes": r.likes_count, "date": r.created_at.date().isoformat(), "hidden": r.is_hidden}


def reply(r) -> dict:
    return {"id": r.id, "reviewId": r.review_id, "userId": r.user_id, "body": r.body, "hidden": r.is_hidden,
            "date": r.created_at.date().isoformat()}


def music_list(entry, items) -> dict:
    return {"id": entry.id, "userId": entry.user_id, "title": entry.title, "description": entry.description,
            "ranked": entry.is_ranked, "public": entry.is_public,
            "items": [{"albumId": i.album_id, "note": i.note} for i in items]}
