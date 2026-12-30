from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field, StringConstraints, field_validator, model_validator


def _birth_date(value: date) -> date:
    if not date(1900, 1, 1) <= value <= datetime.now(UTC).date():
        raise ValueError("Перевірте дату народження")
    return value


BirthDate = Annotated[date, AfterValidator(_birth_date)]


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    username: str | None = Field(None, pattern=r"^[a-z0-9_]{3,32}$")
    display_name: str | None = Field(None, max_length=80)
    birth_date: BirthDate | None = None


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=72)


class Forgot(BaseModel):
    email: EmailStr


class Reset(BaseModel):
    token: str = Field(max_length=100)
    password: str = Field(min_length=8, max_length=72)


class AccountRemoval(BaseModel):
    password: str = Field(max_length=72)


class RatingIn(BaseModel):
    target_type: Literal["album", "track"] = "album"
    target_id: str
    score: float = Field(ge=0.5, le=5)

    @field_validator("score")
    @classmethod
    def half_step(cls, value: float) -> float:
        if value * 2 != int(value * 2):
            raise ValueError("Оцінка має крок 0.5")
        return value


class ReviewIn(BaseModel):
    album_id: str
    title: str | None = Field(None, max_length=200)
    body: str = Field(min_length=20, max_length=10_000)


class ReviewPatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    body: str = Field(min_length=20, max_length=10_000)


class ReplyIn(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class MergeIn(BaseModel):
    into: str = Field(max_length=36)


class DailyIn(BaseModel):
    album_id: str = Field(max_length=36)


class PhotoIn(BaseModel):
    """A photo from the Deezer artist, from an address, or none at all."""
    deezer_id: int | None = Field(None, ge=1)
    url: str | None = Field(None, pattern=r"^https://[^\s\"'<>]+$", max_length=1000)


class ReportIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


class ListIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=1000)
    is_public: bool = True
    is_ranked: bool = False


class ListItemIn(BaseModel):
    album_id: str
    note: str | None = Field(None, max_length=300)


class ProfilePatch(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=80)
    username: str | None = Field(None, pattern=r"^[a-z0-9_]{3,32}$")
    bio: str | None = Field(None, max_length=300)
    birth_date: BirthDate | None = None  # an explicit null removes it


class ReportDecision(BaseModel):
    status: Literal["resolved", "rejected"]


class Flag(BaseModel):
    value: bool = True


class ArtistPick(BaseModel):
    """An artist of the catalogue or of Deezer; `genre` is where the person met them."""
    id: str | None = Field(None, max_length=36)
    deezer: int | None = Field(None, gt=0, lt=10**12)
    genre: str | None = Field(None, max_length=20)

    @model_validator(mode="after")
    def one_source(self):
        if (self.id is None) == (self.deezer is None):
            raise ValueError("either id or deezer is needed")
        return self


MAX_FAVOURITES = 30


class ArtistsIn(BaseModel):
    artists: list[ArtistPick] = Field(max_length=MAX_FAVOURITES)
    genres: list[Annotated[str, StringConstraints(max_length=20)]] | None = Field(None, max_length=20)


class TopIn(BaseModel):
    """Only ids come from the browser: song titles and covers are read from Apple."""
    albums: list[Annotated[str, StringConstraints(max_length=36)]] = Field(max_length=5)
    songs: list[Annotated[str, StringConstraints(pattern=r"^[0-9]{1,20}$")]] = Field(max_length=5)
    country: str = Field("ua", pattern=r"^[a-z]{2}$")

    @field_validator("albums", "songs")
    @classmethod
    def no_repeats(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("repeated items")
        return value
