"""Recommendations belong to one person: the loudest user or genre must not decide for the others."""

from sqlalchemy import select, update

from app.core.db import Session
from app.models import Album, AlbumArtist, AlbumTag, Artist, ArtistTag, SimilarArtist, Tag
from app.repositories import catalog as repo
from app.services import discovery
from tests.conftest import sign_up

API = "/api/v1"


async def catalogue(**genres: int) -> dict[str, list[str]]:
    """genre -> album ids; every album has its own artist named like "jazz 0"."""
    async with Session() as db:
        result = {}
        for genre, count in genres.items():
            tag = Tag(name=genre)
            db.add(tag)
            result[genre] = []
            for n in range(count):
                artist, album = Artist(name=f"{genre} {n}"), Album(title=f"{genre} {n}", release_year=2000)
                db.add_all([artist, album])
                await db.flush()
                db.add_all([AlbumArtist(album_id=album.id, artist_id=artist.id),
                            AlbumTag(album_id=album.id, tag_id=tag.id, weight=100),
                            ArtistTag(artist_id=artist.id, tag_id=tag.id, weight=100)])
                result[genre].append(album.id)
        await db.commit()
        return result


async def rate(client, user: dict, scores: dict[str, float]) -> None:
    for album, score in scores.items():
        done = await client.put(f"{API}/ratings", json={"target_id": album, "score": score}, headers=user["headers"])
        assert done.status_code < 300


async def artist_ids() -> dict[str, str]:
    async with Session() as db:
        return {a.name: a.id for a in await db.scalars(select(Artist))}


async def advised(client, user: dict) -> list[dict]:
    return (await client.get(f"{API}/recommendations", headers=user["headers"])).json()["items"]


async def test_each_person_gets_own_list(client):
    albums = await catalogue(metal=6, jazz=6)
    metal, jazz = await sign_up(client, "metalhead"), await sign_up(client, "jazzfan")
    await rate(client, metal, {albums["metal"][0]: 5, albums["metal"][1]: 4.5, albums["jazz"][0]: 1})
    await rate(client, jazz, {albums["jazz"][0]: 5, albums["jazz"][1]: 4.5, albums["metal"][0]: 1})
    assert {x["title"].split()[0] for x in await advised(client, metal)} == {"metal"}
    assert {x["title"].split()[0] for x in await advised(client, jazz)} == {"jazz"}


async def test_ratings_of_a_stranger_change_nothing(client):
    albums = await catalogue(metal=8, jazz=6, pop=1)
    anna, owner, friend = [await sign_up(client, n) for n in ("anna", "owner", "friend")]
    await rate(client, anna, {albums["jazz"][0]: 5, albums["pop"][0]: 1})
    before = [x["title"] for x in await advised(client, anna)]
    assert len(before) == 5
    await rate(client, owner, {a: 5 for a in albums["metal"][:7]} | {albums["jazz"][2]: 1, albums["metal"][7]: 4})
    assert [x["title"] for x in await advised(client, anna)] == before
    await rate(client, friend, {albums["jazz"][0]: 5, albums["jazz"][4]: 5, albums["jazz"][3]: 3, albums["pop"][0]: 1})
    titles = [x["title"] for x in await advised(client, anna)]
    assert titles[0] == "jazz 4" and titles[-1] == "jazz 3"


async def test_music_found_for_others_is_not_advised(client):
    albums = await catalogue(rock=8, pop=1)
    anna, stranger = await sign_up(client, "anna"), await sign_up(client, "stranger")
    await rate(client, anna, {albums["rock"][0]: 5, albums["pop"][0]: 1})
    async with Session() as db:
        await repo.advise(db, anna["id"], albums["rock"][1:4])
        await db.commit()
    before = await advised(client, anna)
    assert {x["albumId"] for x in before} == set(albums["rock"][1:4])
    more = await catalogue(folk=5)  # the search for the stranger brings new albums, genres and listeners
    async with Session() as db:
        rock = await db.scalar(select(Tag.id).where(Tag.name == "rock"))
        db.add_all(AlbumTag(album_id=a, tag_id=rock, weight=100) for a in more["folk"])
        await db.execute(update(Album).where(Album.id.in_(more["folk"])).values(lastfm_listeners=10**6))
        await repo.advise(db, stranger["id"], more["folk"])
        await db.commit()
    await rate(client, stranger, {more["folk"][0]: 0.5})
    assert await advised(client, anna) == before
    shown = (await client.get(f"{API}/snapshot", headers=anna["headers"])).json()
    assert shown["advised"] == sorted(albums["rock"][1:4])


async def test_every_favourite_is_represented(client):
    await catalogue(rock=9, jazz=3)
    ids, me = await artist_ids(), await sign_up(client, "anna")
    picks = {"artists": [{"id": ids[n]} for n in ("rock 0", "rock 1", "rock 2", "jazz 0")]}
    await client.put(f"{API}/users/me/artists", json=picks, headers=me["headers"])
    first = [x["title"].split()[0] for x in (await advised(client, me))[:6]]
    assert "jazz" in first and "rock" in first


async def test_disliked_artist_is_not_advised(client):
    albums = await catalogue(rock=4, pop=1)
    ids, me = await artist_ids(), await sign_up(client, "anna")
    async with Session() as db:
        second = Album(title="second", release_year=2001)
        db.add(second)
        await db.flush()
        tag = await db.scalar(select(Tag.id).where(Tag.name == "rock"))
        db.add_all([AlbumArtist(album_id=second.id, artist_id=ids["rock 1"]),
                    AlbumTag(album_id=second.id, tag_id=tag, weight=100),
                    SimilarArtist(artist_id=ids["rock 0"], similar_id=ids["rock 1"], match=0.9)])
        await db.commit()
    await rate(client, me, {albums["rock"][0]: 5, albums["rock"][1]: 2, albums["pop"][0]: 0.5})
    assert {x["title"] for x in await advised(client, me)} == {"rock 2", "rock 3"}
    async with Session() as db:  # new music is searched near the liked artist only
        assert [a.name for a in await discovery.favourite_artists(db, me["id"])] == ["rock 0"]


async def test_rating_brings_new_music(client, jobs):
    albums, me = await catalogue(rock=1), await sign_up(client, "anna")
    await rate(client, me, {albums["rock"][0]: 5})
    assert ("refresh_recommendations", (me["id"],)) in jobs
