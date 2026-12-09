// The stack's page on the kit (the UI kit's plan, STK-4284). `npm run build` empties and
// writes src/mandately/admin/app/ (committed) and its manifest (scripts/ui_build.py). The server serves the app's
// paths and /app/assets/*; /tokens.css, /favicon.svg, /fonts/* and /vendor/jsoneditor.js are the page's own files,
// read at run time, so a token's change reaches the app without a rebuild.
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath } from "node:url";

const stack = process.env.MAND_STACK || "http://127.0.0.1:8765";

export default defineConfig({
  base: "/app/",
  publicDir: false,
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  build: {
    outDir: "../src/mandately/admin/app",
    emptyOutDir: true,
    assetsDir: "assets",
    sourcemap: false,
    chunkSizeWarningLimit: 900,
    // each bundled package's licence text, which its licence asks to travel with the code: shipped in the wheel beside
    // the app (pyproject.toml package-data), never served
    license: { fileName: "LICENSES.md" },
  },
  server: {
    proxy: Object.fromEntries(["/api", "/tokens.css", "/favicon.svg", "/fonts", "/vendor"].map((p) => [p, stack])),
  },
});
