# Cloud IR Runbook

An open-source static site that teaches cloud incident response investigation
as a decision tree. The first runbook covers the "Unfamiliar sign-in
properties" (adversary-in-the-middle) alert, with fixed KQL queries and
pre-recorded results.

- All logs are synthetic. They belong to a fictional tenant (`contoso.com`);
  no real customer data, names, tenant IDs, domains or IPs are used.
- Query results are recorded from a real KQL engine, never hand-written.
- Log ingestion differs per company. Queries need to be adapted to your own
  table and column setup before you use them.
- Every query starts from the facts an alert gives you (the user, the IP
  address and the session ID) in a marked input block, and says why it pivots
  on that entity and what its result cannot prove.

## How it works

A scenario file (`scenarios/`) generates synthetic Entra ID sign-in and Office activity logs. The fixed KQL queries
in `queries/` are run against those logs by Kustainer (the Kusto emulator, a Docker amd64 image) in GitHub Actions;
the results are stored as JSON. The site is static (Astro) and shows these pre-recorded results next to the
decision tree in `runbook/`. Nothing is executed in the browser, and recording is not run locally.

The live site will be the GitHub Pages of this repository once Pages is enabled in the repository settings.

## Run locally

    python3 -m venv .venv
    .venv/bin/pip install -e '.[dev]'
    .venv/bin/pytest -q -m "not kustainer"
    .venv/bin/python -m pipeline guard
    .venv/bin/python -m pipeline generate scenarios/aitm_unfamiliar_signin.yml out/logs
    .venv/bin/python -m pipeline export-queries out/queries.json     # needed before any site build
    FIXTURES=1 npm --prefix site run check                           # site against test fixtures

`FIXTURES=1` uses the recorded-style fixtures in `site/tests/fixtures`; real results come only from CI. See
`site/README.md` for the other site commands.

More: maintenance, guard and denylist in `docs/MAINTAINING.md`; build harness (roles, bounded review loop, how to
add an alert) in `docs/HARNESS.md`.
Community reading and reuse terms of third-party sources: `docs/RESOURCES.md`.

## Licenses

Code: MIT (`LICENSE`). Runbook content: CC BY 4.0 (`LICENSE-CONTENT`).
