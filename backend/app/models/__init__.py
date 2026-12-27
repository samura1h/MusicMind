"""All tables from section 4 of ARCHITECTURE.md."""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


def new_id() -> str:
    return str(uuid.uuid4())


def pk() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=new_id)


def fk(target: str, **kw) -> Mapped[str]:
    return mapped_column(String(36), ForeignKey(target, ondelete="CASCADE"), **kw)


def created() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


class Role(enum.StrEnum):
    user = "user"
    moderator = "moderator"
    admin = "admin"


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    username: Mapped[str] = mapped_column(String(32), unique=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    display_name: Mapped[str] = mapped_column(String(80))
    avatar_url: Mapped[str | None]
    bio: Mapped[str] = mapped_column(String(300), default="")
    birth_date: Mapped[date | None]  # optional and shown to the person only
    # {"albums": [album id], "songs": [{id, title, artist, coverUrl}]}, at most five of each
    top: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    role: Mapped[Role] = mapped_column(Enum(Role, name="role"), default=Role.user)
    is_blocked: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = created()


class Avatar(Base):
    """Kept in the database, so that the daily backup covers it."""
    __tablename__ = "avatars"
    user_id: Mapped[str] = fk("users.id", primary_key=True)
    image: Mapped[bytes] = mapped_column(LargeBinary)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id", index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    revoked: Mapped[bool] = mapped_column(default=False)


class ExternalAccount(Base):
    __tablename__ = "external_accounts"
    __table_args__ = (UniqueConstraint("user_id", "provider"),)
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id")
    provider: Mapped[str] = mapped_column(String(16))
    external_username: Mapped[str] = mapped_column(String(128))
    last_sync_at: Mapped[datetime | None]


class Follow(Base):
    __tablename__ = "follows"
    __table_args__ = (CheckConstraint("follower_id <> followee_id", name="no_self_follow"),)
    follower_id: Mapped[str] = fk("users.id", primary_key=True)
    followee_id: Mapped[str] = fk("users.id", primary_key=True)
    created_at: Mapped[datetime] = created()


class Artist(Base):
    __tablename__ = "artists"
    id: Mapped[str] = pk()
    mbid: Mapped[str | None] = mapped_column(String(36), unique=True)
    name: Mapped[str] = mapped_column(String(300), index=True)
    sort_name: Mapped[str | None] = mapped_column(String(300))
    type: Mapped[str] = mapped_column(String(16), default="group")
    country: Mapped[str | None] = mapped_column(String(2))
    begin_year: Mapped[int | None]
    end_year: Mapped[int | None]
    lastfm_listeners: Mapped[int] = mapped_column(default=0)
    lastfm_playcount: Mapped[int] = mapped_column(Numeric(14, 0, asdecimal=False), default=0)
    image_url: Mapped[str | None]
    fetched_at: Mapped[datetime | None]
    albums_loaded_at: Mapped[datetime | None]  # when the whole discography was last looked up


class FavouriteArtist(Base):
    """Picked by the person; affects the recommendations only."""
    __tablename__ = "favourite_artists"
    user_id: Mapped[str] = fk("users.id", primary_key=True)
    artist_id: Mapped[str] = fk("artists.id", primary_key=True)
    position: Mapped[int]


class FavouriteAlbum(Base):
    """The heart on an album. A rating alone does not make a favourite."""
    __tablename__ = "favourite_albums"
    user_id: Mapped[str] = fk("users.id", primary_key=True)
    album_id: Mapped[str] = fk("albums.id", primary_key=True, index=True)
    created_at: Mapped[datetime] = created()


class AdvisedAlbum(Base):
    """The catalogue is shared, but an album is recommended only to the people it was found for."""
    __tablename__ = "advised_albums"
    user_id: Mapped[str] = fk("users.id", primary_key=True)
    album_id: Mapped[str] = fk("albums.id", primary_key=True, index=True)


class Album(Base):
    __tablename__ = "albums"
    __table_args__ = (Index("ix_albums_search", "search_vector", postgresql_using="gin"),)
    id: Mapped[str] = pk()
    mbid: Mapped[str | None] = mapped_column(String(36), unique=True)
    title: Mapped[str] = mapped_column(String(400))
    primary_type: Mapped[str] = mapped_column(String(16), default="album")
    secondary_types: Mapped[list[str]] = mapped_column(ARRAY(String(32)), default=list)
    first_release_date: Mapped[str | None] = mapped_column(String(10))
    release_year: Mapped[int | None]
    cover_url: Mapped[str | None]
    lastfm_listeners: Mapped[int] = mapped_column(default=0)
    deezer_fans: Mapped[int] = mapped_column(default=0, server_default="0")  # used when there is no Last.fm key
    search_vector: Mapped[str | None] = mapped_column(TSVECTOR)
    fetched_at: Mapped[datetime | None]
    original_checked_at: Mapped[datetime | None]  # when the first release date was looked up
    # another edition of the same album ("Deluxe", "Remastered"): only the main one is shown and rated
    main_album_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("albums.id", ondelete="SET NULL"), index=True)
    merge_log: Mapped[dict | None] = mapped_column(JSONB)  # what was moved to the main edition, to undo it
    keep_separate: Mapped[bool] = mapped_column(default=False, server_default="false")  # split by a moderator


