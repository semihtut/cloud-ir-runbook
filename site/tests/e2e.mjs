// Browser click-through against dist/. Not part of `check`. See site/README.md.
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { readFileSync, existsSync, statSync } from "node:fs";
import { dirname, extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";

const siteDir = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const dist = join(siteDir, "dist");
const skip = (why) => { console.log(`e2e skipped: ${why}`); process.exit(0); };

const require = createRequire(import.meta.url);
const paths = [siteDir, process.env.PW_DIR].filter(Boolean);
let chromium;
for (const name of ["playwright", "playwright-core"]) {
  try { ({ chromium } = require(require.resolve(name, { paths }))); break; } catch {}
}
if (!chromium) skip("playwright is not resolvable (npm i playwright-core somewhere and set PW_DIR to that folder)");
if (!existsSync(join(dist, "index.html"))) skip("dist/ missing; run `npm run build` first");

const types = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".json": "application/json" };
const server = createServer((req, res) => {
  let p = join(dist, decodeURIComponent(new URL(req.url, "http://localhost").pathname));
  if (existsSync(p) && statSync(p).isDirectory()) p = join(p, "index.html");
  if (!existsSync(p)) { res.writeHead(404).end(); return; }
  res.writeHead(200, { "content-type": types[extname(p)] ?? "application/octet-stream" }).end(readFileSync(p));
});
await new Promise((r) => server.listen(0, "localhost", r));
const url = `http://localhost:${server.address().port}/alerts/unfamiliar-signin`;

let browser;
try {
  browser = await chromium.launch(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {});
} catch (e) {
  server.close();
  skip(`no browser could be launched (${String(e.message).split("\n")[0]}); set CHROME_PATH`);
}

const queries = JSON.parse(readFileSync(join(siteDir, "src/data/queries.json"), "utf8"));
const results = JSON.parse(readFileSync(join(siteDir, "src/data/results.json"), "utf8"));
let failed = false;
try {
  const ctx = await browser.newContext({ permissions: ["clipboard-read", "clipboard-write"] });
  const p = await ctx.newPage();
  const errors = [];
  p.on("pageerror", (e) => errors.push(String(e)));
  const pick = (id) => p.locator(`.step.current button.outcome[data-outcome="${id}"]`).click();
  const walk = async (ids) => { for (const id of ids) await pick(id); };

  await p.goto(url);
  assert.equal(await p.locator(".step.current").count(), 1);
  await walk(["entities-noted", "noted"]);

  // Run: Running… then header, focus kept on the button
  const run = p.locator(".step.current [data-run]");
  assert.equal(await p.locator(".step.current [data-result]").isVisible(), false);
  await run.click();
  assert.equal(await p.locator(".step.current [data-status]").textContent(), "Running…");
  await p.locator(".step.current [data-result]").waitFor({ state: "visible" });
  const n = results.q01_user_signins_30d.rowCount;
  const header = `${n} ${n === 1 ? "record" : "records"} · pre-recorded on synthetic data`;
  assert.equal(await p.locator(".step.current .result-head").textContent(), header);
  assert.equal(await p.locator(".step.current [data-status]").textContent(), header);
  assert.equal(await p.evaluate(() => document.activeElement?.hasAttribute("data-run")), true, "focus stays on Run");

  // Copy KQL: clipboard equals display_kql
  await p.locator(".step.current [data-copy]").click();
  assert.equal(await p.evaluate(() => navigator.clipboard.readText()), queries.q01_user_signins_30d.display_kql);

  // benign close, back, restart
  await walk(["flagged-ip-established", "known-device", "no-other-ips", "no-suspicious-rule",
    "no-unexplained-method", "no-unexplained-consent", "device-explained", "sources-complete", "confirmed-benign"]);
  assert.match(await p.locator("#closing.benign").innerText(), /Closed as benign[\s\S]*Evidence:/);
  await p.locator("#back").click();
  assert.equal(await p.locator(".step.current").getAttribute("data-node"), "confirm-with-user");
  await p.locator("#restart").click();
  assert.equal(await p.locator(".step.current").getAttribute("data-node"), "alert-entities");
  assert.equal(await p.locator("#trail li").count(), 0);

  // escalate close
  await walk(["entities-noted", "noted", "flagged-ip-new", "only-this-user", "user-entered-creds-from-link", "escalated"]);
  assert.match(await p.locator("#closing.escalate").innerText(), /Escalate/);
  assert.deepEqual(errors, []);
  console.log("e2e passed");
} catch (e) {
  failed = true;
  console.error(e);
} finally {
  await browser.close();
  server.close();
}
process.exit(failed ? 1 : 0);
