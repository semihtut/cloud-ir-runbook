# Cloud IR Runbook Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A free static site that teaches the "Unfamiliar sign-in properties" (AiTM) investigation as a decision tree with fixed KQL queries whose results were recorded from a real KQL engine on deterministic synthetic logs, plus the pipeline and harness that produce it.

**Architecture:** A Python pipeline turns a scenario file into synthetic log CSVs, loads them into Kustainer in CI, runs every fixed query and stores the results as JSON. Validators enforce the fictional identity and the runbook content contract. An Astro static site renders the decision tree and recorded results. A bounded Author-Skeptic loop (max 3 rounds) drives content creation.

**Tech Stack:** Python 3.11, pytest, PyYAML, azure-kusto-data (Kustainer client), Kustainer (Docker, amd64, CI only), Astro + TypeScript + vitest, GitHub Actions + Pages.

**Spec:** `docs/superpowers/specs/2026-12-20-cloud-ir-runbook-design.md`

## Global Constraints

- Project language is English (site, docs, code, queries).
- Only these tables: `SigninLogs`, `AADNonInteractiveUserSignInLogs` (separate from the first), `AuditLogs`, `OfficeActivity`. OfficeActivity operation values/`Parameters` and sign-in `ResultType` meanings are labelled "derived from documentation, not verified" wherever shown.
- Fixed identity: domain `contoso.com`, tenant ID `00000000-1111-2222-3333-444444444444`, 12 fixed users, IPs only in `198.51.100.0/24`, `203.0.113.0/24`, `192.0.2.0/24`, IPv6 `2001:db8::/32`.
- No real customer data, names, tenant IDs, domains, IPs or app names anywhere in the repo.
- The reader never writes queries; every query shows "Run" (recorded result, labelled "N records · pre-recorded on synthetic data", no invented execution time) and "Copy KQL".
- Home page and every query carry the "ingestion differs per company, adapt carefully" note.
- Results must come from the real KQL engine, never hand-written.
- Every decision-tree node has a "why this may mislead" and "what to verify it with" section; every "close as benign" outcome has an evidence field.
- Generation is deterministic (same scenario + seed gives identical files).
- Review loop: maximum 3 Author-Skeptic rounds.
- Licenses: MIT (code), CC BY 4.0 (runbook content).

## Review Focus

- A scenario step references an unknown user/IP/table: expect a clear validation error naming the step, not a crash.
- An IP just outside a documentation range (e.g. `198.51.101.1`, `203.0.114.1`) or a real-looking IPv6: guard must reject; `2001:db8::1` must pass.
- A query returns zero rows: recorder must fail the build when the query's `expects.min_rows` is above zero, and store an empty result (not crash) when it is zero.
- A "close as benign" outcome with an empty or whitespace evidence field: validator rejects.
- Result cells that are null, very long (user agents), or contain commas/newlines: JSON round-trip and table rendering stay intact.
- Running the generator twice, and on a different day/machine: byte-identical output.
- Denylist file absent (fresh clone): guard still enforces domain/IP/tenant rules and says the denylist is missing instead of failing silently.

---

### Task 1: Repo scaffold, fixed identity, guard

**Files:**
- Create: `pyproject.toml`, `LICENSE` (MIT), `LICENSE-CONTENT` (CC BY 4.0 text), `README.md`, `pipeline/__init__.py`, `pipeline/identity.py`, `pipeline/guard.py`, `guard/denylist.sha256` (empty file with a header comment), `tests/test_guard.py`
- Test: `tests/test_guard.py`

**Interfaces:**
- Produces in `pipeline/identity.py`: `TENANT_DOMAIN: str`, `TENANT_ID: str`, `@dataclass(frozen=True) class User: upn: str; display: str; user_id: str; role: str` (role in `"normal"|"admin"|"service"`), `USERS: tuple[User, ...]` (12; user ids are `uuid5(NAMESPACE_DNS, upn)`), `is_allowed_ip(ip: str) -> bool`.
- Produces in `pipeline/guard.py`: `@dataclass class Finding: path: str; line: int; rule: str; text: str`, `scan_text(path: str, text: str, denylist_hashes: set[str]) -> list[Finding]`, `scan_repo(root: Path) -> list[Finding]`, and CLI `python -m pipeline.guard` (exit 1 if findings; prints `denylist missing` notice when the file is absent).

