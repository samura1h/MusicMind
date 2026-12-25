"""One request with everything the SPA renders. Suits a coursework-sized catalogue (hundreds of albums)."""

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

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
    ReviewLike,
    Role,
    User,
)
from app.repositories import catalog as repo
from app.repositories import ratings as ratings_repo
from app.services import serialize


def is_moderator(user: User | None) -> bool:
    return bool(user and user.role != Role.user and not user.is_blocked)


async def build(db: AsyncSession, me: User | None) -> dict:
    albums = list(await db.scalars(select(Album).order_by(Album.title)))
    artists_by_album = await repo.artists_of(db, [a.id for a in albums])
    album_tags = await repo.tags_of(db, AlbumTag, "album_id")
    artist_tags = await repo.tags_of(db, ArtistTag, "artist_id")
    similar = await repo.similar_of(db)
    tracks = await repo.tracks_of(db)
    ratings = list(await db.scalars(select(Rating).where(Rating.target_type == "album")))
    values = await ratings_repo.score_values(db)
    scores = {(r.user_id, r.target_id): r.score for r in ratings}
    favorites: dict[str, list[str]] = {}
    for r in sorted(ratings, key=lambda r: (-r.score, -r.updated_at.timestamp())):
        if len(favorites.setdefault(r.user_id, [])) < 4:
            favorites[r.user_id].append(r.target_id)
    users = list(await db.scalars(select(User).order_by(User.created_at)))

    reviews_q = select(Review).order_by(Review.created_at.desc())
    if not is_moderator(me):
        reviews_q = reviews_q.where(Review.is_hidden.is_(False))
    reviews = list(await db.scalars(reviews_q))

    lists_q = select(MusicList).where(or_(MusicList.is_public, MusicList.user_id == (me.id if me else "")))
    lists = list(await db.scalars(lists_q))
    items: dict[str, list] = {}
    for item in await db.scalars(select(ListItem).order_by(ListItem.position)):
        items.setdefault(item.list_id, []).append(item)

    listens = await db.execute(select(Listen.user_id, Listen.album_id, func.count())
                               .where(Listen.album_id.is_not(None)).group_by(Listen.user_id, Listen.album_id))

    integrations = {"lastfm": {"enabled": lastfm.enabled()}, "spotify": {"enabled": get_settings().spotify_ready}}
    mine, following, liked, reports, track_ratings = None, [], [], [], []
    on_spotify: set[str] = set()  # shown to signed-in users only
    if me:
        mine = serialize.user(me, favorites.get(me.id)) | {"email": me.email}
        for account in await db.scalars(select(ExternalAccount).where(ExternalAccount.user_id == me.id)):
            integrations[account.provider] |= {
                "connected": True, "username": account.external_username,
                "lastSync": account.last_sync_at.isoformat() if account.last_sync_at else None}
        following = list(await db.scalars(select(Follow.followee_id).where(Follow.follower_id == me.id)))
        track_ratings = [{"id": r.id, "trackId": r.target_id, "score": r.score} for r in await db.scalars(
            select(Rating).where(Rating.user_id == me.id, Rating.target_type == "track"))]
        on_spotify = set(await db.scalars(select(ExternalAccount.user_id)
                                          .where(ExternalAccount.provider == "spotify")))
        liked = list(await db.scalars(select(ReviewLike.review_id).where(ReviewLike.user_id == me.id)))
    if is_moderator(me):
        rows = await db.scalars(select(Report).order_by(Report.created_at.desc()))
        reports = [{"id": r.id, "reviewId": r.review_id, "reporterId": r.reporter_id, "reason": r.reason,
                    "status": r.status, "date": r.created_at.date().isoformat()} for r in rows]

    artists = list(await db.scalars(select(Artist)))
    return {
        "me": mine,
        "albums": [serialize.album(a, artists_by_album[a.id], album_tags.get(a.id, []), tracks.get(a.id, []))
                   for a in albums if a.id in artists_by_album],
        "artists": [serialize.artist(a, artist_tags.get(a.id, []), similar.get(a.id, [])) for a in artists],
        "users": [serialize.user(u, favorites.get(u.id)) | {"spotify": u.id in on_spotify} for u in users],
        "ratings": [serialize.rating(r) | {"value": values.get((r.user_id, r.target_id), r.score)} for r in ratings],
        "reviews": [serialize.review(r, scores.get((r.user_id, r.album_id), 0)) for r in reviews],
        "lists": [serialize.music_list(x, items.get(x.id, [])) for x in lists],
        "listens": [{"userId": u, "albumId": a, "plays": n} for u, a, n in listens],
        "reports": reports, "following": following, "likedReviews": liked,
        "trackRatings": track_ratings, "integrations": integrations,
    }
