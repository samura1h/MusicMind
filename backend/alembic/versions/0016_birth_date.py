"""Optional birth date"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("birth_date", sa.Date))


def downgrade() -> None:
    op.drop_column("users", "birth_date")
