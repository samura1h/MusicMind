"""Listening statistics: how long, what and when. Counts real plays only ("spotify_top" rows are favourites)."""

from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Album, AlbumTag, Artist, ArtistTag, Listen, ListenGap, Track
from app.repositories import catalog as repo
from app.services import math_model as mm

PERIODS = {"day": 1, "week": 7, "month": 30, "year": 365, "all": None}
DEFAULT_MS = 210_000  # 3.5 minutes: used only until any real track length is known
DAILY_UP_TO = 62  # longer ranges are drawn by month


def timezone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError):  # unknown name, path-like name, directory
        raise AppError(422, "bad_timezone", "Невідомий часовий пояс") from None


async def _durations(db: AsyncSession, user_id: str, rows: list) -> tuple[list[int], int]:
    """Length of every play and how many of them had to be estimated by the average length."""
    known = {(artist_id, title.lower()): ms for artist_id, title, ms in await db.execute(
        select(Listen.artist_id, Listen.track_title, Listen.duration_ms)
        .where(Listen.user_id == user_id, Listen.duration_ms.is_not(None),
               Listen.source != "spotify_file"))}  # the export stores the time listened, not the length
    albums = {r.album_id for r in rows if r.album_id}
    in_album = {(album_id, title.lower()): ms for album_id, title, ms in await db.execute(
        select(Track.album_id, Track.title, Track.length_ms)
        .where(Track.album_id.in_(albums), Track.length_ms.is_not(None)))}
    found = [r.duration_ms or known.get((r.artist_id, r.track_title.lower()))
             or in_album.get((r.album_id, r.track_title.lower())) for r in rows]
    average = round(mm.mean(x for x in found if x)) or DEFAULT_MS
    return [x or average for x in found], sum(1 for x in found if not x)


def _timeline(first: date, today: date, by_day: dict[date, list[int]]) -> dict:
    """Every day (or month) of the range, silent ones included."""
    if (today - first).days < DAILY_UP_TO:
        days = [first + timedelta(days=n) for n in range((today - first).days + 1)]
        return {"unit": "day", "points": [
            {"date": d.isoformat(), "plays": len(by_day.get(d, [])), "ms": sum(by_day.get(d, []))} for d in days]}
    months: dict[date, list[int]] = {}
    month = first.replace(day=1)
    while month <= today:
        months[month] = []
        month = (month + timedelta(days=32)).replace(day=1)
    for day, lengths in by_day.items():
        months[day.replace(day=1)] += lengths
    return {"unit": "month", "points": [
        {"date": m.isoformat(), "plays": len(x), "ms": sum(x)} for m, x in months.items()]}


def _top(groups: dict, limit: int = 10) -> list[tuple]:
    """(key, plays, ms), the most played first."""
    ranked = sorted(groups.items(), key=lambda x: (-len(x[1]), -sum(x[1]), str(x[0])))
    return [(key, len(lengths), sum(lengths)) for key, lengths in ranked[:limit]]


async def _genres(db: AsyncSession, rows: list, lengths: list[int]) -> list[dict]:
    """Each play is divided between the genres of its album (or artist) by their weight."""
    album_tags = await repo.tags_of(db, AlbumTag, "album_id", list({r.album_id for r in rows if r.album_id}))
    artist_tags = await repo.tags_of(db, ArtistTag, "artist_id", list({r.artist_id for r in rows}))
    result: Counter = Counter()
    for row, ms in zip(rows, lengths, strict=True):
        tags = album_tags.get(row.album_id) or artist_tags.get(row.artist_id) or []
        total = sum(t["weight"] for t in tags)
        for t in tags:
            result[t["tag"]] += ms * t["weight"] / total if total else 0
    return [{"tag": tag, "ms": round(ms)} for tag, ms in result.most_common(10)]


async def streak(db: AsyncSession, user_id: str, tz_name: str, now: datetime | None = None) -> dict:
    """Days in a row with music, and a calendar of the last year."""
    tz = timezone(tz_name)
    today = (now or datetime.now(UTC)).astimezone(tz).date()
    plays = Counter(at.astimezone(tz).date() for at in await db.scalars(
        select(Listen.played_at).where(Listen.user_id == user_id, Listen.source != "spotify_top")))
    longest = run = 0
    previous = None
    for day in sorted(plays):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        longest, previous = max(longest, run), day
    # today is not over yet, so a streak that reached yesterday is still alive
    current = run if previous and today - previous <= timedelta(days=1) else 0
    first = today - timedelta(days=364)
    return {"current": current, "longest": longest, "today": plays[today] > 0,
            "days": [{"date": (first + timedelta(days=n)).isoformat(), "plays": plays[first + timedelta(days=n)]}
                     for n in range(365)]}


