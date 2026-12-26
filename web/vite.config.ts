import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // `npm run dev` uses the API of a server started on this machine.
  server: { proxy: { "/api": "http://127.0.0.1:8100" } },
  test: { environment: "jsdom" },
});