class AlbumArtist(Base):
    __tablename__ = "album_artists"
    album_id: Mapped[str] = fk("albums.id", primary_key=True)
    artist_id: Mapped[str] = fk("artists.id", primary_key=True)
    position: Mapped[int] = mapped_column(default=0)
    join_phrase: Mapped[str] = mapped_column(String(32), default="")


class Track(Base):
    __tablename__ = "tracks"
    id: Mapped[str] = pk()
    mbid: Mapped[str | None] = mapped_column(String(36))
    album_id: Mapped[str] = fk("albums.id", index=True)
    title: Mapped[str] = mapped_column(String(500))
    position: Mapped[int]
    disc_number: Mapped[int] = mapped_column(default=1)
    length_ms: Mapped[int | None]
    isrc: Mapped[str | None] = mapped_column(String(12))


class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(80), unique=True)
    is_genre: Mapped[bool] = mapped_column(default=True)


class AlbumTag(Base):
    __tablename__ = "album_tags"
    album_id: Mapped[str] = fk("albums.id", primary_key=True)
    tag_id: Mapped[str] = fk("tags.id", primary_key=True, index=True)
    weight: Mapped[int]


class ArtistTag(Base):
    __tablename__ = "artist_tags"
    artist_id: Mapped[str] = fk("artists.id", primary_key=True)
    tag_id: Mapped[str] = fk("tags.id", primary_key=True)
    weight: Mapped[int]


class SimilarArtist(Base):
    __tablename__ = "similar_artists"
    artist_id: Mapped[str] = fk("artists.id", primary_key=True)
    similar_id: Mapped[str] = fk("artists.id", primary_key=True)
    match: Mapped[float] = mapped_column(Float)


class Rating(Base):
    __tablename__ = "ratings"
    __table_args__ = (
        UniqueConstraint("user_id", "target_type", "target_id"),
        CheckConstraint("score >= 0.5 AND score <= 5 AND score * 2 = floor(score * 2)", name="score_step"),
        CheckConstraint("target_type IN ('album', 'track')", name="target_type"),
        Index("ix_ratings_target", "target_type", "target_id"),
    )
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id", index=True)
    target_type: Mapped[str] = mapped_column(String(8), default="album")
    target_id: Mapped[str] = mapped_column(String(36))
    score: Mapped[float] = mapped_column(Numeric(2, 1, asdecimal=False))
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Review(Base):
    __tablename__ = "reviews"
    # checked after the whole statement: two editions of an album swap their reviews in one UPDATE
    __table_args__ = (UniqueConstraint("user_id", "album_id", name="reviews_user_id_album_id_key",
                                       deferrable=True, initially="IMMEDIATE"),)
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id")
    album_id: Mapped[str] = fk("albums.id", index=True)
    rating_id: Mapped[str] = fk("ratings.id")
    title: Mapped[str | None] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(10_000))
    is_hidden: Mapped[bool] = mapped_column(default=False)
    likes_count: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = created()


class ReviewLike(Base):
    __tablename__ = "review_likes"
    user_id: Mapped[str] = fk("users.id", primary_key=True)
    review_id: Mapped[str] = fk("reviews.id", primary_key=True)
    created_at: Mapped[datetime] = created()