async def _gaps(db: AsyncSession, user_id: str, tz: ZoneInfo, start: date, end: date) -> list[dict]:
    """Days of the period for which Spotify could not return every play."""
    rows = await db.scalars(select(ListenGap).where(ListenGap.user_id == user_id).order_by(ListenGap.started_at))
    days = [(g.started_at.astimezone(tz).date(), g.ended_at.astimezone(tz).date()) for g in rows]
    return [{"from": a.isoformat(), "to": b.isoformat()} for a, b in days if a <= end and b >= start]


async def stats(db: AsyncSession, user_id: str, period: str, tz_name: str, now: datetime | None = None,
                day: date | None = None) -> dict:
    """`day` picks the date for the period "day"; other periods end today."""
    tz = timezone(tz_name)
    today = (now or datetime.now(UTC)).astimezone(tz).date()
    if period == "day" and day:
        today = min(day, today)
    everything = list((await db.execute(
        select(Listen.played_at, Listen.track_title, Listen.artist_id, Listen.album_id, Listen.duration_ms,
               Artist.name.label("artist"), Album.title.label("album"))
        .join(Artist, Artist.id == Listen.artist_id).outerjoin(Album, Album.id == Listen.album_id)
        .where(Listen.user_id == user_id, Listen.source != "spotify_top")
        .order_by(Listen.played_at.desc()))).all())
    since = everything[-1].played_at.astimezone(tz).date() if everything else None
    size = PERIODS[period]
    start = today - timedelta(days=size - 1) if size else since or today
    rows = [r for r in everything if start <= r.played_at.astimezone(tz).date() <= today]
    lengths, estimated = await _durations(db, user_id, rows)

    by_day: dict[date, list[int]] = defaultdict(list)
    hours, weekdays = [0] * 24, [0] * 7
    tracks, artists, albums = defaultdict(list), defaultdict(list), defaultdict(list)
    titles: dict[tuple, object] = {}
    for row, ms in zip(rows, lengths, strict=True):
        local = row.played_at.astimezone(tz)
        by_day[local.date()].append(ms)
        hours[local.hour] += ms
        weekdays[local.weekday()] += ms
        key = (row.artist_id, row.track_title.lower())
        titles.setdefault(key, row)
        tracks[key].append(ms)
        artists[row.artist_id, row.artist].append(ms)
        if row.album_id:
            albums[row.album_id, row.album, row.artist].append(ms)

    total = sum(lengths)
    # The history starts when the service was connected: days before that are unknown, not silent
    first = min(max(start, since), today) if since else start
    return {
        "period": period, "date": today.isoformat(), "since": since.isoformat() if since else None,
        "totalMs": total, "plays": len(rows), "estimated": estimated,
        "gaps": await _gaps(db, user_id, tz, start, today),
        "tracks": len(tracks), "artists": len(artists), "albums": len(albums), "activeDays": len(by_day),
        "avgMsPerDay": round(total / max(1, (today - first).days + 1)),
        "timeline": _timeline(first if (size or 0) > DAILY_UP_TO or not size else start, today, by_day),
        "hours": hours, "weekdays": weekdays,
        "topTracks": [{"title": titles[key].track_title, "artist": titles[key].artist, "artistId": key[0],
                       "albumId": titles[key].album_id, "plays": n, "ms": ms} for key, n, ms in _top(tracks)],
        "topArtists": [{"id": key[0], "name": key[1], "plays": n, "ms": ms} for key, n, ms in _top(artists)],
        "topAlbums": [{"id": key[0], "title": key[1], "artist": key[2], "plays": n, "ms": ms}
                      for key, n, ms in _top(albums)],
        "genres": await _genres(db, rows, lengths),
        "recent": [{"title": r.track_title, "artist": r.artist, "artistId": r.artist_id, "albumId": r.album_id,
                    "playedAt": r.played_at.isoformat()} for r in rows[:200 if period == "day" else 15]],
    }
