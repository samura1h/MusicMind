import { expect, test, type Page } from "@playwright/test";

const stamp = Date.now().toString(36);
const password = "password123";

async function register(page: Page, name: string) {
  await page.goto("/register");
  await page.getByLabel("Email").fill(`${name}@example.com`);
  await page.getByLabel("Пароль").fill(password);
  await page.getByRole("button", { name: "Зареєструватися", exact: true }).click();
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
  await page.getByRole("slider").press("End");
  await expect(page.getByRole("slider")).toHaveAttribute("aria-valuenow", "5");
  await page.getByRole("button", { name: "Написати рецензію" }).click();
  const body = `Перевірка ${stamp}: слухаю від першого до останнього треку.`;
  await page.getByRole("textbox", { name: /Ваша рецензія/ }).fill(body);
  await page.getByRole("button", { name: "Опублікувати" }).click();
  await expect(page.getByRole("article").filter({ hasText: body })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("slider")).toHaveAttribute("aria-valuenow", "5");
});

test("імпорт Last.fm з прогресом (відповіді Last.fm підмінені)", async ({ page }) => {
  await register(page, `e2e_import_${stamp}`);
  await page.route("**/api/v1/snapshot", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.integrations.lastfm = { enabled: true };
    await route.fulfill({ response, json: data });
  });
  const job = { id: "job1", provider: "lastfm", total: 4, error: null };
  await page.route("**/api/v1/integrations/lastfm", (r) => r.fulfill({ status: 202, json: { ...job, status: "queued", done: 0 } }));
  await page.route("**/api/v1/import-jobs/job1", (r) => r.fulfill({ json: { ...job, status: "done", done: 4 } }));
  await page.goto("/settings");
  await page.getByLabel("Нікнейм на Last.fm").fill("listener");
  await page.getByRole("button", { name: "Імпортувати" }).click();
  await expect(page.getByText("Імпорт завершено")).toBeVisible();
});

test("створення списку й додавання альбому", async ({ page }) => {
  const name = `e2e_list_${stamp}`;
  await register(page, name);
  await page.goto(`/u/${name}`);
  await page.getByRole("tab", { name: "Списки" }).click();
  await page.getByLabel("Назва нового списку").fill("Нічний список");
  await page.getByRole("button", { name: "Створити" }).click();
  await expect(page.getByRole("link", { name: /Нічний список/ })).toBeVisible();
  await openAlbum(page, "Dummy");
  await page.getByLabel("Додати в список").selectOption({ label: "Нічний список" });
  await expect(page.getByText("Додано до «Нічний список»")).toBeVisible();
  await page.goto(`/u/${name}`);
  await page.getByRole("tab", { name: "Списки" }).click();
  await page.getByRole("link", { name: /Нічний список/ }).click();
  await expect(page.getByRole("link", { name: "Dummy" }).first()).toBeVisible();
});

test("скарга на рецензію → модератор приховує", async ({ page, browser }) => {
  await register(page, `e2e_report_${stamp}`);
  await openAlbum(page, "Souvlaki");
  await page.getByRole("slider").press("Home");
  await expect(page.getByRole("slider")).toHaveAttribute("aria-valuenow", "0.5");
  await page.getByRole("button", { name: "Написати рецензію" }).click();
  const body = `Спам для перевірки модерації ${stamp}.`;
  await page.getByRole("textbox", { name: /Ваша рецензія/ }).fill(body);
  await page.getByRole("button", { name: "Опублікувати" }).click();
  const mine = page.getByRole("article").filter({ hasText: body });
  page.once("dialog", (d) => d.accept("спам"));
  await mine.getByRole("button", { name: "Поскаржитися" }).click();
  await expect(page.getByText("Скаргу надіслано")).toBeVisible();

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
  for (const path of ["/", "/charts", "/charts?tab=local", "/search?q=a", "/me/taste", "/me/discover", "/settings", "/u/sofia"]) {
    await page.goto(path);
    await expect(page.locator("main")).toBeVisible();
  }
  await openAlbum(page, "Loveless");
  await page.getByRole("slider").press("End");
  await expect(page).toHaveURL(/\/login$/);
  expect(errors).toEqual([]);
});