class ReviewReply(Base):
    __tablename__ = "review_replies"
    id: Mapped[str] = pk()
    review_id: Mapped[str] = fk("reviews.id", index=True)
    user_id: Mapped[str] = fk("users.id")
    body: Mapped[str] = mapped_column(String(2000))
    is_hidden: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = created()


class RatingHistory(Base):
    """Earlier scores of an album; the current one is in `ratings`."""
    __tablename__ = "rating_history"
    __table_args__ = (Index("ix_rating_history_user_album", "user_id", "album_id"),)
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id")
    album_id: Mapped[str] = fk("albums.id")
    score: Mapped[float] = mapped_column(Numeric(2, 1, asdecimal=False))
    rated_at: Mapped[datetime]


class Notification(Base):
    __tablename__ = "notifications"
    # one event is told once, however many times it repeats
    __table_args__ = (UniqueConstraint("user_id", "kind", "actor_id", "album_id", "reply_id",
                                       name="uq_notification", postgresql_nulls_not_distinct=True),
                      Index("ix_notifications_user_time", "user_id", "created_at"))
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id")
    kind: Mapped[str] = mapped_column(String(16))  # rating, reply, release, round
    actor_id: Mapped[str | None] = fk("users.id", nullable=True)
    album_id: Mapped[str | None] = fk("albums.id", nullable=True)  # none for a new round
    reply_id: Mapped[str | None] = fk("review_replies.id", nullable=True)
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()


class DailyAlbum(Base):
    __tablename__ = "daily_albums"
    day: Mapped[date] = mapped_column(primary_key=True)
    album_id: Mapped[str] = fk("albums.id")


class PersonalDaily(Base):
    """Album of the day of one person, chosen by their genres."""
    __tablename__ = "personal_daily_albums"
    user_id: Mapped[str] = fk("users.id", primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    album_id: Mapped[str] = fk("albums.id", index=True)


class MusicList(Base):
    __tablename__ = "lists"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id", index=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(1000), default="")
    is_public: Mapped[bool] = mapped_column(default=True)
    is_ranked: Mapped[bool] = mapped_column(default=False)


class ListItem(Base):
    __tablename__ = "list_items"
    list_id: Mapped[str] = fk("lists.id", primary_key=True)
    album_id: Mapped[str] = fk("albums.id", primary_key=True)
    position: Mapped[int]
    note: Mapped[str | None] = mapped_column(String(300))


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[str] = pk()
    reporter_id: Mapped[str] = fk("users.id")
    review_id: Mapped[str] = fk("reviews.id")
    reply_id: Mapped[str | None] = fk("review_replies.id", nullable=True)  # the report is about this reply
    reason: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(10), default="open")
    resolved_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()


class Listen(Base):
    __tablename__ = "listens"
    __table_args__ = (
        UniqueConstraint("user_id", "played_at", "track_title"),
        Index("ix_listens_user_time", "user_id", "played_at"),
    )
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id")
    artist_id: Mapped[str] = fk("artists.id")
    album_id: Mapped[str | None] = fk("albums.id", nullable=True)
    track_title: Mapped[str] = mapped_column(String(500))
    played_at: Mapped[datetime]
    source: Mapped[str] = mapped_column(String(16))
    duration_ms: Mapped[int | None]  # length of the track; Last.fm does not send it


class TasteProfile(Base):
    __tablename__ = "taste_profiles"
    user_id: Mapped[str] = fk("users.id", primary_key=True)
    tag_vector: Mapped[dict] = mapped_column(JSONB)
    diversity_index: Mapped[float]
    mainstream_score: Mapped[float]
    avg_score: Mapped[float]
    ratings_count: Mapped[int]
    computed_at: Mapped[datetime] = created()


class ImportJob(Base):
    __tablename__ = "import_jobs"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id", index=True)
    provider: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(10), default="queued")
    items_total: Mapped[int] = mapped_column(default=0)
    items_done: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = created()
    finished_at: Mapped[datetime | None]


class ApiRequestLog(Base):
    __tablename__ = "api_request_log"
    id: Mapped[str] = pk()
    provider: Mapped[str] = mapped_column(String(16))
    endpoint: Mapped[str] = mapped_column(String(120))
    status_code: Mapped[int]
    duration_ms: Mapped[int]
    from_cache: Mapped[bool]
    created_at: Mapped[datetime] = created()
