"""Test listeners with pictures and believable ratings: python -m app.testers

Safe to run again: existing accounts and ratings are never changed, only missing ones are added.
"""

import asyncio
import logging
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import Session
from app.core.security import hash_password
from app.models import Album, AlbumArtist, Artist, Rating, Track, User
from app.repositories import ratings as ratings_repo
from app.services import analytics

log = logging.getLogger("testers")
BIO = "Тестовий акаунт"
# username: (name, how generous the person is, number of ratings, favourite artists)
PEOPLE: dict[str, tuple[str, float, int, str]] = {
    "anna": ("Анна", 3.7, 24, "Beach House, Slowdive, My Bloody Valentine, Mitski, Bon Iver, Tame Impala, Kate Bush, "
             "Björk, The Cure, Radiohead, Joni Mitchell"),
    "dmytro": ("Дмитро", 3.8, 32, "Korn, Limp Bizkit, Slipknot, Linkin Park, Mudvayne, Static-X, Papa Roach, "
               "Deftones, System Of A Down, Adema, Taproot"),
    "olena": ("Олена", 4.0, 20, "Океан Ельзи, Скрябін, ТНМК, Keane, Muse, Placebo, Fleetwood Mac, No Doubt, Boombox, "
              "Oasis, Evanescence"),
    "taras": ("Тарас", 3.5, 30, "Nirvana, Pearl Jam, Alice in Chains, Soundgarden, Mad Season, Screaming Trees, "
              "Stone Temple Pilots, Temple Of The Dog, Chris Cornell, Jerry Cantrell, Melvins, Silverchair"),
    "yulia": ("Юлія", 3.9, 18, "George Michael, Wham!, The Police, The Smiths, The Cure, Talking Heads, Kate Bush, "
              "Fleetwood Mac, Britney Spears, Dire Straits, No Doubt"),
    "maksym": ("Максим", 3.4, 28, "Metallica, Pantera, Slayer, Anthrax, Gojira, Lamb of God, Trivium, Sylosis, "
               "Sepultura, Avenged Sevenfold, "
               "Killswitch Engage, Drudkh"),
    "iryna": ("Ірина", 3.7, 22, "Portishead, Massive Attack, Burial, Aphex Twin, Boards of Canada, Daft Punk, Björk, "
              "Frank Ocean, Lauryn Hill, Kendrick Lamar, Radiohead"),
    "bohdan": ("Богдан", 3.6, 24, "Queens of the Stone Age, Kyuss, Fu Manchu, Monster Magnet, Wolfmother, "
               "Them Crooked Vultures, The Sword, Eagles of Death Metal, Led Zeppelin, Triggerfinger, Jack White"),
    "katya": ("Катя", 4.1, 26, "Bring Me The Horizon, Bad Omens, Spiritbox, Architects, Asking Alexandria, Underoath, "
              "Atreyu, Loathe, Thornhill, Of Mice & Men, Silverstein, I Prevail, Evanescence"),
    "artem": ("Артем", 3.6, 30, "Breaking Benjamin, Three Days Grace, Seether, Foo Fighters, Audioslave, Staind, "
              "Disturbed, Alter Bridge, Godsmack, Red Hot Chili Peppers, Rage Against The Machine, "
              "Chevelle, Stone Sour"),
}
CLASSICS = {  # albums most listeners agree on
    "ok computer", "dummy", "loveless", "mezzanine", "nevermind", "in utero", "ten", "vs.", "dirt", "superunknown",
    "toxicity", "white pony", "around the fur", "hybrid theory", "meteora", "rumours", "blue", "souvlaki", "discovery",
    "to pimp a butterfly", "blonde", "songs for the deaf", "audioslave", "rage against the machine", "homogenic",
    "master of puppets", "vulgar display of power", "iowa", "korn", "disintegration", "in rainbows", "remain in light",
}


def to_step(value: float) -> float:
    return min(5.0, max(0.5, round(value * 2) / 2))


