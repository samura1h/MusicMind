"""Upload, replacement and removal of the profile photo."""

import io

import pytest
from PIL import Image

from app.services import avatars
from tests.conftest import sign_up

URL = "/api/v1/users/me/avatar"


def picture(color="red", size=(300, 200), kind="PNG", **options) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, kind, **options)
    return out.getvalue()


async def test_upload_replace_and_remove(client):
    me = await sign_up(client, "photo")
    first = await client.put(URL, content=picture(), headers=me["headers"])
    assert first.status_code == 200, first.text
    address = first.json()["avatarUrl"]
    shown = await client.get(address)
    assert shown.headers["content-type"] == "image/webp"
    assert "immutable" in shown.headers["cache-control"]
    assert Image.open(io.BytesIO(shown.content)).size == (avatars.SIDE, avatars.SIDE)
    snapshot = (await client.get("/api/v1/snapshot", headers=me["headers"])).json()
    assert snapshot["me"]["avatarUrl"] == address

    second = (await client.put(URL, content=picture("blue"), headers=me["headers"])).json()["avatarUrl"]
    assert second != address
    assert (await client.delete(URL, headers=me["headers"])).status_code == 204
    assert (await client.get(second)).status_code == 404
    snapshot = (await client.get("/api/v1/snapshot", headers=me["headers"])).json()
    assert snapshot["me"]["avatarUrl"] is None


def test_metadata_is_dropped():
    exif = Image.Exif()
    exif[0x010E] = "home address"
    data = picture(kind="JPEG", exif=exif)
    assert b"home address" in data
    assert b"home address" not in avatars.convert(data)


@pytest.mark.parametrize(("body", "status"), [
    (b"", 422), (b"<svg onload='alert(1)'/>", 422), (picture()[:60], 422), (picture(kind="GIF"), 422),
    (b"x" * (avatars.MAX_BYTES + 1), 413), (picture(size=(6000, 5000)), 413),
])
async def test_bad_files_are_refused(client, body, status):
    me = await sign_up(client, "bad")
    assert (await client.put(URL, content=body, headers=me["headers"])).status_code == status


async def test_only_signed_in(client):
    assert (await client.put(URL, content=picture())).status_code == 401
    assert (await client.delete(URL)).status_code == 401
