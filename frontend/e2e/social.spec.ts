import { expect, test, type Browser, type Page } from "@playwright/test";

const stamp = Date.now().toString(36);
const demo = process.env.SEED_PASSWORD ?? "musicmind-demo";

async function signIn(page: Page, name: string, password = demo) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(`${name}@example.com`);
  await page.getByLabel("Пароль").fill(password);
  await page.getByRole("button", { name: "Увійти", exact: true }).click();
  await expect(page.getByRole("link", { name: /^Сповіщення/ })).toBeVisible();
}

// Дискографії сайт добирає з Deezer: у тестах цей запит підмінено
test.beforeEach(({ page }) => page.route("**/api/v1/artists/*/albums", (r) => r.fulfill({ json: { added: 0 } })));

async function register(page: Page, name: string) {
  await page.goto("/register");
  await page.getByLabel("Email").fill(`${name}@example.com`);
  await page.getByLabel("Пароль").fill("password123");
  await page.getByRole("button", { name: "Зареєструватися", exact: true }).click();
  await page.getByRole("button", { name: "Пропустити" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(name);
}

const another = async (browser: Browser) => (await browser.newContext()).newPage();

async function openAlbum(page: Page, title: string) {
  await page.goto(`/search?q=${encodeURIComponent(title)}`);
  await page.getByRole("link", { name: new RegExp(title) }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
}

test("видання: об'єднати, знайти головний за старим посиланням, роз'єднати", async ({ page }) => {
  await signIn(page, "marta");
  const [extra, main] = await page.evaluate(async () => {
    const data = await (await fetch("/api/v1/snapshot")).json();
    const by = new Map<string, { id: string; title: string }[]>();
    for (const a of data.albums) by.set(a.artistId, [...(by.get(a.artistId) ?? []), a]);
    return [...by.values()].find((x) => x.length > 1)!.slice(0, 2);
  });
  await page.goto(`/album/${extra.id}`);
  await page.getByRole("button", { name: "Об'єднати з…" }).click();
  page.once("dialog", (d) => d.accept());
  await page.getByRole("region", { name: "Модерація" }).getByRole("button", { name: new RegExp(main.title) }).click();
  await expect(page).toHaveURL(new RegExp(`/album/${main.id}$`)); // видання веде на головний альбом
  await expect(page.getByRole("heading", { level: 1, name: main.title })).toBeVisible();
  await page.goto(`/album/${extra.id}`);
  await expect(page).toHaveURL(new RegExp(`/album/${main.id}$`));
  await page.goto(`/search?q=${encodeURIComponent(extra.title)}`);
  await expect(page.locator(`main a[href="/album/${extra.id}"]`)).toHaveCount(0);
  await expect(page.locator(`main a[href="/album/${main.id}"]`)).toHaveCount(1); // за назвою видання знаходиться головний
  await page.goto(`/album/${main.id}`);
  const split = page.getByRole("button", { name: `Роз'єднати ${extra.title}` });
  await expect(split).toBeHidden(); // блок згорнутий
  await page.getByText("Інші видання").click();
  page.once("dialog", (d) => d.accept());
  await split.click();
  await expect(page.getByText("Інші видання")).toHaveCount(0);
  await page.goto(`/album/${extra.id}`);
  await expect(page.getByRole("heading", { level: 1, name: extra.title })).toBeVisible();
});

test("відповідь на рецензію → скарга → модератор приховує", async ({ page, browser }) => {
  await register(page, `e2e_author_${stamp}`);
  await openAlbum(page, "Dummy");
  await page.getByRole("slider", { name: "Альбом загалом" }).press("End");
  await expect(page.getByRole("slider", { name: "Альбом загалом" })).toHaveAttribute("aria-valuenow", "5");
  await page.getByRole("button", { name: "Написати рецензію" }).click();
  const body = `Рецензія, на яку відповідають ${stamp}.`;
  await page.getByRole("textbox", { name: /Ваша рецензія/ }).fill(body);
  await page.getByRole("button", { name: "Опублікувати" }).click();
  await expect(page.getByRole("article").filter({ hasText: body })).toBeVisible();

  const reader = await another(browser);
  await register(reader, `e2e_answer_${stamp}`);
  await openAlbum(reader, "Dummy");
  const review = reader.getByRole("article").filter({ hasText: body });
  await review.getByRole("button", { name: "Відповісти" }).click();
  const answer = `Погоджуюсь ${stamp}`;
  await review.getByLabel("Ваша відповідь").fill(answer);
  await review.getByRole("region", { name: "Відповіді" }).getByRole("button", { name: "Відповісти" }).click();
  await expect(review.getByRole("listitem").filter({ hasText: answer })).toBeVisible();
  await expect(review.getByRole("button", { name: "1 відповідь" })).toBeVisible();

  await page.reload();
  const mine = page.getByRole("article").filter({ hasText: body });
  await mine.getByRole("button", { name: "1 відповідь" }).click();
  page.once("dialog", (d) => d.accept("образа"));
  await mine.getByRole("button", { name: "Поскаржитися на відповідь" }).click();
  await expect(page.getByText("Скаргу надіслано модераторам")).toBeVisible();

  const moderator = await another(browser);
  await signIn(moderator, "marta");
  await moderator.goto("/admin");
  await moderator.getByRole("row").filter({ hasText: answer }).getByRole("button", { name: "Приховати відповідь" }).click();
  await expect(moderator.getByText("Відповідь приховано")).toBeVisible();
  await reader.reload();
  await expect(reader.getByRole("article").filter({ hasText: body }).getByRole("button", { name: "Відповісти" })).toBeVisible();
});

test("без вибраних жанрів головна нічого не радить, а про підписку приходить сповіщення", async ({ page, browser }) => {
  const names = [`e2e_new_${stamp}`, `e2e_fan_${stamp}`];
  const fan = await another(browser);
  await register(page, names[0]);
  await register(fan, names[1]);
  const main = page.getByRole("main");
  await expect(main.getByRole("button", { name: "Вибрати жанри й виконавців" })).toBeVisible();
  await expect(main.locator('a[href^="/album/"]')).toHaveCount(0);
  await expect(main.getByRole("heading", { name: /Радить MusicMind|Найвище оцінене|Альбом дня/ })).toHaveCount(0);
  await fan.goto(`/u/${names[0]}`);
  await fan.getByRole("button", { name: "Підписатися" }).click();
  await expect(fan.getByRole("button", { name: "Ви підписані" })).toBeVisible();
  await page.reload();
  await page.getByRole("link", { name: "Сповіщення, нових: 1" }).click();
  await expect(main.getByText(`${names[1]} · нова підписка на вас`)).toBeVisible();
  await expect(page.getByRole("link", { name: "Сповіщення", exact: true })).toBeVisible(); // прочитано
  await fan.context().close();
});

test("історія оцінки: друга оцінка показує зміну", async ({ page }) => {
  await register(page, `e2e_history_${stamp}`);
  // Виправлення тієї ж хвилини історією не вважається, тож давню оцінку підмінено
  let old: object[] = [];
  await page.route("**/api/v1/albums/*/details", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), history: old } });
  });
  await openAlbum(page, "Loveless");
  const whole = page.getByRole("slider", { name: "Альбом загалом" });
  await whole.press("Home");
  await expect(whole).toHaveAttribute("aria-valuenow", "0.5");
  await expect(page.getByRole("region", { name: /З першої оцінки/ })).toHaveCount(0);
  old = [{ score: 0.5, date: "2026-05-01" }];
  await whole.press("End");
  const history = page.getByRole("region", { name: "З першої оцінки альбом виріс на 4,5" });
  await expect(history.getByRole("listitem")).toHaveCount(2);
});

