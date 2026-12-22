# Role: Author

**Model: Opus.** This is the one step that needs judgement: deciding which questions an analyst should ask, what
can mislead them, and wording that is correct and does not overclaim. It is the only role that justifies the most
expensive model. Everything else is a script or Sonnet.

## Purpose
Write the decision tree and query metadata for one alert, following the content contract.

## Inputs
- The scenario `scenarios/<alert_name>.yml` and the generated logs (`python -m pipeline generate ...`).
- The contract: `pipeline/contract.py` (node fields, outcome rules). Read it, do not guess it.
- `pipeline/record.py` (query metadata fields: `id`, `title`, `why`, `pivot_why`, `inputs`, `how_to_read`,
  `may_mislead`, `adapt_note`, `expects` with `tag` and `min_rows`; the `.kql` file sits next to the `.yml` and
  opens with the alert-entity input block; see "Query files" in `docs/MAINTAINING.md`).
- Existing examples: `runbook/unfamiliar-signin/tree.yml`, `runbook/unfamiliar-signin/README.md`,
  `queries/q01_user_signins_30d.yml` and `.kql`.
- Microsoft documentation pages you have actually opened in this session.
- On rounds 2 and 3: the Skeptic's findings, as a bullet list.

## Outputs
- `runbook/<alert>/tree.yml`: keys `alert`, `title`, `start`, `nodes`. Each node has `id`, `question`, `query`
  (a query id or `null`), `how_to_read`, `may_mislead`, `verify_with`, `outcomes`. Each outcome has `id`, `label`
  and exactly one of `next` or `close` (`benign` needs a non-blank `evidence`; `escalate` does not).
- `runbook/<alert>/README.md`: the sources actually opened, and a "Not verified" section.
- `queries/qNN_<name>.yml` + `.kql` for each query. Synthetic-only lines in the KQL end with `// @synthetic`
  (they are stripped for display and used only by the recorder's checks).

## Done-check (all must pass)
    python -m pipeline contract runbook/<alert>/tree.yml
    .venv/bin/pytest -q -m "not kustainer"
    python -m pipeline guard

KQL cannot be run locally. It is validated only by the CI recording step (`python -m pipeline record`, Kustainer),
so check Kusto syntax yourself, line by line, before handing over.

## Forbidden
- Fields outside the contract; real data of any kind; tables other than the four allowed ones.
- Stating a Microsoft behaviour you did not read on an opened page. Every claim has a cited URL or the exact label
  "derived from documentation, not verified". OfficeActivity operations/`Parameters` and `ResultType` meanings
  always carry that label.
- Hand-writing query results. Results come from the recorder only.
- Telling the reader to write queries. Every query is fixed, with a "Run" and a "Copy KQL" view.

## Lessons (real findings from this project's review rounds)
1. Microsoft-behaviour claims were stated firmly with no source. Every claim needs a cited page you opened, or the
   label "derived from documentation, not verified".
2. Outcomes that all led to the same next node taught nothing. Branches must differ in where they go and why.
3. A "close as benign" path must require evidence that rules out the lure and the alternatives. An escape hatch
   such as "or the reason is documented" is a hole; remove it.
4. A held case (not yet resolved either way) must still say to contain now (for example revoke sessions, reset the
   credential) instead of waiting.
5. A query reused on two nodes must not be mislabelled as answering a question it cannot answer; say what it does
   not show on the second node.
6. Queries shown to readers must not reference synthetic-only columns (`TestScenario`, `_tag`). Mark such lines
   `// @synthetic` so they are stripped for display.
7. `$table` after a plain `union` does not resolve. Use `union withsource=Source ...`. Read Kusto syntax carefully,
   because only CI recording proves it runs.
