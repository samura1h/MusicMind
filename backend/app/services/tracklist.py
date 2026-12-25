"""Track lists are loaded when an album is opened for rating: most albums are added without them."""

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.names import name_key
from app.integrations import deezer, spotify
from app.models import Album, Track
from app.repositories import catalog as repo
from app.services import discovery, editions, matching

log = logging.getLogger("tracklist")
RELEASE = (" - Single", " - EP")


def clean_title(title: str) -> str:
    """The title other services know: "Ten (Deluxe Edition)" -> "Ten"."""
    for tail in RELEASE:
        title = title.removesuffix(tail)
    return editions.BRACKETS.sub("", title).strip() or title


async def _from_spotify(db: AsyncSession, album: Album, user_id: str) -> list[dict]:
    token = await discovery.user_token(db, user_id) if album.spotify_id else None
    if not token:
        return []
    items: list[dict] = []
    while True:
        page = await spotify.get(token, f"albums/{album.spotify_id}/tracks", limit=50, offset=len(items))
        items += page.get("items", [])
        if not page.get("next") or not page.get("items"):
            break
    return [{"title": t["name"], "position": t["track_number"], "disc_number": t["disc_number"],
             "length_ms": t.get("duration_ms")} for t in items]


async def _from_deezer(db: AsyncSession, album: Album) -> list[dict]:
    artists = (await repo.artists_of(db, [album.id])).get(album.id)
    found = await deezer.find_album(artists[0].name, clean_title(album.title)) if artists else None
    if not found and artists:  # the artist may be written in another alphabet there
        title = clean_title(album.title)
        found = next((a for a in await deezer.search_albums(title)
                      if name_key(a["title"]) == name_key(title) and matching.close(a["artist"]["name"],
                                                                                    artists[0].name)), None)
    if not found:
        return []
    return [{"title": t["title"], "position": t.get("track_position") or n, "disc_number": t.get("disk_number") or 1,
             "length_ms": (t.get("duration") or 0) * 1000 or None}
            for n, t in enumerate(await deezer.album_tracks(found["id"]), start=1)]


async def ensure(db: AsyncSession, album: Album, user_id: str) -> list[Track]:
    """Returns the tracks, loading them from Spotify or Deezer the first time."""
    if saved := (await repo.tracks_of(db, [album.id])).get(album.id):
        return saved
    rows: list[dict] = []
    for load in (_from_spotify(db, album, user_id), _from_deezer(db, album)):
        if rows:
            load.close()
            continue
        try:
            rows = await load
        except AppError as exc:
            log.warning("tracks of %s: %s", album.title, exc.message)
    # two tabs may ask at once: the second one waits here and finds the list already saved
    await db.scalar(select(Album.id).where(Album.id == album.id).with_for_update())
    if not (await repo.tracks_of(db, [album.id])).get(album.id):
        db.add_all(Track(album_id=album.id, **{**r, "title": r["title"][:500]}) for r in rows)
        await db.flush()
        await editions.carry_songs(db, album)
    await db.commit()
    return (await repo.tracks_of(db, [album.id])).get(album.id, [])
