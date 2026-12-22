# Build harness

This is the working discipline for producing new alerts' content. It is build-time only and is not shipped to
site readers. The goal is to stop a model from improvising: fixed contracts, narrow roles, cheap models where
possible, and a bounded review loop.

## Pipeline

    article
       |  Extractor (Sonnet)
       v
    scenarios/<alert>.yml --(python -m pipeline generate)--> synthetic log CSVs   [script]
       |                                                          |
       |                                         queries/*.yml + *.kql
       v                                                          |
    Author (Opus) --> runbook/<alert>/tree.yml, queries ----------+
       ^   |                                                      |
       |   v                                                      v
    Skeptic (Sonnet) findings        python -m pipeline record (CI, Kustainer) --> JSON results [script]
       (max 3 rounds)                                             |
                                    validators: contract, guard, tests, CI

## Roles and models

| Step | Who | Why this tier |
|---|---|---|
| Extract | Sonnet (`harness/roles/extractor.md`) | mechanical fill of a fixed schema, schema + guard catch errors |
| Generate | script (`pipeline/generate.py`) | deterministic, no model |
| Author | Opus (`harness/roles/author.md`) | the only judgement-heavy step |
| Record | script (`pipeline/record.py`, CI) | results must come from a real engine |
| Skeptic | Sonnet (`harness/roles/skeptic.md`) | checking against a list is cheaper than authoring |
| Validate | scripts (`contract`, `guard`, pytest) | no model |

The roles are written procedures (prompts). Nothing in the repo launches them automatically.

## Contracts between steps

- Scenario: YAML read by `pipeline/scenario.py` (`name`, `seed`, `window_days`, `steps`).
- Logs: four CSVs from `python -m pipeline generate <scenario> <out_dir>`, which also runs the guard on them.
- Queries: `queries/<id>.yml` metadata (including `inputs` and `pivot_why`) plus `<id>.kql`, which opens with the
  alert-entity input block; lines ending `// @synthetic` are stripped for display.
- Tree: `runbook/<alert>/tree.yml`, checked by `python -m pipeline contract <tree>`.
- Results: `python -m pipeline record <logs_dir> <out_dir>` writes JSON (needs Kustainer; CI does it).
- Review: the Skeptic returns a bullet list `- [Important|Minor] <node id>: ...`; an empty list means accepted.

## Bounded loop

`pipeline/loop.py` has `run_review_loop(author, reviewer, max_rounds=3)`. The author gets `[]` first, then the
previous round's findings; the loop stops at the first empty review. After 3 rounds with findings still open it
stops and returns them as `open_findings`. Report them to the maintainer; the maintainer rules. Do not start a
fourth round on your own.

## Adding a new alert

1. Pick an article. Run the Extractor, get `scenarios/<alert>.yml`; it must pass `python -m pipeline generate`.
2. The Author writes the queries (`queries/`), each with `expects.tag` and `min_rows`, then `runbook/<alert>/`. It
   must pass `python -m pipeline contract` and `pytest -q -m "not kustainer"`.
3. Run the Skeptic; feed findings back to the Author. At most 3 rounds, then report to the maintainer.
4. Make CI record the new alert. Today `.github/workflows/build.yml` generates one scenario
   (`scenarios/aitm_unfamiliar_signin.yml`) and runs one `record out/logs out/results`; `record` clears all tables
   and runs every query against that ONE logs dir. The maintainer must merge the new alert's steps and tags into
   that scenario file so the one logs dir holds its rows. Without this, the new queries run against the old logs
   and fail `expects.tag`/`min_rows`, or the site build finds no result file. Recording several scenarios or logs
   dirs would need code changes in `pipeline/record.py`; that is future work.
5. The site needs no code change: `build-data.mjs` and the alert page iterate `runbook/*/tree.yml`. Exception: the
   home page (`site/src/pages/index.astro`) hard-codes the text "Microsoft Entra ID Protection alert" for every
   tree, so change that label if the new alert is not an Entra ID Protection alert.
6. Push. CI runs guard, contract, generate, record (real KQL engine), integration tests and the site build.

## Human-only checks

- Verify every cited Microsoft page yourself; the Skeptic's check is not a replacement.
- Secrets and real data never enter the repo. Real customer strings go into the untracked `guard/denylist.local.sha256` only as hashes
  (see `docs/MAINTAINING.md`).
- Read new KQL by eye: only CI recording proves it runs.
