"""album_stats materialized view: average, count and weighted rating (formula 2.1, m = 5)"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE MATERIALIZED VIEW album_stats AS
        WITH g AS (SELECT COALESCE(AVG(score), 0) AS c FROM ratings WHERE target_type = 'album')
        SELECT a.id AS album_id,
               COUNT(r.id) AS ratings_count,
               COALESCE(AVG(r.score), 0)::float AS avg_score,
               ((COALESCE(SUM(r.score), 0) + 5 * g.c) / (COUNT(r.id) + 5))::float AS weighted
        FROM albums a
        CROSS JOIN g
        LEFT JOIN ratings r ON r.target_type = 'album' AND r.target_id = a.id
        GROUP BY a.id, g.c
    """)
    op.execute("CREATE UNIQUE INDEX ix_album_stats_id ON album_stats (album_id)")


def downgrade() -> None:
    op.execute("DROP MATERIALIZED VIEW album_stats")
