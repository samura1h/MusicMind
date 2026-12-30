"""Artists picked after the registration start the recommendations of a person without any history."""


import pytest
import respx
from sqlalchemy import func, select

from app.core.db import Session
from app.models import Album, AlbumArtist, AlbumTag, Artist, ArtistTag, FavouriteArtist, Rating, SimilarArtist, Tag
from app.services import discovery, editions, genres
from app.services import math_model as mm
from tests.conftest import sign_up

API = "/api/v1"


def pick(*ids: str) -> dict:
    return {"artists": [{"id": i} for i in ids]}


async def catalogue() -> dict[str, str]:
    """Slowdive and Ride share a genre, Mogwai is only similar to Slowdive, ABBA is neither."""
    async with Session() as db:
        shoegaze, pop, post = Tag(name="shoegaze"), Tag(name="pop"), Tag(name="post-rock")
        db.add_all([shoegaze, pop, post])
        ids = {}
        for name, tag in (("Slowdive", shoegaze), ("Ride", shoegaze), ("Mogwai", post), ("ABBA", pop)):
            artist, album = Artist(name=name), Album(title=f"{name} album", release_year=1993)
            db.add_all([artist, album])
            await db.flush()
            db.add_all([AlbumArtist(album_id=album.id, artist_id=artist.id),
                        AlbumTag(album_id=album.id, tag_id=tag.id, weight=100),
                        ArtistTag(artist_id=artist.id, tag_id=tag.id, weight=100)])
            ids[name] = artist.id
        db.add(SimilarArtist(artist_id=ids["Slowdive"], similar_id=ids["Mogwai"], match=0.8))
        await db.commit()
        return ids


async def test_chosen_genres_are_kept(client):
    ids, me = await catalogue(), await sign_up(client, "anna")

    async def save(genres, status=200):
        body = pick(ids["ABBA"]) | ({} if genres is None else {"genres": genres})
        assert (await client.put(f"{API}/users/me/artists", json=body, headers=me["headers"])).status_code == status
        data = (await client.get(f"{API}/snapshot", headers=me["headers"])).json()
        assert all("genres" not in u for u in data["users"])  # nobody else sees them
        return data["me"]["genres"]

    assert await save(["pop", "hiphop", "pop"]) == ["pop", "hiphop"]
    assert await save(None) == ["pop", "hiphop"]
    assert await save(["polka"], 404) == ["pop", "hiphop"]
    assert await save(["rock"]) == ["rock"]  # the same artists, other genres


async def test_choice_gives_recommendations(client, jobs):
    ids, me = await catalogue(), await sign_up(client, "anna")

    async def advised() -> set[str]:
        items = (await client.get(f"{API}/recommendations", headers=me["headers"])).json()["items"]
        return {x["artist"] for x in items}

    assert await advised() == set()
    saved = await client.put(f"{API}/users/me/artists", json=pick(ids["Slowdive"]), headers=me["headers"])
    assert saved.status_code == 200 and jobs == [("refresh_recommendations", (me["id"],))]
    assert await advised() == {"Slowdive", "Ride", "Mogwai"}
    profile = (await client.get(f"{API}/analytics/me/profile", headers=me["headers"])).json()
    assert profile["topTags"] == [["shoegaze", 0.5]]  # the picked artist is on the genre chart
    assert profile["vector"] == {}  # people are compared by ratings only
    await client.put(f"{API}/users/me/artists", json=pick(ids["Slowdive"]), headers=me["headers"])
    assert len(jobs) == 1  # nothing changed
    await client.put(f"{API}/users/me/artists", json={"artists": []}, headers=me["headers"])
    assert await advised() == set()


async def test_choice_is_checked_and_private(client):
    ids, me = await catalogue(), await sign_up(client, "anna")
    url, order = f"{API}/users/me/artists", [ids["Ride"], ids["ABBA"]]
    assert (await client.put(url, json=pick(*order))).status_code == 401
    assert (await client.put(url, json=pick("nobody"), headers=me["headers"])).status_code == 404
    assert (await client.put(url, json=pick(*["x"] * 31), headers=me["headers"])).status_code == 422
    await client.put(url, json=pick(*order, order[0]), headers=me["headers"])
    other = await sign_up(client, "boris")
    mine = (await client.get(f"{API}/snapshot", headers=me["headers"])).json()
    theirs = (await client.get(f"{API}/snapshot", headers=other["headers"])).json()
    assert mine["favouriteArtists"] == order and theirs["favouriteArtists"] == []


async def test_choice_and_ratings_take_turns_and_survive_a_merge(client):
    ids, me = await catalogue(), await sign_up(client, "anna")
    async with Session() as db:
        db.add_all([FavouriteArtist(user_id=me["id"], artist_id=ids[n], position=i)
                    for i, n in enumerate(("Ride", "ABBA"))])
        album = await db.scalar(select(AlbumArtist.album_id).where(AlbumArtist.artist_id == ids["Mogwai"]))
        db.add(Rating(user_id=me["id"], target_id=album, target_type="album", score=5))
        await db.commit()
        assert [a.name for a in await discovery.favourite_artists(db, me["id"])] == ["Ride", "Mogwai", "ABBA"]
        for old, left in (("Ride", {"Slowdive", "ABBA"}), ("ABBA", {"Slowdive"})):  # the second one is already picked
            await editions.merge_artists(db, await db.get(Artist, ids[old]), await db.get(Artist, ids["Slowdive"]))
            await db.commit()
            names = await db.scalars(select(Artist.name).join(FavouriteArtist))
            assert set(names) == left


