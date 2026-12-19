import re

from app.core.config import get_settings
from app.integrations.base import DAY, request_json

BASE = "https://musicbrainz.org/ws/2"


async def _get(path: str, endpoint: str, **params) -> dict:
    return await request_json(
        "musicbrainz", f"{BASE}/{path}", endpoint=endpoint, params={**params, "fmt": "json"},
        headers={"User-Agent": get_settings().mb_user_agent}, per_second=1, cache_ttl=30 * DAY,
    )


def quote(value: str) -> str:
    """Escapes a value for a quoted Lucene phrase."""
    return '"' + re.sub(r'(["\\])', r"\\\1", value) + '"'


async def search_release_groups(query: str, limit: int = 12) -> list[dict]:
    data = await _get("release-group", "release-group?query", query=query, limit=limit)
    return data.get("release-groups", [])


async def release_group(mbid: str) -> dict:
    return await _get(f"release-group/{mbid}", "release-group", inc="artist-credits+genres+tags")


async def releases_of(mbid: str) -> list[dict]:
    data = await _get("release", "release?release-group", **{"release-group": mbid, "limit": 25,
                                                           "inc": "recordings", "status": "official"})
    return data.get("releases", [])


async def release_links(mbid: str) -> list[dict]:
    """Releases with their external links (Spotify among them)."""
    data = await _get("release", "release?url-rels", **{"release-group": mbid, "limit": 100, "inc": "url-rels"})
    return data.get("releases", [])


async def artist(mbid: str) -> dict:
    return await _get(f"artist/{mbid}", "artist", inc="genres+tags")
