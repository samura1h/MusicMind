"""Lazy ingest (algorithm A1): MusicBrainz -> Cover Art Archive -> Last.fm -> DB."""

import logging
import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.integrations import coverart, lastfm, musicbrainz
from app.integrations.base import ProviderError
from app.models import Album, AlbumArtist, AlbumTag, Artist, ArtistTag, Rating, SimilarArtist, Track
from app.repositories import catalog as repo
from app.services import editions

log = logging.getLogger("catalog")
STALE_AFTER = timedelta(days=30)
NOISE_TAGS = {"seen live", "favorites", "favourite", "albums i own", "favorite albums", "vinyl", "love",
              "american", "usa", "estados unidos", "british", "uk", "english", "canadian", "australian",
              "german", "swedish", "ukrainian"}
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def clean_tags(raw: list[dict], limit: int = 6) -> list[tuple[str, int]]:
    """Normalises Last.fm / MusicBrainz tags to (name, weight 0-100) and drops noise."""
    top = max((int(t.get("count") or 0) for t in raw), default=0)
    result: dict[str, int] = {}
    for tag in sorted(raw, key=lambda t: -int(t.get("count") or 0)):
        name = str(tag.get("name", "")).strip().lower()
        if not name or name in NOISE_TAGS or name.isdigit() or re.fullmatch(r"\d0s", name) or len(name) > 80:
            continue
        weight = round(100 * int(tag.get("count") or 0) / top) if top else 50
        if weight > 0:
            result.setdefault(name, weight)
    return list(result.items())[:limit]


def _year(date: str | None) -> int | None:
    return int(date[:4]) if date and date[:4].isdigit() else None


async def _optional(call, default):
    """Last.fm only enriches the data: its failure must not block ingest."""
    try:
        return await call
    except ProviderError as exc:
        log.warning("%s", exc.message)
        return default


async def enrich_artist(db: AsyncSession, artist: Artist, mb_data: dict | None = None,
                        with_similar: bool = True) -> None:
    info = await _optional(lastfm.artist_info(artist.name), {}) if lastfm.enabled() else {}
    stats = info.get("stats", {})
    artist.lastfm_listeners = int(stats.get("listeners") or artist.lastfm_listeners or 0)
    artist.lastfm_playcount = int(stats.get("playcount") or 0)
    tags = []
    if lastfm.enabled():
        tags = await _optional(lastfm.artist_top_tags(artist.name), [])
    if not tags and mb_data:
        tags = mb_data.get("genres") or mb_data.get("tags") or []
    await repo.set_tags(db, ArtistTag, "artist_id", artist.id, clean_tags(tags))
    if with_similar and lastfm.enabled():
        for item in await _optional(lastfm.similar_artists(artist.name), []):
            other = await repo.artist_by_name(db, item["name"])
            if other and other.id != artist.id:  # only artists already in the catalogue
                match = float(item.get("match") or 0)
                await db.merge(SimilarArtist(artist_id=artist.id, similar_id=other.id, match=match))
                await db.merge(SimilarArtist(artist_id=other.id, similar_id=artist.id, match=match))
    artist.fetched_at = datetime.now(UTC)


async def _ensure_artist(db: AsyncSession, credit: dict) -> Artist:
    data = credit["artist"]
    artist = await repo.artist_by_mbid(db, data["id"])
    if artist:
        return artist
    artist = await repo.artist_by_name(db, data["name"])
    if artist and artist.mbid not in (None, data["id"]):
        artist = None  # namesake with another MBID
    full = await musicbrainz.artist(data["id"])
    if artist is None:
        artist = Artist(name=data["name"])
        db.add(artist)
    artist.mbid = data["id"]
    artist.sort_name = full.get("sort-name")
    artist.type = "person" if full.get("type") == "Person" else "group"
    artist.country = full.get("country")
    span = full.get("life-span") or {}
    artist.begin_year, artist.end_year = _year(span.get("begin")), _year(span.get("end"))
    await db.flush()
    await enrich_artist(db, artist, full)
    return artist


def pick_release(releases: list[dict]) -> dict | None:
    """Canonical release: the earliest official one that has a track list."""
    with_tracks = [r for r in releases if any(m.get("tracks") for m in r.get("media", []))]
    return min(with_tracks, key=lambda r: r.get("date") or "9999", default=None)


SPOTIFY_ALBUM = re.compile(r"open\.spotify\.com/album/([A-Za-z0-9]{22})")


async def spotify_album_id(mbid: str) -> str | None:
    """The Spotify id recorded in MusicBrainz, preferring the earliest official release."""
    releases = await musicbrainz.release_links(mbid)
    for release in sorted(releases, key=lambda r: (r.get("status") != "Official", r.get("date") or "9999")):
        for relation in release.get("relations", []):
            if found := SPOTIFY_ALBUM.search((relation.get("url") or {}).get("resource", "")):
                return found.group(1)
    return None


