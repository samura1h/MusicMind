"""«Хочу послухати» is kept on the server, and nobody else sees it."""

from sqlalchemy import select

from app.core.db import Session
from app.models import Album, AlbumArtist
from app.services import editions
from tests.conftest import sign_up

API = "/api/v1"


async def add_albums(like: str, *titles: str) -> list[str]:
    async with Session() as db:
        artist = await db.scalar(select(AlbumArtist.artist_id).where(AlbumArtist.album_id == like))
        db.add_all(albums := [Album(title=t) for t in titles])
        await db.flush()
        db.add_all(AlbumArtist(album_id=a.id, artist_id=artist) for a in albums)
        await db.commit()
        return [a.id for a in albums]


async def test_wanted_albums_are_private_and_follow_the_account(client, album):
    me, other = await sign_up(client, "anna"), await sign_up(client, "oleh")

    async def snapshot(who=None):
        return (await client.get(f"{API}/snapshot", headers=who["headers"] if who else {})).json()

    url = f"{API}/users/me/wanted"
    assert (await client.put(f"{url}/{album}")).status_code == 401
    assert (await client.put(f"{url}/none", headers=me["headers"])).status_code == 404
    for _ in range(2):
        assert (await client.put(f"{url}/{album}", headers=me["headers"])).status_code == 204
    assert (await snapshot(me))["wanted"] == [album]
    assert (await snapshot(other))["wanted"] == (await snapshot())["wanted"] == []

    # the album becomes an edition of another one
    [main] = await add_albums(album, "Souvlaki!")
    async with Session() as db:
        await editions.merge(db, await db.get(Album, album), await db.get(Album, main))
        await db.commit()
    assert (await snapshot(me))["wanted"] == [main]
    assert (await client.delete(f"{url}/{main}", headers=me["headers"])).status_code == 204
    assert (await snapshot(me))["wanted"] == []


async def test_list_of_the_browser_moves_to_the_server(client, album):
    me = await sign_up(client, "anna")
    first, second = await add_albums(album, "One", "Two")
    await client.put(f"{API}/users/me/wanted/{album}", headers=me["headers"])
    old = {"albums": [first, "removed", second, album]}  # the oldest first
    assert (await client.post(f"{API}/users/me/wanted", json=old)).status_code == 401
    for _ in range(2):  # sent again after a lost answer
        answer = await client.post(f"{API}/users/me/wanted", json=old, headers=me["headers"])
        assert set(answer.json()["albums"]) == {first, second, album}
    order = (await client.get(f"{API}/snapshot", headers=me["headers"])).json()["wanted"]
    assert order.index(second) < order.index(first)
