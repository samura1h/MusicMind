from fastapi import APIRouter, Response
from sqlalchemy import select

from app.core.deps import DB, CurrentUser, OptionalUser, Writer
from app.core.errors import AppError, not_found
from app.integrations import apple
from app.models import Album, Artist, ExternalAccount, Follow, Listen, Rating, Review, User
from app.repositories import catalog as catalog_repo
from app.repositories import ratings as ratings_repo
from app.schemas import ProfilePatch, TopIn
from app.services import notify, serialize, snapshot

router = APIRouter(tags=["users"])


async def _user(db: DB, username: str) -> User:
    user = await db.scalar(select(User).where(User.username == username))
    if user is None:
        raise not_found("Такого користувача немає")
    return user


@router.get("/snapshot")
async def get_snapshot(db: DB, user: OptionalUser):
    """All data the SPA needs for rendering."""
    return Response(await snapshot.build(db, user), media_type="application/json")


@router.patch("/users/me")
async def patch_me(data: ProfilePatch, user: Writer, db: DB):
    if data.username and data.username != user.username:
        if await db.scalar(select(User.id).where(User.username == data.username)):
            raise AppError(409, "username_taken", "Такий нікнейм уже зайнятий")
    for key, value in data.model_dump(exclude_none=True).items():
        setattr(user, key, value)
    await db.commit()
    return serialize.user(user)


@router.put("/users/me/top")
async def put_top(data: TopIn, user: Writer, db: DB):
    """The five albums and songs of the profile card, in the order the user likes them."""
    known = await catalog_repo.main_ids(db, data.albums)
    if len(known) != len(data.albums):
        raise not_found("Альбом не знайдено")
    songs = {s["id"]: s for s in (user.top or {}).get("songs", [])}
    if missing := [i for i in data.songs if i not in songs]:
        for song_id, x in (await apple.songs(missing, data.country)).items():
            songs[song_id] = {"id": song_id, "title": x["trackName"], "artist": x["artistName"],
                              "coverUrl": apple.large_art(x.get("artworkUrl100", "")) or None}
    if any(i not in songs for i in data.songs):
        raise not_found("Пісню не знайдено")
    user.top = {"albums": list(dict.fromkeys(known[a] for a in data.albums)), "songs": [songs[i] for i in data.songs]}
    await db.commit()
    return user.top


@router.get("/users/{username}")
async def profile(username: str, db: DB):
    return serialize.user(await _user(db, username))


@router.post("/users/{username}/follow", status_code=204)
async def follow(username: str, me: Writer, db: DB):
    other = await _user(db, username)
    if other.id == me.id:
        raise AppError(422, "self_follow", "Не можна підписатися на себе")
    await db.merge(Follow(follower_id=me.id, followee_id=other.id))
    await db.commit()


@router.delete("/users/{username}/follow", status_code=204)
async def unfollow(username: str, me: Writer, db: DB):
    row = await db.get(Follow, (me.id, (await _user(db, username)).id))
    if row:
        await db.delete(row)
        await db.commit()


@router.get("/activity/friends")
async def friends_activity(me: CurrentUser, db: DB):
    """The latest Spotify play of every followed user with a connected Spotify, newest first."""
    latest = (select(Listen).join(Follow, Follow.followee_id == Listen.user_id)
              .join(ExternalAccount, (ExternalAccount.user_id == Listen.user_id)
                    & (ExternalAccount.provider == "spotify"))
              # "spotify_top" rows are favourites without a real play time
              .where(Follow.follower_id == me.id, Listen.source == "spotify")
              .distinct(Listen.user_id).order_by(Listen.user_id, Listen.played_at.desc())).subquery()
    rows = await db.execute(
        select(latest.c.user_id, latest.c.track_title, latest.c.played_at, latest.c.album_id, Artist.name,
               Album.title, Album.cover_url)
        .join(Artist, Artist.id == latest.c.artist_id).outerjoin(Album, Album.id == latest.c.album_id)
        .order_by(latest.c.played_at.desc()))
    return [{"userId": user_id, "track": track, "playedAt": played_at.isoformat(), "albumId": album_id,
             "artist": artist, "album": album, "coverUrl": cover}
            for user_id, track, played_at, album_id, artist, album, cover in rows]


@router.get("/feed")
async def feed(me: CurrentUser, db: DB):
    followed = select(Follow.followee_id).where(Follow.follower_id == me.id)
    ratings = await db.scalars(ratings_repo.shown_ratings(Rating).where(Rating.user_id.in_(followed))
                               .order_by(Rating.updated_at.desc()).limit(20))
    reviews = await db.execute(select(Review, Rating.score).join(Rating, Rating.id == Review.rating_id)
                               .join(Album, Album.id == Review.album_id)
                               .where(Album.main_album_id.is_(None), Review.user_id.in_(followed),
                                      Review.is_hidden.is_(False))
                               .order_by(Review.created_at.desc()).limit(20))
    items = [{"kind": "rating", **serialize.rating(r)} for r in ratings]
    items += [{"kind": "review", **serialize.review(r, score)} for r, score in reviews]
    return sorted(items, key=lambda x: x["date"], reverse=True)[:20]


@router.get("/notifications")
async def notifications(me: CurrentUser, db: DB):
    return await notify.latest(db, me.id)


@router.post("/notifications/read", status_code=204)
async def read_notifications(me: CurrentUser, db: DB):
    await notify.mark_read(db, me.id)
