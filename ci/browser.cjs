"use strict";

// Start the packaged API and serve only the candidate's website on loopback.
// Browser tooling lives in the checkout. Runtime dependencies live in the extracted bundle.
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const { once } = require("node:events");
const fs = require("node:fs");
const path = require("node:path");
const { createRequire } = require("node:module");
const { chromium } = require("../backend/node_modules/playwright");

async function run() {
  const [directory, commit] = process.argv.slice(2);
  assert(directory && /^[a-f0-9]{40}$/.test(commit), "Usage: node ci/browser.cjs EXTRACTED_DIR COMMIT");
  const root = fs.realpathSync(directory);
  const website = path.join(root, "website");
  const manifest = JSON.parse(fs.readFileSync(path.join(root, "release-manifest.json")));
  const fromBundle = createRequire(path.join(root, "backend/package.json"));
  const express = fromBundle("express");
  const host = express();
  const { createApp } = fromBundle("./src/app");
  host.use(express.static(website));
  host.use(createApp());
  const server = host.listen(0, "127.0.0.1");
  let browser;
  try {
    await once(server, "listening");
    const origin = "http://127.0.0.1:" + server.address().port;
    browser = await chromium.launch({ headless: true });
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("response", response => {
      if (response.status() >= 400 && new URL(response.url()).pathname !== "/api/auth/me") {
        errors.push(response.status() + " " + new URL(response.url()).pathname);
      }
    });
    await page.addInitScript(() => { window.SENTINEL_API_BASE = location.origin; });
    await page.route("**/*", route => new URL(route.request().url()).origin === origin
      ? route.continue() : route.abort());
    assert.equal((await page.request.get(origin + "/api/health")).status(), 200);
    assert.deepEqual(await (await page.request.get(origin + "/version.json")).json(), { commit });
    for (const url of ["/", "/dashboard/home.html"]) {
      const response = await page.goto(origin + url, { waitUntil: "load" });
      assert.equal(response.status(), 200);
      const name = "website" + (url === "/" ? "/index.html" : url);
      assert.equal(crypto.createHash("sha256").update(await response.body()).digest("hex"), manifest.sha256[name]);
      assert(await page.title());
      assert(await page.locator("body").innerText());
      assert(await page.locator('link[rel="stylesheet"]').count());
      assert(await page.evaluate(() => [...document.styleSheets].some(sheet => sheet.cssRules.length > 0)));
    }
    assert.deepEqual(errors, []);
    console.log("Packaged API, landing page, dashboard, styles, HTML hashes and version passed.");
  } finally {
    if (browser) await browser.close();
    server.closeAllConnections();
    await new Promise(resolve => server.close(resolve));
  }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
