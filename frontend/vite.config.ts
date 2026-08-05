import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The SPA is served by the backend under /app, with the API keeping the root
// paths the specs define (ADR-0006). `base` makes the build emit /app/assets/*
// URLs; the dev proxy makes localhost:5173 resolve the API paths the same way
// production does, so `apiClient` can use relative URLs in both.
export default defineConfig({
  base: "/app/",
  plugins: [react(), tailwindcss()],
  server: {
    proxy: Object.fromEntries(
      ["/auth", "/files", "/drafts", "/health", "/ws"].map((path) => [
        path,
        { target: "http://localhost:8000", ws: path === "/ws" },
      ]),
    ),
  },
});
