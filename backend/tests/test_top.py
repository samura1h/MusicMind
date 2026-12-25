"""The five albums and songs of the profile card."""

import respx

from tests.conftest import sign_up

URL = "/api/v1/users/me/top"
LOOKUP = "https://itunes.apple.com/lookup"


def song(n: int) -> dict:
    return {"trackId": n, "trackName": f"Song {n}", "artistName": "Slowdive", "artworkUrl100": "https://i/100x100bb.jpg"}


@respx.mock
async def test_top_is_saved_in_order_and_public(client, album):
    me = await sign_up(client, "anna")
    lookup = respx.get(LOOKUP).respond(json={"results": [song(1), song(2)]})
    saved = await client.put(URL, json={"albums": [album], "songs": ["2", "1"]}, headers=me["headers"])
    assert saved.status_code == 200, saved.text
    top = (await client.get("/api/v1/users/anna")).json()["top"]
    assert top["albums"] == [album] and [s["title"] for s in top["songs"]] == ["Song 2", "Song 1"]
    assert top["songs"][0]["coverUrl"] == "https://i/600x600bb.jpg"
    # known songs need no second request
    await client.put(URL, json={"albums": [], "songs": ["1"]}, headers=me["headers"])
    assert lookup.call_count == 1
    users = (await client.get("/api/v1/snapshot")).json()["users"]
    assert users[0]["top"] == {"albums": [], "songs": [top["songs"][1]]}


@respx.mock
async def test_top_is_checked(client, album):
    assert (await client.put(URL, json={"albums": [], "songs": []})).status_code == 401
    me = await sign_up(client, "anna")
    respx.get(LOOKUP).respond(json={"results": []})
    for albums, songs, code in [([album] * 2, [], 422), (["x"] * 6, [], 422), (["missing"], [], 404),
                                ([], ["7"], 404), ([], ["https://evil"], 422), ([], list("123456"), 422)]:
        answer = await client.put(URL, json={"albums": albums, "songs": songs}, headers=me["headers"])
        assert answer.status_code == code, (albums, songs)
    assert (await client.get("/api/v1/users/anna")).json()["top"] == {"albums": [], "songs": []}
