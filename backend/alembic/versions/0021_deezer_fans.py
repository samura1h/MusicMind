"""Popularity from Deezer for a site without a Last.fm key"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("albums", sa.Column("deezer_fans", sa.Integer, nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("albums", "deezer_fans")
