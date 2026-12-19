import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": "/src" } },
  server: {
    host: "127.0.0.1",
    port: 5173,
    // Дозволяє відкривати сайт за посиланням із VS Code (Ports → Forward a Port)
    allowedHosts: [".devtunnels.ms"],
    // Усі запити /api йдуть на FastAPI
    proxy: { "/api": "http://127.0.0.1:8010" },
  },
});