test("порівняння з другом, підсумки року, альбом дня й фільтри порад", async ({ page }) => {
  await signIn(page, "sofia");
  await expect(page.getByRole("region", { name: "Альбом дня" })).toBeVisible();
  await page.goto("/u/oleh");
  await page.getByRole("link", { name: "Порівняти смаки" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /^Ви і / })).toBeVisible();
  await expect(page.getByRole("region", { name: "Збіг смаку" })).toContainText("%");
  await expect(page.getByRole("region", { name: "Тут ви згодні" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Тут сперечаєтесь" })).toBeVisible();

  await page.goto("/me/year");
  for (const [tab, title] of [["Альбом", "Альбом року"], ["Артист", "Артист року"], ["Жанр", "Жанр року"], ["Бал", "Середній бал"]]) {
    await page.getByRole("tab", { name: tab }).click();
    await expect(page.getByRole("img", { name: new RegExp(`^${title}`) })).toHaveAttribute("aria-busy", "false", { timeout: 20_000 });
  }
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Зберегти фото" }).click()]);
  expect(file.suggestedFilename()).toMatch(/^musicmind-\d{4}-sofia\.png$/);

  await page.goto("/me/taste");
  const recs = page.getByRole("region", { name: "Радить MusicMind" });
  await expect(recs.getByRole("listitem").first()).toBeVisible();
  await recs.getByLabel("Десятиліття порад").selectOption("1990");
  for (const text of await recs.getByRole("listitem").allInnerTexts()) expect(text).toMatch(/^199\d/m);
  await recs.getByLabel("Десятиліття порад").selectOption("");
  const artists = await page.evaluate(() => [...document.querySelectorAll('[aria-labelledby="art"] a')].map((a) => a.textContent!));
  await recs.getByLabel("Лише нові для мене артисти").check();
  for (const text of await recs.getByRole("listitem").allInnerTexts()) for (const name of artists) expect(text.split("\n")).not.toContain(name);
});

test("телефон 390 px: жодна сторінка не ширша за екран, помилок немає", async ({ page }) => {
  test.setTimeout(90_000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, "marta");
  const { album, artist, list } = await page.evaluate(async () => {
    const data = await (await fetch("/api/v1/snapshot")).json();
    return { album: data.albums[0].id, artist: data.artists[0].id, list: data.lists[0].id };
  });
  for (const path of ["/", "/search", "/search?q=a", "/charts", `/album/${album}`, `/artist/${artist}`, "/u/marta", "/u/sofia", "/compare/sofia",
    `/list/${list}`, "/me/taste", "/me/year", "/me/notifications", "/me/artists", "/settings", "/admin"]) {
    await page.goto(path);
    await expect(page.locator("main h1, main p").first()).toBeVisible();
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth), { message: path }).toBeLessThanOrEqual(390);
  }
  expect(errors).toEqual([]);
});

