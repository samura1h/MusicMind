# MusicMind — платформа оцінювання музики (курсова робота)

Архітектура, схема БД, формули, API: docs/ARCHITECTURE.md. Вигляд інтерфейсу: DESIGN.md (замість розділу 7).

## Правила коду
- Шари бекенду: api/v1 -> services (логіка й формули) -> repositories. integrations/ — лише HTTP до зовнішніх API.
- Формули (2.1)-(2.7): backend/app/services/math_model.py і frontend/src/lib/model.ts мають давати однакові результати.
- MusicBrainz: User-Agent з MB_USER_AGENT, 1 запит/с. Last.fm: <= 5 запитів/с.
- У тестах жодних реальних запитів до зовнішніх API (respx).
- Секрети лише в .env. Тексти інтерфейсу українською; код, коментарі й коміти англійською.

## Команди
- docker compose up -d --build            # сайт на http://127.0.0.1:8080
- backend:  .venv/Scripts/python -m pytest ; .venv/Scripts/python -m ruff check .
- frontend: npm run dev ; npm run build
- e2e:      docker compose -f docker-compose.e2e.yml up -d --build --wait ; cd frontend ; npx playwright test   # окремий сайт на 8090
