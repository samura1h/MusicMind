"""Last.fm is gone, and with it the listening history: the popularity of albums comes from Deezer"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # the demo albums have only this number
    op.execute("UPDATE albums SET deezer_fans = lastfm_listeners WHERE deezer_fans = 0")
    op.drop_column("albums", "lastfm_listeners")
    op.drop_column("artists", "lastfm_listeners")
    op.drop_column("artists", "lastfm_playcount")
    for table in ("listens", "import_jobs", "external_accounts"):
        op.drop_table(table)


def downgrade() -> None:
    time = sa.DateTime(timezone=True)

    def owner(table: str = "users", column: str = "user_id", nullable: bool = False) -> sa.Column:
        return sa.Column(column, sa.String(36), sa.ForeignKey(f"{table}.id", ondelete="CASCADE"), nullable=nullable)

    op.create_table(
        "external_accounts", sa.Column("id", sa.String(36), primary_key=True), owner(),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("external_username", sa.String(128), nullable=False), sa.Column("last_sync_at", time),
        sa.UniqueConstraint("user_id", "provider"))
    op.create_table(
        "import_jobs", sa.Column("id", sa.String(36), primary_key=True), owner(),
        sa.Column("provider", sa.String(16), nullable=False), sa.Column("status", sa.String(10), nullable=False),
        sa.Column("items_total", sa.Integer(), nullable=False), sa.Column("items_done", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text()), sa.Column("started_at", time, server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", time))
    op.create_index("ix_import_jobs_user_id", "import_jobs", ["user_id"])
    op.create_table(
        "listens", sa.Column("id", sa.String(36), primary_key=True), owner(), owner("artists", "artist_id"),
        owner("albums", "album_id", nullable=True), sa.Column("track_title", sa.String(500), nullable=False),
        sa.Column("played_at", time, nullable=False), sa.Column("source", sa.String(16), nullable=False),
        sa.Column("duration_ms", sa.Integer()), sa.UniqueConstraint("user_id", "played_at", "track_title"))
    op.create_index("ix_listens_user_time", "listens", ["user_id", "played_at"])
    op.add_column("artists", sa.Column("lastfm_playcount", sa.Numeric(14, 0), nullable=False, server_default="0"))
    op.add_column("artists", sa.Column("lastfm_listeners", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("albums", sa.Column("lastfm_listeners", sa.Integer(), nullable=False, server_default="0"))
