"""Replies, notifications, album of the day, rating history and year summary."""

from datetime import UTC, datetime, timedelta

import respx
from sqlalchemy import select, update

from app.core.db import Session
from app.models import Album, AlbumArtist, AlbumTag, Artist, ArtistTag, Rating, Role, Tag, User
from app.repositories import ratings as ratings_repo
from app.services import daily, releases, rounds
from tests.conftest import sign_up

API = "/api/v1"
NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)


async def rate(client, who, album, score):
    body = {"target_type": "album", "target_id": album, "score": score}
    answer = await client.put(f"{API}/ratings", json=body, headers=who["headers"])
    assert answer.status_code == 200, answer.text


async def test_replies_and_reports(client, album):
    anna, boris, mod = await sign_up(client, "anna"), await sign_up(client, "boris"), await sign_up(
        client, "marta", Role.moderator)
    await rate(client, anna, album, 5)
    review = (await client.post(f"{API}/reviews", json={"album_id": album, "body": "Слухаю щовечора вже місяць"},
                                headers=anna["headers"])).json()
    url = f"{API}/reviews/{review['id']}/replies"
    assert (await client.post(url, json={"body": "Так"})).status_code == 401
    assert (await client.post(url, json={"body": "   "}, headers=boris["headers"])).status_code == 422
    reply = (await client.post(url, json={"body": "Згоден"}, headers=boris["headers"])).json()
    await client.post(url, json={"body": "Дякую"}, headers=anna["headers"])

    assert (await client.get(f"{API}/notifications", headers=anna["headers"])).json() == {"unread": 0, "items": []}

    one = f"{API}/replies/{reply['id']}"
    assert (await client.delete(one, headers=anna["headers"])).status_code == 403
    assert (await client.post(f"{one}/report", json={"reason": "спам"}, headers=anna["headers"])).status_code == 201
    report = (await client.get(f"{API}/snapshot", headers=mod["headers"])).json()["reports"][0]
    assert (report["replyId"], report["body"], report["authorId"]) == (reply["id"], "Згоден", boris["id"])
    hide = f"{API}/admin/replies/{reply['id']}/hide"
    assert (await client.patch(hide, json={"value": True}, headers=anna["headers"])).status_code == 403
    await client.patch(hide, json={"value": True}, headers=mod["headers"])
    assert [r["body"] for r in (await client.get(url)).json()] == ["Дякую"]
    assert (await client.get(f"{API}/albums/{album}/details")).json()["reviews"][0]["replies"] == 1
    assert (await client.get(f"{API}/users/anna/reviews")).json()[0]["body"].startswith("Слухаю")


async def test_ratings_of_friends_are_not_told(client, album):
    anna, boris = await sign_up(client, "anna"), await sign_up(client, "boris")
    await client.post(f"{API}/users/boris/follow", headers=anna["headers"])
    await rate(client, anna, album, 5)
    await rate(client, boris, album, 4)
    news = (await client.get(f"{API}/notifications", headers=anna["headers"])).json()
    assert news == {"unread": 0, "items": []}


async def test_new_follower_is_told_once(client):
    anna, boris = await sign_up(client, "anna"), await sign_up(client, "boris")
    url = f"{API}/users/anna/follow"
    for call in (client.post, client.post, client.delete, client.post):
        assert (await call(url, headers=boris["headers"])).status_code == 204
    news = (await client.get(f"{API}/notifications", headers=anna["headers"])).json()
    assert news["unread"] == 1
    assert [(n["kind"], n["actor"]["username"]) for n in news["items"]] == [("follow", "boris")]
    assert (await client.get(f"{API}/notifications", headers=boris["headers"])).json()["items"] == []


