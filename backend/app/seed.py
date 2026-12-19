"""Demo data: `python -m app.seed` (add --enrich to fetch covers and tracks from MusicBrainz).

Album and artist names are real; ratings, reviews, listeners and listening history are made up.
"""

import asyncio
import json
import logging
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import Session
from app.core.security import hash_password
from app.integrations import musicbrainz
from app.models import (
    Album,
    AlbumArtist,
    AlbumTag,
    Artist,
    ArtistTag,
    Follow,
    Listen,
    ListItem,
    MusicList,
    Rating,
    Report,
    Review,
    Role,
    SimilarArtist,
    Track,
    User,
    new_id,
)
from app.repositories import catalog as repo
from app.repositories import ratings as ratings_repo
from app.services import analytics, catalog

log = logging.getLogger("seed")


async def seed() -> None:
    data = json.loads((Path(__file__).parent / "seed_data.json").read_text(encoding="utf-8"))
    async with Session() as db:
        if await db.scalar(select(func.count()).select_from(User)):
            return
        ids: dict[str, str] = {}

        def real(key: str) -> str:
            return ids.setdefault(key, new_id())

        password = hash_password(get_settings().seed_password)
        for i, u in enumerate(data["users"]):
            db.add(User(id=real(u["id"]), email=f"{u['username']}@example.com", username=u["username"],
                        password_hash=password, display_name=u["displayName"], bio=u.get("bio", ""),
                        role=Role(u["role"]), created_at=datetime.fromisoformat(u["joined"]).replace(tzinfo=UTC)
                        + timedelta(seconds=i)))
        for a in data["artists"]:
            db.add(Artist(id=real(a["id"]), name=a["name"], country=a.get("country"), type=a["type"],
                          begin_year=a.get("beginYear"), lastfm_listeners=a["lastfmListeners"]))
        await db.flush()
        for a in data["artists"]:
            await repo.set_tags(db, ArtistTag, "artist_id", real(a["id"]),
                                [(t["tag"], t["weight"]) for t in a["tags"]])
            for s in a["similar"]:
                db.add(SimilarArtist(artist_id=real(a["id"]), similar_id=real(s["artistId"]), match=s["match"]))
        names = {a["id"]: a["name"] for a in data["artists"]}
        for a in data["albums"]:
            album = Album(id=real(a["id"]), title=a["title"], release_year=a["year"],
                          first_release_date=str(a["year"]), lastfm_listeners=a["lastfmListeners"])
            await repo.index_album(db, album, [names[a["artistId"]]])
            db.add(album)
            await db.flush()
            db.add(AlbumArtist(album_id=album.id, artist_id=real(a["artistId"])))
            await repo.set_tags(db, AlbumTag, "album_id", album.id, [(t["tag"], t["weight"]) for t in a["tags"]])
            for t in a["tracks"]:
                await db.execute(Track.__table__.insert().values(
                    id=new_id(), album_id=album.id, title=t["title"], position=t["position"], disc_number=1))
        ratings: dict[tuple[str, str], str] = {}
        for r in data["ratings"]:
            key = (r["userId"], r["albumId"])
            if key in ratings:
                continue
            ratings[key] = new_id()
            when = datetime.fromisoformat(r["date"]).replace(tzinfo=UTC)
            db.add(Rating(id=ratings[key], user_id=real(r["userId"]), target_id=real(r["albumId"]),
                          score=r["score"], created_at=when, updated_at=when))
        await db.flush()
        for r in data["reviews"]:
            key = (r["userId"], r["albumId"])
            if key not in ratings:
                ratings[key] = new_id()
                db.add(Rating(id=ratings[key], user_id=real(r["userId"]), target_id=real(r["albumId"]),
                              score=r["score"]))
                await db.flush()
            db.add(Review(id=real(r["id"]), user_id=real(r["userId"]), album_id=real(r["albumId"]),
                          rating_id=ratings[key], title=r.get("title"), body=r["body"], likes_count=r["likes"],
                          created_at=datetime.fromisoformat(r["date"]).replace(tzinfo=UTC)))
        await db.flush()
        for entry in data["lists"]:
            db.add(MusicList(id=real(entry["id"]), user_id=real(entry["userId"]), title=entry["title"],
                             description=entry.get("description", ""), is_ranked=entry["ranked"]))
            await db.flush()
            for position, item in enumerate(entry["items"]):
                db.add(ListItem(list_id=real(entry["id"]), album_id=real(item["albumId"]), position=position,
                                note=item.get("note")))
        for r in data["reports"]:
            db.add(Report(reporter_id=real(r["reporterId"]), review_id=real(r["reviewId"]), reason=r["reason"],
                          status=r["status"]))
        for follower, followee in [("u-sofia", "u-marta"), ("u-sofia", "u-oleh"), ("u-oleh", "u-sofia")]:
            db.add(Follow(follower_id=real(follower), followee_id=real(followee)))
        albums = {a["id"]: a for a in data["albums"]}
        now = datetime.now(UTC).replace(microsecond=0)
        for n, entry in enumerate(data["listens"]):
            album = albums[entry["albumId"]]
            db.add_all(Listen(user_id=real(entry["userId"]), artist_id=real(album["artistId"]),
                              album_id=real(entry["albumId"]), track_title=album["title"], source="manual",
                              played_at=now - timedelta(hours=7 * i + n)) for i in range(entry["plays"]))
        await db.commit()
        await ratings_repo.refresh_album_stats(db)
        for user in data["users"]:
            await analytics.recompute_profile(db, real(user["id"]))
        log.info("demo data created")


async def enrich() -> None:
    """Attaches MusicBrainz ids, covers and track lists to albums that have none."""
    async with Session() as db:
        albums = list(await db.scalars(select(Album).where(Album.mbid.is_(None))))
        artists = await repo.artists_of(db, [a.id for a in albums])
        targets = [(a.id, a.title, artists[a.id][0].name) for a in albums if a.id in artists]
        for album_id, title, artist in targets:
            try:
                query = f"releasegroup:{musicbrainz.quote(title)} AND artist:{musicbrainz.quote(artist)}"
                found = await musicbrainz.search_release_groups(query, limit=5)
                if not found or await repo.album_by_mbid(db, found[0]["id"]):
                    continue
                album = await db.get(Album, album_id)
                listeners = album.lastfm_listeners
                await catalog.ingest_album(db, found[0]["id"], existing=album)
                if not album.lastfm_listeners:
                    album.lastfm_listeners = listeners
                    await db.commit()
                log.info("enriched %s - %s", artist, title)
            except Exception as exc:
                log.warning("could not enrich %s: %s", title, exc)
                await db.rollback()


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    await seed()
    if "--enrich" in sys.argv:
        await enrich()


if __name__ == "__main__":
    asyncio.run(main())

