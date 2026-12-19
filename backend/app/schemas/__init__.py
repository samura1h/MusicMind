from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    username: str | None = Field(None, pattern=r"^[a-z0-9_]{3,32}$")
    display_name: str | None = Field(None, max_length=80)


class Login(BaseModel):
    email: EmailStr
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


class LastfmIn(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{1,30}$")


class ReportDecision(BaseModel):
    status: Literal["resolved", "rejected"]


class Flag(BaseModel):
    value: bool = True