async def test_no_round_until_genres_are_chosen(client, album):
    me, other = await sign_up(client, "anna"), await sign_up(client, "boris")
    async with Session() as db:
        db.add_all([artist := Artist(name="Ride"), item := Album(title="Nowhere")])
        await db.flush()
        tag = await db.scalar(select(Tag).where(Tag.name == "shoegaze"))
        db.add_all([AlbumArtist(album_id=item.id, artist_id=artist.id),
                    AlbumTag(album_id=item.id, tag_id=tag.id, weight=100)])
        await db.commit()
    for who in (me, other):
        await rate(client, who, album, 5)  # advice is possible, but only one of them has chosen genres
    async with Session() as db:
        (await db.get(User, me["id"])).genres = ["indie"]
        await db.commit()
        assert await rounds.announce(db) == 1
    assert (await client.get(f"{API}/notifications", headers=other["headers"])).json()["items"] == []


async def test_rating_history(client, album):
    me = await sign_up(client, "anna")
    await rate(client, me, album, 3)
    await rate(client, me, album, 3.5)  # corrected at once
    async with Session() as db:
        old = datetime(2026, 5, 1, tzinfo=UTC)
        await db.execute(update(Rating).values(updated_at=old))
        await db.commit()
    await rate(client, me, album, 3.5)
    async with Session() as db:
        await db.execute(update(Rating).values(updated_at=old))
        await db.commit()
    await rate(client, me, album, 5)
    url = f"{API}/albums/{album}/details"
    assert (await client.get(url, headers=me["headers"])).json()["history"] == [{"score": 3.5, "date": "2026-05-01"}]
    assert (await client.get(url)).json()["history"] == []


async def test_album_of_the_day(client, album):
    me, mod = await sign_up(client, "anna"), await sign_up(client, "marta", Role.moderator)
    async with Session() as db:
        await ratings_repo.refresh_album_stats(db)
        assert (await daily.current(db, now=NOW)) == {
            "albumId": album, "since": "2026-12-24", "personal": False}
        assert (await daily.current(db, now=NOW + timedelta(hours=1)))["albumId"] == album
        # the only album comes back: a day without an album would look broken
        assert (await daily.current(db, now=NOW + timedelta(days=1)))["since"] == "2026-12-25"
    body = {"album_id": album}
    assert (await client.put(f"{API}/admin/daily", json=body, headers=me["headers"])).status_code == 403
    assert (await client.put(f"{API}/admin/daily", json=body, headers=mod["headers"])).status_code == 200
    assert (await client.get(f"{API}/snapshot")).json()["daily"]["albumId"] == album


async def test_everybody_gets_an_album_of_their_genres(client):
    voters = [await sign_up(client, n) for n in ("voter1", "voter2")]
    people = {n: await sign_up(client, n) for n in ("rocker", "popper", "nobody")}
    async with Session() as db:
        artists, albums = {}, {}
        for genre in ("rock", "pop"):
            db.add(tag := Tag(name=genre))
            artists[genre] = Artist(name=f"{genre} star")
            db.add(artists[genre])
            await db.flush()
            db.add(ArtistTag(artist_id=artists[genre].id, tag_id=tag.id, weight=100))
            for n in range(3):
                item = Album(title=f"{genre} {n}", release_year=2000 + n)
                db.add(item)
                await db.flush()
                db.add_all([AlbumArtist(album_id=item.id, artist_id=artists[genre].id),
                            AlbumTag(album_id=item.id, tag_id=tag.id, weight=100)])
                albums.setdefault(genre, []).append(item.id)
        await db.commit()
    for who in voters:
        for album_id in albums["rock"] + albums["pop"]:
            await rate(client, who, album_id, 4)
    async with Session() as db:
        await ratings_repo.refresh_album_stats(db)

    async def pick(name, genre):
        body = {"artists": [{"id": artists[genre].id}]}
        answer = await client.put(f"{API}/users/me/artists", json=body, headers=people[name]["headers"])
        assert answer.status_code == 200, answer.text

    async def of(name):
        return (await client.get(f"{API}/snapshot", headers=people[name]["headers"])).json()["daily"]

    await pick("rocker", "rock")
    await pick("popper", "pop")
    rock = await of("rocker")
    assert rock["personal"] and rock["albumId"] in albums["rock"]
    assert (await of("popper"))["albumId"] in albums["pop"]
    assert (await of("nobody"))["personal"] is False
    await rate(client, people["rocker"], rock["albumId"], 5)
    assert await of("rocker") == rock  # stays for the whole day

    offered = {rock["albumId"]}
    async with Session() as db:
        for days in (1, 2):
            later = await daily.current(db, people["rocker"]["id"], datetime.now(UTC) + timedelta(days=days))
            assert later["albumId"] in albums["rock"] and later["albumId"] not in offered
            offered.add(later["albumId"])
    await pick("rocker", "pop")
    assert (await of("rocker"))["albumId"] in albums["pop"]