DEEZER = "https://api.deezer.com"
PHOTO = "https://cdn/artist/1/500.jpg"


def related(router):
    """Monk is close to every representative of jazz, the others to nobody else."""
    router.get(url__regex=rf"{DEEZER}/artist/\d+/related").respond(json={"data": [
        {"id": 7, "name": "Thelonious Monk", "picture_big": PHOTO}, {"id": 1910, "name": "Miles Davis"}]})


@respx.mock
async def test_artists_of_a_genre_do_not_come_from_the_catalogue(client):
    await catalogue()
    related(respx)
    listed = (await client.get(f"{API}/genres")).json()
    assert {"jazz", "rock", "pop"} <= {g["id"] for g in listed}
    found = (await client.get(f"{API}/genres/jazz/artists")).json()
    assert [a["name"] for a in found] == [*genres.GENRES["jazz"].artists.values(), "Thelonious Monk"]
    assert found[-1] == {"deezer": 7, "name": "Thelonious Monk", "imageUrl": PHOTO}
    assert (await client.get(f"{API}/genres/none/artists")).status_code == 404


@respx.mock
async def test_genre_is_shown_when_deezer_is_down(client):
    respx.get(url__startswith=DEEZER).respond(503)
    assert len((await client.get(f"{API}/genres/jazz/artists")).json()) == len(genres.GENRES["jazz"].artists)


@respx.mock
async def test_picked_deezer_artists_join_the_catalogue(client):
    me = await sign_up(client, "anna")
    async with Session() as db:
        db.add(Artist(name="Okean Elzy"))
        await db.commit()
    related(respx)
    respx.get(f"{DEEZER}/artist/55").respond(json={"id": 55, "name": "Found by search", "picture_big": PHOTO})
    respx.get(f"{DEEZER}/artist/56").respond(json={"error": {"code": 800}})
    url = f"{API}/users/me/artists"
    body = {"artists": [{"deezer": 7, "genre": "jazz"}, {"deezer": 796042, "genre": "ukrainian"}, {"deezer": 55}]}
    for _ in range(2):  # the second time nothing is added
        assert (await client.put(url, json=body, headers=me["headers"])).status_code == 200
        async with Session() as db:
            assert set(await db.scalars(select(Artist.name))) == {"Okean Elzy", "Thelonious Monk", "Found by search"}
            picked = await db.scalars(select(Artist.name).join(FavouriteArtist).order_by(FavouriteArtist.position))
            assert list(picked) == ["Thelonious Monk", "Okean Elzy", "Found by search"]
            assert list(await db.scalars(select(Tag.name))) == ["jazz"]
    for bad, status in (({"deezer": 56}, 404), ({"deezer": 7, "genre": "none"}, 404), ({}, 422),
                        ({"id": "x", "deezer": 7}, 422)):
        assert (await client.put(url, json={"artists": [bad]}, headers=me["headers"])).status_code == status

    respx.get(url__startswith=f"{DEEZER}/search/artist").respond(json={"data": [{"id": 7, "name": "Thelonious Monk"}]})
    respx.get(f"{DEEZER}/artist/7/albums").respond(json={"data": [
        {"title": "Single", "record_type": "single", "fans": 9}, {"title": "Monk", "record_type": "album"}]})
    async with Session() as db:
        for _ in range(2):
            await discovery.add_picked_albums(db, me["id"])
        assert await db.scalar(select(func.count()).select_from(Album)) == 1
        assert await db.scalar(select(Artist.name).join(AlbumArtist)) == "Thelonious Monk"


def test_picked_artists_in_2_7():
    vector, weights = mm.with_picked({"rock": 1.0}, {"a": 2.0}, {"a": [("rock", 50)], "b": [("doom", 100)]})
    assert vector == pytest.approx({"rock": 1.5, "doom": 0.5})  # rock is the main genre of "a"
    assert weights == {"a": 7.0, "b": 5.0}


async def test_heart_adds_and_removes_one_artist(client, jobs):
    ids, me = await catalogue(), await sign_up(client, "anna")

    async def mine() -> list[str]:
        return (await client.get(f"{API}/snapshot", headers=me["headers"])).json()["favouriteArtists"]

    def url(name):
        return f"{API}/users/me/artists/{ids[name]}"

    assert (await client.put(url("ABBA"))).status_code == 401
    for name in ("Ride", "ABBA", "Ride"):
        assert (await client.put(url(name), headers=me["headers"])).status_code == 204
    assert await mine() == [ids["Ride"], ids["ABBA"]] and len(jobs) == 2
    assert (await client.delete(url("Ride"), headers=me["headers"])).status_code == 204
    assert (await client.delete(url("Ride"), headers=me["headers"])).status_code == 204
    assert await mine() == [ids["ABBA"]] and len(jobs) == 3
    assert (await client.put(f"{API}/users/me/artists/none", headers=me["headers"])).status_code == 404

    async with Session() as db:
        db.add_all(more := [Artist(name=f"Artist {n}") for n in range(30)])
        await db.commit()
        extra = [a.id for a in more]
    answers = [(await client.put(f"{API}/users/me/artists/{i}", headers=me["headers"])).status_code for i in extra]
    assert answers == [204] * 29 + [409] and len(await mine()) == 30
