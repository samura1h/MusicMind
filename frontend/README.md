# MusicMind — фронтенд

React 19 + TypeScript + Vite + Tailwind CSS 4. Дизайн-система «Нічна платівка» — [DESIGN.md](../DESIGN.md).

## Запуск

Потрібні Node.js 20.19+ або 22.12+ і бекенд: `docker compose up -d` у корені проєкту.

```bash
cd frontend
npm install
npm run dev        # http://127.0.0.1:5173
npm run build      # перевірка типів + збірка в dist/
npx playwright test   # потрібен тестовий сайт на 8090, див. ../README.md
```

Запити `/api` у режимі розробки йдуть на `http://127.0.0.1:8010` (`vite.config.ts`).

## Звідки дані

- `GET /api/v1/snapshot` віддає каталог, оцінки й підписки одним запитом; сторінки читають їх через `useDb()` з `src/api/db.ts`.
- Пісні, рецензії й історія оцінки приходять окремо, коли відкрито альбом (`src/api/details.ts`).
- Дії (оцінити, підписатися, написати рецензію) — у `src/store/app.ts`.
- «Не цікаво» і стан підходу зберігаються в localStorage, окремо для кожного акаунта.

Формули (2.1)–(2.7) у `src/lib/model.ts` мають давати ті самі результати, що `backend/app/services/math_model.py`.
Бал з урахуванням пісень (2.8) рахує сервер.

## Структура

```
src/
├── api/          клієнт REST API, типи, шар даних useDb()
├── components/   дизайн-система й блоки сторінок
├── lib/          формули, групи жанрів, форматування, картки «Топ 5» і року
├── pages/        сторінки
├── store/        стан (zustand)
└── styles/       токени @theme і базові стилі
e2e/              сценарії Playwright
```