- [ ] **Step 1: Write failing tests** in `tests/test_guard.py`: `test_allows_doc_ipv4` (`198.51.100.10`, `203.0.113.45`, `192.0.2.66` pass), `test_rejects_ip_outside_doc_ranges` (`198.51.101.1`, `203.0.114.1`, `8.8.8.8` each give rule `ip`), `test_allows_doc_ipv6` (`2001:db8::1`) and `test_rejects_real_ipv6` (`2600:1234:5678::1`), `test_rejects_foreign_domain` (`user@example.org` and `login.example.net` give rule `domain`; `a@contoso.com` passes), `test_rejects_foreign_tenant_id` (a line `"TenantId": "<other guid>"` gives rule `tenant`; the fixed TENANT_ID passes; random correlation GUIDs in other fields pass), `test_denylist_hash_match` (sha256 of a lowercase token in the set gives rule `denylist`), `test_missing_denylist_reports_notice`, `test_users_are_twelve_and_stable` (12 users, ids identical across two imports).
- [ ] **Step 2: Run** `pytest tests/test_guard.py -v`. Expected: FAIL (modules missing).
- [ ] **Step 3: Implement** `identity.py` and `guard.py` per the signatures. Domain rule: any `name@domain` or hostname-like token ending in a TLD that is not `contoso.com` (allow `microsoft.com`, `microsoftonline.com`, `learn.microsoft.com` via a small allow list in `guard.py`). Denylist: hash each lowercase alphanumeric token of length >= 4 and compare against the set. Skip `.git/`, `node_modules/`, `dist/`, `guard/denylist.sha256`.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "scaffold repo, fixed identity and data guard"`.

### Task 2: Scenario schema and first scenario file

**Files:**
- Create: `pipeline/scenario.py`, `scenarios/aitm_unfamiliar_signin.yml`, `tests/test_scenario.py`

**Interfaces:**
- Consumes: `identity.USERS`, `identity.is_allowed_ip`.
- Produces: `@dataclass class Step: kind: Literal["signin","noninteractive","audit","office"]; at_minutes: int; user: str; ip: str; app: str; result_type: int; user_agent: str; operation: str; tag: str; extra: dict`; `@dataclass class Scenario: name: str; seed: int; window_days: int; steps: list[Step]`; `load_scenario(path: Path) -> Scenario`; `class ScenarioError(ValueError)` whose message names the step index and field.

- [ ] **Step 1: Write failing tests**: `test_loads_aitm_scenario` (name `aitm_unfamiliar_signin`, seed 1, window_days 30, at least one step per kind, tags include `aitm_phish_click`, `aitm_replay`, `aitm_inbox_rule`), `test_unknown_user_names_step` (message contains `step 2` and `user`), `test_ip_outside_doc_range_rejected`, `test_unknown_kind_rejected`, `test_at_minutes_outside_window_rejected`.
- [ ] **Step 2: Run** `pytest tests/test_scenario.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `load_scenario` with explicit field checks (no schema library needed). Write the AiTM scenario: finance user `carol.nguyen` interactive sign-in from a corporate IP, then proxy-relayed interactive sign-in (tag `aitm_phish_click`), replay from a different country IP with `python-requests` style agent through non-interactive and interactive tables (tag `aitm_replay`), `New-InboxRule` office event with ForwardTo parameter (tag `aitm_inbox_rule`, labelled unverified), a new MFA method audit event (tag `aitm_persistence`). Place all attack steps in the last 3 days of the window.
- [ ] **Step 4: Run** tests. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -am "scenario schema and AiTM scenario"` (use `git add` for new files).

### Task 3: Deterministic baseline generator

**Files:**
- Create: `pipeline/generate.py`, `pipeline/schemas.py`, `tests/test_generate_baseline.py`

**Interfaces:**
- Consumes: `identity`, `scenario.Scenario`.
- Produces: `TABLE_COLUMNS: dict[str, list[str]]` in `schemas.py` (columns for the four tables; the first three copy the column lists of the maintainer's reference samples: TimeGenerated, TenantId, Id, CorrelationId, UserPrincipalName, UserDisplayName, UserId, AppDisplayName, AppId, ResourceDisplayName, ResultType, ResultDescription, IPAddress, Location, LocationDetails, DeviceDetail, UserAgent, ClientAppUsed, IsInteractive, ConditionalAccessStatus, AuthenticationRequirement, AuthenticationProcessingDetails, IncomingTokenType, SessionId, UniqueTokenIdentifier, RiskLevelDuringSignIn, RiskState, Category, OperationName, Type, TestScenario for sign-in tables; AuditLogs per the reference sample; OfficeActivity per Microsoft docs, flagged `UNVERIFIED_TABLES = {"OfficeActivity"}`), `generate(scenario: Scenario) -> dict[str, list[dict[str, str]]]`, `write_csv(tables: dict[str, list[dict]], out_dir: Path) -> None`.
- Baseline rules (from spec 5.3): 12 users, 30 days, per-user stable ASN-like IP pool of 2-3 documentation IPs, city varies within the same country, non-interactive rows dominate (about 85%), benign error codes (70043, 70044, 50173, 700082) at low rate, mixed user agents, two decoy relay/VPN IPs with city jumps in baseline. `TestScenario` is `baseline` for baseline rows. All GUIDs derive from `uuid5` of the seed and a counter.

- [ ] **Step 1: Write failing tests**: `test_deterministic_bytes` (two `write_csv` runs into two tmp dirs have identical file bytes), `test_row_volume` (30 days, between 2000 and 8000 total rows, noninteractive share between 0.75 and 0.92), `test_all_tables_have_declared_columns`, `test_only_allowed_ips_and_domain` (every IP passes `is_allowed_ip`, every UPN ends with `@contoso.com`, every `TenantId` equals `TENANT_ID`), `test_benign_error_codes_present_in_baseline`, `test_decoy_city_jump_in_baseline` (some user has two rows within 60 seconds with different `Location` city and a decoy IP).
- [ ] **Step 2: Run** `pytest tests/test_generate_baseline.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** with `random.Random(scenario.seed)` only (no global random, no `datetime.now`; window start fixed at 2026-11-03T06:00:00Z + day offsets).
- [ ] **Step 4: Run** tests. Expected: PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "deterministic baseline log generator"`.

### Task 4: Scenario injection and CLI

**Files:**
- Modify: `pipeline/generate.py`
- Create: `pipeline/__main__.py` (subcommands `generate`, `guard`), `tests/test_generate_scenario.py`

**Interfaces:**
- Consumes: Task 3 `generate`, Task 2 `Step`.
- Produces: `generate` now appends scenario rows with `TestScenario` set to `step.tag`; CLI `python -m pipeline generate scenarios/aitm_unfamiliar_signin.yml out/logs` writes CSVs and then runs the guard on `out/logs` (non-zero exit on findings).

- [ ] **Step 1: Write failing tests**: `test_tags_present` (each tag in the scenario appears in the intended table with the intended user and IP), `test_attack_rows_inside_last_three_days`, `test_replay_uses_different_country_and_agent_than_user_baseline`, `test_cli_writes_four_csvs_and_guard_passes` (invoke via `subprocess` with `-m pipeline`), `test_office_rows_marked_unverified` (the generated CSV for OfficeActivity has no hidden marker, but `schemas.UNVERIFIED_TABLES` contains it).
- [ ] **Step 2: Run** `pytest tests/test_generate_scenario.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** injection (rows built by the same row builders as baseline so columns match) and the CLI.
- [ ] **Step 4: Run** `pytest -q`. Expected: all PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "scenario injection and pipeline CLI"`.

### Task 5: Query format and Kustainer recorder

**Files:**
- Create: `pipeline/record.py`, `queries/q01_user_signins_30d.kql` and `.yml`, `queries/q02_replay_signals.kql` and `.yml`, `queries/q03_inbox_rules.kql` and `.yml`, `tests/test_record_unit.py`, `tests/integration/test_record_kustainer.py`
- Test: unit tests run everywhere; integration tests marked `@pytest.mark.kustainer` (CI only)

**Interfaces:**
- Consumes: CSVs from Task 4.
- Produces: query metadata file shape `{id: str, title: str, why: str, how_to_read: str, may_mislead: str, adapt_note: str, expects: {tag: str|null, min_rows: int}}`; `load_queries(dir: Path) -> list[Query]`; `to_result_json(columns: list[tuple[str, str]], rows: list[list]) -> dict` returning `{columns: [{name,type}], rows, rowCount}`; `record(queries_dir: Path, logs_dir: Path, out_dir: Path, endpoint: str = "http://localhost:8080") -> None` writing `<id>.json`; raises `RecordError` if a result has fewer than `expects.min_rows` rows or, when `expects.tag` is set, if none of the returned rows trace back to that `TestScenario` tag (queries that need this must project `TestScenario` into a hidden column named `_tag` which is stripped from the stored JSON).
- Queries start with `union SigninLogs, AADNonInteractiveUserSignInLogs` where sign-ins are involved, and filter `UserPrincipalName == "carol.nguyen@contoso.com"` and `TimeGenerated > ago(30d)` relative to a fixed anchor via `let anchor = datetime(2026-12-03);` so recorded results do not depend on today's date; the displayed KQL for readers replaces the anchor line with `now()` through a `display_kql` field computed at build time.

- [ ] **Step 1: Write failing unit tests**: `test_to_result_json_handles_null_long_and_special_cells` (null, 600-char string, `a,b\nc` survive `json.dumps`/`loads`), `test_load_queries_requires_all_metadata_fields`, `test_record_error_when_min_rows_not_met` (with a fake client returning zero rows and `min_rows: 1`), `test_zero_rows_allowed_when_min_rows_zero`, `test_tag_trace_required` (fake client with `_tag` column lacking the expected tag raises), `test_display_kql_replaces_anchor_with_now`.
- [ ] **Step 2: Run** `pytest tests/test_record_unit.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** with the client behind a small `KustoClient` protocol (`execute(db: str, kql: str) -> tuple[list[tuple[str,str]], list[list]]`) so unit tests use fakes; the real implementation uses `azure-kusto-data` with no authentication against Kustainer. Loading CSVs into Kustainer (create tables from `TABLE_COLUMNS`, ingest) is the builder's choice; the integration test asserts post-load row counts equal the CSV row counts.
- [ ] **Step 4: Write integration test** `test_all_queries_pass_expectations` (starts from `docker run -p 8080:8080 mcr.microsoft.com/azuredataexplorer/kustainer-linux:latest` already running; records all queries; asserts files exist and expectations hold). Run in CI only; locally run only if an amd64 Docker is available.
- [ ] **Step 5: Add the `record` subcommand** to `pipeline/__main__.py`: `python -m pipeline record out/logs out/results [--endpoint URL]` calls `record(Path("queries"), logs_dir, out_dir, endpoint)`. Run unit tests (PASS), then commit `git add -A && git commit -m "query format and Kustainer recorder"`.

