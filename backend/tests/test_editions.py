"""Editions of one album: recognition, moving the data, new imports and undoing."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app import merge_editions
from app.core.db import Session
from app.models import (
    Album,
    AlbumArtist,
    Artist,
    ImportJob,
    Listen,
    ListItem,
    MusicList,
    Rating,
    Review,
    Role,
    Track,
    User,
)
from app.services import editions, external, imports
from app.services.editions import base_title, choose_main, same_album
from tests.conftest import sign_up

API = "/api/v1"
NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)


@pytest.mark.parametrize(("title", "base"), [
    ("Californication (2014 Remaster)", "Californication"), ("Meteora (Bonus Edition)", "Meteora"),
    ("Ten - Remastered", "Ten"), ("Pearl Jam (2017 Mix)", "Pearl Jam"), ("Gigaton (Tour Edition)", "Gigaton"),
    ("Tiny Music (Super Deluxe Edition) [2021 Remaster]", "Tiny Music"),
    ("Rage Against The Machine - XX (20th Anniversary Special Edition)", "Rage Against The Machine"),
    ("Weezer (Blue Album)", "Weezer (Blue Album)"), ("Stone Temple Pilots (2018)", "Stone Temple Pilots (2018)"),
    ("3 (Remixes)", "3 (Remixes)"), ("Ten (Live)", "Ten (Live)"), ("(Deluxe)", "(Deluxe)"),
    ("Different Class / Deluxe Edition", "Different Class"),
    ("Rust In Peace (2004 Remix / Expanded Edition)", "Rust In Peace"), ("Ten (Remix Edition)", "Ten (Remix Edition)")])
def test_edition_marks(title, base):
    assert base_title(title) == (base, title != base)


def test_what_is_the_same_album():
    def same(a: str, b: str, **kw) -> bool:
        return same_album(Album(title=a, primary_type="album"), Album(title=b, primary_type="album", **kw))

    assert same("Meteora (Deluxe Edition)", "METEORA") and same("Ten", "Ten")
    assert not same("Live", "Live (Remastered)") and not same("Greatest Hits", "Greatest Hits (Deluxe)")
    assert not same("2003.06.10 - Little Rock (Live)", "2003.06.24 - Columbus (Live)")
    assert not same("Toxic - EP", "Toxic") and not same("Ten", "Ten (Deluxe)", secondary_types=["Live"])
    assert not same("Ten", "Ten (Deluxe)", keep_separate=True)
    first, second = (Album(title="Weezer", primary_type="album", release_year=y) for y in (1994, 2001))
    assert not same_album(first, second)
    first.mbid = second.mbid = "x"
    assert same_album(first, second)


def test_main_edition():
    plain, rated, early = Album(id="p", title="A"), Album(id="r", title="A (Deluxe)"), Album(id="e", title="A (Mix)")
    rated.release_year, early.release_year = 2010, 2000
    assert choose_main([rated, plain, early], {"r": 9}, set()) is plain
    assert choose_main([rated, early], {"r": 9}, set()) is rated
    assert choose_main([rated, early], {}, set()) is early


async def catalogue(*titles: str, artist: str = "Band") -> list[str]:
    async with Session() as db:
        db.add(band := Artist(name=artist))
        db.add_all(albums := [Album(title=t) for t in titles])
        await db.flush()
        db.add_all(AlbumArtist(album_id=a.id, artist_id=band.id) for a in albums)
        await db.commit()
        return [a.id for a in albums]


async def rate(db, user: str, target: str, score: float, days_ago: int, kind: str = "album", review: str = "") -> str:
    at = NOW - timedelta(days=days_ago)
    db.add(rating := Rating(user_id=user, target_id=target, target_type=kind, score=score, updated_at=at))
    await db.flush()
    if review:
        db.add(Review(user_id=user, album_id=target, rating_id=rating.id, body=review, created_at=at))
    return rating.id


async def state() -> dict:
    async with Session() as db:
        return {
            "ratings": sorted((await db.execute(select(Rating.user_id, Rating.target_id, Rating.score,
                                                       Rating.updated_at))).tuples()),
            "reviews": sorted((await db.execute(select(Review.user_id, Review.album_id, Review.body,
                                                       Review.rating_id))).tuples()),
            "listens": sorted((await db.execute(select(Listen.track_title, Listen.album_id))).tuples()),
            "lists": sorted((await db.execute(select(ListItem.list_id, ListItem.album_id,
                                                     ListItem.position))).tuples()),
            "tops": sorted((u.id, str(u.top)) for u in await db.scalars(select(User)))}


async def test_merge_moves_everything_and_split_returns_it(client):
    main, deluxe = await catalogue("Ten", "Ten (Deluxe Edition)")
    anna, boris, clara = [await sign_up(client, n) for n in ("anna", "boris", "clara")]
    mod = await sign_up(client, "marta", Role.moderator)
    async with Session() as db:
        db.add_all(songs := [Track(album_id=main, title="Once", position=1),
                             Track(album_id=main, title="Black", position=2),
                             Track(album_id=deluxe, title="Once (Remastered)", position=1),
                             Track(album_id=deluxe, title="Bonus", position=2)])
        await db.flush()
        # anna: the newer rating and the only review are on different editions
        await rate(db, anna["id"], main, 3, 10, review="An old review of the album")
        await rate(db, anna["id"], deluxe, 5, 1)
        # boris: both on the edition, clara: the newer on the main one, two reviews
        await rate(db, boris["id"], deluxe, 4, 5, review="A review of the edition")
        await rate(db, clara["id"], deluxe, 1, 9, review="First thoughts")
        await rate(db, clara["id"], main, 2, 2, review="Second thoughts")
        await rate(db, boris["id"], songs[2].id, 4.5, 3, kind="track")
        await rate(db, boris["id"], songs[3].id, 0.5, 3, kind="track")
        artist = await db.scalar(select(Artist.id))
        db.add(Listen(user_id=anna["id"], artist_id=artist, album_id=deluxe, track_title="Once", played_at=NOW,
                      source="lastfm"))
        db.add_all(lists := [MusicList(user_id=anna["id"], title=t) for t in ("one", "both")])
        await db.flush()
        db.add_all([ListItem(list_id=lists[0].id, album_id=deluxe, position=0),
                    ListItem(list_id=lists[1].id, album_id=main, position=0),
                    ListItem(list_id=lists[1].id, album_id=deluxe, position=1)])
        (await db.get(User, anna["id"])).top = {"albums": [deluxe, main], "songs": []}
        await db.commit()
    before = await state()

    url = f"{API}/admin/albums/{deluxe}"
    assert (await client.post(f"{url}/merge", json={"into": main}, headers=anna["headers"])).status_code == 403
    assert (await client.post(f"{url}/merge", json={"into": main}, headers=mod["headers"])).status_code == 200
    assert (await client.post(f"{url}/merge", json={"into": main}, headers=mod["headers"])).status_code == 409

    data = (await client.get(f"{API}/snapshot", headers=anna["headers"])).json()
    assert [(a["id"], [e["id"] for e in a["editions"]]) for a in data["albums"]] == [(main, [deluxe])]
    assert {r["userId"]: r["score"] for r in data["ratings"]} == {anna["id"]: 5, boris["id"]: 4, clara["id"]: 2}
    # boris rated one of two songs with 4.5: formula (2.8); the bonus song does not count
    assert next(r["value"] for r in data["ratings"] if r["userId"] == boris["id"]) == 4 + 0.5 * 1 / 2 * 0.5
    assert data["listens"] == [{"userId": anna["id"], "albumId": main, "plays": 1}]
    assert [x["items"] for x in data["lists"]] == [[{"albumId": main, "note": None}]] * 2
    assert next(u["top"]["albums"] for u in data["users"] if u["id"] == anna["id"]) == [main]
    details = (await client.get(f"{API}/albums/{deluxe}/details")).json()  # an old link opens the main album
    assert details["id"] == main
    assert {r["body"]: r["score"] for r in details["reviews"]} == {
        "An old review of the album": 5, "A review of the edition": 4, "Second thoughts": 2}
    assert (await client.get(f"{API}/albums/{main}")).json()["stats"]["count"] == 3
    assert len((await client.get(f"{API}/charts")).json()) == 1
    assert len((await client.get(f"{API}/search?q=ten")).json()["results"]) == 1
    # a stale page rates the main album
    body = {"target_type": "album", "target_id": deluxe, "score": 5}
    assert (await client.put(f"{API}/ratings", json=body, headers=mod["headers"])).json()["albumId"] == main
    again = (await client.put(f"{API}/ratings", json=body, headers=mod["headers"])).json()
    await client.delete(f"{API}/ratings/{again['id']}", headers=mod["headers"])

    assert (await client.post(f"{url}/split", headers=mod["headers"])).status_code == 200
    assert await state() == before
    async with Session() as db:  # and the recognition does not join them again
        assert (await editions.attach(db, await db.get(Album, deluxe))).id == deluxe


async def test_new_editions_join_on_import(client):
    me = await sign_up(client, "anna")
    async with Session() as db:
        deluxe = await external.add_album(db, artist="Band", title="Meteora (Deluxe)", cover_url="https://c/1")
        item = {"artist": "Band", "track": "Numb", "played_at": NOW, "source": "lastfm"}
        await external.add_album(db, artist="Band", title="Meteora", cover_url=None)
        plays = [item | {"album": "Meteora (Deluxe)"},
                 item | {"album": "Meteora", "played_at": NOW - timedelta(hours=1)}]
        for _ in range(2):  # the second import changes nothing
            await imports.save_listens(db, ImportJob(user_id=me["id"], provider="lastfm"), plays)
    async with Session() as db:
        albums = {a.title: a for a in await db.scalars(select(Album))}
        main = albums["Meteora"]
        assert len(albums) == 2 and albums["Meteora (Deluxe)"].main_album_id == main.id and deluxe.id != main.id
        assert set(await db.scalars(select(Listen.album_id))) == {main.id}
        assert await db.scalar(select(func.count()).select_from(Listen)) == 2
        again = await external.add_album(db, artist="Band", title="Meteora (Deluxe)", cover_url=None)
        assert again.id == main.id


async def test_two_namesake_albums_are_left_alone():
    ids = await catalogue("Weezer", "Weezer", "Weezer (Deluxe Edition)")
    async with Session() as db:
        for album_id, year in zip(ids, (1994, 2001, 2004), strict=True):
            (await db.get(Album, album_id)).release_year = year
        await db.commit()
        for album_id in ids:
            assert (await editions.attach(db, await db.get(Album, album_id))).id == album_id


async def test_script_shows_first_and_joins_later(client):
    first = await catalogue("Korn", artist="Korn")
    await catalogue("Issues", artist="KoЯn")
    await catalogue("Bleach", "Bleach (Deluxe)", "Live", "Live (Deluxe)", artist="Nirvana")
    await merge_editions.run(apply=False)
    async with Session() as db:
        assert await db.scalar(select(func.count()).select_from(Artist)) == 3
        assert not list(await db.scalars(select(Album.id).where(Album.main_album_id.is_not(None))))
    await merge_editions.run(apply=True)
    data = (await client.get(f"{API}/snapshot")).json()
    assert sorted(a["name"] for a in data["artists"]) == ["Korn", "Nirvana"]
    assert sorted(a["title"] for a in data["albums"]) == ["Bleach", "Issues", "Korn", "Live", "Live (Deluxe)"]
    async with Session() as db:  # the next import does not bring the second spelling back
        await external.add_album(db, artist="KoЯn", title="Untouchables", cover_url=None)
        assert await db.scalar(select(func.count()).select_from(Artist)) == 2
        korn = await db.scalar(select(AlbumArtist.artist_id).where(AlbumArtist.album_id == first[0]))
        assert len(list(await db.scalars(select(AlbumArtist.album_id).where(AlbumArtist.artist_id == korn)))) == 3
