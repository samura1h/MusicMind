from datetime import UTC, datetime

from sqlalchemy import select

from app.core.db import Session
from app.core.rate_limiter import acquire_slot, hit
from app.models import Artist, ExternalAccount, Listen, Role, User
from tests.conftest import make_client, sign_up

API = "/api/v1"
TEXT = "Чудовий альбом, слухаю вже вкотре."


async def test_health(client):
    assert (await client.get(f"{API}/health")).json() == {"status": "ok", "database": "ok", "redis": "ok"}


async def test_refresh_rotation_and_logout(client):
    await sign_up(client, "olena")
    old = client.cookies["mm_refresh"]
    assert (await client.post(f"{API}/auth/refresh")).status_code == 200
    async with make_client() as thief:
        thief.cookies.set("mm_refresh", old)
        assert (await thief.post(f"{API}/auth/refresh")).status_code == 401
    assert (await client.post(f"{API}/auth/logout")).status_code == 204
    assert (await client.post(f"{API}/auth/refresh")).status_code == 401


async def test_register_rules_and_login_limit(client):
    await sign_up(client, "olena")
    again = await client.post(f"{API}/auth/register", json={"email": "OLENA@example.com", "password": "password123"})
    assert again.status_code == 409
    short = await client.post(f"{API}/auth/register", json={"email": "a@example.com", "password": "123"})
    assert short.status_code == 422 and short.json()["error"]["code"] == "validation_error"
    body = {"email": "olena@example.com", "password": "wrong-password"}
    codes = [(await client.post(f"{API}/auth/login", json=body)).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


async def test_guest_cannot_rate_and_step_is_checked(client, album):
    body = {"target_id": album, "score": 4}
    assert (await client.put(f"{API}/ratings", json=body)).status_code == 401
    user = await sign_up(client, "olena")
    bad = await client.put(f"{API}/ratings", json=body | {"score": 4.3}, headers=user["headers"])
    assert bad.status_code == 422


async def test_rating_review_like_permissions(client, album, jobs):
    anna, bohdan = await sign_up(client, "anna"), await sign_up(client, "bohdan")
    review = {"album_id": album, "body": TEXT}
    assert (await client.post(f"{API}/reviews", json=review, headers=anna["headers"])).status_code == 409
    first = await client.put(f"{API}/ratings", json={"target_id": album, "score": 4}, headers=anna["headers"])
    second = await client.put(f"{API}/ratings", json={"target_id": album, "score": 4.5}, headers=anna["headers"])
    assert first.json()["id"] == second.json()["id"] and second.json()["score"] == 4.5
    assert [name for name, _ in jobs][:2] == ["refresh_stats", "recompute_profile"]

    created = await client.post(f"{API}/reviews", json=review | {"body": "<script>alert(1)</script> " + TEXT},
                                headers=anna["headers"])
    assert created.status_code == 201
    url = f"{API}/reviews/{created.json()['id']}"
    assert (await client.patch(url, json={"body": TEXT}, headers=bohdan["headers"])).status_code == 403
    assert (await client.delete(url, headers=bohdan["headers"])).status_code == 403
    assert (await client.post(f"{url}/like", headers=bohdan["headers"])).json() == {"liked": True, "likes": 1}
    assert (await client.post(f"{url}/like", headers=bohdan["headers"])).json() == {"liked": False, "likes": 0}
    page = (await client.get(f"{API}/albums/{album}")).json()
    assert page["stats"]["count"] == 1 and page["stats"]["distribution"][8] == 1
    assert len((await client.get(f"{API}/albums/{album}/reviews")).json()) == 1
    assert (await client.get(f"{API}/charts?genre=shoegaze&period=month")).json()[0]["count"] == 1
    rating_url = f"{API}/ratings/{first.json()['id']}"
    assert (await client.delete(rating_url, headers=bohdan["headers"])).status_code == 403
    assert (await client.delete(rating_url, headers=anna["headers"])).status_code == 204
    assert (await client.get(f"{API}/albums/{album}/reviews")).json() == []


async def test_moderation_and_blocking(client, album):
    anna = await sign_up(client, "anna")
    mod = await sign_up(client, "moder", Role.moderator)
    await client.put(f"{API}/ratings", json={"target_id": album, "score": 1}, headers=anna["headers"])
    review = (await client.post(f"{API}/reviews", json={"album_id": album, "body": TEXT},
                                headers=anna["headers"])).json()
    await client.post(f"{API}/reviews/{review['id']}/report", json={"reason": "спам"}, headers=mod["headers"])
    assert (await client.get(f"{API}/admin/reports", headers=anna["headers"])).status_code == 403
    report = (await client.get(f"{API}/admin/reports", headers=mod["headers"])).json()[0]
    await client.patch(f"{API}/admin/reports/{report['id']}", json={"status": "resolved"}, headers=mod["headers"])
    await client.patch(f"{API}/admin/reviews/{review['id']}/hide", json={}, headers=mod["headers"])
    assert (await client.get(f"{API}/snapshot")).json()["reviews"] == []
    blocked = await client.patch(f"{API}/admin/users/{anna['id']}/block", json={}, headers=mod["headers"])
    assert blocked.json()["blocked"] is True
    denied = await client.put(f"{API}/ratings", json={"target_id": album, "score": 5}, headers=anna["headers"])
    assert denied.status_code == 403
    for path in ("stats", "api-health"):
        assert (await client.get(f"{API}/admin/{path}", headers=mod["headers"])).status_code == 200


async def test_lists_and_follows(client, album):
    anna, bohdan = await sign_up(client, "anna"), await sign_up(client, "bohdan")
    created = (await client.post(f"{API}/lists", json={"title": "Топ", "is_public": False},
                                 headers=anna["headers"])).json()
    url = f"{API}/lists/{created['id']}"
    items = await client.put(f"{url}/items", json=[{"album_id": album}], headers=anna["headers"])
    assert items.json()["items"] == [{"albumId": album, "note": None}]
    assert (await client.get(url)).status_code == 404
    assert (await client.delete(url, headers=bohdan["headers"])).status_code == 403
    assert (await client.post(f"{API}/users/anna/follow", headers=anna["headers"])).status_code == 422
    assert (await client.post(f"{API}/users/anna/follow", headers=bohdan["headers"])).status_code == 204
    await client.put(f"{API}/ratings", json={"target_id": album, "score": 5}, headers=anna["headers"])
    assert len((await client.get(f"{API}/feed", headers=bohdan["headers"])).json()) == 1
    assert (await client.delete(f"{API}/users/anna/follow", headers=bohdan["headers"])).status_code == 204


async def test_snapshot_never_leaks_private_fields(client, album):
    anna = await sign_up(client, "anna")
    guest = (await client.get(f"{API}/snapshot")).text
    assert "anna@example.com" not in guest and "password" not in guest and "$2b$" not in guest
    mine = (await client.get(f"{API}/snapshot", headers=anna["headers"])).json()
    assert mine["me"]["email"] == "anna@example.com" and mine["albums"][0]["id"] == album
    async with Session() as db:
        assert (await db.get(User, anna["id"])).password_hash.startswith("$2b$")


async def test_analytics_and_reports(client, album):
    anna, bohdan = await sign_up(client, "anna"), await sign_up(client, "bohdan")
    for user in (anna, bohdan):
        await client.put(f"{API}/ratings", json={"target_id": album, "score": 5}, headers=user["headers"])
    for path in ("analytics/me/profile", "analytics/me/stats", "analytics/compatibility/bohdan", "recommendations"):
        assert (await client.get(f"{API}/{path}", headers=anna["headers"])).status_code == 200, path
    pdf = await client.get(f"{API}/analytics/me/report", headers=anna["headers"])
    assert pdf.content.startswith(b"%PDF")
    csv = await client.get(f"{API}/analytics/me/report?format=csv", headers=anna["headers"])
    assert "Souvlaki" in csv.content.decode("utf-8-sig")


async def test_rate_limiter():
    assert [await hit("k", 2, 60) for _ in range(3)] == [True, True, False]
    await acquire_slot("x", 5)


async def test_friends_activity_shows_the_latest_real_play(client):
    me, friend = await sign_up(client, "anna"), await sign_up(client, "boris")
    async with Session() as db:
        artist = Artist(name="Band")
        db.add(artist)
        await db.flush()
        friend_id = await db.scalar(select(User.id).where(User.username == "boris"))
        for track, hour, source in (("Old", 1, "spotify"), ("New", 2, "spotify"), ("Favourite", 3, "spotify_top"),
                                    ("Manual", 4, "manual")):
            db.add(Listen(user_id=friend_id, artist_id=artist.id, track_title=track, source=source,
                          played_at=datetime(2026, 1, 1, hour, tzinfo=UTC)))
        await db.commit()
    assert (await client.get(f"{API}/activity/friends")).status_code == 401
    assert (await client.get(f"{API}/activity/friends", headers=me["headers"])).json() == []
    await client.post(f"{API}/users/boris/follow", headers=me["headers"])
    # without a connected Spotify the friend is neither listed nor suggested
    assert (await client.get(f"{API}/activity/friends", headers=me["headers"])).json() == []
    async with Session() as db:
        db.add(ExternalAccount(user_id=friend_id, provider="spotify", external_username="boris"))
        await db.commit()

    async def on_spotify(**kwargs) -> dict:
        users = (await client.get(f"{API}/snapshot", **kwargs)).json()["users"]
        return {u["username"]: u["spotify"] for u in users}

    assert await on_spotify(headers=me["headers"]) == {"anna": False, "boris": True}
    assert await on_spotify() == {"anna": False, "boris": False}
    rows = (await client.get(f"{API}/activity/friends", headers=me["headers"])).json()
    assert [(r["userId"], r["track"], r["artist"]) for r in rows] == [(friend_id, "New", "Band")]
    assert friend

