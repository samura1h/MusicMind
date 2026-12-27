"""Editions of one album: "Meteora (Deluxe Edition)" belongs to "Meteora".

An edition stays in the database and points at the main album. Ratings, reviews, plays and list entries move to the
main album; what moved is written to `merge_log`, so a wrong merge can be undone. When a person rated both editions the
newer rating counts and the older one stays with the hidden edition: nothing is deleted.
"""

import re

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.names import name_key
from app.models import (
    Album,
    AlbumArtist,
    Artist,
    ArtistTag,
    DailyAlbum,
    FavouriteArtist,
    Listen,
    ListItem,
    PersonalDaily,
    Rating,
    RatingHistory,
    Review,
    SimilarArtist,
    User,
)
from app.repositories import catalog as repo
from app.workers import queue

MARK = re.compile(r"\b(deluxe|remaster(ed)?|expanded|anniversary|bonus|edition|reissue|mix|перевидання|ремастер\w*)\b",
                  re.I)
OTHER_MUSIC = re.compile(r"\b(live|unplugged|acoustic|instrumental|demos?|remix(es|ed)?|dj mix|feat)\b", re.I)
BRACKETS = re.compile(r"\s*(\([^()]*\)|\[[^\[\]]*\])")
TAIL = re.compile(r"\s+[-–—/]\s+([^-–—/]+)$")
NEW_MIX = re.compile(r"\b(19|20)\d\d remix\b", re.I)  # "(2004 Remix / Expanded Edition)" is the same album mixed again
ROMAN = re.compile(r"\s+[-–—]\s+[IVXL]+$")  # "Rage Against The Machine - XX (20th Anniversary Special Edition)"
# Concerts, collections, EPs, singles and remixes are never joined automatically
SEPARATE = re.compile(r"\b(live|unplugged|greatest hits|best of|the best|the remixes|remix(es)?|наживо)\b"
                      r"|\bep$|[-–—] single$|^\d{4}[.-]\d{2}[.-]\d{2}", re.I)
SEPARATE_TYPES = {"live", "compilation", "remix", "dj-mix", "demo", "mixtape/street"}


def is_mark(text: str) -> bool:
    return bool(MARK.search(text)) and not OTHER_MUSIC.search(NEW_MIX.sub("", text))


def base_title(title: str) -> tuple[str, bool]:
    """The title without edition marks, and whether there were any."""
    base = title
    for part in BRACKETS.findall(title):
        if is_mark(part):
            base = base.replace(part, "").strip()
    tail = TAIL.search(base)
    if tail and is_mark(tail.group(1)):
        base = base[:tail.start()]
    if base != title and re.search(r"anniversary", title, re.I):
        base = ROMAN.sub("", base)
    base = " ".join(base.split())
    return (base, base != " ".join(title.split())) if base else (title, False)


def title_key(title: str) -> str:
    return name_key(base_title(title)[0])


def may_join(album: Album) -> bool:
    return (album.primary_type == "album" and not album.keep_separate and not SEPARATE.search(album.title.strip())
            and not SEPARATE_TYPES & {t.lower() for t in album.secondary_types or []})


def same_album(a: Album, b: Album) -> bool:
    """For two albums of one artist. An equal MusicBrainz release group is stronger than the titles."""
    if a.mbid and a.mbid == b.mbid:
        return True
    if not may_join(a) or not may_join(b) or title_key(a.title) != title_key(b.title):
        return False
    if base_title(a.title)[1] or base_title(b.title)[1]:
        return True
    # equal titles without any mark may be different albums, like the two "Weezer"
    if a.mbid and b.mbid:
        return False
    return not a.release_year or not b.release_year or abs(a.release_year - b.release_year) <= 1


def choose_main(albums: list[Album], ratings: dict[str, int], mains: set[str]) -> Album:
    """No mark in the title, then already the main one, then more ratings, then the earliest year."""
    return min(albums, key=lambda a: (base_title(a.title)[1], a.id not in mains, -ratings.get(a.id, 0),
                                      a.release_year or 9999, a.id))


async def root(db: AsyncSession, album: Album) -> Album:
    return await db.get(Album, album.main_album_id) if album.main_album_id else album


