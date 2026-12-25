"""Related artists and their albums. Public Deezer API, no key."""

from app.integrations.base import DAY, request_json

BASE = "https://api.deezer.com"


async def _get(path: str, endpoint: str, **params) -> list[dict]:
    data = await request_json("deezer", f"{BASE}/{path}", endpoint=endpoint, params=params, per_second=5,
                              cache_ttl=7 * DAY, is_rate_error=lambda d: d.get("error", {}).get("code") == 4)
    return data.get("data", [])


def _key(name: str) -> str:
    """Letters and digits only, so "KoЯn" is "Korn" and any crosses fit "✝✝✝ (Crosses)"."""
    folded = name.casefold().replace("я", "r")
    return "".join(c for c in folded if c.isalnum()) or folded


async def find_artist(name: str) -> dict | None:
    found = await _get("search/artist", "search/artist", q=name, limit=5)
    same = [a for a in found if _key(a["name"]) == _key(name)]
    return max(same, key=lambda a: a.get("nb_fan", 0), default=None)  # namesakes: the best known one


def picture(artist: dict) -> str | None:
    """A 500 px photo; Deezer's grey placeholder has no picture id in its address."""
    url = artist.get("picture_big") or ""
    return url if url.startswith("https://") and "/artist//" not in url else None


async def related(artist_id: int) -> list[dict]:
    return await _get(f"artist/{artist_id}/related", "artist/related", limit=8)


async def find_album(artist: str, title: str) -> dict | None:
    found = await _get("search/album", "search/album", q=f'artist:"{artist}" album:"{title}"', limit=10)
    same = [a for a in found if a["artist"]["name"].casefold() == artist.casefold()]
    exact = [a for a in same if a["title"].casefold() == title.casefold()]
    return next(iter(exact or same), None)


async def album_tracks(album_id: int) -> list[dict]:
    return await _get(f"album/{album_id}/tracks", "album/tracks", limit=300)


async def top_album(artist_id: int) -> dict | None:
    albums = await _get(f"artist/{artist_id}/albums", "artist/albums", limit=50)
    full = [a for a in albums if a.get("record_type") == "album"]
    return max(full, key=lambda a: a.get("fans", 0), default=None)
