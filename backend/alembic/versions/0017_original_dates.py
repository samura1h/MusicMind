"""When the original release date of an album was looked up"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("albums", sa.Column("original_checked_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("albums", "original_checked_at")
