// Renders the landing's static 3D images with the same three.js engine the page uses.
// Usage: npm run stills --workspace @roomfit/landing [-- id id ...]
import { mkdir, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { createServer } from "vite";
import { chromium } from "@playwright/test";

const root = fileURLToPath(new URL("..", import.meta.url));
const out = new URL("../public/stills/", import.meta.url);
await mkdir(out, { recursive: true });

const server = await createServer({ root, logLevel: "error", server: { port: 4198, strictPort: true, host: "127.0.0.1" } });
await server.listen();
const browser = await chromium.launch({
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
});
try {
  const page = await browser.newPage({ viewport: { width: 900, height: 700 }, deviceScaleFactor: 2 });
  page.on("pageerror", (e) => console.error("page error:", e.message));
  await page.goto("http://127.0.0.1:4198/stills.html");
  await page.waitForFunction(() => Array.isArray(window.stillIds));
  const wanted = process.argv.slice(2);
  const ids = wanted.length ? wanted : await page.evaluate(() => window.stillIds);
  for (const id of ids) {
    const started = Date.now();
    const url = await page.evaluate((id) => window.renderStill(id), id);
    const data = Buffer.from(url.split(",")[1], "base64");
    await writeFile(new URL(`${id}.webp`, out), data);
    console.log(`${id}.webp  ${(data.length / 1024).toFixed(0)} KB  ${((Date.now() - started) / 1000).toFixed(1)} s`);
  }
} finally {
  await browser.close();
  await server.close();
}
