"""Country charts, online search, one-click import and the user's Spotify library."""

import asyncio
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.deps import DB, CurrentUser, Writer
from app.core.errors import AppError, not_found
from app.integrations import apple, spotify
from app.models import Album, AlbumArtist, ExternalAccount
from app.repositories import catalog as repo
from app.services import discovery, editions, external, imports, serialize, tracklist

router = APIRouter(tags=["external"])
COUNTRY = r"^[a-z]{2}$"


class AlbumImport(BaseModel):
    source: Literal["apple", "spotify"]
    id: str = Field(pattern=r"^[A-Za-z0-9]{1,30}$")
    country: str = Field("us", pattern=COUNTRY)


@router.get("/charts/country")
async def country_chart(country: str = Query("ua", pattern=COUNTRY), kind: Literal["albums", "songs"] = "albums"):
    return [{"id": x["id"], "title": x["name"], "artist": x["artistName"],
             "coverUrl": apple.large_art(x.get("artworkUrl100", "")), "url": x.get("url"),
             "genre": next((g["name"] for g in x.get("genres", []) if g.get("name") != "Music"), None)}
            for x in await apple.chart(country, kind)]


async def _spotify_token(db: DB, user_id: str) -> str:
    account = await db.scalar(select(ExternalAccount).where(
        ExternalAccount.user_id == user_id, ExternalAccount.provider == "spotify"))
    if account is None:
        raise AppError(409, "not_connected", "Спершу підключіть Spotify")
    return await imports.spotify_token(db, account)


def _hit(x: dict) -> dict:
    return {"id": str(x["collectionId"]), "title": x["collectionName"], "artist": x["artistName"],
            "coverUrl": apple.large_art(x.get("artworkUrl100", "")),
            "year": (x.get("releaseDate") or "")[:4] or None, "genre": x.get("primaryGenreName")}


@router.get("/search/online")
async def search_online(q: str = Query(min_length=2, max_length=100), country: str = Query("ua", pattern=COUNTRY)):
    """Anything in the Apple Music catalogue: artists, songs and albums."""
    term = q.strip()
    artists, songs, albums = await asyncio.gather(
        apple.search(term, "musicArtist", country, 5), apple.search(term, "song", country, 10),
        apple.search(term, "album", country, 20))
    return {
        "artists": [{"id": str(a["artistId"]), "name": a["artistName"], "genre": a.get("primaryGenreName")}
                    for a in artists if a.get("artistId")],
        "songs": [_hit(s) | {"id": str(s["trackId"]), "albumId": str(s["collectionId"]), "title": s["trackName"],
                             "album": s["collectionName"]}
                  for s in songs if s.get("collectionId") and s.get("trackId")],
        "albums": [_hit(a) for a in albums if a.get("collectionId")],
    }


async def _add_apple(db: DB, item: dict, artist: str | None = None, commit: bool = True):
    # No Spotify lookup here: it made opening slow. The id is resolved when the album is played.
    return await external.add_album(
        db, artist=artist or item["artistName"], title=item["collectionName"], release_date=item.get("releaseDate"),
        cover_url=apple.large_art(item.get("artworkUrl100", "")), commit=commit,
        genres=[item["primaryGenreName"]] if item.get("primaryGenreName") else [])


@router.post("/catalog/import")
async def import_album(data: AlbumImport, me: Writer, db: DB):
    """Only the id comes from the browser: title and cover are read from the provider."""
    if data.source == "apple":
        item = await apple.album(data.id, data.country)
        if item is None:
            raise not_found("Альбом не знайдено")
        album = await _add_apple(db, item)
    else:
        item = await spotify.get(await _spotify_token(db, me.id), f"albums/{data.id}")
        album = await external.add_album(db, **external.from_spotify(item))
    return {"id": album.id}


class ArtistImport(BaseModel):
    id: str = Field(pattern=r"^[0-9]{1,20}$")
    country: str = Field("ua", pattern=COUNTRY)
    name: str = Field(min_length=1, max_length=200)


@router.post("/catalog/import-artist")
async def import_artist(data: ArtistImport, me: Writer, db: DB):
    """Adds the artist with every album and EP Apple knows about."""
    items = await apple.artist_albums(data.id, data.country)
    if not items:
        raise not_found("У цього артиста немає альбомів")
    items = [x for x in items if not x["collectionName"].endswith(" - Single")] or items
    # Lookup answers with romanised names (Okean Elzy), search with the local spelling the user saw.
    # The name from the browser is only a search term: what is stored comes from Apple, matched by id.
    found = await apple.search(data.name, "musicArtist", data.country, 5)
    name = next((a["artistName"] for a in found if str(a.get("artistId")) == data.id), None)
    name = name or next((x["artistName"] for x in items if str(x.get("artistId")) == data.id), items[0]["artistName"])
    added = [await _add_apple(db, item, name, commit=False) for item in items]
    await db.commit()
    artist_id = await db.scalar(select(AlbumArtist.artist_id).where(AlbumArtist.album_id == added[0].id).limit(1))
    return {"id": artist_id}


@router.post("/albums/{album_id}/spotify")
async def resolve_spotify(album_id: str, me: CurrentUser, db: DB):
    """Finds the album in Spotify the first time somebody wants to listen to it."""
    album = await db.get(Album, album_id)
    if album is None:
        raise not_found("Альбом не знайдено")
    album = await editions.root(db, album)
    performers = (await repo.artists_of(db, [album.id])).get(album.id)
    if not album.spotify_id and performers:
        title = tracklist.clean_title(album.title)
        token = await discovery.user_token(db, me.id)
        album.spotify_id = await discovery.find_spotify_id(token, performers[0].name, title)
        await db.commit()
    return {"spotifyId": album.spotify_id}


@router.post("/albums/{album_id}/tracks")
async def load_tracks(album_id: str, me: CurrentUser, db: DB):
    """The track list, fetched from Spotify or Deezer the first time it is needed."""
    album = await db.get(Album, album_id)
    if album is None:
        raise not_found("Альбом не знайдено")
    return serialize.track_list(await tracklist.ensure(db, await editions.root(db, album), me.id))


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
