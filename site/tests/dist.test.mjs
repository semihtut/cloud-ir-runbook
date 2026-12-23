// Run after `npm run build`: node --test tests/dist.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync, existsSync, mkdtempSync, copyFileSync, rmSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const siteDir = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const dist = join(siteDir, "dist");
const read = (p) => readFileSync(join(dist, p), "utf8");
const data = (n) => JSON.parse(readFileSync(join(siteDir, "src", "data", n), "utf8"));

function walk(dir) {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    return statSync(p).isDirectory() ? walk(p) : [p];
  });
}
const htmlFiles = (d = dist) => walk(d).filter((f) => f.endsWith(".html"));
const alertPage = () => read("alerts/unfamiliar-signin/index.html");
/** Fixture-only assertions depend on hand-built edge cases (null cell, 1-row result, hostile cell, long UA). */
export const isFixtureBuild = (meta) => meta?.fixtures === true;
const fixtureOnly = { skip: isFixtureBuild(data("meta.json")) ? false : "fixture-only assertion (meta.fixtures is false)" };
const decode = (s) =>
  s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, "&");
const squash = (s) => s.replace(/\s+/g, " ").trim();
const label = (n) => `${n} ${n === 1 ? "record" : "records"} · pre-recorded on synthetic data`;
const unfamiliar = () => data("trees.json").find((t) => t.alert === "unfamiliar-signin");
const queryNodes = () => unfamiliar().nodes.filter((n) => n.query);
/** Visible text of the page: drop the embedded JSON, turn paragraph ends into spaces, strip tags, decode. */
const pageText = (html) =>
  squash(decode(html.replace(/<script type="application\/json"[\s\S]*?<\/script>/, "").replace(/<\/p>/g, " ").replace(/<[^>]+>/g, "")));

test("dist exists", () => assert.ok(existsSync(dist), "run the build first"));

test("home page leads with the ingestion disclaimer", () => {
  const html = read("index.html");
  const text = "Ingestion differs per company; the queries here must be adapted to your own log sources";
  assert.ok(html.includes(text));
  assert.ok(html.indexOf(text) < html.indexOf("<h2"), "disclaimer comes before other sections");
  assert.ok(html.includes("contoso.com"));
  assert.ok(html.includes("Unfamiliar sign-in properties"));
});

test("every query block shows exactly '<N> record(s) · pre-recorded on synthetic data'", () => {
  const html = alertPage();
  const results = data("results.json");
  const actual = [...html.matchAll(/<p class="result-head">([^<]*)<\/p>/g)].map((m) => m[1]).sort();
  const expected = queryNodes().map((n) => label(results[n.query].rowCount)).sort();
  assert.ok(expected.length > 0);
  assert.deepEqual(actual, expected);
});

test("every query block notes the anchor date below the result header", () => {
  const html = alertPage();
  const note = "Recorded with anchor 2026-12-03; the copied query uses now().";
  const n = queryNodes().length;
  assert.equal(html.split(`<p class="result-note">${note}</p>`).length - 1, n);
  assert.ok(!/Step \d+ of \d+/.test(pageText(html)), "no 'Step i of N' counter");
  assert.ok(/Step 1\b/.test(pageText(html)));
});

test("fixtures cover the singular '1 record' form", fixtureOnly, () => {
  assert.ok(Object.values(data("results.json")).some((r) => r.rowCount === 1));
});

test("null cells carry aria-label=null, one per null in the data", fixtureOnly, () => {
  const results = data("results.json");
  const expected = queryNodes().reduce((n, node) => n + results[node.query].rows.flat().filter((c) => c === null).length, 0);
  assert.ok(expected > 0);
  assert.equal((alertPage().match(/<td class="null" aria-label="null"><\/td>/g) ?? []).length, expected);
});

test("display_kql is in the copy source with newlines preserved", () => {
  const html = alertPage();
  const queries = data("queries.json");
  const blocks = [...html.matchAll(/<pre class="kql"[^>]*data-kql><code>([\s\S]*?)<\/code><\/pre>/g)].map((m) => decode(m[1]));
  assert.equal(blocks.length, queryNodes().length);
  for (const node of queryNodes()) {
    assert.ok(blocks.includes(queries[node.query].display_kql), `${node.query} display_kql verbatim`);
  }
});

test("every KQL block keeps its newlines", fixtureOnly, () => {
  const blocks = [...alertPage().matchAll(/<pre class="kql"[^>]*data-kql><code>([\s\S]*?)<\/code><\/pre>/g)].map((m) => decode(m[1]));
  assert.ok(blocks.length > 0 && blocks.every((b) => b.includes("\n")));
});

