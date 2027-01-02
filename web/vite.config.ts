/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Lets a free Cloudflare quick tunnel (RUNNING.md, section 9) reach the dev server. Demo use only.
    allowedHosts: [".trycloudflare.com"],
    // Same-origin in development so the Django session and CSRF cookies just work.
    proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } },
  },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test-setup.ts"] },
});
