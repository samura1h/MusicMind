"""A hundred made-up listeners, 25 for each genre: rock, metal, pop and hip hop.

python -m app.crowd           creates them
python -m app.crowd remove    deletes them with their ratings

Nobody can sign in to these accounts. Their scores vary around the real mean score of the album among MusicBrainz users
(crowd_data.json), and scores of songs also depend on how popular the song is on Deezer.
"""

import asyncio
import json
import random
import secrets
import statistics
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import Session
from app.core.errors import AppError
from app.core.security import hash_password
from app.integrations import deezer
from app.models import Album, Rating, Track, User, new_id
from app.repositories import ratings as ratings_repo
from app.services import analytics, external, tracklist

PER_GENRE = 25
EMAIL = "crowd-{}@example.com"
MINE = User.email.like("crowd-%@example.com")
LABELS = {"rock": "рок", "metal": "метал", "pop": "поп", "hip hop": "хіп-хоп"}
NAMES = [x.split(":") for x in (
    "Андрій:andrii Олена:olena Тарас:taras Ірина:iryna Максим:maksym Юлія:yuliia Богдан:bohdan Катерина:kateryna "
    "Назар:nazar Соломія:solomiia Дмитро:dmytro Анна:anna Остап:ostap Марія:mariia Роман:roman Вікторія:viktoriia "
    "Артем:artem Наталія:nataliia Денис:denys Христина:khrystyna Павло:pavlo Оксана:oksana Юрій:yurii Дарина:daryna "
    "Ілля:illia Софія:sofiia Сергій:serhii Яна:yana Владислав:vladyslav Поліна:polina Микола:mykola Аліна:alina "
    "Євген:yevhen Тетяна:tetiana Олег:oleh Діана:diana Віталій:vitalii Злата:zlata Ігор:ihor Мирослава:myroslava "
    "Степан:stepan Уляна:uliana Кирило:kyrylo Вероніка:veronika Лев:lev Єва:yeva Матвій:matvii Лілія:liliia "
    "Данило:danylo Ольга:olha").split()]


def load() -> list[dict]:
    return json.loads((Path(__file__).parent / "crowd_data.json").read_text(encoding="utf-8"))


def score(mean: float, rng: random.Random) -> float:
    """One opinion: half a star steps, most of them within one star of the mean."""
    return min(5.0, max(0.5, round(rng.gauss(mean, 0.55) * 2) / 2))


def appeal(ranks: list[int]) -> list[float]:
    """Deezer ranks of the songs of one album -> how much above or below the album they are liked."""
    spread = statistics.pstdev(ranks) if ranks else 0
    middle = statistics.fmean(ranks) if ranks else 0
    return [max(-0.7, min(0.7, 0.4 * (r - middle) / spread)) if spread else 0.0 for r in ranks]


async def _album(db: AsyncSession, item: dict) -> tuple[Album, list[tuple[str, float]]]:
    """The album in the catalogue and its songs with their appeal."""
    try:
        found = await tracklist.on_deezer(item["artist"], item["title"])
        songs = await deezer.album_tracks(found["id"]) if found else []
    except AppError:
        found, songs = None, []
    album = await external.add_album(db, artist=item["artist"], title=item["title"], release_date=item["year"],
                                     cover_url=(found or {}).get("cover_xl"), genres=[item["genre"]])
    liked = dict(zip([s["title"].casefold() for s in songs], appeal([s.get("rank", 0) for s in songs]), strict=True))
    tracks: list[Track] = await tracklist.ensure(db, album)
    return album, [(t.id, liked.get(t.title.casefold(), 0.0)) for t in tracks]


async def create(db: AsyncSession, data: list[dict], per_genre: int = PER_GENRE) -> int:
    if await db.scalar(select(func.count()).select_from(User).where(MINE)):
        return 0
    rng = random.Random(2026)
    catalogue = {}
    for item in data:
        album, songs = await _album(db, item)
        catalogue[album.id] = (item, songs)
    locked, now = hash_password(secrets.token_urlsafe(32)), datetime.now(UTC)
    taken = set(await db.scalars(select(User.username)))
    people: list[str] = []
    for genre, label in LABELS.items():
        own = [a for a, (item, _) in catalogue.items() if item["genre"] == genre]
        other = [a for a in catalogue if a not in own]
        for _ in range(per_genre):
            n = len(people)
            name, latin = NAMES[n % len(NAMES)]
            username = next(u for k in range(1000) if (u := f"{latin}_{genre.replace(' ', '')}{k or ''}") not in taken)
            taken.add(username)
            joined = now - timedelta(days=rng.uniform(20, 90))
            user = User(id=new_id(), email=EMAIL.format(n + 1), username=username, password_hash=locked,
                        display_name=f"{name} {rng.choice('БВГДЖЗКЛМНПРСТФХШ')}.",
                        bio=f"Демо-акаунт. Слухає переважно {label}.", created_at=joined)
            db.add(user)
            await db.flush()
            people.append(user.id)
            rated = rng.sample(own, min(len(own), rng.randint(12, 16)))
            rows = []
            for i, album_id in enumerate(rated + rng.sample(other, min(len(other), rng.randint(2, 4)))):
                item, songs = catalogue[album_id]
                when = joined + (now - joined) * rng.random()
                mine = score(item["score"], rng)
                rows.append(("album", album_id, mine, when))
                if i < 4:  # songs of four favourite-genre albums
                    rows += [("track", t, score((mine + item["score"]) / 2 + liked, rng), when)
                             for t, liked in rng.sample(songs, min(len(songs), 8))]
            db.add_all(Rating(user_id=user.id, target_type=kind, target_id=target, score=value, created_at=at,
                              updated_at=at) for kind, target, value, at in rows)
    await db.commit()
    await ratings_repo.refresh_album_stats(db)
    for user_id in people:
        await analytics.recompute_profile(db, user_id)
    return len(people)


async def remove(db: AsyncSession) -> int:
    count = (await db.execute(delete(User).where(MINE))).rowcount
    await db.commit()
    await ratings_repo.refresh_album_stats(db)
    return count


async def main() -> None:
    async with Session() as db:
        if sys.argv[1:] == ["remove"]:
            print("deleted accounts:", await remove(db))
        elif not sys.argv[1:]:
            print("created accounts:", await create(db, load()))
        else:
            print(__doc__)


if __name__ == "__main__":
    asyncio.run(main())