async def attach(db: AsyncSession, album: Album) -> Album:
    """Joins the album with its other editions and returns the main one. The caller commits."""
    if album.main_album_id:
        return await root(db, album)
    if not may_join(album):
        return album
    artist = select(AlbumArtist.artist_id).where(AlbumArtist.album_id == album.id, AlbumArtist.position == 0)
    others = list(await db.scalars(
        select(Album).join(AlbumArtist).where(AlbumArtist.position == 0, AlbumArtist.artist_id.in_(artist),
                                              Album.id != album.id, Album.main_album_id.is_(None))))
    key = title_key(album.title)
    group = [album, *(o for o in others if same_album(album, o) or may_join(o) and title_key(o.title) == key)]
    unmarked = [a for a in group if not base_title(a.title)[1]]
    if len(group) == 1 or any(not same_album(a, b) for a in unmarked for b in unmarked if a is not b):
        return album  # "Weezer (Deluxe)" could belong to any "Weezer": left to a moderator
    ids = [a.id for a in group]
    ratings = dict((await db.execute(select(Rating.target_id, func.count()).group_by(Rating.target_id)
                                     .where(Rating.target_type == "album", Rating.target_id.in_(ids)))).all())
    mains = set(await db.scalars(select(Album.main_album_id).where(Album.main_album_id.in_(ids))))
    main = choose_main(group, ratings, mains)
    for edition in group:
        if edition is not main:
            await merge(db, edition, main)
    return main


async def _retarget(db: AsyncSession, moves: list[list[str]]) -> None:
    """moves: [rating id, from, to]. Two steps, because two ratings may change places."""
    if not moves:
        return
    mine = Rating.id.in_([m[0] for m in moves])
    keep = {"updated_at": Rating.updated_at}  # moving is not rating again
    quiet = {"synchronize_session": False}
    await db.execute(update(Rating).where(mine).values(target_id=Rating.id, **keep), execution_options=quiet)
    await db.execute(update(Rating).where(mine).values(
        target_id=case({m[0]: m[2] for m in moves}, value=Rating.id), **keep), execution_options=quiet)


async def _move_ratings(db: AsyncSession, pairs: dict[str, str]) -> list[list[str]]:
    """Moves ratings from the keys to the values; of two ratings by one person the newer goes to the value."""
    if not pairs:
        return []
    rows = await db.execute(select(Rating.id, Rating.user_id, Rating.target_id, Rating.updated_at)
                            .where(Rating.target_id.in_([*pairs, *pairs.values()])))
    found = {(user, target): (rating, at) for rating, user, target, at in rows}
    moves = []
    for (user, source), (rating, at) in found.items():
        if source not in pairs:
            continue
        target = pairs[source]
        other = found.get((user, target))
        if other is None:
            moves.append([rating, source, target])
        elif at > other[1]:
            moves += [[rating, source, target], [other[0], target, source]]
    await _retarget(db, moves)
    return moves


async def _move_reviews(db: AsyncSession, edition: Album, main: Album) -> list[list[str]]:
    """Returns [review id, album, album after, rating, rating after]. The newer review goes with the newer rating."""
    ratings = {(user, album): rating for rating, user, album in await db.execute(
        select(Rating.id, Rating.user_id, Rating.target_id)
        .where(Rating.target_type == "album", Rating.target_id.in_([edition.id, main.id])))}
    found: dict[str, dict[str, Review]] = {}
    for review in await db.scalars(select(Review).where(
            Review.album_id.in_([edition.id, main.id])).execution_options(populate_existing=True)):
        found.setdefault(review.user_id, {})[review.album_id] = review
    moves = []
    for user, own in found.items():
        shown = max(own.values(), key=lambda r: r.created_at)
        for review in own.values():
            album = main.id if review is shown else edition.id
            rating = ratings.get((user, album))
            if rating and (album, rating) != (review.album_id, review.rating_id):
                moves.append([review.id, review.album_id, album, review.rating_id, rating])
    await _place_reviews(db, [(m[0], m[2], m[4]) for m in moves])
    return moves


async def _place_reviews(db: AsyncSession, places: list[tuple[str, str, str]]) -> None:
    if places:
        await db.execute(update(Review).where(Review.id.in_([p[0] for p in places])).values(
            album_id=case({p[0]: p[1] for p in places}, value=Review.id),
            rating_id=case({p[0]: p[2] for p in places}, value=Review.id)),
            execution_options={"synchronize_session": False})


