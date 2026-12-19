"""albums.spotify_id for the embedded player"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("albums", sa.Column("spotify_id", sa.String(22)))


def downgrade() -> None:
    op.drop_column("albums", "spotify_id")
