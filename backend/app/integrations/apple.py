"""Country charts (Apple Music RSS), search and lookup (iTunes). Public, no key."""

from app.integrations.base import DAY, request_json

__all__ = ["DAY", "album", "chart", "large_art", "request_json", "search", "songs", "artist_albums"]

CHARTS = "https://rss.marketingtools.apple.com/api/v2"


def large_art(url: str) -> str:
    return url.replace("100x100bb", "600x600bb")


async def chart(country: str, kind: str) -> list[dict]:
    data = await request_json("apple", f"{CHARTS}/{country}/music/most-played/50/{kind}.json",
                              endpoint=f"most-played/{kind}", cache_ttl=3600)
    return data.get("feed", {}).get("results", [])


async def album(album_id: str, country: str) -> dict | None:
    data = await request_json("apple", "https://itunes.apple.com/lookup", endpoint="lookup", cache_ttl=7 * DAY,
                              params={"id": album_id, "country": country, "entity": "album"})
    return next((r for r in data.get("results", []) if r.get("collectionName")), None)


async def album_songs(album_id: int, country: str) -> list[dict]:
    data = await request_json("apple", "https://itunes.apple.com/lookup", endpoint="lookup/album-songs",
                              cache_ttl=7 * DAY,
                              params={"id": album_id, "country": country, "entity": "song", "limit": 200})
    return [r for r in data.get("results", []) if r.get("wrapperType") == "track" and r.get("trackName")]


async def songs(ids: list[str], country: str) -> dict[str, dict]:
    data = await request_json("apple", "https://itunes.apple.com/lookup", endpoint="lookup/song", cache_ttl=7 * DAY,
                              params={"id": ",".join(ids), "country": country, "entity": "song"})
    return {str(r["trackId"]): r for r in data.get("results", []) if r.get("trackId") and r.get("trackName")}


async def search(term: str, entity: str, country: str, limit: int, per_second: float | None = None) -> list[dict]:
    data = await request_json("apple", "https://itunes.apple.com/search", endpoint=f"search/{entity}", cache_ttl=DAY,
                              per_second=per_second,
                              params={"term": term, "country": country, "media": "music", "entity": entity,
                                      "limit": limit})
    return data.get("results", [])


async def artist_albums(artist_id: str, country: str, per_second: float | None = None) -> list[dict]:
    data = await request_json("apple", "https://itunes.apple.com/lookup", endpoint="lookup/artist", cache_ttl=DAY,
                              per_second=per_second,
                              params={"id": artist_id, "country": country, "entity": "album", "limit": 200})
    return [r for r in data.get("results", []) if r.get("wrapperType") == "collection"]
