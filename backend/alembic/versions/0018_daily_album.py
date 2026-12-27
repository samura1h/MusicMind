"""Album of the day instead of the week; notifications without an album"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for old, new in (("weekly_albums", "daily_albums"), ("personal_weekly_albums", "personal_daily_albums")):
        op.rename_table(old, new)
        op.alter_column(new, "week", new_column_name="day")
    op.execute("ALTER INDEX ix_personal_weekly_albums_album_id RENAME TO ix_personal_daily_albums_album_id")
    op.alter_column("notifications", "album_id", existing_type=sa.String(36), nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE album_id IS NULL")
    op.alter_column("notifications", "album_id", existing_type=sa.String(36), nullable=False)
    op.execute("ALTER INDEX ix_personal_daily_albums_album_id RENAME TO ix_personal_weekly_albums_album_id")
    for old, new in (("weekly_albums", "daily_albums"), ("personal_weekly_albums", "personal_daily_albums")):
        op.alter_column(new, "day", new_column_name="week")
        op.rename_table(new, old)
