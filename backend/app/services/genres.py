"""Artists of a genre for the first choice after the registration.

Deezer answers with the same chart for every genre, so each genre starts from well-known representatives and grows with
the artists Deezer calls related to them. The catalogue is not used: it holds what other people here listen to."""

import asyncio
import logging
from collections import Counter
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.core.names import name_key
from app.integrations import deezer
from app.models import Artist, ArtistTag
from app.repositories import catalog as repo
from app.services.external import COARSE

log = logging.getLogger("genres")


class Genre(NamedTuple):
    name: str
    tag: str | None  # the same genre in our tags
    artists: dict[int, str]  # Deezer id -> name


GENRES = {
    "rock": Genre("Рок", "rock", {
        412: "Queen", 848: "Led Zeppelin", 860: "Pink Floyd", 11: "The Rolling Stones", 115: "AC/DC",
        182: "Red Hot Chili Peppers", 566: "Foo Fighters", 415: "Nirvana"}),
    "pop": Genre("Поп", "pop", {
        259: "Michael Jackson", 290: "Madonna", 12246: "Taylor Swift", 75491: "Lady Gaga", 8706544: "Dua Lipa",
        384236: "Ed Sheeran", 9635624: "Billie Eilish", 429675: "Bruno Mars"}),
    "hiphop": Genre("Хіп-хоп", "hip hop", {
        13: "Eminem", 167095: "2Pac", 525046: "Kendrick Lamar", 246791: "Drake", 230: "Kanye West",
        4495513: "Travis Scott", 1309: "JAY Z", 3: "Snoop Dogg"}),
    "metal": Genre("Метал", "metal", {
        119: "Metallica", 931: "Iron Maiden", 117: "Slipknot", 647: "Black Sabbath", 3048: "Slayer", 2993: "Gojira",
        1327: "Korn", 3487: "Megadeth"}),
    "indie": Genre("Інді та альтернатива", "indie rock", {
        1182: "Arctic Monkeys", 569: "The Strokes", 134790: "Tame Impala", 399: "Radiohead", 1201: "Arcade Fire",
        1297: "The Smiths", 1619572: "Mac DeMarco", 183716: "Florence + The Machine"}),
    "electronic": Genre("Електронна", "electronic", {
        27: "Daft Punk", 81: "The Chemical Brothers", 580: "Aphex Twin", 85: "The Prodigy", 142381: "deadmau5",
        926: "Kraftwerk", 2108: "Bonobo", 6404: "Justice"}),
    "ukrainian": Genre("Українська", None, {
        796042: "Океан Ельзи", 4814224: "Скрябін", 4394817: "Бумбокс", 1432088: "The Hardkiss",
        9828422: "Один в каное", 75567382: "KALUSH", 5492952: "DakhaBrakha", 7872896: "Христина Соловій",
        13009335: "Жадан і Собаки", 5848638: "ONUKA"}),
    "jazz": Genre("Джаз", "jazz", {
        1910: "Miles Davis", 2449: "John Coltrane", 2337: "Louis Armstrong", 3280: "Ella Fitzgerald",
        5853: "Chet Baker", 1406: "Herbie Hancock", 2060: "Bill Evans", 1036: "Billie Holiday"}),
    "rnb": Genre("R&B і соул", "r&b", {
        166: "Stevie Wonder", 1154: "Marvin Gaye", 2059: "Aretha Franklin", 4050205: "The Weeknd",
        1350335: "Frank Ocean", 5531258: "SZA", 145: "Beyoncé", 2056: "Erykah Badu"}),
    "punk": Genre("Панк", "punk", {
        1725: "Ramones", 2: "The Clash", 52: "Green Day", 882: "The Offspring", 409: "blink-182",
        3299: "Sex Pistols", 936: "Bad Religion", 3566: "Rise Against"}),
    "classical": Genre("Класична", "classical", {
        1900: "Johann Sebastian Bach", 6144: "Ludwig van Beethoven", 5695: "Wolfgang Amadeus Mozart",
        8473: "Frédéric Chopin", 5176: "Claude Debussy", 4081: "Antonio Vivaldi", 4331: "Ludovico Einaudi",
        58960: "Yo-Yo Ma"}),
    "folk": Genre("Фолк", "folk", {
        808: "Bob Dylan", 2707: "Simon & Garfunkel", 3283: "Joni Mitchell", 2062: "Nick Drake", 78668: "Bon Iver",
        74444: "Fleet Foxes", 288092: "Mumford & Sons", 1834: "Leonard Cohen"}),
    "blues": Genre("Блюз", "blues", {
        3614: "B.B. King", 5414: "Muddy Waters", 12297: "Stevie Ray Vaughan", 8987: "Howlin' Wolf",
        1159: "John Lee Hooker", 8680: "Buddy Guy", 620: "Etta James", 4781: "Joe Bonamassa"}),
    "reggae": Genre("Реггі", "reggae", {
        719: "Bob Marley & The Wailers", 2326: "Peter Tosh", 2425: "Jimmy Cliff", 2325: "Burning Spear",
        254: "Damian Marley", 5871: "Toots & The Maytals", 6542: "Steel Pulse", 1562638: "Chronixx"}),
    "country": Genre("Кантрі", "country", {
        405: "Johnny Cash", 8741: "Dolly Parton", 2947: "Willie Nelson", 343290: "Chris Stapleton",
        9626504: "Luke Combs", 3134: "Shania Twain", 8815: "Garth Brooks", 399990: "Kacey Musgraves"}),
    "kpop": Genre("K-pop", "k-pop", {
        6982223: "BTS", 10803980: "BLACKPINK", 161553: "TWICE", 13923487: "Stray Kids", 88684: "EXO",
        178008437: "NewJeans", 338654: "Red Velvet", 240582: "SEVENTEEN"}),
}
NAMES = {i: name for genre in GENRES.values() for i, name in genre.artists.items()}  # our spelling comes first


