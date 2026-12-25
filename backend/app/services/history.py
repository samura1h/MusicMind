"""Plays from the data export of Spotify: the API itself only returns the last 50 tracks."""

from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.names import plain_name
from app.models import Album, AlbumArtist, Artist, Listen, ListenGap, Track, new_id
from app.schemas import HistoryPlay

SOURCE = "spotify_file"
SPOTIFY_BORN = datetime(2006, 1, 1, tzinfo=UTC)
MAIN = func.coalesce(Album.main_album_id, Album.id)  # plays of an edition belong to the main album
SAME_PLAY = timedelta(minutes=10)  # the API and the export may note the start or the end of a track


async def _artist_ids(db: AsyncSession, plays: list[HistoryPlay]) -> dict[str, str]:
    names = {plain_name(p.artist).lower(): plain_name(p.artist)[:300] for p in plays}
    found: dict[str, str] = {}
    for artist_id, name in await db.execute(
            select(Artist.id, func.lower(Artist.name)).where(func.lower(Artist.name).in_(names))):
        found.setdefault(name, artist_id)
    for key, name in names.items():
        if key not in found:
            found[key] = new_id()
            db.add(Artist(id=found[key], name=name))
    await db.flush()
    return found


async def save(db: AsyncSession, user_id: str, plays: list[HistoryPlay]) -> int:
    """Stores plays that are not known yet. Albums are matched with the local catalogue only."""
    latest = datetime.now(UTC) + timedelta(days=1)
    plays = [p for p in plays if SPOTIFY_BORN < p.at < latest]
    if not plays:
        return 0
    artists = await _artist_ids(db, plays)
    ids = set(artists.values())
    albums = {(artist_id, title.lower()): album_id for artist_id, title, album_id in await db.execute(
        select(AlbumArtist.artist_id, Album.title, MAIN).join(Album, Album.id == AlbumArtist.album_id)
        .where(AlbumArtist.artist_id.in_(ids)))}
    # the short export has no album names: take the album from the track lists and from earlier plays
    by_track = {(artist_id, title.lower()): album_id for artist_id, title, album_id in await db.execute(
        select(AlbumArtist.artist_id, Track.title, MAIN).join(Track, Track.album_id == AlbumArtist.album_id)
        .join(Album, Album.id == Track.album_id)
        .where(AlbumArtist.artist_id.in_(ids)))}
    by_track |= {(artist_id, title.lower()): album_id for artist_id, title, album_id in await db.execute(
        select(Listen.artist_id, Listen.track_title, Listen.album_id)
        .where(Listen.user_id == user_id, Listen.album_id.is_not(None), Listen.artist_id.in_(ids)))}

    first, last = min(p.at for p in plays), max(p.at for p in plays)
    known: dict[tuple[str, str], list[tuple[datetime, str]]] = defaultdict(list)
    for artist_id, title, at, source in await db.execute(
            select(Listen.artist_id, Listen.track_title, Listen.played_at, Listen.source)
            .where(Listen.user_id == user_id, Listen.source != "spotify_top",
                   Listen.played_at.between(first - SAME_PLAY, last + SAME_PLAY))):
        known[artist_id, title.lower()].append((at, source))

    def is_known(key: tuple[str, str], at: datetime) -> bool:
        minute = at.replace(second=0, microsecond=0)  # the short export has no seconds
        return any(t.replace(second=0, microsecond=0) == minute if source == SOURCE else abs(t - at) <= SAME_PLAY
                   for t, source in known[key])

    rows: dict[tuple, dict] = {}
    for p in plays:
        title = p.track[:500]
        key = (artists[plain_name(p.artist).lower()], title.lower())
        if not is_known(key, p.at):
            album_id = albums.get((key[0], p.album.lower())) if p.album else None
            rows[p.at, title] = {"id": new_id(), "user_id": user_id, "artist_id": key[0], "track_title": title,
                                 "album_id": album_id or by_track.get(key), "played_at": p.at, "source": SOURCE,
                                 "duration_ms": p.ms}
    values, added = list(rows.values()), 0
    for start in range(0, len(values), 500):
        result = await db.execute(insert(Listen).values(values[start:start + 500]).on_conflict_do_nothing())
        added += result.rowcount
    await db.execute(delete(ListenGap).where(  # the file covers what the API has lost
        ListenGap.user_id == user_id,
        select(Listen.id).where(Listen.user_id == user_id, Listen.source == SOURCE,
                                Listen.played_at.between(ListenGap.started_at, ListenGap.ended_at)).exists()))
    await db.commit()
    return added
