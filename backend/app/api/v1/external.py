"""Country charts, one-click import of an album and the user's Spotify library."""

from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.deps import DB, CurrentUser, Writer
from app.core.errors import AppError, not_found
from app.integrations import apple, spotify
from app.models import ExternalAccount
from app.services import external, imports

router = APIRouter(tags=["external"])
COUNTRY = r"^[a-z]{2}$"


class AlbumImport(BaseModel):
    source: Literal["apple", "spotify"]
    id: str = Field(pattern=r"^[A-Za-z0-9]{1,30}$")
    country: str = Field("us", pattern=COUNTRY)


@router.get("/charts/country")
async def country_chart(country: str = Query("ua", pattern=COUNTRY), kind: Literal["albums", "songs"] = "albums"):
    return [{"id": x["id"], "title": x["name"], "artist": x["artistName"],
             "coverUrl": apple.large_art(x.get("artworkUrl100", "")), "url": x.get("url")}
            for x in await apple.chart(country, kind)]


async def _spotify_token(db: DB, user_id: str) -> str:
    account = await db.scalar(select(ExternalAccount).where(
        ExternalAccount.user_id == user_id, ExternalAccount.provider == "spotify"))
    if account is None:
        raise AppError(409, "not_connected", "Спершу підключіть Spotify")
    return await imports.spotify_token(db, account)


@router.post("/catalog/import")
async def import_album(data: AlbumImport, me: Writer, db: DB):
    """Only the id comes from the browser: title and cover are read from the provider."""
    if data.source == "apple":
        item = await apple.album(data.id, data.country)
        if item is None:
            raise not_found("Альбом не знайдено")
        album = await external.add_album(
            db, artist=item["artistName"], title=item["collectionName"], release_date=item.get("releaseDate"),
            cover_url=apple.large_art(item.get("artworkUrl100", "")),
            genres=[item["primaryGenreName"]] if item.get("primaryGenreName") else [])
    else:
        item = await spotify.get(await _spotify_token(db, me.id), f"albums/{data.id}")
        album = await external.add_album(db, **external.from_spotify(item))
    return {"id": album.id}


def _cards(albums: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for a in albums:
        if a and a.get("id") and a.get("album_type") != "single":
            x = external.from_spotify(a)
            seen.setdefault(a["id"], {"id": a["id"], "title": x["title"], "artist": x["artist"],
                                      "coverUrl": x["cover_url"]})
    return list(seen.values())


@router.get("/integrations/spotify/library")
async def spotify_library(me: CurrentUser, db: DB):
    """Live data from the user's account. Spotify's own recommendations are closed to new apps."""
    token = await _spotify_token(db, me.id)
    saved = await spotify.get(token, "me/albums", limit=50)
    top = await spotify.get(token, "me/top/tracks", time_range="short_term", limit=50)
    recent = await spotify.get(token, "me/player/recently-played", limit=50)
    return {"saved": _cards([x.get("album") for x in saved.get("items", [])]),
            "top": _cards([t.get("album") for t in top.get("items", [])]),
            "recent": _cards([x["track"].get("album") for x in recent.get("items", [])])}
