"""When the whole discography of an artist was looked up"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("artists", sa.Column("albums_loaded_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("artists", "albums_loaded_at")
