# Maintaining cloud-ir-runbook

## Guard hook

The guard rejects anything that is not the fictional identity: real-looking domains, IPs outside the
documentation ranges, other tenant IDs, and denylisted tokens. Install it once per clone:

    cp scripts/pre-commit .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit

Run it by hand with `python -m pipeline guard` (exit 1 on findings). CI runs it too, before anything is built.

## Denylist

`guard/denylist.sha256` holds SHA-256 hashes of forbidden tokens (a real customer name, tenant, host...), one per
line. The guard lowercases every alphanumeric run of 4+ characters on each scanned line and hashes it, so add the
hash of the lowercase token:

    printf %s token | tr A-Z a-z | shasum -a 256 | cut -d' ' -f1 >> guard/denylist.local.sha256

The guard never prints a matched token, only `(hash <first 8 hex chars>)`.

Real customer-name hashes go ONLY in `guard/denylist.local.sha256` (same format, gitignored, optional; the guard
loads it in addition to the committed file and says nothing when it is absent). An unsalted SHA-256 of a short name
is dictionary-attackable, so the committed `guard/denylist.sha256` should hold only non-sensitive examples or
placeholders. CI cannot enforce the local list; run the guard locally (pre-commit hook) before pushing.

Never commit the token itself, not even in a commit message. If the committed file is missing the guard says so
and still enforces the domain, IP and tenant rules.

## CI (`.github/workflows/build.yml`)

Push to `main`, manual dispatch, and pull requests (pull requests build and test, never deploy). One `build` job:
unit tests (`-m "not kustainer"`), guard, runbook contract, generate logs, record results against a Kustainer
service container, integration tests with `REQUIRE_KUSTAINER=1` (they fail instead of skipping), export queries,
build the site from the recorded results (`SITE_BASE=/<repo name>`, no fixtures), vitest and dist tests, upload
`site/dist`. A separate `deploy` job publishes to GitHub Pages on `main` only. In the repository settings set
Pages source to "GitHub Actions".

## Running things locally

    pip install -e ".[dev]"
    pytest -q -m "not kustainer"
    python -m pipeline guard
    python -m pipeline contract runbook/*/tree.yml
    python -m pipeline generate scenarios/aitm_unfamiliar_signin.yml out/logs
    python -m pipeline export-queries out/queries.json
    FIXTURES=1 npm --prefix site run check      # site against test fixtures

Recording (`python -m pipeline record out/logs out/results`) and `pytest -m kustainer` need Kustainer, which is a
Docker amd64 image; run them in CI. A real-data build never uses `FIXTURES` or `RESULTS_DIR`
(`build-data` logs the results directory and warns when `RESULTS_DIR` is set).

## Adding a new alert

1. Write a scenario in `scenarios/` (fixed users and documentation-range IPs only) and generate its logs.
2. Add queries as `queries/<id>.kql` plus `<id>.yml` (see "Query files" below).
3. Add `runbook/<alert>/tree.yml` (each node needs "why this may mislead" and "what to verify it with"; every
   "close as benign" outcome needs evidence) and a README with the cited sources.
4. Run the guard and the contract check. CI generates one scenario and `record` clears all tables and runs every
   query against ONE logs dir, so merge the new scenario's rows into that one scenario file (or its logs); do not
   add workflow lines for a second scenario (supporting several logs dirs is future work in `pipeline/record.py`).
5. The alert page needs no new file: `site/src/pages/alerts/[alert].astro` is built from `runbook/*/tree.yml`.
   Extend `site/tests/dist.test.mjs` only if the new alert is not covered by its data-independent checks.

## Query files

Each query is a pair `queries/<id>.kql` + `queries/<id>.yml`. `pipeline/record.py` (`load_queries`) rejects a
query that breaks these rules, so `export-queries`, `contract` and `record` all fail on it.

The `.kql` file starts with the input block, exactly these marker lines, holding one `let` per alert entity the
query needs and nothing else:

    // ---- Inputs from your alert: replace these values ----
    // The user named in the alert (user principal name).
    let user = "carol.nguyen@contoso.com";
    // ---- End of inputs ----
    let anchor = datetime(2026-12-03);

Use the variables in the body, never the literal values. Keep `let anchor = datetime(2026-12-03);` as its own
line right after the block: the site shows it as `let anchor = now();`. Lines ending `// @synthetic` (the `_tag`
column) are stripped from the displayed query. Entity names used so far: `user`, `alert_ip`, `session_id`,
`correlation_id`. Only fixed synthetic values go in the block (contoso.com users, documentation-range IPs,
generated GUIDs).

The `.yml` file has these fields, all required and non-empty:

- `id`, `title`, `why` (what the query does and why it exists), `how_to_read`, `may_mislead`, `adapt_note`
  (must say that ingestion differs per company).
- `pivot_why`: one paragraph, starting "We pivot on ...": why this entity, what question it answers, what you
  expect to learn, and what it does NOT prove.
- `inputs`: a list of `{name, from_alert}`. `name` is the `let` variable in the input block (lowercase
  identifier); `from_alert` says where the analyst finds the value in the alert or the flagged sign-in record.
  Every entry must be declared in the block, and the tests check that every declared input is used.
- `expects`: `tag` (a `TestScenario` value one returned row must carry) and `min_rows`.

Microsoft claims carry an inline `(source: <learn.microsoft.com URL>)` listed in the runbook README, or the label
"derived from documentation, not verified". The site renders `inputs` as "Inputs from your alert" and
`pivot_why` as "Why this pivot" above the KQL (`site/src/components/QueryBlock.astro`). A new query also needs a
fixture result in `site/tests/fixtures/results/<id>.json` for `FIXTURES=1` builds once a tree node uses it.

## Open verification items (humans)

- Every Microsoft docs page cited in `runbook/unfamiliar-signin/README.md` must be opened and checked by a person.
- OfficeActivity operation names and `Parameters` shapes are derived from documentation, not verified.
- AuditLogs JSON paths (`InitiatedBy.user.ipAddress`, `TargetResources[0].displayName`, the consent permissions
  property) and SessionId/CorrelationId behaviour across token refreshes are derived from documentation, not
  verified. q04-q08 have never been run on a real engine before their first CI recording.
- Sign-in `ResultType` meanings are derived from documentation, not verified.
- First CI run on GitHub has never been exercised; expect to iterate on the Kustainer service startup.
