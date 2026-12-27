"""Events a person wants to know about."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import Album, FavouriteAlbum, Follow, Notification, Rating, Review, ReviewReply, User, new_id
from app.repositories import catalog as repo

LOVED = 4.5  # an album rated this high (or put into the top 5, or marked with a heart) is a favourite
SHOWN = 30
KEEP = timedelta(days=90)


async def add(db: AsyncSession, user_ids, kind: str, album_id: str, actor_id: str | None = None,
              reply_id: str | None = None) -> None:
    rows = [{"id": new_id(), "user_id": u, "kind": kind, "album_id": album_id, "actor_id": actor_id,
             "reply_id": reply_id} for u in user_ids if u != actor_id]
    if rows:
        await db.execute(insert(Notification).values(rows).on_conflict_do_nothing())


async def friend_rated(db: AsyncSession, actor: User, album_id: str) -> None:
    """Tells the followers whose favourite album has just been rated."""
    loves = select(Rating.id).where(Rating.user_id == User.id, Rating.target_type == "album",
                                    Rating.target_id == album_id, Rating.score >= LOVED).exists()
    heart = select(FavouriteAlbum.user_id).where(FavouriteAlbum.user_id == User.id,
                                                 FavouriteAlbum.album_id == album_id).exists()
    users = await db.scalars(select(User.id).join(Follow, Follow.follower_id == User.id).where(
        Follow.followee_id == actor.id, or_(loves, heart, User.top["albums"].contains([album_id]))))
    await add(db, list(users), "rating", album_id, actor.id)


async def replied(db: AsyncSession, review: Review, reply: ReviewReply) -> None:
    await add(db, [review.user_id], "reply", review.album_id, reply.user_id, reply.id)


async def latest(db: AsyncSession, user_id: str) -> dict:
    actor = aliased(User)
    rows = (await db.execute(
        select(Notification, actor, ReviewReply, Rating.score)
        .outerjoin(actor, actor.id == Notification.actor_id)
        .outerjoin(ReviewReply, ReviewReply.id == Notification.reply_id)
        .outerjoin(Rating, (Rating.user_id == Notification.actor_id) & (Rating.target_type == "album")
                   & (Rating.target_id == Notification.album_id))
        .where(Notification.user_id == user_id, Notification.created_at > datetime.now(UTC) - KEEP,
               or_(ReviewReply.id.is_(None), ReviewReply.is_hidden.is_(False)))
        .order_by(Notification.created_at.desc(), Notification.id).limit(SHOWN))).all()
    found = {a.id: a for a in await db.scalars(select(Album).where(
        Album.id.in_([n.album_id for n, *_ in rows if n.album_id])))}
    mains = {a.id: a for a in await repo.main_albums(db, list(found.values()))}
    artists = await repo.artists_of(db, list(mains))
    items = []
    for note, who, reply, score in rows:
        album = mains[found[note.album_id].main_album_id or note.album_id] if note.album_id else None
        items.append({
            "id": note.id, "kind": note.kind, "date": note.created_at.isoformat(), "read": note.read_at is not None,
            "actor": {"username": who.username, "displayName": who.display_name} if who else None,
            "album": {"id": album.id, "title": album.title, "coverUrl": album.cover_url,
                      "artist": artists[album.id][0].name if artists.get(album.id) else ""} if album else None,
            "score": score if note.kind == "rating" else None, "text": reply.body if reply else None})
    unread = await db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user_id, Notification.read_at.is_(None),
        Notification.created_at > datetime.now(UTC) - KEEP))
    return {"unread": unread, "items": items}


async def mark_read(db: AsyncSession, user_id: str) -> None:
    await db.execute(update(Notification).where(Notification.user_id == user_id, Notification.read_at.is_(None))
                     .values(read_at=func.now()))
    await db.commit()
