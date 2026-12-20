# Cloud IR Runbook — Design (working name)

Status: draft for approval. Date: 2026-12-20. Language of the project: English.

## 1. Intent and why

An open-source, free, static website that teaches SOC analysts and security engineers how to
**investigate cloud / Microsoft-cloud alerts step by step**: what an attack looks like in the logs, what to
look at first, how to read each result, how to hunt for related activity, and when to escalate.

It is a response book, not a KQL course. The reader never writes queries. The runbook ships a fixed set of
KQL queries; each one explains **why it is needed** and **how to read its result**. The reader can press
"Run" to see a recorded result, and copy the KQL to run it in their own tenant.

The author's reason for the shape: investigations go wrong when analysts trust the first signal ("MFA passed,
so it is legit"). The project must teach the reader to **doubt** at every step.

## 2. Goals, non-goals, anti-goals

Goals
- First alert only: **"Unfamiliar sign-in properties"**, phishing-based, scenario = AiTM (token theft). More alerts later, same pattern.
- Alert-based **decision tree** (not a linear checklist). Every node says why its finding may be misleading and how to verify it.
- Every "close as benign" outcome requires cited evidence.
- Fully static, free to host (GitHub Pages), no Microsoft account, no Docker for the reader.
- Synthetic logs: normal activity plus anomalous IOCs, deterministic, reproducible from a scenario file.
- Given an article about an attack, the project can produce a scenario file and from it new synthetic logs.

Non-goals
- Teaching KQL syntax. Letting readers type their own queries. A live query engine on the site.
- Contributions from others (single-maintainer repo, no contribution workflow).
- Covering every alert in v1.
- Translation (Turkish may come later).

Anti-goals (failure even if it "works")
- Any real customer data, names, tenant IDs, domains, IPs or app names in the repo.
- Query results that were hand-written and do not match the query shown.
- Runbook text that tells the reader a signal is conclusive without a "why this may mislead" note.
- Claude improvising structure or facts per alert instead of following the fixed contracts.

## 3. Constraints

- Table and column names must be correct. Source of truth, in order: Microsoft official docs, then the maintainer's real-derived synthetic samples (`SigninLogs`, `AADNonInteractiveUserSignInLogs`, `AuditLogs`). Anything else is labelled "derived from documentation, not verified".
- Known unverified: `OfficeActivity` operation values and `Parameters` content; sign-in `ResultType` code meanings (official page not yet sourced); nested JSON of `AuthenticationDetails`.
- Companies ingest logs differently (table/column names, Sentinel vs Splunk). The site states this first, on the home page and on every query ("adapt carefully" note). The project teaches the logic; adapting queries is the reader's job.
- Fixed fictional identity everywhere: tenant domain `contoso.com`, tenant ID `00000000-1111-2222-3333-444444444444`, fixed 12-user set, documentation-only IP ranges (`198.51.100.0/24`, `203.0.113.0/24`, `192.0.2.0/24`, IPv6 `2001:db8::/32`).
- Real logs and the maintainer's private Claude Project content stay outside the repo; only anonymised behavioural patterns (sequence, timing, technique) may inform scenarios.

## 4. Approaches considered

How query results are produced for the site:
- A. **Build-time real KQL engine (Kustainer), results recorded as JSON, shown on a static site.** Chosen.
  Real KQL output; a broken query breaks the build; each query can be asserted against scenario-tagged rows. Cost: Docker image is amd64 (Apple Silicon unreliable, unverified), so recording runs in GitHub Actions (amd64).
- B. SQL/DuckDB twin of each query. Rejected: the displayed result would be SQL's, not KQL's, and the two can silently diverge.
- C. Free Azure Data Explorer cluster. Rejected: needs a Microsoft account, contradicts the "no Microsoft" goal.

The maintainer picked A (after asking for results to feel like a real query run, which A delivers).

## 5. Decisions

### 5.1 Site experience
- Static pages (static site generator; builder's call, suggested Astro or similar) with a small interactive decision-tree component.
- Query block: KQL, **Run** (short "Running…" animation, then results table), **Copy KQL**.
- Result header says "N records · pre-recorded on synthetic data". No invented execution time.
- Under each result: "How to read this" and "Why this may mislead you".
- Home page leads with the ingestion-differences disclaimer.

### 5.2 Runbook content contract (validated by script)
Each alert has a decision tree. Each node must contain: question, query reference, how to read, **why this finding may be misleading**, **what to verify it with**, outcomes. Outcomes "close as benign" require an evidence field. Nodes missing a doubt section fail validation.

### 5.3 Synthetic data
- Deterministic generator driven by a **scenario file** (schema validated). Same seed gives same output.
- Tables: `SigninLogs`, `AADNonInteractiveUserSignInLogs` (separate), `AuditLogs`, `OfficeActivity` (unverified, labelled). Rows carry a `TestScenario` tag used only for tests.
- Baseline realism requirements (learned from real samples, no real values): per-user stable ASN but varying city; non-interactive tables dominate volume; benign error codes appear in baseline (token expiry, device-auth required, revoked grant); mixed user agents; relay/VPN-style IPs with city jumps exist in baseline as decoys.
- Size: 12 users, 30 days, a few thousand rows; attack rows embedded in baseline.
- Existing reference generators (`gen_noninteractive_audit.py`, `gen_signinlogs.py` style) are reusable ideas: stable user IDs, documentation IPs, `TestScenario` tag. They are not published as is.

### 5.4 First scenario (AiTM)
Finance employee gets a fake "document shared" mail. An AiTM proxy relays the real Microsoft login; the user enters the password and approves MFA. Attacker replays the stolen session token from another country with a different device and user agent, reads the mailbox, creates an inbox rule. Logs: sign-in tables, `AuditLogs`, `OfficeActivity`.
Doubt points to cover: "MFA passed so it is legit"; VPN / travel false positives; attacker proxy in the user's own country; detection latency (real-time detections 5-10 min, offline up to 48 h per Microsoft docs); city jitter on mobile carriers; relay/CDN IPs as decoys.

### 5.5 Build harness (development discipline, not shipped)
Goal: stop Claude from improvising. Written spec first; fixed contracts; roles with cost-aware models; bounded loop.
Roles (graph pipeline):
1. Extractor (Sonnet): article to scenario file (schema-checked).
2. Generator (script, no model): scenario to synthetic logs.
3. Author (Opus): decision tree and runbook text for the alert, using the content contract.
4. Query recorder (script): runs every query in Kustainer, saves JSON results.
5. Skeptic reviewer (Sonnet): reads runbook against contracts and doubt rule, checks claims against sources; returns findings.
6. Validators (scripts): scenario schema, content contract, identity allow-list and denylist (blocks any non-fictional domain, tenant GUID, IP outside documentation ranges, known customer strings), per-query assertions against `TestScenario` rows.
Loop: Author to Skeptic to Author, **maximum 3 rounds**, then stop and report. Same pipeline for every future alert.

### 5.6 Repo
Working name `cloud-ir-runbook` (maintainer can rename). License: MIT for code, CC BY 4.0 for runbook content. Recording runs in GitHub Actions; Pages deploys from the build.

## 6. Left to the builder
Choice of static site tool; exact scenario file schema; file layout; styling; how the decision-tree component stores state; Kustainer loading details; how the denylist is maintained without itself containing real customer strings (suggest hashed entries or a local untracked file).

## 7. Open items
- Source for official `ResultType` meanings; until found, labelled unverified.
- `OfficeActivity` samples; until provided, labelled unverified.
- Optional: export of the maintainer's Claude Project for pattern extraction (outside the repo).
