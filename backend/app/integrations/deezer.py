"""Related artists and their albums. Public Deezer API, no key."""

from app.core.names import is_collection, is_live
from app.integrations.base import DAY, request_json

BASE = "https://api.deezer.com"


async def _get(path: str, endpoint: str, cache_ttl: int = 7 * DAY, **params) -> list[dict]:
    data = await request_json("deezer", f"{BASE}/{path}", endpoint=endpoint, params=params, per_second=5,
                              cache_ttl=cache_ttl, is_rate_error=lambda d: d.get("error", {}).get("code") == 4)
    return data.get("data", [])


async def search_artists(name: str, limit: int = 10) -> list[dict]:
    return await _get("search/artist", "search/artist", q=name, limit=limit)


async def search_albums_freely(text: str) -> list[dict]:
    """The search by fields knows only a part of the catalogue, this one finds the rest."""
    return await _get("search/album", "search/album", q=text, limit=25)


async def search_albums(title: str) -> list[dict]:
    return await _get("search/album", "search/album", q=f'album:"{title}"', limit=25)


async def artist_albums(artist_id: int, cache_ttl: int = 7 * DAY) -> list[dict]:
    return await _get(f"artist/{artist_id}/albums", "artist/albums", cache_ttl=cache_ttl, limit=100)


def picture(artist: dict) -> str | None:
    """A 500 px photo; Deezer's grey placeholder has no picture id in its address."""
    url = artist.get("picture_big") or ""
    return url if url.startswith("https://") and "/artist//" not in url else None


def image_address(artist_id: int) -> str:
    """Leads to the current photo of the artist."""
    return f"{BASE}/artist/{artist_id}/image?size=big"


async def artist(artist_id: int) -> dict | None:
    data = await request_json("deezer", f"{BASE}/artist/{artist_id}", endpoint="artist", per_second=5,
                              cache_ttl=7 * DAY, is_rate_error=lambda d: d.get("error", {}).get("code") == 4)
    return data if data.get("name") else None


async def related(artist_id: int, limit: int = 8) -> list[dict]:
    return await _get(f"artist/{artist_id}/related", "artist/related", limit=limit)


async def search_albums_by(artist: str, title: str) -> list[dict]:
    return await _get("search/album", "search/album", q=f'artist:"{artist}" album:"{title}"', limit=10)


async def album_tracks(album_id: int) -> list[dict]:
    return await _get(f"album/{album_id}/tracks", "album/tracks", limit=300)


async def studio_albums(artist_id: int, cache_ttl: int = 7 * DAY) -> list[dict]:
    """Full albums only: no singles, EPs, collections or concerts."""
    return [a for a in await artist_albums(artist_id, cache_ttl)
            if a.get("record_type") == "album" and not is_live(a["title"])
            and not is_collection(a["title"])]


async def top_album(artist_id: int) -> dict | None:
    return max(await studio_albums(artist_id), key=lambda a: a.get("fans", 0), default=None)