### Task 6: Runbook content contract and validator

**Files:**
- Create: `pipeline/contract.py`, `runbook/unfamiliar-signin/tree.yml` (skeleton with the root node only), `tests/test_contract.py`

**Interfaces:**
- Produces: tree file shape `{alert: str, title: str, start: str, nodes: [{id, question, query: str|null, how_to_read, may_mislead, verify_with, outcomes: [{id, label, next: str|null, close: "benign"|"escalate"|null, evidence: str|null}]}]}`; `validate_tree(path: Path, query_ids: set[str]) -> list[str]` returning error strings (empty list means valid); CLI `python -m pipeline contract runbook/<alert>/tree.yml`.
- Rules: every node has non-empty `question`, `how_to_read`, `may_mislead`, `verify_with`; `query` is null or in `query_ids`; every `next` points to an existing node; a `close: "benign"` outcome has non-blank `evidence`; `start` exists; no unreachable nodes; no cycles without an outcome that closes.

- [ ] **Step 1: Write failing tests** (one per rule): `test_missing_may_mislead_rejected`, `test_unknown_query_rejected`, `test_dangling_next_rejected`, `test_benign_close_requires_evidence` (empty and whitespace-only both rejected), `test_unreachable_node_rejected`, `test_valid_minimal_tree_passes`.
- [ ] **Step 2: Run** `pytest tests/test_contract.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `validate_tree`, and add the `contract` subcommand to `pipeline/__main__.py` (loads query ids from `queries/*.yml`, prints errors, exit 1 if any).
- [ ] **Step 4: Run** tests. Expected: PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "runbook content contract validator"`.

### Task 7: First alert content (Author step)

**Files:**
- Modify: `runbook/unfamiliar-signin/tree.yml`, `queries/*.yml` (fill text fields)
- Create: `runbook/unfamiliar-signin/README.md` (source list: Microsoft docs pages used)

**Interfaces:**
- Consumes: Task 6 contract; Task 5 queries; spec 5.4 doubt points.
- Produces: a complete tree with at least these nodes: triage (what the alert says), sign-in context (q01), device and agent comparison, MFA-passed doubt, replay signals (q02), mailbox persistence (q03), audit follow-up (new MFA method), escalate and benign-close outcomes. Doubt points from spec 5.4 each appear in some node's `may_mislead`.

- [ ] **Step 1: Write failing check** `tests/test_content.py::test_first_alert_is_valid_and_covers_doubts` (validates `tree.yml` against the real query ids; asserts the strings "MFA", "VPN", "same country", "48 hours" and "mobile carrier" each appear in at least one `may_mislead`).
- [ ] **Step 2: Run** `pytest tests/test_content.py -v`. Expected: FAIL.
- [ ] **Step 3: Author the content** following the contract; every factual claim about Microsoft behaviour cites a docs URL in the README; unverified items carry the "derived from documentation, not verified" phrase.
- [ ] **Step 4: Run** `pytest -q -m "not kustainer"`. Expected: PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "first alert runbook content"`.

### Task 8: Static site

**Files:**
- Create: `site/` Astro project: `site/package.json`, `site/astro.config.mjs`, `site/src/lib/tree.ts`, `site/src/lib/tree.test.ts`, `site/src/components/DecisionTree.astro` (or island), `site/src/components/QueryBlock.astro`, `site/src/pages/index.astro`, `site/src/pages/alerts/[alert].astro`, `site/scripts/build-data.mjs`
- Test: `site/src/lib/tree.test.ts` (vitest), `site/tests/dist.test.mjs`

**Interfaces:**
- Consumes: `runbook/*/tree.yml`, `queries/*.yml`, recorded `out/results/*.json`.
- Produces: `nextNode(tree: Tree, nodeId: string, outcomeId: string): { node: Node | null; closed: "benign" | "escalate" | null }`; `build-data.mjs` copies trees, query metadata and results into `site/src/data/` and fails if any referenced result is missing.
- UI: query block with **Run** (150-400 ms "Running..." then table, header `N records · pre-recorded on synthetic data`), **Copy KQL** (copies `display_kql` preserving newlines), "Why this query" / "How to read this" / "Why this may mislead you" / adaptation note under each; home page leads with the ingestion-differences disclaimer; footer states logs are synthetic and the fictional tenant.

- [ ] **Step 1: Write failing tests**: `tree.test.ts`: `follows_next`, `returns_closed_state_on_close_outcome`, `unknown_outcome_throws`; `dist.test.mjs` (after build): `dist/index.html` contains the disclaimer text, an alert page contains each query's recorded `rowCount` text and the string `pre-recorded on synthetic data`, and a node page never contains an editable query input (no `<textarea`, no `contenteditable`).
- [ ] **Step 2: Run** `npm --prefix site test`. Expected: FAIL.
- [ ] **Step 3: Implement** the lib, build-data script, components and pages; null cells render as an empty cell with `aria-label="null"`, long cells wrap.
- [ ] **Step 4: Run** `npm --prefix site run build && npm --prefix site test`. Expected: PASS (use fixture results in `site/tests/fixtures/results` when real recorded results are absent locally; the build flag `FIXTURES=1` selects them and the page footer then shows "fixture data").
- [ ] **Step 5: Commit** `git add -A && git commit -m "static site with decision tree and recorded results"`.

### Task 9: CI, Pages deploy, repo guard hook

**Files:**
- Create: `.github/workflows/build.yml`, `scripts/pre-commit` (runs `python -m pipeline guard`), `docs/MAINTAINING.md`

**Interfaces:**
- Produces: workflow on push to `main`: install deps, `pytest -q -m "not kustainer"`, `python -m pipeline guard`, start Kustainer service container, `python -m pipeline generate ... && python -m pipeline record ...`, `pytest -q -m kustainer`, `python -m pipeline contract runbook/*/tree.yml`, `npm --prefix site ci && npm --prefix site run build`, deploy `site/dist` to GitHub Pages.

- [ ] **Step 1: Write failing check**: `tests/test_ci_files.py::test_workflow_runs_guard_before_build` parses the YAML and asserts the guard step index is lower than the Pages deploy step index and that the Kustainer integration step exists.
- [ ] **Step 2: Run** `pytest tests/test_ci_files.py -v`. Expected: FAIL.
- [ ] **Step 3: Write** the workflow, hook script and maintainer doc (how to add a denylist entry: `echo -n token | sha256sum` appended to `guard/denylist.sha256`; never commit the token itself).
- [ ] **Step 4: Run** `pytest -q -m "not kustainer"`. Expected: PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "CI, Pages deploy and guard hook"`.