def card(deezer_id: int, name: str, image: str | None) -> dict:
    return {"deezer": deezer_id, "name": NAMES.get(deezer_id, name), "imageUrl": image}


async def _related(deezer_id: int) -> list[dict]:
    try:
        return await deezer.related(deezer_id, 25)
    except AppError as exc:  # the representatives are shown anyway
        log.warning("related to %s: %s", deezer_id, exc.message)
        return []


async def artists(key: str) -> list[dict]:
    """The representatives first, then the artists related to most of them."""
    genre = GENRES[key]
    found: dict[int, dict] = {}
    votes: Counter = Counter()
    for related in await asyncio.gather(*map(_related, genre.artists)):
        for artist in related:
            found[artist["id"]] = artist
            votes[artist["id"]] += 1
    cards = [card(i, name, deezer.image_address(i)) for i, name in genre.artists.items()]
    cards += [card(i, found[i]["name"], deezer.picture(found[i])) for i, _ in votes.most_common()
              if i not in genre.artists]
    unique: dict[str, dict] = {}
    for c in cards:
        unique.setdefault(name_key(c["name"]), c)
    return list(unique.values())


async def search(name: str) -> list[dict]:
    return [card(a["id"], a["name"], deezer.picture(a)) for a in await deezer.search_artists(name)]


async def _details(deezer_id: int, key: str | None) -> tuple[str, str | None]:
    """Name and photo. Only the id comes from the browser."""
    if deezer_id in NAMES:
        return NAMES[deezer_id], deezer.image_address(deezer_id)
    if key:
        known = next((a for a in await artists(key) if a["deezer"] == deezer_id), None)
        if known:
            return known["name"], known["imageUrl"]
    artist = await deezer.artist(deezer_id)
    if artist is None:
        raise not_found("Виконавця не знайдено")
    return artist["name"], deezer.picture(artist)


async def to_catalogue(db: AsyncSession, deezer_id: int, key: str | None) -> str:
    """Our id of a Deezer artist; a new one is created without albums, the worker adds them. The caller commits."""
    name, image = await _details(deezer_id, key)
    artist = await repo.artist_by_name(db, name)
    if artist is None:  # "Okean Elzy" is our "Океан Ельзи"
        same = next((i for i, n in (await db.execute(select(Artist.id, Artist.name))).all()
                     if name_key(n) == name_key(name)), None)
        artist = await db.get(Artist, same) if same else None
    if artist is None:
        artist = Artist(name=name[:300], image_url=image)
        db.add(artist)
        await db.flush()
    tag = GENRES[key].tag if key else None
    if tag and not (await repo.tags_of(db, ArtistTag, "artist_id", [artist.id])):
        await repo.set_tags(db, ArtistTag, "artist_id", artist.id, [(tag, COARSE)])  # specified by the worker later
    return artist.id
