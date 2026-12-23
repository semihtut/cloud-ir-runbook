# Password spray: notes

Content licence: CC BY 4.0. The decision tree is `tree.yml`; the queries are in `queries/`. All data is synthetic
(contoso.com, documentation IP ranges).

- Suggested severity: Medium; High when any account shows success or password accepted
- MITRE ATT&CK: T1110.003 Password Spraying, T1078.004 Cloud Accounts, T1098.005 Device Registration
- Entity mappings: Account = UserPrincipalName, IP = IPAddress
- Common false positives: stale application credentials, shared egress, mass password change

## Microsoft documentation used

Cited from Microsoft documentation. Human verification of every page against the claim attributed to it is
pending (see docs/MAINTAINING.md).

- https://learn.microsoft.com/en-us/entra/id-protection/concept-identity-protection-risks
  The "Password spray" risk detection is only triggered when an attacker successfully validates a user's
  password; unsuccessful spray attempts do not generate it (alert-entities, footprint, benign close).
  Verified by a human: [ ]
- https://learn.microsoft.com/en-us/entra/id-protection/concept-risk-detection-types
  Offline detections take up to 48 hours to surface (alert-entities).
  Verified by a human: [ ]
- https://learn.microsoft.com/en-us/entra/identity-platform/reference-error-codes
  50053 has two causes (lockout, or a sign-in blocked from a malicious IP) (q09).
  Verified by a human: [ ]
- https://learn.microsoft.com/en-us/entra/identity/conditional-access/overview
  Conditional Access policies are enforced after first-factor authentication is completed, so 53000 and
  53003 imply an accepted password (q09).
  Verified by a human: [ ]

## Not verified

Sign-in `ResultType` meanings, OfficeActivity operation names and `Parameters` layout, AuditLogs JSON paths and
product behaviour described in this tree are derived from documentation, not verified, except
the claims cited above. The queries have not been
run on a real engine before their first CI recording.
