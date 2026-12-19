"""Country charts (Apple Music RSS) and album lookup (iTunes). Public, no key."""

from app.integrations.base import DAY, request_json

__all__ = ["DAY", "album", "chart", "large_art", "request_json"]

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
