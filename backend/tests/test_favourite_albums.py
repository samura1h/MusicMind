"""A rated album is not a favourite one until its heart is pressed."""

from sqlalchemy import select

from app.core.db import Session
from app.models import Album, AlbumArtist
from app.services import editions
from tests.conftest import sign_up

API = "/api/v1"


async def test_only_the_heart_makes_a_favourite(client, album):
    me = await sign_up(client, "anna")

    async def favourites():
        users = (await client.get(f"{API}/snapshot")).json()["users"]  # everybody sees them
        return next(u["favorites"] for u in users if u["username"] == "anna")

    await client.put(f"{API}/ratings", json={"target_id": album, "score": 5}, headers=me["headers"])
    assert await favourites() == []
    url = f"{API}/users/me/albums/{album}"
    assert (await client.put(url)).status_code == 401
    for _ in range(2):
        assert (await client.put(url, headers=me["headers"])).status_code == 204
    assert await favourites() == [album]
    assert (await client.put(f"{API}/users/me/albums/none", headers=me["headers"])).status_code == 404

    async with Session() as db:  # the album becomes an edition of another one
        artist = await db.scalar(select(AlbumArtist.artist_id).where(AlbumArtist.album_id == album))
        db.add(main := Album(title="Souvlaki!"))
        await db.flush()
        db.add(AlbumArtist(album_id=main.id, artist_id=artist))
        await editions.merge(db, await db.get(Album, album), main)
        await db.commit()
    assert await favourites() == [main.id]
    assert (await client.delete(f"{API}/users/me/albums/{main.id}", headers=me["headers"])).status_code == 204
    assert await favourites() == []
