"""The generated test listeners."""

from sqlalchemy import func, select

from app import testers
from app.core.db import Session
from app.models import Rating, User
from tests.conftest import sign_up


async def test_testers_are_added_once_and_leave_others_alone(client, album):
    real = await sign_up(client, "real")
    body = {"target_id": album, "score": 2}
    await client.put("/api/v1/ratings", json=body, headers=real["headers"])
    for _ in range(2):
        await testers.run()
        async with Session() as db:
            users = {u.username: u for u in await db.scalars(select(User))}
            assert set(users) == {"real", *testers.PEOPLE}
            assert users["real"].avatar_url is None
            assert len({u.avatar_url for u in users.values()}) == len(testers.PEOPLE) + 1
            count = await db.scalar(select(func.count()).select_from(Rating))
            mine = list(await db.scalars(select(Rating).where(Rating.user_id == real["id"])))
            assert [r.score for r in mine] == [2]
            assert 1 < count <= 1 + len(testers.PEOPLE)


def test_scores_stay_on_the_scale():
    assert [testers.to_step(x) for x in (-3, 0.6, 3.3, 9)] == [0.5, 0.5, 3.5, 5]
