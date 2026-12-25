"""rating history, replies to reviews, notifications, album of the week, gaps in the listening history"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column("id", sa.String(36), primary_key=True)


def _fk(name: str, target: str, **kw) -> sa.Column:
    return sa.Column(name, sa.String(36), sa.ForeignKey(target, ondelete="CASCADE"), **{"nullable": False} | kw)


def _time(name: str, **kw) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), **{"nullable": False} | kw)


def upgrade() -> None:
    now = {"server_default": sa.func.now()}
    op.create_table("rating_history", _id(), _fk("user_id", "users.id"), _fk("album_id", "albums.id"),
                    sa.Column("score", sa.Numeric(2, 1), nullable=False), _time("rated_at"))
    op.create_index("ix_rating_history_user_album", "rating_history", ["user_id", "album_id"])
    op.create_table("review_replies", _id(), _fk("review_id", "reviews.id"), _fk("user_id", "users.id"),
                    sa.Column("body", sa.String(2000), nullable=False),
                    sa.Column("is_hidden", sa.Boolean(), nullable=False), _time("created_at", **now))
    op.create_index("ix_review_replies_review_id", "review_replies", ["review_id"])
    op.add_column("reports", _fk("reply_id", "review_replies.id", nullable=True))
    op.create_table("notifications", _id(), _fk("user_id", "users.id"),
                    sa.Column("kind", sa.String(16), nullable=False), _fk("actor_id", "users.id", nullable=True),
                    _fk("album_id", "albums.id"), _fk("reply_id", "review_replies.id", nullable=True),
                    _time("read_at", nullable=True), _time("created_at", **now),
                    sa.UniqueConstraint("user_id", "kind", "actor_id", "album_id", "reply_id", name="uq_notification",
                                        postgresql_nulls_not_distinct=True))
    op.create_index("ix_notifications_user_time", "notifications", ["user_id", "created_at"])
    op.create_table("weekly_albums", sa.Column("week", sa.Date(), primary_key=True), _fk("album_id", "albums.id"))
    op.create_table("listen_gaps", _id(), _fk("user_id", "users.id"), _time("started_at"), _time("ended_at"))
    op.create_index("ix_listen_gaps_user_id", "listen_gaps", ["user_id"])


def downgrade() -> None:
    op.drop_table("listen_gaps")
    op.drop_table("weekly_albums")
    op.drop_table("notifications")
    op.drop_column("reports", "reply_id")
    op.drop_table("review_replies")
    op.drop_table("rating_history")