test("сайт можна поставити на екран телефона", async ({ page, request }) => {
  await page.goto("/");
  const href = await page.locator('link[rel="manifest"]').getAttribute("href");
  const manifest = await (await request.get(href!)).json();
  expect(manifest.display).toBe("standalone");
  for (const icon of manifest.icons) {
    const answer = await request.get(icon.src);
    expect(answer.headers()["content-type"]).toBe("image/png");
    expect((await answer.body()).readUInt32BE(16)).toBe(Number(icon.sizes.split("x")[0]));
  }
});

test("видалення акаунта з паролем і сторінки відновлення пароля", async ({ page }) => {
  const name = `e2e_gone_${stamp}`;
  await register(page, name);
  await page.goto("/settings");
  await page.getByRole("button", { name: "Видалити акаунт" }).click();
  await page.getByLabel("Щоб підтвердити, введіть пароль").fill("wrong-password");
  await page.getByRole("button", { name: "Видалити назавжди" }).click();
  await expect(page.getByRole("alert")).toHaveText("Неправильний пароль");
  await page.getByLabel("Щоб підтвердити, введіть пароль").fill("password123");
  await page.getByRole("button", { name: "Видалити назавжди" }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/login");
  await page.getByLabel("Email").fill(`${name}@example.com`);
  await page.getByLabel("Пароль").fill("password123");
  await page.getByRole("button", { name: "Увійти", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText("Неправильний email або пароль");

  await page.route("**/api/v1/auth/forgot", (r) => r.fulfill({ status: 204 }));
  await page.getByRole("link", { name: "Забули пароль?" }).click();
  await expect(page.getByRole("heading", { name: "Забули пароль?" })).toBeVisible();
  await page.getByLabel("Email").fill("anna@example.com");
  await page.getByRole("button", { name: "Надіслати посилання" }).click();
  await expect(page.getByRole("heading", { name: "Перевірте пошту" })).toBeVisible();
  await page.goto("/reset#used-link");
  await page.getByLabel("Новий пароль").fill("password456");
  await page.getByLabel("Ще раз").fill("password456");
  await page.getByRole("button", { name: "Зберегти пароль" }).click();
  await expect(page.getByRole("alert")).toHaveText("Посилання вже не діє. Попросіть нове");
});

test("у профілі оцінені й улюблені альбоми окремо", async ({ page }) => {
  const name = `e2e_love_${stamp}`;
  await register(page, name);
  await openAlbum(page, "Souvlaki");
  await page.getByRole("slider", { name: "Альбом загалом" }).press("End");
  await expect(page.getByRole("slider", { name: "Альбом загалом" })).toHaveAttribute("aria-valuenow", "5");
  await openAlbum(page, "Dummy");
  await page.getByRole("button", { name: "Додати до улюблених", exact: true }).click();
  await expect(page.getByText("Dummy: додано до улюблених")).toBeVisible();
  await page.goto(`/u/${name}`);
  const main = page.getByRole("main");
  await expect(main.getByRole("link", { name: /Souvlaki/ }).first()).toBeVisible();
  await expect(main.getByRole("link", { name: /Dummy/ })).toHaveCount(0);
  await page.getByRole("tab", { name: "Улюблені" }).click();
  await expect(main.getByRole("link", { name: /Dummy/ }).first()).toBeVisible();
  await expect(main.getByRole("link", { name: /Souvlaki/ })).toHaveCount(0);
});