### Task 10: Harness roles and bounded loop

**Files:**
- Create: `harness/roles/extractor.md`, `harness/roles/author.md`, `harness/roles/skeptic.md`, `pipeline/loop.py`, `tests/test_loop.py`, `docs/HARNESS.md`

**Interfaces:**
- Produces: `run_review_loop(author: Callable[[list[str]], str], reviewer: Callable[[str], list[str]], max_rounds: int = 3) -> LoopResult` where `author(findings)` returns the artifact path/text (first call receives `[]`), `reviewer(artifact)` returns findings (empty list means accepted), and `@dataclass class LoopResult: accepted: bool; rounds: int; artifact: str; open_findings: list[str]`.
- Role files: Extractor (Sonnet): article to scenario YAML conforming to Task 2, replacing every real name/IP/domain with the fixed identity; Author (Opus): tree and query metadata following the Task 6 contract; Skeptic (Sonnet): reads against the contract, the doubt rule and cited sources, returns findings as a list. Each role file lists inputs, outputs, forbidden actions (no improvising fields outside the contract, no real data) and the model to use.

- [ ] **Step 1: Write failing tests**: `test_accepts_on_first_clean_review` (rounds == 1), `test_stops_at_three_rounds_with_open_findings` (reviewer always returns a finding; `rounds == 3`, `accepted is False`, findings preserved), `test_author_receives_previous_findings`, `test_max_rounds_zero_rejected` (ValueError).
- [ ] **Step 2: Run** `pytest tests/test_loop.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `run_review_loop`; write the three role files and `docs/HARNESS.md` (pipeline graph: Extractor, Generator, Author, Recorder, Skeptic loop, Validators, with the model per role).
- [ ] **Step 4: Run** `pytest -q -m "not kustainer"`. Expected: all PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "harness roles and bounded review loop"`.
