# OAuth app consent: notes

Content licence: CC BY 4.0. The decision tree is `tree.yml`; the queries are in `queries/`. All data is synthetic
(contoso.com, documentation IP ranges).

- Suggested severity: High for mail, file or directory scopes from an unverified publisher
- MITRE ATT&CK: T1528 Steal Application Access Token, T1566.002 Spearphishing Link, T1098.003 Additional Cloud Roles
- Entity mappings: Account = Initiator, IP = InitiatorIP, Cloud application = app ID
- Common false positives: approved SaaS rollout, admin consent during onboarding, internal line-of-business apps

## Microsoft documentation used

Cited from Microsoft documentation. Human verification of every page against the claim attributed to it is
pending (see docs/MAINTAINING.md).

- https://learn.microsoft.com/en-us/defender-office-365/detect-and-remediate-illicit-consent-grants
  Search "Consent to application"; IsAdminConsent True means someone with administrator rights may have
  granted broad access; AllPrincipals means access to everyone's content (consents, q17).
  Verified by a human: [ ]
- https://learn.microsoft.com/en-us/entra/identity-platform/scopes-oidc
  offline_access lets an app receive refresh tokens, which last longer than access tokens (q17).
  Verified by a human: [ ]

## Not verified

Sign-in `ResultType` meanings, OfficeActivity operation names and `Parameters` layout, AuditLogs JSON paths and
product behaviour described in this tree are derived from documentation, not verified, except
the claims cited above. The queries have not been
run on a real engine before their first CI recording.
