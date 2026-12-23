# Suspicious inbox rule: notes

Content licence: CC BY 4.0. The decision tree is `tree.yml`; the queries are in `queries/`. All data is synthetic
(contoso.com, documentation IP ranges).

- Suggested severity: High when the rule hides or forwards mail from a new IP
- MITRE ATT&CK: T1564.008 Email Hiding Rules, T1114.003 Email Forwarding Rule, T1534 Internal Spearphishing
- Entity mappings: Account = UserId, IP = ClientIP
- Common false positives: user newsletter sorting, mobile client rule sync, mailbox migration tools

## Microsoft documentation used

Cited from Microsoft documentation. Human verification of every page against the claim attributed to it is
pending (see docs/MAINTAINING.md).

- https://learn.microsoft.com/en-us/entra/id-protection/concept-identity-protection-risks
  "Suspicious inbox manipulation rules" comes from Defender for Cloud Apps and fires on rules that delete or
  move messages or folders; "Suspicious inbox forwarding" looks for forwarding rules (alert-entities).
  Verified by a human: [ ]
- https://learn.microsoft.com/en-us/entra/id-protection/concept-risk-detection-types
  Offline detections take up to 48 hours to surface (alert-entities).
  Verified by a human: [ ]

## Not verified

Sign-in `ResultType` meanings, OfficeActivity operation names and `Parameters` layout, AuditLogs JSON paths and
product behaviour described in this tree are derived from documentation, not verified, except
the claims cited above. The queries have not been
run on a real engine before their first CI recording.
