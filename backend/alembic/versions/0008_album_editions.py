"""editions of one album: albums.main_album_id; album_stats counts main editions only"""

import importlib.util

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

# 0.5 is TRACKS_WEIGHT of app/services/math_model.py; 5 is MIN_VOTES
VIEW = """
    CREATE MATERIALIZED VIEW album_stats AS
    WITH songs AS (
        SELECT t.album_id, r.user_id, COUNT(*) AS rated, AVG(r.score)::float AS mean
        FROM ratings r JOIN tracks t ON r.target_type = 'track' AND r.target_id = t.id
        GROUP BY t.album_id, r.user_id
    ), sizes AS (
        SELECT album_id, COUNT(*) AS total FROM tracks GROUP BY album_id
    ), scores AS (
        SELECT r.target_id AS album_id,
               COALESCE(r.score + 0.5 * s.rated / z.total * (s.mean - r.score), r.score)::float AS score
        FROM ratings r
        JOIN albums m ON m.id = r.target_id AND m.main_album_id IS NULL
        LEFT JOIN songs s ON s.album_id = r.target_id AND s.user_id = r.user_id
        LEFT JOIN sizes z ON z.album_id = r.target_id
        WHERE r.target_type = 'album'
    ), g AS (SELECT COALESCE(AVG(score), 0) AS c FROM scores)
    SELECT a.id AS album_id,
           COUNT(x.score) AS ratings_count,
           COALESCE(AVG(x.score), 0)::float AS avg_score,
           ((COALESCE(SUM(x.score), 0) + 5 * g.c) / (COUNT(x.score) + 5))::float AS weighted
    FROM albums a
    CROSS JOIN g
    LEFT JOIN scores x ON x.album_id = a.id
    WHERE a.main_album_id IS NULL
    GROUP BY a.id, g.c
"""
INDEX = "CREATE UNIQUE INDEX ix_album_stats_id ON album_stats (album_id)"
REVIEW_KEY = "reviews_user_id_album_id_key"


def upgrade() -> None:
    op.add_column("albums", sa.Column("main_album_id", sa.String(36),
                                      sa.ForeignKey("albums.id", ondelete="SET NULL"), nullable=True))
    op.create_index("ix_albums_main_album_id", "albums", ["main_album_id"])
    op.add_column("albums", sa.Column("merge_log", JSONB(), nullable=True))
    op.add_column("albums", sa.Column("keep_separate", sa.Boolean(), nullable=False, server_default="false"))
    op.drop_constraint(REVIEW_KEY, "reviews", type_="unique")
    op.create_unique_constraint(REVIEW_KEY, "reviews", ["user_id", "album_id"], deferrable=True, initially="IMMEDIATE")
    op.execute("DROP MATERIALIZED VIEW album_stats")
    op.execute(VIEW)
    op.execute(INDEX)


def downgrade() -> None:
    path = __file__.replace("0008_album_editions", "0006_scores_with_tracks")
    spec = importlib.util.spec_from_file_location("album_stats_0006", path)
    previous = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(previous)
    op.execute("DROP MATERIALIZED VIEW album_stats")
    op.drop_constraint(REVIEW_KEY, "reviews", type_="unique")
    op.create_unique_constraint(REVIEW_KEY, "reviews", ["user_id", "album_id"])
    for column in ("keep_separate", "merge_log", "main_album_id"):
        op.drop_column("albums", column)
    op.execute(previous.VIEW)
    op.execute(previous.INDEX)
