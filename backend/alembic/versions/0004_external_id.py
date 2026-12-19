"""external_accounts.external_id for "Sign in with Spotify" """

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("external_accounts", sa.Column("external_id", sa.String(128)))
    op.create_unique_constraint("uq_external_identity", "external_accounts", ["provider", "external_id"])


def downgrade() -> None:
    op.drop_constraint("uq_external_identity", "external_accounts")
    op.drop_column("external_accounts", "external_id")
