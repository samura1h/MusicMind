"""Genres chosen after the registration; for older accounts they are restored from the picked artists"""

import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from app.services.families import main_family

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

KEYS = {"Рок": "rock", "Поп": "pop", "Хіп-хоп": "hiphop", "Метал": "metal", "Інді": "indie",
        "Електронна": "electronic", "Джаз": "jazz", "R&B і соул": "rnb", "Панк": "punk", "Класична": "classical",
        "Фолк": "folk", "Блюз": "blues", "Реггі": "reggae", "Кантрі": "country", "K-pop": "kpop"}


def upgrade() -> None:
    op.add_column("users", sa.Column("genres", JSONB, nullable=False, server_default="[]"))
    db = op.get_bind()
    tags: dict[tuple[str, str], list[tuple[str, int]]] = {}
    for user, artist, tag, weight in db.execute(sa.text("""
            SELECT f.user_id, f.artist_id, t.name, x.weight FROM favourite_artists f
            JOIN artist_tags x ON x.artist_id = f.artist_id JOIN tags t ON t.id = x.tag_id
            ORDER BY f.user_id, f.position, x.weight DESC, t.name""")):
        tags.setdefault((user, artist), []).append((tag, weight))
    chosen: dict[str, list[str]] = {}
    for (user, _), own in tags.items():
        key = KEYS.get(main_family(own))
        if key and key not in chosen.setdefault(user, []):
            chosen[user].append(key)
    for user, keys in chosen.items():
        db.execute(sa.text("UPDATE users SET genres = CAST(:keys AS jsonb) WHERE id = :id"),
                   {"keys": json.dumps(keys), "id": user})


def downgrade() -> None:
    op.drop_column("users", "genres")
