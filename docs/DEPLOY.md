# Сайт в інтернеті

Потрібні: сервер з Ubuntu (2 vCPU, 4 ГБ пам'яті, 20 ГБ диска), домен і Docker на сервері.
HTTPS-сертифікат сайт отримує й оновлює сам (Caddy). База, Redis і бекенд назовні не відкриті.

## 1. Домен
У реєстратора домену створіть запис `A`, наприклад `music.example.com`, з адресою сервера. На сервері відкрийте порти 80 і 443.

## 2. Файл `.env` на сервері
Скопіюйте `.env.example` і впишіть **нові** значення, а не ті, що на вашому комп'ютері:

```
DOMAIN=music.example.com
SECRET_KEY=            # python3 -c "import secrets; print(secrets.token_urlsafe(48))"
POSTGRES_PASSWORD=     # ще один випадковий рядок, лише літери й цифри
SPOTIFY_CLIENT_ID=
SPOTIFY_CLIENT_SECRET=
LASTFM_API_KEY=
MB_USER_AGENT=MusicMind/1.0 (ваша адреса)
```

З типовим `SECRET_KEY` публічний сайт не запуститься. `POSTGRES_PASSWORD` діє лише для нової бази, тож задайте його до першого запуску.

## 3. Spotify
У [кабінеті розробника](https://developer.spotify.com/dashboard) додайте Redirect URI
`https://music.example.com/api/v1/integrations/spotify/callback`. Стару адресу з `127.0.0.1` можна лишити для роботи вдома.
Поки застосунок у режимі розробки, увійти через Spotify зможуть лише до 5 людей з User Management. Звичайна реєстрація працює для всіх.

## 4. Запуск

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

База буде порожня: демо-акаунти на публічному сайті не створюються. Зареєструйтесь і дайте собі права модератора:

```bash
docker compose exec backend python -m app.accounts moderator ВАШ_НІК
```

## 5. Перенести свої дані (необов'язково)
Скопіюйте останній файл з `backups/` на сервер у таку саму папку і **до** відкриття сайту людям виконайте:

```bash
docker compose stop backend worker
docker compose exec backup sh -c 'pg_restore --clean --if-exists -d musicmind /backups/НАЗВА.dump'
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
docker compose exec backend python -m app.accounts lock-demo
```

`lock-demo` обов'язковий: разом з даними переїдуть тестові акаунти, пароль яких є в цьому репозиторії. Після команди
в них ніхто не ввійде, а їхні оцінки лишаться. Spotify кожному доведеться підключити ще раз: токени зашифровані старим `SECRET_KEY`.

## 6. Перевірка
- `https://music.example.com` відкривається із замком у рядку адреси, а `http://` веде на `https://`.
- `sofia@example.com` зі старим паролем не входить.
- У меню браузера на телефоні є «Додати на головний екран», і сайт відкривається на весь екран.
- Наступного дня в `backups/` є нова копія. Час від часу забирайте її з сервера.
