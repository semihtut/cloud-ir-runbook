# Community resources

Further reading for the runbook, from Bert-Jan Pals ([bert-janpals.com](https://bert-janpals.com/)),
a defensive-security practitioner and Microsoft Security MVP. We link to this work and describe it in our
own words. We do not copy it.

## Reuse terms (checked 2026-12-20)

| Source | Terms | What we do |
|---|---|---|
| bert-janpals.com and kqlquery.com (posts, pages) | No licence stated; footer reads "© Bert-Jan Pals" | Treat as all rights reserved. Link and paraphrase only. Never copy text or code. |
| github.com/Bert-JanP/Hunting-Queries-Detection-Rules | BSD 3-Clause; README asks for credit to @Bert-JanP | May be reused if the copyright notice and disclaimer are kept. We write our own queries and link here instead. |
| github.com/Bert-JanP/KustoHawk | BSD 3-Clause | Same. |

If a query is ever copied from these repositories, add the BSD-3-Clause notice with the file and credit the author.
The other repositories listed below were not checked for licences.

## Closest to this runbook (unfamiliar sign-in, AiTM)

Hunting-Queries-Detection-Rules, folder "Azure Active Directory"
(https://github.com/Bert-JanP/Hunting-Queries-Detection-Rules/tree/main/Azure%20Active%20Directory):

- `PotentialAiTMPhishing.md`: successful OfficeHome sign-ins with no device ID, grouped by correlation ID,
  optionally limited to risky ones. Unmanaged and BYOD devices also lack a device ID, so expect false positives.
- `SuccessfulDeviceCodeAuthenticationUnmanagedDevice.md`: device-code sign-ins from unmanaged devices. Exclude the
  Microsoft Authentication Broker app, which causes benign onboarding hits.
- `SuccessfulSignInFromNewCountry.md` and `NewUserAgentUsed.md`: baseline against older history, flag what is new in
  the last 3 days. Both baselines are tenant-wide, so a country or agent another user already uses is not flagged.
- `NewAuthenticationAppDetected.md`: new apps by display name, which can change.

KustoHawk, `Resources/IdentityQueries.json`
(https://github.com/Bert-JanP/KustoHawk/blob/main/Resources/IdentityQueries.json): 22 identity triage queries run in a
fixed order for one user: alerts, risk events, behaviour anomalies, AiTM sign-ins, new country, new user agent, new
app, device code, cloud persistence, Graph permissions, Conditional Access changes, mailbox rules and mailbox
permissions. Its mailbox rule checks use CloudAppEvents, which is the table OfficeActivity-based queries are
often compared against.

## Ideas this gave us

These are ideas for runbook content, not facts yet. Each needs a Microsoft source before it goes into `tree.yml`.

- Compare against the user's own 30 to 90 day baseline, not the tenant's. (Tenant-wide baselines miss a country or
  agent that others already use.)
- Follow one correlation ID across interactive and non-interactive logs to see the full sequence.
- Check whether the sign-in had a device ID, and compare with the user's known devices.
- After a suspected AiTM sign-in, check mailbox rules, mailbox permissions, OAuth consents, Graph permission grants and
  Conditional Access changes for that user.
- A compromise older than the baseline window is already "normal" and is not flagged. Say so in the runbook.

## Background reading (kqlquery.com, links only)

- Unified audit log coverage gaps (OfficeActivity covers far less than Purview or CloudAppEvents; no single source is
  complete): https://kqlquery.com/posts/unified-audit-logs-coverage-gaps/
- Detection engineering best practices, part 1 (ingestion delay, default join kind drops matches, case-sensitive
  joins): https://kqlquery.com/posts/dxbp-part1/
- GraphAPIAuditEvents and Graph activity after sign-in: https://kqlquery.com/posts/graphapiauditevents/
- KQL sources roundup: https://kqlquery.com/posts/kql-sources-2026/
- Not yet read: https://kqlquery.com/posts/graphactivitylogs/ and the archive page 2
  (https://kqlquery.com/posts/page/2/).

## Talks (recordings)

- The Kusto Approach to Unified Audit Log (KustoCon 2024): https://www.youtube.com/watch?v=CLYvovdlThk
- Automating Incident Response with the Power of Kusto (KustoCon 2025): https://www.youtube.com/watch?v=VCdIrZXothw
- Slides and materials: https://github.com/Bert-JanP/Presentations

## Other repositories on the tools page

- https://github.com/Bert-JanP/EntraTrace: tracking offensive tooling aimed at Microsoft Entra ID.
- https://github.com/Bert-JanP/Sentinel-Automation: Logic Apps, playbooks, workbooks.
- https://github.com/Bert-JanP/Incident-Response-Powershell: DFIR scripts.
- https://github.com/Bert-JanP/LogGen: generates realistic logs for testing. Compare with our generator.
- https://github.com/Bert-JanP/Domain-Response: phishing-domain investigation.