test("Run and Copy buttons exist for every query block", () => {
  const html = alertPage();
  const n = queryNodes().length;
  assert.equal((html.match(/<button[^>]*\bdata-run\b/g) ?? []).length, n);
  assert.equal((html.match(/<button[^>]*\bdata-copy\b/g) ?? []).length, n);
});

test("per-node text of every node appears in the alert page", () => {
  const text = pageText(alertPage());
  const tree = unfamiliar();
  for (const n of tree.nodes) {
    for (const f of ["question", "how_to_read", "may_mislead", "verify_with"]) {
      assert.ok(text.includes(squash(n[f])), `${n.id}.${f}`);
    }
    assert.ok(alertPage().includes(`id="step-${n.id}"`));
    for (const o of n.outcomes) {
      assert.ok(text.includes(squash(o.label)), `${n.id}/${o.id} label`);
      if (o.close === "benign") assert.ok(text.includes(squash(o.evidence)), `${n.id}/${o.id} evidence`);
    }
  }
});

test("HTML-special characters in recorded cells are escaped, never raw tags", fixtureOnly, () => {
  const html = alertPage();
  assert.ok(html.includes("&lt;b&gt;x&lt;/b&gt; &amp; &quot;q&quot;"), "escaped markup cell present");
  assert.ok(!html.includes("<b>x</b>"));
  assert.ok(html.includes("<td>Office 365, Exchange\nOnline</td>"), "comma and newline kept in one cell");
  const longUa = data("results.json").q02_replay_signals.rows[0][4];
  assert.ok(longUa.length > 600 && html.includes(`<td>${longUa.replace(/&/g, "&amp;")}</td>`), "long user agent intact");
});

test("no editable query input anywhere", () => {
  for (const f of htmlFiles()) {
    const html = readFileSync(f, "utf8").toLowerCase();
    assert.ok(!html.includes("<textarea"), f);
    assert.ok(!html.includes("contenteditable"), f);
  }
});

