# Suspicious inbox rule: notes

Content licence: CC BY 4.0. The decision tree is `tree.yml`; the queries are in `queries/`. All data is synthetic
(contoso.com, documentation IP ranges).

- Suggested severity: High when the rule hides or forwards mail from a new IP
- MITRE ATT&CK: T1564.008 Email Hiding Rules, T1114.003 Email Forwarding Rule, T1534 Internal Spearphishing
- Entity mappings: Account = UserId, IP = ClientIP
- Common false positives: user newsletter sorting, mobile client rule sync, mailbox migration tools

## Not verified

Sign-in `ResultType` meanings, OfficeActivity operation names and `Parameters` layout, AuditLogs JSON paths and
product behaviour described in this tree are derived from documentation, not verified. The queries have not been
run on a real engine before their first CI recording.
