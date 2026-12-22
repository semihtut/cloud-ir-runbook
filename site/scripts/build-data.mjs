// Reads trees, exported query metadata and recorded results; writes site/src/data/*.json.
// Usage: python -m pipeline export-queries out/queries.json && node scripts/build-data.mjs
// Env: RESULTS_DIR overrides the results directory; FIXTURES=1 reads site/tests/fixtures/results instead of out/results; QUERIES_JSON overrides the queries path.
import { readFileSync, writeFileSync, mkdirSync, readdirSync, existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parse } from "yaml";

const siteDir = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repoDir = resolve(siteDir, "..");
const fixtures = process.env.FIXTURES === "1";
const queriesPath = resolve(process.env.QUERIES_JSON ?? join(repoDir, "out", "queries.json"));
const resultsDir = process.env.RESULTS_DIR ? resolve(process.env.RESULTS_DIR) : fixtures ? join(siteDir, "tests", "fixtures", "results") : join(repoDir, "out", "results");
const resultsOverride = Boolean(process.env.RESULTS_DIR);
const outDir = join(siteDir, "src", "data");

console.log(`build-data: results directory ${resultsDir}`);
if (resultsOverride) console.warn("build-data: RESULTS_DIR override active");

function fail(msg) {
  console.error(`build-data: ${msg}`);
  process.exit(1);
}

if (!existsSync(queriesPath)) fail(`${queriesPath} not found; run "python -m pipeline export-queries out/queries.json" first`);
if (!existsSync(resultsDir)) fail(`${resultsDir} not found; record results first (or build with FIXTURES=1)`);

const queries = JSON.parse(readFileSync(queriesPath, "utf8"));
const byId = Object.fromEntries(queries.map((q) => [q.id, q]));

const results = {};
for (const f of readdirSync(resultsDir).filter((f) => f.endsWith(".json"))) {
  results[f.slice(0, -5)] = JSON.parse(readFileSync(join(resultsDir, f), "utf8"));
}

const runbookDir = join(repoDir, "runbook");
const trees = readdirSync(runbookDir, { withFileTypes: true })
  .filter((d) => d.isDirectory() && existsSync(join(runbookDir, d.name, "tree.yml")))
  .map((d) => parse(readFileSync(join(runbookDir, d.name, "tree.yml"), "utf8")));
if (trees.length === 0) fail("no runbook/*/tree.yml found");

const used = new Set();
for (const tree of trees) {
  for (const node of tree.nodes) {
    if (!node.query) continue;
    if (!byId[node.query]) fail(`node ${tree.alert}/${node.id} references unknown query ${node.query}`);
    if (!results[node.query]) fail(`node ${tree.alert}/${node.id}: query ${node.query} has no result file in ${resultsDir}`);
    used.add(node.query);
  }
}

mkdirSync(outDir, { recursive: true });
const write = (name, data) => writeFileSync(join(outDir, name), JSON.stringify(data, null, 2) + "\n");
write("trees.json", trees);
write("queries.json", Object.fromEntries([...used].map((id) => [id, byId[id]])));
write("results.json", Object.fromEntries([...used].map((id) => [id, results[id]])));
write("meta.json", { fixtures });
console.log(`build-data: ${trees.length} tree(s), ${used.size} query result(s)${fixtures ? " (fixtures)" : ""}`);
