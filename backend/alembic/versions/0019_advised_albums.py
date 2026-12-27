"""Albums found for one person: other people's music does not get into their recommendations"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "advised_albums",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("album_id", sa.String(36), sa.ForeignKey("albums.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_index("ix_advised_albums_album_id", "advised_albums", ["album_id"])


def downgrade() -> None:
    op.drop_table("advised_albums")
