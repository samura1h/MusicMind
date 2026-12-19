import { defineConfig } from "@playwright/test";

// Потрібен запущений стек: docker compose up -d
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 30_000,
  use: { baseURL: process.env.E2E_URL ?? "http://127.0.0.1:8080", screenshot: "only-on-failure" },
});
