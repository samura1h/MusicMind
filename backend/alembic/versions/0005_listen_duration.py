"""listens.duration_ms: track length for the listening time statistics"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("listens", sa.Column("duration_ms", sa.Integer()))


def downgrade() -> None:
    op.drop_column("listens", "duration_ms")
