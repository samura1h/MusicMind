import { expect, test, type Page } from "@playwright/test";

const stamp = Date.now().toString(36);
const password = "password123";

// Дискографії сайт добирає з Deezer: у тестах цей запит підмінено
test.beforeEach(({ page }) => page.route("**/api/v1/artists/*/albums", (r) => r.fulfill({ json: { added: 0 } })));

async function register(page: Page, name: string) {
  await page.goto("/register");
  await page.getByLabel("Email").fill(`${name}@example.com`);
  await page.getByLabel("Пароль").fill(password);
  await page.getByRole("button", { name: "Зареєструватися", exact: true }).click();
  await page.getByRole("button", { name: "Пропустити" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(name);
}

async function openAlbum(page: Page, title: string) {
  await page.goto(`/search?q=${encodeURIComponent(title)}`);
  await page.getByRole("link", { name: new RegExp(title) }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
}

test("реєстрація → пошук → оцінка → рецензія", async ({ page }) => {
  await register(page, `e2e_rate_${stamp}`);
  await openAlbum(page, "Loveless");
  await page.getByRole("slider", { name: "Альбом загалом" }).press("End");
  await expect(page.getByRole("slider", { name: "Альбом загалом" })).toHaveAttribute("aria-valuenow", "5");
  await page.getByRole("button", { name: "Написати рецензію" }).click();
  const body = `Перевірка ${stamp}: слухаю від першого до останнього треку.`;
  await page.getByRole("textbox", { name: /Ваша рецензія/ }).fill(body);
  await page.getByRole("button", { name: "Опублікувати" }).click();
  const mine = page.getByRole("article").filter({ hasText: body });
  await expect(mine).toBeVisible();
  await expect(page.getByRole("button", { name: "Видалити", exact: true })).toHaveCount(1); // чужі видалити не можна
  page.once("dialog", (d) => d.accept());
  await mine.getByRole("button", { name: "Видалити" }).click();
  await expect(mine).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("slider", { name: "Альбом загалом" })).toHaveAttribute("aria-valuenow", "5");
  await expect(mine).toHaveCount(0);
  await page.goto("/me/taste");
  const cover = page.getByRole("link", { name: "Loveless, My Bloody Valentine" });
  const still = await cover.locator("span").first().getAttribute("style");
  await cover.hover();
  await expect(cover.locator("span").first()).not.toHaveAttribute("style", still!);
  await expect(page.getByLabel("Мої оцінки в цифрах")).toContainText("Альбомів оцінено1");
  const genres = page.locator("section", { has: page.getByRole("heading", { name: "Оцінки за жанрами" }) });
  await expect(genres.getByRole("listitem")).toHaveText(["Інді1сер. 5,0"]);
  // Дата народження необов'язкова: її можна додати тут, а прибрати в налаштуваннях
  const life = page.getByRole("region", { name: "Музика вашого життя" });
  await life.getByLabel("Дата народження").fill("1999-05-04");
  await life.getByRole("button", { name: "Зберегти" }).click();
  await expect(life).toContainText("До вас");
  await page.goto("/settings");
  await expect(page.getByLabel("Дата народження")).toHaveValue("1999-05-04");
  await page.getByLabel("Дата народження").fill("");
  await page.getByRole("button", { name: "Зберегти", exact: true }).click();
  await expect(page.getByText("Профіль збережено")).toBeVisible();
  await page.goto("/me/taste");
  await expect(life.getByRole("button", { name: "Зберегти" })).toBeVisible();
});

test("після реєстрації вибираємо жанр і виконавців, і з'являються поради", async ({ page }) => {
  await page.route("**/api/v1/genres/indie/artists", (r) => r.fulfill({ json: [
    { deezer: 399, name: "Radiohead", imageUrl: null }, { deezer: 569, name: "The Strokes", imageUrl: null }] }));
  await page.goto("/register");
  await expect(page.getByText(/Spotify|Last\.fm/)).toHaveCount(0); // лише email і пароль
  await page.getByLabel("Email").fill(`e2e_pick_${stamp}@example.com`);
  await page.getByLabel("Пароль").fill(password);
  await page.getByRole("button", { name: "Зареєструватися", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Яка музика вам подобається?" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Далі" })).toBeDisabled();
  await page.getByRole("button", { name: "Інді та альтернатива" }).click();
  await page.getByRole("button", { name: "Далі" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Кого ви любите слухати?" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Готово" })).toBeDisabled();
  await page.getByRole("button", { name: "Radiohead", exact: true }).click();
  await expect(page.getByRole("button", { name: "Radiohead", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Готово" }).click();
  const recs = page.locator("section", { has: page.getByRole("heading", { name: "Радить MusicMind" }) });
  await expect(recs.getByRole("link").nth(1)).toBeVisible(); // перше посилання — «Усі рекомендації»
  await expect(page.getByText("Оцініть, якщо слухали, або пропустіть")).toBeVisible(); // оцінити теж пропонуємо дібране для людини
  await expect(page.getByText("Дібрано для вас за вашими жанрами")).toBeVisible();
  await expect(page.getByRole("link", { name: "Для вас" })).toHaveCount(0);
  await page.goto("/me/taste");
  await expect(page.getByText(/Схоже на Radiohead|Популярне в жанрі|Бо вам подобається/).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Радить MusicMind" })).toBeVisible();
  await expect(page.getByText(/Підключити Last\.fm|Профіль смаку ще порожній/)).toHaveCount(0);
  await expect(page.getByRole("link", { name: /статистика|Підсумки року/i })).toHaveCount(0);
  await page.goto("/me/artists");
  await expect(page.getByRole("button", { name: "Прибрати: Radiohead" })).toBeVisible();
});

test("профіль за основними жанрами, а оцінка в чарті та сама, що на шкалі", async ({ page }) => {
  await register(page, `e2e_two_${stamp}`);
  let loveless = "";
  await page.route("**/api/v1/snapshot", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const album = data.albums.find((a: { title: string }) => a.title === "Loveless");
    loveless = album.id;
    if (data.me) data.me.genres = ["pop", "hiphop"];
    data.ratings = [{ id: "r", userId: data.me?.id, albumId: album.id, score: 5, value: 4.7, date: "2026-12-29" }];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/me/taste");
  const radar = page.getByRole("region", { name: "Жанровий профіль" }).getByRole("img", { name: /^Профіль смаку/ });
  await expect(radar).toHaveCount(1);
  await expect(radar).toHaveAttribute("aria-label", /: Інді 100, Поп \d+,.*Хіп-хоп 0/); // вибрані жанри є завжди
  await page.goto("/charts?tab=local");
  const first = page.getByRole("list", { name: "Перша трійка" }).getByRole("listitem").first();
  await expect(first.locator(`a[href="/album/${loveless}"]`).first()).toBeVisible();
  await expect(first.getByText("4,7", { exact: true })).toHaveCount(2); // плитка на обкладинці та власна шкала
  await expect(first.getByText("5,0", { exact: true })).toHaveCount(0);
  await expect(page.getByText(/середня/)).toHaveCount(0);
});

test("сайт і сервер радять людині те саме й у тому самому порядку", async ({ page }) => {
  for (const name of ["sofia", "marta"]) {
    await page.context().clearCookies();
    await page.goto("/login");
    await page.getByLabel("Email").fill(`${name}@example.com`);
    await page.getByLabel("Пароль").fill("musicmind-demo");
    await page.getByRole("button", { name: "Увійти", exact: true }).click();
    await expect(page).not.toHaveURL(/login/);
    await expect(async () => { // інші тести саме зараз можуть додавати оцінки
      const answer = page.waitForResponse("**/api/v1/snapshot");
      await page.goto("/me/taste");
      const headers = { authorization: (await (await answer).request().allHeaders()).authorization };
      const { items } = await (await page.request.get("/api/v1/recommendations", { headers })).json();
      const shown = page.getByRole("region", { name: "Радить MusicMind" }).getByRole("listitem");
      expect(items.length).toBeGreaterThan(3);
      await expect(shown).toHaveCount(Math.min(items.length, 12)); // решта — за кнопкою «Показати ще»
      const titles = await shown.locator("a.block.truncate.font-semibold").allTextContents();
      expect(titles).toEqual(items.slice(0, 12).map((x: { title: string }) => x.title));
    }).toPass({ timeout: 30_000 });
  }
});

test("жанри поділені на групи, у групі є піджанри й артисти", async ({ page }) => {
  await page.goto("/search");
  await page.getByRole("link", { name: /^Інді/ }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Інді" })).toBeVisible();
  const subs = page.getByRole("list", { name: "Піджанри" });
  await expect(subs.getByRole("button", { name: /metal|hip hop/ })).toHaveCount(0);
  await subs.getByRole("button", { name: /^shoegaze/ }).click();
  await expect(page.getByRole("link", { name: /Loveless/ }).first()).toBeVisible();
  await expect(page.getByRole("tab", { name: /Люди/ })).toHaveCount(0);
  await page.getByRole("tab", { name: /^Артисти [1-9]/ }).click();
  await expect(page.getByRole("link", { name: /Slowdive/ })).toBeVisible();
  await page.goto("/search?q=Loveless"); // порожніх вкладок немає
  await expect(page.getByRole("link", { name: /Loveless/ }).first()).toBeVisible();
  await expect(page.getByRole("tab", { name: / 0$/ })).toHaveCount(0);
  await page.goto("/search?q=marta&tab=artists"); // порожня вкладка веде туди, де є результати
  await expect(page.getByRole("link", { name: /@marta/ })).toBeVisible();
});

test("налаштування: перегляд змінюється одразу, зберігаємо лише зміни", async ({ page }) => {
  const name = `e2e_set_${stamp}`;
  await register(page, name);
  await page.goto("/settings");
  const preview = page.getByRole("region", { name: "Так вас бачать інші" });
  const save = page.getByRole("button", { name: "Зберегти", exact: true });
  await expect(save).toBeDisabled();
  await page.getByLabel("Ім'я").fill("Нічний слухач");
  await page.getByLabel("Про себе").fill("Платівки після опівночі");
  await expect(preview).toContainText("Нічний слухач");
  await expect(preview).toContainText("Платівки після опівночі");
  await page.getByRole("button", { name: "Скасувати" }).click();
  await expect(preview).not.toContainText("Нічний слухач");
  await page.getByLabel("Ім'я").fill("Нічний слухач");
  await save.click();
  await expect(page.getByText("Профіль збережено")).toBeVisible();
  await expect(save).toBeDisabled();
  await page.reload();
  await expect(page.getByLabel("Ім'я")).toHaveValue("Нічний слухач");
  await expect(page.getByText(`${name}@example.com`)).toBeVisible();
});

test("виконавців не можна додати до улюблених сердечком", async ({ page }) => {
  await register(page, `e2e_heart_${stamp}`);
  await page.goto("/search?q=Slowdive&tab=artists");
  await page.getByRole("main").getByRole("link", { name: "Slowdive" }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: "Slowdive" })).toBeVisible();
  await expect(page.getByRole("button", { name: /улюблен/i })).toHaveCount(0);
});

test("аватарка: завантажити, побачити в профілі, прибрати", async ({ page }) => {
  const name = `e2e_photo_${stamp}`;
  await register(page, name);
  await page.goto("/settings");
  await expect(page.getByText("Last.fm")).toHaveCount(0);
  await page.getByLabel("Фото профілю").setInputFiles("public/icon-512.png");
  await expect(page.getByText("Фото оновлено")).toBeVisible();
  await page.goto(`/u/${name}`);
  const photo = page.getByRole("main").locator('img[src*="/avatar?v="]').first();
  await expect(photo).toBeVisible();
  expect(await photo.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(512);
  await page.goto("/settings");
  await page.getByLabel("Фото профілю").setInputFiles({ name: "x.png", mimeType: "image/png", buffer: Buffer.from("not a picture") });
  await expect(page.getByText(/Не вдалося відкрити фото/)).toBeVisible();
  await page.getByRole("button", { name: "Прибрати", exact: true }).click();
  await expect(page.getByRole("button", { name: "Завантажити фото" })).toBeVisible();
});

test("скарга на рецензію → модератор приховує", async ({ page, browser }) => {
  await register(page, `e2e_report_${stamp}`);
  await openAlbum(page, "Souvlaki");
  await page.getByRole("slider", { name: "Альбом загалом" }).press("Home");
  await expect(page.getByRole("slider", { name: "Альбом загалом" })).toHaveAttribute("aria-valuenow", "0.5");
  await page.getByRole("button", { name: "Написати рецензію" }).click();
  const body = `Спам для перевірки модерації ${stamp}.`;
  await page.getByRole("textbox", { name: /Ваша рецензія/ }).fill(body);
  await page.getByRole("button", { name: "Опублікувати" }).click();
  const mine = page.getByRole("article").filter({ hasText: body });
  await expect(mine).toBeVisible();
  await expect(mine.getByRole("button", { name: "Поскаржитися" })).toHaveCount(0); // на свою рецензію не скаржаться

  const reader = await (await browser.newContext()).newPage();
  await register(reader, `e2e_reader_${stamp}`);
  await openAlbum(reader, "Souvlaki");
  reader.once("dialog", (d) => d.accept("спам"));
  await reader.getByRole("article").filter({ hasText: body }).getByRole("button", { name: "Поскаржитися" }).click();
  await expect(reader.getByText("Скаргу надіслано")).toBeVisible();

  const moderator = await (await browser.newContext()).newPage();
  await moderator.goto("/login");
  await moderator.getByLabel("Email").fill("marta@example.com");
  await moderator.getByLabel("Пароль").fill(process.env.SEED_PASSWORD ?? "musicmind-demo");
  await moderator.getByRole("button", { name: "Увійти", exact: true }).click();
  await expect(moderator.getByRole("heading", { level: 1 })).toContainText("Марта");
  await moderator.goto("/admin");
  await moderator.getByRole("row").filter({ hasText: body }).getByRole("button", { name: "Приховати рецензію" }).click();
  await expect(moderator.getByText("Рецензію приховано")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("article").filter({ hasText: body })).toHaveCount(0);
});

test("гість не може оцінити", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  for (const path of ["/", "/charts", "/charts?tab=local", "/search?q=a", "/me/taste", "/settings", "/u/sofia"]) {
    await page.goto(path);
    await expect(page.locator("main")).toBeVisible();
  }
  await openAlbum(page, "Loveless");
  await page.getByRole("slider", { name: "Альбом загалом" }).press("End");
  await expect(page).toHaveURL(/\/login$/);
  expect(errors).toEqual([]);
});

test("гості бачать порожню стрічку друзів, а посилання на друга копіює лише учасник", async ({ page }) => {
  await page.goto("/");
  const panel = page.getByRole("complementary", { name: "Оцінки друзів" });
  await expect(panel.getByText("Підпишіться на друга")).toBeVisible();
  await expect(panel.getByRole("button", { name: "Запросити друга" })).toHaveCount(0);
  await pretend(page, () => "me");
  await page.reload();
  await expect(panel.getByRole("button", { name: "Запросити друга" })).toBeVisible();
});

/** Вхід і знімок підмінені: справжні дані каталогу, вигаданий користувач. */
async function pretend(page: Page, id: () => string) {
  await page.route("**/api/v1/auth/refresh", (r) => r.fulfill({ json: { access_token: "fake" } }));
  await page.route("**/api/v1/snapshot", async (route) => {
    const headers = { ...route.request().headers() };
    delete headers.authorization;
    const response = await route.fetch({ headers });
    const data = await response.json();
    data.me = { id: id(), username: id(), displayName: id(), email: "me@example.com", role: "user", joined: "2026-01-01", hue: 200, favorites: [] };
    data.users.push(data.me);
    await route.fulfill({ response, json: data });
  });
}

test("«Хочу послухати» зберігається в акаунті: інший браузер бачить, інша людина ні", async ({ page, browser }) => {
  const name = `e2e_want_${stamp}`;
  await register(page, name);
  await openAlbum(page, "Loveless");
  const want = page.getByRole("button", { name: "Хочу послухати" });
  await want.click();
  await expect(want).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Додано до «Хочу послухати»")).toBeVisible();

  const other = await (await browser.newContext({ viewport: { width: 390, height: 844 } })).newPage();
  await other.goto("/login");
  await other.getByLabel("Email").fill(`${name}@example.com`);
  await other.getByLabel("Пароль").fill(password);
  const [answer] = await Promise.all([other.waitForResponse("**/api/v1/auth/login"), other.getByRole("button", { name: "Увійти", exact: true }).click()]);
  expect(answer.status()).toBe(200);
  await expect(other.getByRole("heading", { level: 1 })).toContainText(name, { timeout: 15_000 });
  // Список старої версії, збережений у цьому браузері, переходить на сервер
  const souvlaki = await other.evaluate(async () => {
    const { albums } = await (await fetch("/api/v1/snapshot")).json();
    const id = albums.find((a: { title: string }) => a.title === "Souvlaki").id;
    const saved = JSON.parse(localStorage.getItem("musicmind")!);
    saved.state.wantToListen = [id];
    localStorage.setItem("musicmind", JSON.stringify(saved));
    return id;
  });
  await other.goto(`/u/${name}`);
  const tab = other.getByRole("tab", { name: "Хочу послухати" });
  await tab.click();
  await expect(other.getByRole("tab", { name: "Рецензії" })).toBeInViewport({ ratio: 1 });
  const main = other.getByRole("main");
  await expect(main.getByRole("link", { name: /Loveless/ })).toBeVisible();
  await expect(main.locator(`a[href="/album/${souvlaki}"]`)).toBeVisible();
  await expect.poll(() => other.evaluate(() => JSON.parse(localStorage.getItem("musicmind")!).state.wantToListen)).toEqual([]);
  for (const title of ["Loveless", "Souvlaki"]) await other.getByRole("button", { name: `Прибрати: ${title}` }).click();
  await expect(other.getByText("Збережених альбомів ще немає")).toBeVisible();
  await other.waitForLoadState("networkidle");
  await other.goto("/u/sofia");
  await expect(other.getByRole("tab", { name: "Улюблені" })).toBeVisible();
  await expect(tab).toHaveCount(0);
  await page.reload();
  await expect(want).toHaveAttribute("aria-pressed", "false");
  await other.context().close();
});

test("10 альбомів з піснями, а потім екран «Це все»", async ({ page }) => {
  const scores = new Map<string, number>();
  let heard: string[] = [];
  await page.route("**/api/v1/auth/refresh", (r) => r.fulfill({ json: { access_token: "fake" } }));
  await page.route("**/api/v1/snapshot", async (route) => {
    const headers = { ...route.request().headers() };
    delete headers.authorization;
    const response = await route.fetch({ headers });
    const data = await response.json();
    data.me = { id: "me", username: "me", displayName: "me", email: "me@example.com", role: "user", joined: "2026-01-01", hue: 200, favorites: [] };
    data.users.push(data.me);
    heard = data.albums.slice(0, 12).map((a: { id: string }) => a.id);
    // Поради в цьому ж порядку: один жанр на всіх, різні артисти, популярність спадає
    const tags = [{ tag: "мій жанр", weight: 100 }];
    data.artists.forEach((a: { similar: unknown[] }) => { a.similar = []; });
    data.albums.slice(0, 12).forEach((a: object, i: number) => Object.assign(a, { artistId: data.artists[i].id, tags, listeners: 10 ** (14 - i) }));
    data.artists[12].tags = tags;
    data.favouriteArtists = [data.artists[12].id];
    data.advised = heard;
    for (const a of data.albums) a.trackCount = 2;
    const mine = [...scores].map(([id, score]) => ({ id: `r-${id}`, target: id, score }));
    data.ratings = mine.filter((r) => heard.includes(r.target)).map((r) => ({ id: r.id, userId: "me", albumId: r.target, score: r.score, value: 4.25, date: "2026-12-24" }));
    data.trackRatings = mine.filter((r) => !heard.includes(r.target)).map((r) => ({ id: r.id, trackId: r.target, albumId: r.target.slice(0, -2), score: r.score }));
    await route.fulfill({ response, json: data });
  });
  await page.route("**/api/v1/albums/*/details", (route) => {
    const id = route.request().url().split("/").at(-2);
    return route.fulfill({ json: { id, reviews: [], history: [], tracks: [1, 2].map((n) => ({ id: `${id}-${n}`, position: n, title: `Пісня ${n}` })) } });
  });
  await page.route("**/api/v1/ratings", (route) => {
    const body = route.request().postDataJSON();
    scores.set(body.target_id, body.score);
    return route.fulfill({ json: {} });
  });
  await page.clock.install({ time: new Date("2026-12-24T09:00:00Z") });
  await page.goto("/");
  await expect(page.getByText("Альбом 1 з 10")).toBeVisible();
  // Пісні: 5 і 4 дають альбому 4,5
  const first = page.getByRole("slider", { name: "Оцінка пісні Пісня 1" });
  await expect(first).toBeHidden(); // оцінювати пісні необов'язково
  await page.getByRole("button", { name: "Оцінити пісні" }).click();
  await first.getByRole("button", { includeHidden: true }).nth(8).hover();
  await expect(page.getByText("4,5 · Чудово")).toBeVisible();
  await first.press("End");
  await expect(page.getByText("Оцінено 1 пісню з 2, середня 5,0")).toBeVisible();
  await expect(page.getByText("Оцініть альбом загалом, щоб пісні вплинули")).toBeVisible();
  const second = page.getByRole("slider", { name: "Оцінка пісні Пісня 2" });
  await second.getByRole("button", { includeHidden: true }).nth(7).click();
  await page.getByRole("button", { name: "Поставити альбому 4,5" }).click();
  const whole = page.getByRole("slider", { name: "Альбом загалом" });
  await expect(whole).toHaveAttribute("aria-valuenow", "4.5");
  await expect(page.getByTestId("my-score")).toHaveText("4,3"); // підсумковий бал великою плиткою, а не 4,5 зі шкали
  await expect(page.getByText("Альбом 4,5 + пісні 4,5 (2 з 2)")).toBeVisible();
  await page.getByRole("button", { name: "Сховати оцінки пісень" }).click();
  await expect(first).toBeHidden();
  await page.goto(`/album/${heard[0]}`); // на сторінці альбому шкали відкриті одразу, але їх можна сховати
  await expect(first).toHaveAttribute("aria-valuenow", "5");
  await page.getByRole("button", { name: "Сховати оцінки пісень" }).click();
  await expect(first).toBeHidden();
  await expect(page.getByLabel("Ваша оцінка 5,0")).toBeVisible();
  await page.goto("/");
  await page.reload(); // підхід не починається спочатку
  await expect(page.getByText("Альбом 2 з 10")).toBeVisible();
  // «Назад»: до випадково пропущеного, далі до вже оціненого, і знову вперед
  const name = page.locator("#next-title"), back = page.getByRole("button", { name: "Назад" });
  const second2 = await name.innerText();
  await page.getByRole("button", { name: "Пропустити" }).click();
  await expect(name).not.toHaveText(second2);
  await expect(page.getByText("Альбом 3 з 10")).toBeVisible(); // пропуск теж просуває підхід
  await expect(page.getByText("1 оцінено · 1 без оцінки")).toBeVisible();
  await back.click();
  await expect(name).toHaveText(second2);
  await back.click();
  await expect(page.getByText("Альбом 1 з 10")).toBeVisible();
  await expect(whole).toHaveAttribute("aria-valuenow", "4.5");
  await expect(back).toHaveCount(0); // далі назад нікуди
  await page.getByRole("button", { name: "Далі" }).click();
  await expect(name).toHaveText(second2);
  for (let n = 2; n <= 10; n++) {
    await expect(page.getByText(`Альбом ${n} з 10`)).toBeVisible();
    const next = page.getByRole("button", { name: n === 10 ? "Завершити" : "Далі" });
    await whole.press("End");
    await expect(whole).toHaveAttribute("aria-valuenow", "5");
    await next.click();
  }
  await expect(page.getByRole("heading", { name: "Це все!" })).toBeVisible();
  await expect(page.getByText("Ви оцінили 10 альбомів")).toBeVisible();
  await back.click(); // і з підсумку можна повернутися до останнього альбому
  await expect(page.getByText("Альбом 10 з 10")).toBeVisible();
  await page.getByRole("button", { name: "Завершити" }).click();
  await expect(page.getByRole("link", { name: /ваш бал 4,3$/ })).toHaveCount(10); // підсумковий бал, а не «5,0» зі шкали
  const next = await page.evaluate(() => new Date("2026-12-24T12:00:00Z").toLocaleTimeString("uk-UA", { hour: "2-digit", minute: "2-digit" }));
  await expect(page.getByText(`Підбір оновиться о ${next}`)).toBeVisible();
  await page.clock.fastForward("03:01:00"); // новий підбір з'являється сам
  await expect(page.getByText("Альбом 1 з 10")).toBeVisible();
  // У підсумку видно, що оцінено, а що ні; до пропущеного можна повернутися
  await whole.press("End");
  await page.getByRole("button", { name: "Далі" }).click();
  await expect(page.getByText("Альбом 2 з 10")).toBeVisible();
  const missed = await name.innerText();
  await page.getByRole("button", { name: "Пропустити" }).click();
  await expect(page.getByText("Ви оцінили 1 альбом")).toBeVisible();
  await page.getByRole("button", { name: `Оцінити ${missed}`, exact: true }).click();
  await expect(name).toHaveText(missed);
  // Оцінка просто з дискографії, без відкриття альбому
  await page.goto(`/album/${heard[11]}`);
  await expect(page.getByTestId("my-score")).toHaveText("–");
  const title = await page.getByRole("heading", { level: 1 }).innerText();
  const search = page.waitForRequest((r) => r.method() === "POST" && /\/artists\/[^/]+\/albums$/.test(r.url()));
  await page.locator('main a[href^="/artist/"]').first().click();
  await search;
  await expect(page.getByText("Концертні записи не додаються")).toBeVisible();
  const quick = page.getByRole("slider", { name: `Ваша оцінка альбому ${title}`, exact: true });
  await quick.press("End");
  await expect(quick).toHaveAttribute("aria-valuenow", "5");
});

test("за підхід не більше двох альбомів одного артиста", async ({ page }) => {
  await pretend(page, () => "me");
  await page.route("**/api/v1/snapshot", async (route) => {
    const headers = { ...route.request().headers() };
    delete headers.authorization;
    const response = await route.fetch({ headers });
    const data = await response.json();
    data.me = { id: "me", username: "me", displayName: "me", email: "me@example.com", role: "user", joined: "2026-01-01", hue: 200, favorites: [], genres: ["rock"] };
    data.users.push(data.me);
    // Сім найпопулярніших альбомів — одного артиста, решта — різних
    const tags = [{ tag: "rock", weight: 100 }];
    data.albums.forEach((a: object, i: number) => Object.assign(a, { artistId: data.artists[i < 7 ? 0 : i - 6].id, tags, listeners: 10 ** (12 - i / 4) }));
    data.artists.forEach((a: { similar: unknown[] }) => { a.similar = []; });
    data.artists[23].tags = tags;
    data.favouriteArtists = [data.artists[23].id];
    data.ratings = [];
    await route.fulfill({ response, json: data });
  });
  await page.goto("/");
  const artists: string[] = [];
  for (let n = 1; n <= 10; n++) {
    await expect(page.getByText(`Альбом ${n} з 10`)).toBeVisible();
    artists.push(await page.locator('section[aria-labelledby="next-title"] a[href^="/artist/"]').innerText());
    await page.getByRole("button", { name: "Пропустити" }).click();
  }
  const times = artists.map((x) => artists.filter((y) => y === x).length);
  expect(Math.max(...times)).toBe(2);
});

test("аватарка, а якщо фото не відкрилось — літера", async ({ page }) => {
  let url = "https://i.example.com/image/ok";
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"><rect width="9" height="9" fill="red"/></svg>';
  await page.route("https://i.example.com/image/ok", (r) => r.fulfill({ contentType: "image/svg+xml", body: svg }));
  await page.route("https://i.example.com/image/gone", (r) => r.fulfill({ status: 404 }));
  await page.route("**/api/v1/snapshot", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.users.find((u: { username: string }) => u.username === "sofia").avatarUrl = url;
    await route.fulfill({ response, json: data });
  });
  const photo = page.locator('main img[src^="https://i.example.com/image/"][width="128"]');
  await page.goto("/u/sofia");
  await expect(photo).toBeVisible();
  url = "https://i.example.com/image/gone";
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(photo).toHaveCount(0);
});

test("топ 5: вибір, порядок і збереження картки як фото", async ({ page }) => {
  type Top = { albums: string[]; songs: string[] };
  let saved: Top = { albums: [], songs: [] };
  const songs = [1, 2, 3].map((n) => ({ id: String(n), title: `Пісня ${n}`, artist: "Slowdive", album: "Souvlaki", coverUrl: "https://covers.test/song.svg" }));
  await pretend(page, () => "me");
  await page.route("**/api/v1/snapshot", async (route) => {
    const headers = { ...route.request().headers() };
    delete headers.authorization;
    const response = await route.fetch({ headers });
    const data = await response.json();
    data.me = { id: "me", username: "me", displayName: "Дуже Довге Імʼя Користувача", role: "user", joined: "2026-01-01", hue: 200, favorites: [],
      top: { albums: saved.albums, songs: saved.songs.map((id) => songs.find((x) => x.id === id)) } };
    data.users.push(data.me);
    data.ratings = data.albums.slice(0, 12).map((a: { id: string }, i: number) => ({ id: `r${i}`, userId: "me", albumId: a.id, score: 5, value: 3 + i / 10, date: "2026-12-24" }));
    for (const a of data.albums) a.coverUrl = a.title === "Loveless" ? "https://covers.test/gone" : "https://covers.test/album.svg";
    await route.fulfill({ response, json: data });
  });
  await page.route("https://covers.test/*", (r) => r.request().url().endsWith("gone") ? r.fulfill({ status: 404 }) : r.fulfill({
    contentType: "image/svg+xml", headers: { "access-control-allow-origin": "*" },
    body: '<svg xmlns="http://www.w3.org/2000/svg" width="60" height="60"><rect width="60" height="60" fill="#2f6fb0"/></svg>' }));
  await page.route("**/api/v1/search/online?*", (r) => r.fulfill({ json: { artists: [], songs, albums: [] } }));
  await page.route("**/api/v1/users/me/top", (route) => {
    saved = route.request().postDataJSON();
    return route.fulfill({ json: {} });
  });
  await page.goto("/u/me");
  await page.getByRole("button", { name: "Скласти топ 5" }).click();
  const albums = page.getByRole("region", { name: /^Альбоми/ }), tracks = page.getByRole("region", { name: /^Пісні/ });
  // Усі оцінені альбоми, спершу з найвищим балом разом з піснями; список гортається
  const rated = albums.getByRole("button", { name: /^Додати: / });
  await expect(rated).toHaveCount(12);
  await expect(rated.first()).toContainText("4,1");
  await expect(rated.last()).not.toBeInViewport();
  await rated.last().scrollIntoViewIfNeeded();
  await expect(rated.last()).toBeInViewport();
  await expect(rated.last()).toContainText("3,0");
  for (const title of ["Loveless", "Souvlaki"]) {
    await albums.getByPlaceholder("Назва альбому або виконавець").fill(title);
    await albums.getByRole("button", { name: `Додати: ${title}` }).first().click();
  }
  await tracks.getByPlaceholder("Назва пісні або виконавець").fill("slowdive");
  await tracks.getByRole("button", { name: "Додати: Пісня 2" }).click();
  await tracks.getByPlaceholder("Назва пісні або виконавець").fill("пісня");
  await tracks.getByRole("button", { name: "Додати: Пісня 1" }).click();
  await tracks.getByRole("button", { name: "Вище: Пісня 1" }).click();
  await expect(albums.getByRole("listitem").first()).toContainText("Loveless");
  await page.getByRole("button", { name: "Зберегти", exact: true }).click();
  const card = page.getByRole("img", { name: /^Топ 5, .*1\. Loveless.*1\. Пісня 1, Slowdive; 2\. Пісня 2/ });
  await expect(card).toHaveAttribute("aria-busy", "false");
  expect(saved.albums).toHaveLength(2);
  expect(saved.songs).toEqual(["1", "2"]);
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Зберегти фото" }).click()]);
  expect(file.suggestedFilename()).toBe("musicmind-top5-me.png");
  const { readFileSync } = await import("node:fs");
  const png = readFileSync(await file.path());
  expect(png.subarray(1, 4).toString()).toBe("PNG");
  expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1080, 1920]);
  expect(png.length).toBeGreaterThan(50_000); // не порожня картинка
});

test("телефон: «Мій смак» пояснює, чому аналізу ще немає, і показує його після оцінки", async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 360, height: 740 }, isMobile: true, hasTouch: true });
  const page = await context.newPage();
  await register(page, `e2e_phone_${stamp}`);
  const nav = page.getByRole("navigation", { name: "Основна навігація" });
  await nav.getByRole("link", { name: "Мій смак" }).click();
  await expect(page.getByText("Аналіз з'явиться після першої оцінки")).toBeVisible();
  await openAlbum(page, "Loveless");
  await page.getByRole("slider", { name: "Альбом загалом" }).press("End");
  await expect(page.getByRole("slider", { name: "Альбом загалом" })).toHaveAttribute("aria-valuenow", "5");
  await nav.getByRole("link", { name: "Мій смак" }).click();
  await expect(page.getByRole("heading", { name: "Жанровий профіль" })).toBeVisible();
  await expect(page.getByRole("img", { name: /^Профіль смаку/ })).toHaveCount(1);
  await expect(page.getByRole("heading", { name: "Індекси смаку" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  await context.close();
});