async def ingest_album(db: AsyncSession, mbid: str, existing: Album | None = None) -> Album:
    """Creates or refreshes an album by release group MBID in one transaction."""
    if not UUID_RE.match(mbid):
        raise AppError(422, "bad_mbid", "Некоректний ідентифікатор MusicBrainz")
    album = existing or await repo.album_by_mbid(db, mbid)
    if album and not existing and album.fetched_at and datetime.now(UTC) - album.fetched_at < STALE_AFTER:
        return await editions.root(db, album)
    try:
        group = await musicbrainz.release_group(mbid)
    except ProviderError as exc:
        if exc.upstream == 404:
            raise not_found("Такого альбому в MusicBrainz немає") from exc
        raise
    release = pick_release(await musicbrainz.releases_of(mbid))
    credits = group.get("artist-credit", [])
    if not credits:
        raise not_found("У релізу немає виконавця")

    if album is None:
        album = Album(title=group["title"])
        db.add(album)
    album.mbid = mbid
    album.title = group["title"]
    album.primary_type = (group.get("primary-type") or "album").lower()
    album.secondary_types = group.get("secondary-types") or []
    album.first_release_date = group.get("first-release-date") or None
    album.release_year = _year(album.first_release_date)
    album.cover_url = coverart.front_cover_url(mbid)
    album.spotify_id = await _optional(spotify_album_id(mbid), album.spotify_id)

    names = [c["artist"]["name"] for c in credits]
    info, tags = {}, []
    if lastfm.enabled():
        info = await _optional(lastfm.album_info(names[0], album.title), {})
        tags = await _optional(lastfm.album_top_tags(names[0], album.title), [])
    album.lastfm_listeners = int(info.get("listeners") or album.lastfm_listeners or 0)
    await repo.index_album(db, album, names)
    await db.flush()

    artists = [await _ensure_artist(db, credit) for credit in credits]
    for position, (credit, artist) in enumerate(zip(credits, artists, strict=True)):
        await db.merge(AlbumArtist(album_id=album.id, artist_id=artist.id, position=position,
                                   join_phrase=credit.get("joinphrase", "")))

    tags = clean_tags(tags or group.get("genres") or group.get("tags") or [])
    if not tags:  # no album tags anywhere: fall back to the artist's genres
        inherited = await repo.tags_of(db, ArtistTag, "artist_id", [artists[0].id])
        tags = [(t["tag"], t["weight"]) for t in inherited.get(artists[0].id, [])]
    if tags:
        await db.execute(delete(AlbumTag).where(AlbumTag.album_id == album.id))
        await repo.set_tags(db, AlbumTag, "album_id", album.id, tags)

    if release:
        # ratings point at track ids, so known tracks are updated in place, not created again
        old: dict[str, list[Track]] = {}
        for track in await db.scalars(select(Track).where(Track.album_id == album.id)):
            old.setdefault(track.title.lower(), []).append(track)
        for medium in release.get("media", []):
            for track in medium.get("tracks", []):
                title = track["title"][:500]
                same = old.get(title.lower())
                row = same.pop(0) if same else Track(album_id=album.id, title=title)
                row.mbid = (track.get("recording") or {}).get("id")
                row.position, row.disc_number = track.get("position", 1), medium.get("position", 1)
                row.length_ms = track.get("length") or row.length_ms
                db.add(row)
        rated = set(await db.scalars(select(Rating.target_id).where(Rating.target_type == "track")))
        for track in (t for tracks in old.values() for t in tracks if t.id not in rated):
            await db.delete(track)
    album.fetched_at = datetime.now(UTC)
    album = await editions.attach(db, album)
    await db.commit()
    return album


async def find_or_ingest(db: AsyncSession, artist: str, title: str) -> Album | None:
    """Matches an imported listen (artist + album names) with the catalogue or MusicBrainz."""
    if album := await repo.album_by_names(db, artist, title):
        return await editions.root(db, album)
    query = f"releasegroup:{musicbrainz.quote(title)} AND artist:{musicbrainz.quote(artist)}"
    found = await musicbrainz.search_release_groups(query, limit=5)
    if not found or int(found[0].get("score", 0)) < 85:
        return None
    return await ingest_album(db, found[0]["id"])


async def search(db: AsyncSession, query: str) -> tuple[list[Album], list[dict], str | None]:
    """Local full-text search; MusicBrainz is asked only when we have fewer than 5 hits."""
    local = await repo.search_albums(db, query)
    remote, error = [], None
    if len(local) < 5 and len(query) >= 3:
        try:
            known = set(await db.scalars(select(Album.mbid).where(Album.mbid.is_not(None))))
            titles = {a.title.lower() for a in local}
            for group in await musicbrainz.search_release_groups(query):
                credits = group.get("artist-credit", [])
                if group["id"] in known or not credits or group["title"].lower() in titles:
                    continue
                remote.append({"mbid": group["id"], "title": group["title"],
                               "artist": credits[0]["artist"]["name"],
                               "year": _year(group.get("first-release-date")),
                               "type": (group.get("primary-type") or "").lower(),
                               "coverUrl": coverart.front_cover_url(group["id"], 250)})
        except ProviderError as exc:
            error = exc.message
    return local, remote, error


__all__ = ["clean_tags", "enrich_artist", "find_or_ingest", "ingest_album", "search"]
