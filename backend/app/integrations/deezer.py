"""Related artists and their albums. Public Deezer API, no key."""

from app.integrations.base import DAY, request_json

BASE = "https://api.deezer.com"


async def _get(path: str, endpoint: str, **params) -> list[dict]:
    data = await request_json("deezer", f"{BASE}/{path}", endpoint=endpoint, params=params, per_second=5,
                              cache_ttl=7 * DAY, is_rate_error=lambda d: d.get("error", {}).get("code") == 4)
    return data.get("data", [])


async def find_artist(name: str) -> dict | None:
    found = await _get("search/artist", "search/artist", q=name, limit=5)
    return next((a for a in found if a["name"].casefold() == name.casefold()), None)


async def related(artist_id: int) -> list[dict]:
    return await _get(f"artist/{artist_id}/related", "artist/related", limit=8)


async def top_album(artist_id: int) -> dict | None:
    albums = await _get(f"artist/{artist_id}/albums", "artist/albums", limit=50)
    full = [a for a in albums if a.get("record_type") == "album"]
    return max(full, key=lambda a: a.get("fans", 0), default=None)
