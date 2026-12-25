# MusicMind

Веб-платформа для оцінювання музики та аналізу музичних уподобань (курсова робота).
FastAPI + PostgreSQL + Redis + ARQ, React + TypeScript + Vite.

## Запуск

Потрібен Docker Desktop.

1. Скопіюйте `.env.example` у `.env` і заповніть ключі (див. нижче).
2. `docker compose up -d --build`
3. Відкрийте http://127.0.0.1:8080 (Swagger: http://127.0.0.1:8080/docs).

Демо-акаунти (пароль `SEED_PASSWORD`, типово `musicmind-demo`):
`sofia@example.com` (адмін), `marta@example.com` (модератор), `oleh@example.com`, `ihor@example.com`.
10 тестових слухачів з аватарками й оцінками (`anna`, `dmytro`, `olena`, `taras`, `yulia`, `maksym`, `iryna`, `bohdan`, `katya`, `artem`, усі `@example.com`, той самий пароль) додає `docker compose exec backend python -m app.testers`.
Сайт в інтернеті запускається інакше, без демо-даних: [docs/DEPLOY.md](docs/DEPLOY.md).

## Ключі зовнішніх API

Найпростіше для Spotify: запустіть `setup-spotify.ps1` (потрібен лише Client ID; секрет необов'язковий).
Вхід через Spotify і бібліотека працюють для акаунтів, доданих у User Management (до 5).
Чарти країн беруться з Apple Music і ключів не потребують.

**Spotify** (власнику застосунку потрібен Premium, до 5 користувачів):
1. https://developer.spotify.com/dashboard → Create app, API: Web API.
2. Redirect URI: `http://127.0.0.1:8080/api/v1/integrations/spotify/callback`
3. У User Management додайте email свого акаунта Spotify.
4. Client ID і Client secret запишіть у `SPOTIFY_CLIENT_ID` і `SPOTIFY_CLIENT_SECRET`.

**Last.fm** (необов'язково): https://www.last.fm/api/account/create → `LASTFM_API_KEY`.

**MusicBrainz**: ключ не потрібен; у `MB_USER_AGENT` впишіть свій email.

Після зміни `.env`: `docker compose up -d`.

Демо-альбоми вже мають обкладинки (iTunes, Deezer) і, де вдалося перевірити, плеєр Spotify.
Треклісти й дані MusicBrainz: `docker compose exec backend python -m app.seed --enrich`

## Резервна копія

Контейнер `backup` раз на день зберігає базу в `backups/` і тримає останні 7 копій. У копіях є адреси й хеші паролів,
тож папку не викладайте; якщо проєкт лежить в OneDrive, вона синхронізується туди.

```bash
docker compose exec backup sh /backup.sh once    # зробити копію зараз
# відновити (теперішні дані будуть замінені):
docker compose stop backend worker
docker compose exec backup sh -c 'pg_restore --clean --if-exists -d musicmind /backups/НАЗВА.dump'
docker compose start backend worker
```

## Видання альбомів

Нові альбоми об'єднуються самі під час імпорту. Перевірити весь каталог: `docker compose exec backend python -m app.merge_editions`
друкує, що з чим об'єднається, а з `--apply` робить це.

## Розробка

```bash
docker compose up -d                       # бекенд на http://127.0.0.1:8010
cd frontend && npm install && npm run dev  # http://127.0.0.1:5173
```
Spotify повертається на адресу з `FRONTEND_URL` (типово порт 8080). Щоб підключати його з dev-сервера,
замініть у `.env` порт 8080 на 5173 у `FRONTEND_URL` і `SPOTIFY_REDIRECT_URI` та додайте цей URI в Spotify.

## Тести

```bash
# бекенд (потрібна база з docker compose)
docker compose exec db createdb -U musicmind musicmind_test
cd backend && py -3.12 -m venv .venv && .venv/Scripts/pip install -e ".[dev]"
.venv/Scripts/python -m pytest
.venv/Scripts/locust -f locustfile.py --headless -u 100 -r 20 -t 1m -H http://127.0.0.1:8011   # сайт з docker-compose.e2e.yml
# E2E: окремий сайт на порту 8090 з демо-даними, справжньої бази не чіпає
cd .. && docker compose -f docker-compose.e2e.yml up -d --build --wait
cd frontend && npx playwright install chromium && npx playwright test
cd .. && docker compose -f docker-compose.e2e.yml down
```

Результати тестів: [docs/test-results.md](docs/test-results.md).

## Відмінності від docs/ARCHITECTURE.md (врахувати в записці)

- Дизайн — за DESIGN.md (темна тема, шрифт Onest), React 19.
- Фронтенд отримує дані одним запитом `GET /api/v1/snapshot` і зберігає їх у Zustand; TanStack Query,
  openapi-typescript, react-hook-form, zod і dnd-kit не використані (порядок у списку змінюється кнопками).
- Знімок не містить пісень і текстів рецензій: їх віддає `GET /albums/{id}/details`, коли відкрито альбом.
- Формула (2.5) нормується між найменш і найбільш популярним альбомом: `(lg L - lg Lmin) / (lg Lmax - lg Lmin)`.
- У формулі (2.6) косинус рахується лише за додатними компонентами профілю.
- PDF-звіт формує fpdf2, а не WeasyPrint.
- Дані seed вигадані (оцінки, рецензії, слухачі, історія); назви альбомів і артистів справжні.
- Рекомендації: після імпорту воркер бере жанри виконавців з MusicBrainz (запасне джерело — iTunes) і додає
  альбоми схожих артистів із Deezer. Прослухані й оцінені альбоми не радяться.