async def test_year_summary(client, album):
    me = await sign_up(client, "anna")
    empty = (await client.get(f"{API}/analytics/me/year?year=2001", headers=me["headers"])).json()
    assert (empty["albums"], empty["artists"], empty["genres"], empty["avgScore"]) == ([], [], [], 0)
    await rate(client, me, album, 4.5)
    s = (await client.get(f"{API}/analytics/me/year", headers=me["headers"])).json()
    assert (s["ratings"], s["avgScore"]) == (1, 4.5)
    assert s["albums"][0]["title"] == "Souvlaki" and s["artists"][0]["name"] == "Slowdive"
    assert s["genres"] == [{"tag": "shoegaze", "share": 1.0}]


@respx.mock
async def test_new_releases_of_favourite_artists(client, album):
    me = await sign_up(client, "anna")
    await rate(client, me, album, 5)
    api = "https://api.deezer.com"
    respx.get(f"{api}/search/artist").respond(json={"data": [{"id": 3, "name": "Slowdive"}]})
    rows = [("Souvlaki", "1993-05-17", "album"), ("Souvlaki (Deluxe)", "2026-12-20", "album"),
            ("New One", "2026-12-20", "album"), ("Old One", "2026-12-20", "album"),
            ("Song", "2026-12-20", "single"), ("Soon", "2027-02-01", "album"),
            ("Unknown", "0000-00-00", "album")]
    respx.get(f"{api}/artist/3/albums").respond(json={"data": [
        {"title": t, "release_date": d, "record_type": kind} for t, d, kind in rows]})
    respx.get("https://itunes.apple.com/search").respond(json={"results": [{"artistName": "Slowdive", "artistId": 9}]})
    old = {"wrapperType": "collection", "collectionName": "Old One (Remastered)", "releaseDate": "1995-02-06T08:00:00Z"}
    respx.get("https://itunes.apple.com/lookup").respond(json={"results": [old]})
    async with Session() as db:
        for _ in range(2):
            await releases.check(db, NOW.date())
        assert set(await db.scalars(select(Album.title))) == {"Souvlaki", "Souvlaki (Deluxe)", "New One", "Old One"}
    news = (await client.get(f"{API}/notifications", headers=me["headers"])).json()
    assert news["items"] == []  # the album is in the catalogue, nobody is told


async def test_new_round_of_albums_to_rate(client, album):
    anna, _ = await sign_up(client, "anna"), await sign_up(client, "newcomer")  # nothing to offer to the second one
    async with Session() as db:
        artist = await db.scalar(select(AlbumArtist.artist_id).where(AlbumArtist.album_id == album))
        tag = await db.scalar(select(Tag.id))
        db.add(ArtistTag(artist_id=artist, tag_id=tag, weight=100))
        await db.commit()
    body = {"artists": [{"id": artist}]}
    assert (await client.put(f"{API}/users/me/artists", json=body, headers=anna["headers"])).status_code == 200
    async with Session() as db:
        assert await rounds.announce(db) == 1
    news = (await client.get(f"{API}/notifications", headers=anna["headers"])).json()
    assert news["unread"] == 1 and (news["items"][0]["kind"], news["items"][0]["actor"]) == ("round", None)
    await client.post(f"{API}/notifications/read", headers=anna["headers"])
    async with Session() as db:
        await rounds.announce(db)
    news = (await client.get(f"{API}/notifications", headers=anna["headers"])).json()
    assert (news["unread"], len(news["items"])) == (1, 1)  # the new one replaces the old one
    await rate(client, anna, album, 4)
    async with Session() as db:
        assert await rounds.announce(db) == 0  # everything offered is rated
