"""album_stats counts album scores corrected by the ratings of songs (formula 2.8)"""

import importlib.util

from alembic import op

revision = "0006"
down_revision = "0005"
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
    GROUP BY a.id, g.c
"""
INDEX = "CREATE UNIQUE INDEX ix_album_stats_id ON album_stats (album_id)"


def upgrade() -> None:
    op.execute("DROP MATERIALIZED VIEW album_stats")
    op.execute(VIEW)
    op.execute(INDEX)


def downgrade() -> None:
    op.execute("DROP MATERIALIZED VIEW album_stats")
    _previous().upgrade()


def _previous():
    path = __file__.replace("0006_scores_with_tracks", "0002_album_stats")
    spec = importlib.util.spec_from_file_location("album_stats_0002", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
