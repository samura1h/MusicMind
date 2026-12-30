"""Sign-in through other services is gone, so external_accounts.external_id is not needed"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_external_identity", "external_accounts")
    op.drop_column("external_accounts", "external_id")


def downgrade() -> None:
    op.add_column("external_accounts", sa.Column("external_id", sa.String(128)))
    op.create_unique_constraint("uq_external_identity", "external_accounts", ["provider", "external_id"])
