from app.core.config import get_settings
from app.core.errors import AppError
from app.integrations.base import DAY, ProviderError, request_json

BASE = "https://ws.audioscrobbler.com/2.0/"
NO_COVER = "2a96cbd8b46e442fc41c2b86b821562f"


def enabled() -> bool:
    return bool(get_settings().lastfm_api_key)


async def _call(method: str, cache_ttl: int = 7 * DAY, **params) -> dict:
    if not enabled():
        raise AppError(503, "lastfm_disabled", "Last.fm не налаштовано: додайте LASTFM_API_KEY у файл .env")
    data = await request_json(
        "lastfm", BASE, endpoint=method, per_second=5, cache_ttl=cache_ttl,
        params={**params, "method": method, "api_key": get_settings().lastfm_api_key, "format": "json"},
        is_rate_error=lambda d: d.get("error") == 29,
    )
    if "error" in data:
        raise ProviderError("lastfm", data.get("message", "помилка"), 404 if data["error"] == 6 else 0)
    return data


async def album_info(artist: str, album: str) -> dict:
    return (await _call("album.getInfo", artist=artist, album=album, autocorrect=1)).get("album", {})


async def album_top_tags(artist: str, album: str) -> list[dict]:
    data = await _call("album.getTopTags", artist=artist, album=album, autocorrect=1)
    return data.get("toptags", {}).get("tag", [])


async def artist_info(artist: str) -> dict:
    return (await _call("artist.getInfo", artist=artist, autocorrect=1)).get("artist", {})


async def artist_top_tags(artist: str) -> list[dict]:
    data = await _call("artist.getTopTags", artist=artist, autocorrect=1)
    return data.get("toptags", {}).get("tag", [])


async def similar_artists(artist: str) -> list[dict]:
    data = await _call("artist.getSimilar", artist=artist, autocorrect=1, limit=30)
    return data.get("similarartists", {}).get("artist", [])


def cover(album: dict) -> str | None:
    """The largest picture; Last.fm sends the same grey star for every album without one."""
    urls = [i.get("#text") or "" for i in album.get("image", [])]
    return next((u for u in reversed(urls) if u.startswith("https://") and NO_COVER not in u), None)


async def tag_top_albums(tag: str) -> list[dict]:
    data = await _call("tag.getTopAlbums", tag=tag, limit=20)
    return data.get("albums", {}).get("album", [])


async def user_info(username: str) -> dict:
    return (await _call("user.getInfo", cache_ttl=0, user=username)).get("user", {})


async def recent_tracks(username: str, page: int, since: int) -> tuple[list[dict], int]:
    """Returns (scrobbles, total pages). History is never cached."""
    try:
        data = (await _call("user.getRecentTracks", cache_ttl=0, user=username, page=page,
                            limit=200, **{"from": since})).get("recenttracks", {})
    except ProviderError as exc:
        if exc.upstream == 403:
            raise AppError(409, "lastfm_private", "Історію на Last.fm приховано: вимкніть «Hide recent listening "
                                                  "information» у налаштуваннях приватності Last.fm") from exc
        raise
    tracks = data.get("track", [])
    if isinstance(tracks, dict):
        tracks = [tracks]
    return [t for t in tracks if "date" in t], int(data.get("@attr", {}).get("totalPages", 0))