async def _songs(db: AsyncSession, edition: Album, main: Album) -> dict[str, str]:
    """Tracks of the edition -> the same songs of the main album. Bonus songs have no pair."""
    tracks = await repo.tracks_of(db, [edition.id, main.id])
    ours: dict[str, str] = {}
    for track in tracks.get(main.id, []):
        ours.setdefault(title_key(track.title), track.id)
    pairs = {}
    for track in tracks.get(edition.id, []):
        if target := ours.pop(title_key(track.title), None):
            pairs[track.id] = target
    return pairs


async def carry_songs(db: AsyncSession, main: Album) -> None:
    """The track list of the main album has just been loaded: song ratings of its editions find their place."""
    for edition in list(await db.scalars(select(Album).where(Album.main_album_id == main.id))):
        if moves := await _move_ratings(db, await _songs(db, edition, main)):
            log = edition.merge_log or {}
            edition.merge_log = log | {"ratings": [*log.get("ratings", []), *moves]}


async def merge(db: AsyncSession, edition: Album, main: Album) -> None:
    """Makes `edition` an edition of `main`. The caller commits."""
    if edition.id == main.id or main.main_album_id or edition.main_album_id:
        raise AppError(409, "bad_merge", "Ці альбоми вже об'єднані")
    await db.flush()
    await db.scalars(select(Album.id).where(Album.id.in_([edition.id, main.id])).order_by(Album.id).with_for_update())
    quiet = {"synchronize_session": False}
    log: dict = {"editions": list(await db.scalars(select(Album.id).where(Album.main_album_id == edition.id)))}
    await db.execute(update(Album).where(Album.main_album_id == edition.id).values(main_album_id=main.id))
    log["ratings"] = await _move_ratings(db, {edition.id: main.id})
    log["reviews"] = await _move_reviews(db, edition, main)
    log["ratings"] += await _move_ratings(db, await _songs(db, edition, main))
    for name, model in (("history", RatingHistory), ("listens", Listen)):
        log[name] = list(await db.scalars(update(model).where(model.album_id == edition.id).values(album_id=main.id)
                                          .returning(model.id), execution_options=quiet))
    log["days"] = [d.isoformat() for d in await db.scalars(
        update(DailyAlbum).where(DailyAlbum.album_id == edition.id).values(album_id=main.id)
        .returning(DailyAlbum.day), execution_options=quiet)]
    await db.execute(update(PersonalDaily).where(PersonalDaily.album_id == edition.id).values(album_id=main.id),
                     execution_options=quiet)

    has_main = set(await db.scalars(select(ListItem.list_id).where(ListItem.album_id == main.id)))
    log["lists"] = []
    for item in list(await db.scalars(select(ListItem).where(ListItem.album_id == edition.id))):
        log["lists"].append([item.list_id, item.position, item.note])
        await db.delete(item)
        if item.list_id not in has_main:
            db.add(ListItem(list_id=item.list_id, album_id=main.id, position=item.position, note=item.note))
    log["tops"] = []
    for user in list(await db.scalars(select(User).where(User.top["albums"].contains([edition.id])))):
        log["tops"].append([user.id, user.top["albums"]])
        albums = [main.id if a == edition.id else a for a in user.top["albums"]]
        user.top = user.top | {"albums": list(dict.fromkeys(albums))}

    main.lastfm_listeners = max(main.lastfm_listeners or 0, edition.lastfm_listeners or 0)
    main.deezer_fans = max(main.deezer_fans or 0, edition.deezer_fans or 0)
    main.cover_url = main.cover_url or edition.cover_url
    edition.main_album_id, edition.merge_log, edition.keep_separate = main.id, log, False
    await db.flush()


