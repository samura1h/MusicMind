"""The birth date is optional and only its owner sees it."""

from datetime import UTC, datetime, timedelta

from tests.conftest import sign_up

API = "/api/v1"


async def test_birth_date_is_optional_private_and_removable(client):
    me, other = await sign_up(client, "anna"), await sign_up(client, "boris")

    async def mine():
        return (await client.get(f"{API}/snapshot", headers=me["headers"])).json()["me"]["birthDate"]

    async def save(**body):
        return (await client.patch(f"{API}/users/me", json=body, headers=me["headers"])).status_code

    assert await mine() is None
    assert await save(birth_date="1999-05-04") == 200 and await mine() == "1999-05-04"
    assert await save(bio="Hi") == 200 and await mine() == "1999-05-04"  # other fields do not touch it
    for path in ("snapshot", "users/anna"):
        assert "1999-05-04" not in (await client.get(f"{API}/{path}", headers=other["headers"])).text
    tomorrow = (datetime.now(UTC) + timedelta(days=1)).date().isoformat()
    for wrong in (tomorrow, "1899-12-31", "yesterday"):
        assert await save(birth_date=wrong) == 422
    assert await save(birth_date=None) == 200 and await mine() is None


async def test_birth_date_at_registration(client):
    body = {"email": "vira@example.com", "password": "password123", "birth_date": "2001-02-03"}
    answer = await client.post(f"{API}/auth/register", json=body)
    assert answer.status_code == 201 and answer.json()["user"]["birthDate"] == "2001-02-03"
