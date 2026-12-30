"""Track lists are loaded when an album is opened for rating: most albums are added without them."""

import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.names import name_key
from app.integrations import apple, deezer
from app.models import Album, Track
from app.repositories import catalog as repo
from app.services import editions, matching

log = logging.getLogger("tracklist")
RELEASE = (" - Single", " - EP")
REMIX = re.compile(r"\b(remix(es|ed)?|instrumental|demos?)\b|^\W*\d{4}\W*$", re.I)
LIVE = re.compile(r"\b(live|unplugged|acoustic)\b", re.I)
COUNTRY = "us"  # the widest iTunes catalogue


def kind_of(title: str) -> str:
    return "single" if title.endswith(" - Single") else "ep" if re.search(r"\bEP$", title) else "album"


def _plain(title: str) -> str:
    for tail in RELEASE:
        title = title.removesuffix(tail)
    return title.strip()


def clean_title(title: str) -> str:
    """The title other services know: "Ten (Deluxe Edition)" -> "Ten". Remixes, concerts and years stay."""
    title = _plain(title)
    for part in editions.BRACKETS.findall(title):
        rest = title.replace(part, "").strip()
        if rest and not REMIX.search(part) and (not LIVE.search(part) or LIVE.search(rest)):
            title = rest
    return title


def pick(albums: list[dict], title: str) -> dict | None:
    """The record with our songs among {"title", "kind", "count"}: the same kind and title, never another title."""
    full, clean = _plain(title), clean_title(title)
    key = editions.title_key(clean)
    same = [a for a in albums if key in (editions.title_key(a["title"]), editions.title_key(clean_title(a["title"])))]
    if not same:
        return None

    def rank(a: dict) -> tuple[bool, int]:
        name = a["title"].casefold()
        return a["kind"] != kind_of(title), 0 if name == full.casefold() else 1 if name == clean.casefold() else 2

    best = min(rank(a) for a in same)
    same = [a for a in same if rank(a) == best]
    # Bonus discs make a record much longer; a copy one or two songs shorter misses some of them
    shortest = min(a["count"] for a in same)
    return max((a for a in same if a["count"] <= shortest + 2), key=lambda a: a["count"])


def _deezer_records(albums: list[dict]) -> list[dict]:
    return [{"id": a["id"], "title": a["title"], "kind": a.get("record_type") or "album",
             "count": a.get("nb_tracks") or 0, "cover_xl": a.get("cover_xl")} for a in albums]


async def on_deezer(artist: str, title: str) -> dict | None:
    clean = clean_title(title)
    found = {a["id"]: a for a in [*await deezer.search_albums_by(artist, clean),
                                  *await deezer.search_albums_freely(f"{artist} {clean}")]}.values()
    performer = await matching.find_artist(artist, [title, clean])  # the best known of the namesakes
    if performer:
        own = [a for a in found if a["artist"].get("id") == performer["id"]]
        # the search may miss the album altogether
        return pick(_deezer_records(own), title) or pick(
            _deezer_records(await deezer.artist_albums(performer["id"])), title)
    return pick(_deezer_records([a for a in found if name_key(a["artist"]["name"]) == name_key(artist)]), title)


async def _from_deezer(artist: str, title: str) -> list[dict]:
    found = await on_deezer(artist, title)
    return [{"title": t["title"], "position": t.get("track_position") or n, "disc_number": t.get("disk_number") or 1,
             "length_ms": (t.get("duration") or 0) * 1000 or None}
            for n, t in enumerate(await deezer.album_tracks(found["id"]), start=1)] if found else []


async def _from_apple(artist: str, title: str) -> list[dict]:
    found = pick([{"id": a["collectionId"], "title": _plain(a["collectionName"]), "kind": kind_of(a["collectionName"]),
                   "count": a.get("trackCount") or 0}
                  for a in await apple.search(f"{artist} {clean_title(title)}", "album", COUNTRY, 25)
                  if a.get("collectionName") and matching.close(a["artistName"], artist)], title)
    return [{"title": t["trackName"], "position": t.get("trackNumber") or n, "disc_number": t.get("discNumber") or 1,
             "length_ms": t.get("trackTimeMillis")}
            for n, t in enumerate(await apple.album_songs(found["id"], COUNTRY), start=1)] if found else []


async def ensure(db: AsyncSession, album: Album) -> list[Track]:
    """Returns the tracks, loading them from Deezer or iTunes the first time."""
    if saved := (await repo.tracks_of(db, [album.id])).get(album.id):
        return saved
    artists = (await repo.artists_of(db, [album.id])).get(album.id)
    rows: list[dict] = []
    for source in (_from_deezer, _from_apple) if artists else ():
        try:
            rows = await source(artists[0].name, album.title)
        except AppError as exc:
            log.warning("tracks of %s: %s", album.title, exc.message)
        if rows:
            break
    # two tabs may ask at once: the second one waits here and finds the list already saved
    await db.scalar(select(Album.id).where(Album.id == album.id).with_for_update())
    if not (await repo.tracks_of(db, [album.id])).get(album.id):
        db.add_all(Track(album_id=album.id, **{**r, "title": r["title"][:500]}) for r in rows)
        await db.flush()
        await editions.carry_songs(db, album)
    await db.commit()
    return (await repo.tracks_of(db, [album.id])).get(album.id, [])