def album_quality(album: Album) -> float:
    """The part of a score that does not depend on the listener, the same for everybody."""
    if album.title.lower() in CLASSICS:
        return 0.7
    return random.Random(f"quality:{album.title.lower()}").gauss(-0.1, 0.4)


async def add_people(db) -> None:
    password = hash_password(get_settings().seed_password)
    for username, (name, *_) in PEOPLE.items():
        if not await db.scalar(select(User.id).where(User.username == username)):
            db.add(User(email=f"{username}@example.com", username=username, display_name=name, bio=BIO,
                        password_hash=password))
    await db.flush()
    pictured = [*PEOPLE, "sofia", "marta", "oleh", "ihor"]
    for user in await db.scalars(select(User).where(User.username.in_(pictured), User.avatar_url.is_(None),
                                                    User.email.endswith("@example.com"))):
        user.avatar_url = f"/avatars/{user.username}.svg"


async def add_ratings(db, user: User, albums: list[tuple[Album, str]], songs: dict[str, list[Track]]) -> int:
    _, mean, amount, favourites = PEOPLE[user.username]
    loved = {x.strip().lower() for x in favourites.split(",")}
    rng = random.Random(f"ratings:{user.username}")
    mine = [a for a, artist in albums if artist.lower() in loved]
    known = [a for a, artist in albums if artist.lower() not in loved]
    mine = rng.sample(mine, min(len(mine), round(amount * 0.75)))
    # outside the favourite music people mostly know the famous albums
    known.sort(key=lambda a: a.title.lower() not in CLASSICS)
    famous = [a for a in known if a.title.lower() in CLASSICS]
    pool = famous + rng.sample(known[len(famous):], min(6, len(known) - len(famous)))
    others = rng.sample(pool, min(len(pool), amount - len(mine)))
    now = datetime.now(UTC)
    added = 0
    for album, bonus in [(a, 0.35) for a in mine] + [(a, -0.55) for a in others]:
        score = to_step(mean + bonus + album_quality(album) + rng.gauss(0, 0.45))
        when = now - timedelta(days=rng.triangular(0.5, 120, 10))
        db.add(Rating(user_id=user.id, target_type="album", target_id=album.id, score=score,
                      created_at=when, updated_at=when))
        added += 1
        tracks = songs.get(album.id, [])
        if tracks and rng.random() < 0.5:  # some people also rate a few songs
            for track in rng.sample(tracks, min(len(tracks), rng.randint(2, 6))):
                db.add(Rating(user_id=user.id, target_type="track", target_id=track.id,
                              score=to_step(score + rng.gauss(0.1, 0.6)), created_at=when, updated_at=when))
    return added


async def run() -> None:
    async with Session() as db:
        await add_people(db)
        # one edition of every album: "Ten" and "Ten (Deluxe)" would look odd in the same profile
        albums, seen = [], set()
        for album, artist in (await db.execute(
                select(Album, Artist.name).join(AlbumArtist, AlbumArtist.album_id == Album.id)
                .join(Artist, Artist.id == AlbumArtist.artist_id)
                .where(Album.main_album_id.is_(None)).order_by(func.length(Album.title), Album.id))).all():
            key = (artist.lower(), album.title.lower().split(" (")[0].split(" [")[0].split(" - ")[0])
            if key not in seen and artist.lower() != "various artists":
                seen.add(key)
                albums.append((album, artist))
        songs: dict[str, list[Track]] = {}
        for track in await db.scalars(select(Track).order_by(Track.id)):
            songs.setdefault(track.album_id, []).append(track)
        users = list(await db.scalars(select(User).where(User.username.in_(PEOPLE), User.bio == BIO)))
        for user in users:
            if await db.scalar(select(func.count()).select_from(Rating).where(Rating.user_id == user.id)):
                log.info("%s already has ratings, skipped", user.username)
                continue
            log.info("%s: %s albums", user.username, await add_ratings(db, user, albums, songs))
        await db.commit()
        await ratings_repo.refresh_album_stats(db)
        for user in users:
            await analytics.recompute_profile(db, user.id)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    asyncio.run(run())
