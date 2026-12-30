"""Country charts, online search and one-click import."""

import asyncio
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.deps import DB, CurrentUser, Writer
from app.core.errors import not_found
from app.core.names import is_live
from app.integrations import apple, deezer
from app.models import Album, AlbumArtist, Artist
from app.services import discography, editions, external, genres, serialize, tracklist

router = APIRouter(tags=["external"])
COUNTRY = r"^[a-z]{2}$"


class AlbumImport(BaseModel):
    source: Literal["apple"]
    id: str = Field(pattern=r"^[A-Za-z0-9]{1,30}$")
    country: str = Field("us", pattern=COUNTRY)


@router.get("/charts/country")
async def country_chart(country: str = Query("ua", pattern=COUNTRY), kind: Literal["albums", "songs"] = "albums"):
    return [{"id": x["id"], "title": x["name"], "artist": x["artistName"],
             "coverUrl": apple.large_art(x.get("artworkUrl100", "")), "url": x.get("url"),
             "genre": next((g["name"] for g in x.get("genres", []) if g.get("name") != "Music"), None)}
            for x in await apple.chart(country, kind)]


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


@router.get("/genres")
async def genre_list():
    """Genres of the first choice after the registration, each with a photo of its first representative."""
    return [{"id": key, "name": g.name, "imageUrl": deezer.image_address(next(iter(g.artists)))}
            for key, g in genres.GENRES.items()]


@router.get("/genres/{key}/artists")
async def genre_artists(key: str):
    if key not in genres.GENRES:
        raise not_found("Такого жанру немає")
    return await genres.artists(key)


@router.get("/search/artists")
async def search_artists(q: str = Query(min_length=2, max_length=100)):
    return await genres.search(q.strip())


async def _add_apple(db: DB, item: dict, artist: str | None = None, commit: bool = True):
    return await external.add_album(
        db, artist=artist or item["artistName"], title=item["collectionName"], release_date=item.get("releaseDate"),
        cover_url=apple.large_art(item.get("artworkUrl100", "")), commit=commit,
        genres=[item["primaryGenreName"]] if item.get("primaryGenreName") else [])


@router.post("/catalog/import")
async def import_album(data: AlbumImport, me: Writer, db: DB):
    """Only the id comes from the browser: title and cover are read from the provider."""
    item = await apple.album(data.id, data.country)
    if item is None:
        raise not_found("Альбом не знайдено")
    return {"id": (await _add_apple(db, item)).id}


class ArtistImport(BaseModel):
    id: str = Field(pattern=r"^[0-9]{1,20}$")
    country: str = Field("ua", pattern=COUNTRY)
    name: str = Field(min_length=1, max_length=200)


@router.post("/catalog/import-artist")
async def import_artist(data: ArtistImport, me: Writer, db: DB):
    """Adds the artist with every album and EP Apple knows about, except concerts."""
    items = [x for x in await apple.artist_albums(data.id, data.country) if not is_live(x["collectionName"])]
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


@router.post("/artists/{artist_id}/albums")
async def load_discography(artist_id: str, me: CurrentUser, db: DB):
    """Albums of the artist we do not have yet, fetched from Deezer when the page is opened."""
    artist = await db.get(Artist, artist_id)
    if artist is None:
        raise not_found("Артиста не знайдено")
    return {"added": await discography.load(db, artist)}


@router.post("/albums/{album_id}/tracks")
async def load_tracks(album_id: str, me: CurrentUser, db: DB):
    """The track list, fetched from Deezer or iTunes the first time it is needed."""
    album = await db.get(Album, album_id)
    if album is None:
        raise not_found("Альбом не знайдено")
    return serialize.track_list(await tracklist.ensure(db, await editions.root(db, album)))
