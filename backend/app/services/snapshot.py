"""What every page of the SPA needs. Track lists and texts of reviews are loaded by the pages that show them."""

import json

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import unchanged
from app.core.config import get_settings
from app.integrations import lastfm
from app.models import (
    Album,
    AlbumTag,
    Artist,
    ArtistTag,
    ExternalAccount,
    Follow,
    Listen,
    ListItem,
    MusicList,
    Rating,
    Report,
    Review,
    ReviewReply,
    Role,
    Track,
    User,
)
from app.repositories import catalog as repo
from app.repositories import ratings as ratings_repo
from app.services import serialize, weekly


def is_moderator(user: User | None) -> bool:
    return bool(user and user.role != Role.user and not user.is_blocked)


async def _shared(db: AsyncSession) -> tuple[str, list[dict], dict[str, list[str]]]:
    """The large part that is equal for everybody, already as JSON; public profiles; favourite albums."""
    albums = list(await db.scalars(select(Album).where(Album.main_album_id.is_(None)).order_by(Album.title)))
    artists_by_album = await repo.artists_of(db, [a.id for a in albums])
    album_tags = await repo.tags_of(db, AlbumTag, "album_id")
    artist_tags = await repo.tags_of(db, ArtistTag, "artist_id")
    similar = await repo.similar_of(db)
    editions = await repo.editions_of(db)
    track_counts = dict((await db.execute(select(Track.album_id, func.count()).group_by(Track.album_id))).all())
    ratings = list(await db.scalars(ratings_repo.shown_ratings(Rating)))
    values = await ratings_repo.all_values(db)
    favorites: dict[str, list[str]] = {}
    for r in sorted(ratings, key=lambda r: (-r.score, -r.updated_at.timestamp())):
        if len(favorites.setdefault(r.user_id, [])) < 4:
            favorites[r.user_id].append(r.target_id)
    users = list(await db.scalars(select(User).order_by(User.created_at)))
    listens = await db.execute(select(Listen.user_id, Listen.album_id, func.count())
                               .where(Listen.album_id.is_not(None)).group_by(Listen.user_id, Listen.album_id))

    artists = list(await db.scalars(select(Artist)))
    big = {
        "albums": [serialize.album(a, artists_by_album[a.id], album_tags.get(a.id, []), track_counts.get(a.id, 0),
                                   editions.get(a.id))
                   for a in albums if a.id in artists_by_album],
        "artists": [serialize.artist(a, artist_tags.get(a.id, []), similar.get(a.id, [])) for a in artists],
        "ratings": [serialize.rating(r) | {"value": values.get((r.user_id, r.target_id), r.score)} for r in ratings],
        "listens": [{"userId": u, "albumId": a, "plays": n} for u, a, n in listens],
    }
    return (json.dumps(big, ensure_ascii=False, separators=(",", ":"))[1:-1],
            [serialize.user(u, favorites.get(u.id)) for u in users], favorites)


async def build(db: AsyncSession, me: User | None) -> str:
    """The snapshot as JSON."""
    shared, users, favorites = await unchanged(db, ("snapshot",), lambda: _shared(db))

    reviews_q = (select(Review.id, Review.user_id, Review.album_id, Review.created_at)
                 .join(Album, Album.id == Review.album_id).where(Album.main_album_id.is_(None))
                 .order_by(Review.created_at.desc()))
    if not is_moderator(me):
        reviews_q = reviews_q.where(Review.is_hidden.is_(False))
    reviews = (await db.execute(reviews_q)).all()

    lists_q = select(MusicList).where(or_(MusicList.is_public, MusicList.user_id == (me.id if me else "")))
    lists = list(await db.scalars(lists_q))
    items: dict[str, list] = {}
    for item in await db.scalars(select(ListItem).order_by(ListItem.position)):
        items.setdefault(item.list_id, []).append(item)

    integrations = {"lastfm": {"enabled": lastfm.enabled()}, "spotify": {"enabled": get_settings().spotify_ready}}
    mine, following, reports, track_ratings = None, [], [], []
    on_spotify: set[str] = set()  # shown to signed-in users only
    if me:
        mine = serialize.user(me, favorites.get(me.id)) | {"email": me.email}
        for account in await db.scalars(select(ExternalAccount).where(ExternalAccount.user_id == me.id)):
            integrations[account.provider] |= {
                "connected": True, "username": account.external_username,
                "lastSync": account.last_sync_at.isoformat() if account.last_sync_at else None}
        following = list(await db.scalars(select(Follow.followee_id).where(Follow.follower_id == me.id)))
        track_ratings = [{"id": i, "trackId": t, "albumId": a, "score": score} for i, t, a, score in await db.execute(
            select(Rating.id, Rating.target_id, Track.album_id, Rating.score).join(Track, Track.id == Rating.target_id)
            .where(Rating.user_id == me.id, Rating.target_type == "track"))]
        on_spotify = set(await db.scalars(select(ExternalAccount.user_id)
                                          .where(ExternalAccount.provider == "spotify")))
    if is_moderator(me):
        rows = await db.execute(
            select(Report, Review, ReviewReply, func.coalesce(Album.main_album_id, Album.id))
            .join(Review, Review.id == Report.review_id).join(Album, Album.id == Review.album_id)
            .outerjoin(ReviewReply, ReviewReply.id == Report.reply_id).order_by(Report.created_at.desc()))
        reports = [{"id": r.id, "reviewId": r.review_id, "replyId": r.reply_id, "reporterId": r.reporter_id,
                    "reason": r.reason, "status": r.status, "date": r.created_at.date().isoformat(),
                    "albumId": album_id, "authorId": (reply or review).user_id, "body": (reply or review).body}
                   for r, review, reply, album_id in rows]

    own = {
        "me": mine, "users": [u | {"spotify": u["id"] in on_spotify} for u in users],
        "reviews": [{"id": i, "userId": u, "albumId": a, "date": at.date().isoformat()} for i, u, a, at in reviews],
        "lists": [serialize.music_list(x, items.get(x.id, [])) for x in lists],
        "reports": reports, "following": following, "weekly": await weekly.current(db),
        "trackRatings": track_ratings, "integrations": integrations,
    }
    return f"{json.dumps(own, ensure_ascii=False, separators=(',', ':'))[:-1]},{shared}}}"
