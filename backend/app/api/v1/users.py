from fastapi import APIRouter, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.deps import DB, CurrentUser, OptionalUser, Writer
from app.core.errors import AppError, forbidden, not_found
from app.core.rate_limiter import hit
from app.core.security import verify_password
from app.integrations import apple
from app.models import (
    Album,
    Artist,
    Avatar,
    ExternalAccount,
    FavouriteAlbum,
    FavouriteArtist,
    Follow,
    Listen,
    Rating,
    Review,
    User,
)
from app.repositories import catalog as catalog_repo
from app.repositories import ratings as ratings_repo
from app.schemas import MAX_FAVOURITES, AccountRemoval, ArtistsIn, ProfilePatch, TopIn
from app.services import accounts, avatars, daily, editions, genres, notify, serialize, snapshot
from app.workers import queue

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
    if "birth_date" in data.model_fields_set:
        user.birth_date = data.birth_date
    await db.commit()
    return serialize.user(user)


@router.delete("/users/me", status_code=204)
async def delete_me(data: AccountRemoval, user: CurrentUser, db: DB, response: Response):
    if not await hit(f"delete:{user.id}", 5, 15 * 60):
        raise AppError(429, "too_many_attempts", "Забагато спроб. Спробуйте за 15 хвилин")
    if not verify_password(data.password, user.password_hash):
        raise forbidden("Неправильний пароль")
    await accounts.remove(db, user)
    response.delete_cookie("mm_refresh", path="/api/v1/auth")
    await queue.enqueue("refresh_stats")


@router.put("/users/me/avatar")
async def put_avatar(request: Request, user: Writer, db: DB):
    """The body is the picture itself."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > avatars.MAX_BYTES:
            raise AppError(413, "too_large", "Фото завелике, найбільше 1 МБ")
    await avatars.save(db, user, bytes(data))
    return serialize.user(user)


@router.delete("/users/me/avatar", status_code=204)
async def delete_avatar(user: CurrentUser, db: DB):
    await avatars.remove(db, user)


@router.get("/users/{user_id}/avatar")
async def get_avatar(user_id: str, db: DB):
    saved = await db.get(Avatar, user_id)
    if saved is None:
        raise not_found("Фото немає")
    return Response(saved.image, media_type="image/webp", headers={
        "Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"})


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


@router.put("/users/me/artists")
async def put_artists(data: ArtistsIn, user: Writer, db: DB):
    """Favourite artists: the start of recommendations for people without ratings and listening history."""
    if any(x.genre and x.genre not in genres.GENRES for x in data.artists):
        raise not_found("Такого жанру немає")
    own = {x.id for x in data.artists if x.id}
    if set(await db.scalars(select(Artist.id).where(Artist.id.in_(own)))) != own:
        raise not_found("Виконавця не знайдено")
    ids = list(dict.fromkeys([x.id or await genres.to_catalogue(db, x.deezer, x.genre) for x in data.artists]))
    before = [a.id for a in await catalog_repo.picked_artists(db, user.id)]
    if ids != before:
        await db.execute(delete(FavouriteArtist).where(FavouriteArtist.user_id == user.id))
        db.add_all(FavouriteArtist(user_id=user.id, artist_id=i, position=n) for n, i in enumerate(ids))
        await daily.forget(db, user.id)
        await db.commit()
        if ids:
            await queue.enqueue("refresh_recommendations", user.id)
    return {"artists": ids}


async def _advise_later(user_id: str) -> None:
    # several hearts in a row are answered by one refresh; today's album stays
    await queue.enqueue("refresh_recommendations", user_id, _defer_by=60, _job_id=f"advice:{user_id}")


@router.put("/users/me/artists/{artist_id}", status_code=204)
async def add_artist(artist_id: str, user: Writer, db: DB):
    """The heart on an artist: one more favourite at the end of the list."""
    if await db.get(Artist, artist_id) is None:
        raise not_found("Виконавця не знайдено")
    await db.scalar(select(User.id).where(User.id == user.id).with_for_update())  # quick clicks wait for each other
    mine = {a.id for a in await catalog_repo.picked_artists(db, user.id)}
    if artist_id in mine:
        return
    if len(mine) >= MAX_FAVOURITES:
        raise AppError(409, "too_many", f"Улюблених може бути до {MAX_FAVOURITES}. Приберіть когось і спробуйте ще раз")
    last = await db.scalar(select(func.max(FavouriteArtist.position)).where(FavouriteArtist.user_id == user.id))
    await db.execute(insert(FavouriteArtist).values(
        user_id=user.id, artist_id=artist_id, position=0 if last is None else last + 1).on_conflict_do_nothing())
    await db.commit()
    await _advise_later(user.id)


@router.delete("/users/me/artists/{artist_id}", status_code=204)
async def remove_artist(artist_id: str, user: Writer, db: DB):
    removed = await db.execute(delete(FavouriteArtist).where(
        FavouriteArtist.user_id == user.id, FavouriteArtist.artist_id == artist_id))
    await db.commit()
    if removed.rowcount:
        await _advise_later(user.id)


@router.put("/users/me/albums/{album_id}", status_code=204)
async def love_album(album_id: str, user: Writer, db: DB):
    """The heart on an album."""
    album = await db.get(Album, album_id)
    if album is None:
        raise not_found("Альбом не знайдено")
    main = await editions.root(db, album)
    await db.execute(insert(FavouriteAlbum).values(user_id=user.id, album_id=main.id).on_conflict_do_nothing())
    await db.commit()


@router.delete("/users/me/albums/{album_id}", status_code=204)
async def unlove_album(album_id: str, user: Writer, db: DB):
    same = select(Album.id).where(func.coalesce(Album.main_album_id, Album.id) == album_id)
    await db.execute(delete(FavouriteAlbum).where(
        FavouriteAlbum.user_id == user.id, FavouriteAlbum.album_id.in_(same)))
    await db.commit()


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
    """The latest play of every followed user with a connected Last.fm, newest first."""
    latest = (select(Listen).join(Follow, Follow.followee_id == Listen.user_id)
              .join(ExternalAccount, (ExternalAccount.user_id == Listen.user_id)
                    & (ExternalAccount.provider == Listen.source))
              .where(Follow.follower_id == me.id)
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
