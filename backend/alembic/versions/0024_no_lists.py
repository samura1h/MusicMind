"""Lists of albums are gone: favourite albums and the top 5 are enough"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("list_items")
    op.drop_table("lists")


def downgrade() -> None:
    def owner(table: str, column: str, **kwargs) -> sa.Column:
        return sa.Column(column, sa.String(36), sa.ForeignKey(f"{table}.id", ondelete="CASCADE"), **kwargs)

    op.create_table(
        "lists", sa.Column("id", sa.String(36), primary_key=True), owner("users", "user_id", nullable=False),
        sa.Column("title", sa.String(120), nullable=False), sa.Column("description", sa.String(1000), nullable=False),
        sa.Column("is_public", sa.Boolean(), nullable=False), sa.Column("is_ranked", sa.Boolean(), nullable=False))
    op.create_index("ix_lists_user_id", "lists", ["user_id"])
    op.create_table(
        "list_items", owner("lists", "list_id", primary_key=True), owner("albums", "album_id", primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False), sa.Column("note", sa.String(300)))
