"""Spotify is gone: its accounts, plays, tokens and album ids"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM listens WHERE source IN ('spotify', 'spotify_top', 'spotify_file')")
    for table in ("external_accounts", "import_jobs", "api_request_log"):
        op.execute(f"DELETE FROM {table} WHERE provider = 'spotify'")
    op.execute("UPDATE users SET avatar_url = NULL WHERE avatar_url LIKE 'https://i.scdn.co/%'")
    op.drop_table("listen_gaps")
    for column in ("access_token_enc", "refresh_token_enc", "expires_at"):
        op.drop_column("external_accounts", column)
    op.drop_column("albums", "spotify_id")


def downgrade() -> None:
    """Restores the structure, not the data."""
    op.add_column("albums", sa.Column("spotify_id", sa.String(22)))
    op.add_column("external_accounts", sa.Column("access_token_enc", sa.Text()))
    op.add_column("external_accounts", sa.Column("refresh_token_enc", sa.Text()))
    op.add_column("external_accounts", sa.Column("expires_at", sa.DateTime(timezone=True)))
    op.create_table(
        "listen_gaps",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_listen_gaps_user_id", "listen_gaps", ["user_id"])
