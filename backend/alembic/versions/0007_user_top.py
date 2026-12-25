"""users.top: the five albums and songs of the profile card"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("top", JSONB(), nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("users", "top")
