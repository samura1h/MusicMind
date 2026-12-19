# MusicMind — фронтенд

React 19 + TypeScript + Vite + Tailwind CSS 4. Темна дизайн-система «Нічна платівка» — див. `../DESIGN.md`.

## Запуск

Потрібен Node.js 20+.

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
npm run build      # перевірка типів + продакшн-збірка в dist/
```

## Демо-режим

Поки немає бекенду, усі дані беруться з `src/api/mock-data.ts`: назви альбомів, артисти й роки — реальні, а оцінки, рецензії, користувачі та кількість слухачів — згенеровані. Ваші оцінки, рецензії й підписки зберігаються в localStorage (скинути: Налаштування → Демо-дані).

Математична модель (формули 2.1–2.7 з ARCHITECTURE.md) уже працює на фронтенді: `src/lib/model.ts`. На бекенді ті самі формули мають бути в `services/math_model.py` з однаковими результатами.

## Як підключити бекенд

Сторінки читають дані лише через `useDb()` з `src/api/db.ts`. Для переходу на REST API:

1. `npm i @tanstack/react-query openapi-typescript` і згенерувати типи з `http://localhost:8000/openapi.json`.
2. Замінити функції в `src/api/db.ts` на хуки `useQuery` до ендпоінтів з розділу 6 ARCHITECTURE.md.
3. Видалити `mock-data.ts` і демо-стан у `src/store/app.ts`, залишивши там лише UI-стан.

Запити `/api` у режимі розробки проксіюються на `http://localhost:8000` (див. `vite.config.ts`).

## Структура

```
src/
├── api/          типи, демо-дані, шар даних useDb()
├── components/   дизайн-система: ui, RatingInput, Waveform, Cover, cards, charts, AppShell
├── lib/          math model, форматування (кома, множина, шкала оцінок)
├── pages/        12 екранів з розділу 7 ARCHITECTURE.md
├── store/        стан демо-режиму (zustand + localStorage)
└── styles/       токени @theme і базові стилі
```
