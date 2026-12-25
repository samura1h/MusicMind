import { defineConfig } from "@playwright/test";

// Потрібен окремий тестовий сайт: docker compose -f docker-compose.e2e.yml up -d --build --wait
export default defineConfig({
  testDir: "e2e",
  workers: 2, // два файли сценаріїв ідуть одночасно
  timeout: 30_000,
  use: { baseURL: process.env.E2E_URL ?? "http://127.0.0.1:8090", screenshot: "only-on-failure" },
});