async def split(db: AsyncSession, edition: Album) -> Album:
    """Undoes `merge` and remembers not to join the album again. Returns the former main album."""
    main = await root(db, edition)
    if main is edition:
        raise AppError(409, "not_merged", "Цей альбом ні з чим не об'єднаний")
    log = edition.merge_log or {}
    quiet = {"synchronize_session": False}
    # a rating deleted or given after the merge wins over the log
    moves = log.get("ratings", [])
    ids = [m[0] for m in moves]
    now = {r.id: r for r in await db.scalars(select(Rating).where(Rating.id.in_(ids))
                                         .execution_options(populate_existing=True))}
    taken = {(u, t) for u, t in await db.execute(select(Rating.user_id, Rating.target_id).where(
        Rating.target_id.in_([m[1] for m in moves]), Rating.id.not_in(ids)))}
    back = [[r, after, before] for r, before, after in moves
            if r in now and now[r].target_id == after and (now[r].user_id, before) not in taken]
    await _retarget(db, back)
    returned = {m[0] for m in back}
    reviews = [m for m in log.get("reviews", []) if m[3] in returned or m[4] in returned]
    alive = set(await db.scalars(select(Rating.id).where(Rating.id.in_([m[3] for m in reviews]))))
    await _place_reviews(db, [(m[0], m[1], m[3]) for m in reviews if m[3] in alive])
    # a review written after the merge goes where its rating went
    await db.execute(update(Review).where(Review.rating_id == Rating.id, Review.album_id == main.id,
                                          Rating.target_id == edition.id).values(album_id=edition.id),
                     execution_options=quiet)
    for name, model in (("history", RatingHistory), ("listens", Listen)):
        await db.execute(update(model).where(model.id.in_(log.get(name, []))).values(album_id=edition.id),
                         execution_options=quiet)
    for list_id, position, note in log.get("lists", []):
        item = await db.get(ListItem, (list_id, main.id))
        if item and (item.position, item.note) == (position, note):
            await db.delete(item)
            await db.flush()
        if item:
            db.add(ListItem(list_id=list_id, album_id=edition.id, position=position, note=note))
    for user_id, before in log.get("tops", []):
        user = await db.get(User, user_id)
        after = list(dict.fromkeys(main.id if a == edition.id else a for a in before))
        if user and (user.top or {}).get("albums") == after:
            user.top = user.top | {"albums": before}
    await db.execute(update(Album).where(Album.id.in_(log.get("editions", [])), Album.main_album_id == main.id)
                     .values(main_album_id=edition.id))
    edition.main_album_id, edition.merge_log, edition.keep_separate = None, None, True
    await db.flush()
    return main


async def listeners(db: AsyncSession, album_ids: list[str]) -> set[str]:
    """People whose taste profile depends on these albums."""
    rated = await db.scalars(select(Rating.user_id).where(Rating.target_id.in_(album_ids)))
    heard = await db.scalars(select(Listen.user_id).where(Listen.album_id.in_(album_ids)))
    return {*rated, *heard}


async def recalculate(db: AsyncSession, album_ids: list[str]) -> None:
    await queue.enqueue("refresh_stats")
    for user_id in await listeners(db, album_ids):
        await queue.enqueue("recompute_profile", user_id)


async def merge_artists(db: AsyncSession, old: Artist, new: Artist) -> None:
    """Moves everything from a second spelling of the same artist ("KoЯn") and removes it. The caller commits."""
    theirs = select(AlbumArtist.album_id).where(AlbumArtist.artist_id == new.id)
    moved = list(await db.scalars(update(AlbumArtist).where(
        AlbumArtist.artist_id == old.id, AlbumArtist.album_id.not_in(theirs)).values(artist_id=new.id)
        .returning(AlbumArtist.album_id), execution_options={"synchronize_session": False}))
    await db.execute(update(Listen).where(Listen.artist_id == old.id).values(artist_id=new.id))
    fans = select(FavouriteArtist.user_id).where(FavouriteArtist.artist_id == new.id)
    await db.execute(update(FavouriteArtist).where(
        FavouriteArtist.artist_id == old.id, FavouriteArtist.user_id.not_in(fans)).values(artist_id=new.id),
        execution_options={"synchronize_session": False})
    known = set(await db.scalars(select(SimilarArtist.similar_id).where(SimilarArtist.artist_id == new.id)))
    for link in list(await db.scalars(select(SimilarArtist).where(SimilarArtist.artist_id == old.id))):
        if link.similar_id not in known | {new.id}:
            await db.merge(SimilarArtist(artist_id=new.id, similar_id=link.similar_id, match=link.match))
            await db.merge(SimilarArtist(artist_id=link.similar_id, similar_id=new.id, match=link.match))
    if not (await repo.tags_of(db, ArtistTag, "artist_id", [new.id])):
        await db.execute(update(ArtistTag).where(ArtistTag.artist_id == old.id).values(artist_id=new.id))
    new.image_url = new.image_url or old.image_url
    await db.flush()
    await db.execute(delete(Artist).where(Artist.id == old.id), execution_options={"synchronize_session": False})
    names = await repo.artists_of(db, moved)
    for album in await db.scalars(select(Album).where(Album.id.in_(moved))):
        await repo.index_album(db, album, [a.name for a in names.get(album.id, [])])
    await db.flush()
