"""Everybody gets an own album of the week"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "personal_weekly_albums",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("week", sa.Date, primary_key=True),
        sa.Column("album_id", sa.String(36), sa.ForeignKey("albums.id", ondelete="CASCADE"), nullable=False),
    )
    op.create_index("ix_personal_weekly_albums_album_id", "personal_weekly_albums", ["album_id"])


def downgrade() -> None:
    op.drop_table("personal_weekly_albums")
