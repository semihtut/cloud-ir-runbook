# Password spray: notes

Content licence: CC BY 4.0. The decision tree is `tree.yml`; the queries are in `queries/`. All data is synthetic
(contoso.com, documentation IP ranges).

- Suggested severity: Medium; High when any account shows success or password accepted
- MITRE ATT&CK: T1110.003 Password Spraying, T1078.004 Cloud Accounts, T1098.005 Device Registration
- Entity mappings: Account = UserPrincipalName, IP = IPAddress
- Common false positives: stale application credentials, shared egress, mass password change

## Not verified

Sign-in `ResultType` meanings, OfficeActivity operation names and `Parameters` layout, AuditLogs JSON paths and
product behaviour described in this tree are derived from documentation, not verified. The queries have not been
run on a real engine before their first CI recording.