test("no external resources; links only to Microsoft docs", () => {
  for (const f of htmlFiles()) {
    const html = readFileSync(f, "utf8");
    for (const m of html.matchAll(/\b(?:src|href)="(https?:\/\/[^"]+)"/g)) {
      const external = /^https:\/\/(github\.com\/Bert-JanP\/|kqlquery\.com\/|bert-janpals\.com\/|www\.youtube\.com\/watch)/;
      const ok = f.includes("resources") ? external.test(m[1]) : /^https:\/\/learn\.microsoft\.com\//.test(m[1]);
      assert.ok(ok, `${f}: ${m[1]}`);
    }
    assert.ok(!/<script[^>]+src="https?:/.test(html), f);
    assert.ok(!/url\(\s*['"]?https?:/.test(html), f);
  }
});

test("resources page: every external link opens safely and licence is stated", () => {
  const f = htmlFiles().find((x) => x.includes("resources"));
  assert.ok(f, "resources page missing");
  const html = readFileSync(f, "utf8");
  const anchors = [...html.matchAll(/<a [^>]*href="https?:[^>]*>/g)].map((m) => m[0]);
  assert.ok(anchors.length >= 10);
  for (const a of anchors) assert.ok(a.includes('rel="noopener noreferrer"'), a);
  assert.ok(html.includes("BSD 3-Clause") && html.includes("all rights"));
});

test("query library lists every query as copy-only KQL", () => {
  const html = read("queries/index.html");
  const queries = Object.values(data("queries.json"));
  assert.ok(queries.length >= 3);
  for (const q of queries) {
    assert.ok(html.includes(`Query: ${q.title.replace(/&/g, "&#38;")}`) || html.includes(q.title), q.id);
  }
  assert.equal((html.match(/<pre[^>]*data-kql/g) ?? []).length, queries.length);
  assert.equal((html.match(/<button[^>]*data-copy/g) ?? []).length, queries.length);
  assert.ok(!/<button[^>]*data-run/.test(html) && !/<div[^>]*data-result/.test(html));
  assert.ok(html.includes("adapt"));
});

/** Text between an h5 heading and the next <pre class="kql">, for each query block of a page. */
const inputBlocks = (html) =>
  [...html.matchAll(/<h5>Inputs from your alert<\/h5>([\s\S]*?)<pre class="kql"/g)].map((m) => m[1]);

test("every query block lists its alert inputs and the pivot reason above the KQL", () => {
  const queries = data("queries.json");
  for (const [page, copyOnly] of [[alertPage(), false], [read("queries/index.html"), true]]) {
    const blocks = inputBlocks(page);
    const expected = copyOnly ? Object.keys(queries).length : queryNodes().length;
    assert.equal(blocks.length, expected, copyOnly ? "queries page" : "alert page");
    const text = blocks.map((b) => pageText(b)).join(" | ");
    for (const q of copyOnly ? Object.values(queries) : queryNodes().map((n) => queries[n.query])) {
      assert.ok(q.inputs.length > 0 && q.pivot_why, q.id);
      for (const i of q.inputs) {
        assert.ok(text.includes(`${i.name}: ${squash(i.from_alert)}`), `${q.id} input ${i.name}`);
      }
      assert.ok(text.includes(squash(q.pivot_why)), `${q.id} pivot_why`);
    }
    for (const b of blocks) assert.ok(b.indexOf("Why this pivot") > b.indexOf("data-inputs"), "inputs come first");
  }
});

test("every copied query opens with the input block", () => {
  for (const q of Object.values(data("queries.json"))) {
    assert.ok(q.display_kql.startsWith("// ---- Inputs from your alert: replace these values ----"), q.id);
    assert.ok(q.display_kql.includes("// ---- End of inputs ----"), q.id);
    for (const i of q.inputs) assert.ok(q.display_kql.includes(`let ${i.name} = `), `${q.id} ${i.name}`);
  }
});

test("the runbook uses all eight queries", () => {
  const used = new Set(queryNodes().map((n) => n.query));
  for (const id of ["q01_user_signins_30d", "q02_replay_signals", "q03_inbox_rules", "q04_ip_pivot",
    "q05_session_pivot", "q06_mfa_registration", "q07_oauth_consent", "q08_device_signals"]) {
    assert.ok(used.has(id), id);
  }
  assert.equal(unfamiliar().start, "alert-entities");
});

test("footer states synthetic logs and licences", () => {
  const html = read("index.html");
  assert.ok(html.includes("MIT"));
  assert.ok(html.includes("CC BY 4.0"));
  assert.ok(html.toLowerCase().includes("synthetic"));
});

test("footer shows 'fixture data' exactly when built from fixtures", () => {
  assert.equal(read("index.html").includes("fixture data"), data("meta.json").fixtures);
});

test("SITE_BASE prefixes internal links", () => {
  const out = mkdtempSync(join(tmpdir(), "site-base-"));
  try {
    const r = spawnSync("npx", ["astro", "build", "--outDir", out], {
      cwd: siteDir, env: { ...process.env, SITE_BASE: "/x" }, encoding: "utf8",
    });
    assert.equal(r.status, 0, r.stderr);
    const home = readFileSync(join(out, "index.html"), "utf8");
    assert.ok(home.includes('href="/x/"'), "brand link");
    assert.ok(home.includes('href="/x/alerts/unfamiliar-signin"'), "alert link");
    const alert = readFileSync(join(out, "alerts/unfamiliar-signin/index.html"), "utf8");
    assert.ok(alert.includes('href="/x/"'));
    for (const f of htmlFiles(out)) {
      for (const m of readFileSync(f, "utf8").matchAll(/\b(?:href|src)="(\/[^"]*)"/g)) {
        assert.ok(m[1] === "/x" || m[1].startsWith("/x/"), `${f}: unprefixed ${m[1]}`);
      }
    }
  } finally {
    rmSync(out, { recursive: true, force: true });
  }
});

test("build-data fails clearly when a referenced query has no result file", () => {
  const dir = mkdtempSync(join(tmpdir(), "results-"));
  try {
    copyFileSync(join(siteDir, "tests/fixtures/results/q01_user_signins_30d.json"), join(dir, "q01_user_signins_30d.json"));
    const r = spawnSync("node", ["scripts/build-data.mjs"], {
      cwd: siteDir, env: { ...process.env, FIXTURES: "", RESULTS_DIR: dir }, encoding: "utf8",
    });
    assert.equal(r.status, 1);
    assert.match(r.stderr, /build-data: .*query q\d\d_\w+ has no result file/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("every runbook has its own page with all steps and query blocks", () => {
  for (const tree of data("trees.json")) {
    const html = read(`alerts/${tree.alert}/index.html`);
    for (const n of tree.nodes) assert.ok(html.includes(`id="step-${n.id}"`), `${tree.alert}/${n.id}`);
    assert.equal((html.match(/<button[^>]*\bdata-run\b/g) ?? []).length, tree.nodes.filter((n) => n.query).length, tree.alert);
  }
});
