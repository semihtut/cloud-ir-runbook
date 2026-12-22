# Unfamiliar sign-in properties: sources

Content licence: CC BY 4.0. The decision tree is `tree.yml`; the queries it uses are in `queries/`.
All data shown in this runbook is synthetic (contoso.com, documentation IP ranges).

## Microsoft documentation used

Cited from Microsoft documentation. Human verification of every page against the claim attributed to it is
pending (see docs/MAINTAINING.md). Each entry names the claim in the runbook it supports.

- https://learn.microsoft.com/en-us/entra/id-protection/concept-identity-protection-risks
  Unfamiliar sign-in properties compares a sign-in with the user's past sign-ins (IP, ASN, location,
  device, browser, tenant IP subnet), is calculated in real time, can fire on interactive and
  non-interactive sign-ins, and is off during a learning mode of at least five days for new users;
  "Attacker in the Middle" is a separate detection calculated offline (licence: Microsoft 365 E5 with
  EMS E5) and "Anomalous token" is calculated in real time or offline; both are named as second
  sources in the triage and weigh-evidence nodes.
  Verified by a human: [ ]

- https://learn.microsoft.com/en-us/entra/id-protection/concept-risk-detection-types
  Real-time detections take 5-10 minutes to surface in the reports and offline detections up to
  48 hours; location in risk detections is determined by IP address lookup (the runbook's extension
  of this to sign-in log cities is labelled unverified).
  Verified by a human: [ ]

- https://learn.microsoft.com/en-us/entra/identity/users/users-revoke-access
  After sessions are revoked, apps using access tokens keep access until the token expires and
  existing browser sessions end when their session token expires (escalate-handover node).
  Verified by a human: [ ]

- https://learn.microsoft.com/en-us/security/zero-trust/security-operations-playbook-token-theft
  Token theft replays tokens issued to a user even if the user satisfied MFA; remediation includes
  revoking tokens, resetting passwords, disabling added credentials and devices, and disabling
  suspicious email rules.
  Verified by a human: [ ]

- https://learn.microsoft.com/en-us/powershell/module/exchangepowershell/new-inboxrule
  ForwardTo, RedirectTo and DeleteMessage are inbox rule actions (forward, redirect, move to Deleted
  Items). This is the cmdlet reference, not the OfficeActivity log format.
  Verified by a human: [ ]

- https://learn.microsoft.com/en-us/entra/identity-platform/reference-error-codes
  Background for sign-in error codes such as AADSTS50173 and AADSTS700082. The runbook still labels
  ResultType meanings "derived from documentation, not verified", because the table is not an
  authoritative mapping for every log export.
  Verified by a human: [ ]

- https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/signinlogs
  Column reference for SigninLogs: SessionId is the ID of the session generated during the sign-in;
  CorrelationId is the identifier sent from the client when sign-in is initiated; DeviceDetail
  (dynamic) includes deviceId; AuthenticationProtocol lists the protocol or grant type, with deviceCode
  among its values; ResultType 0 indicates success and other values are failures; RiskLevelDuringSignIn
  details need a Premium P2 licence and are otherwise returned as hidden (alert-entities, ip-pivot,
  session-chain, q04, q05, q08).
  Verified by a human: [ ]

- https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/aadnoninteractiveusersigninlogs
  Column reference for the non-interactive table: SessionId and CorrelationId ("ID to provide sign-in
  trail") exist there too, and DeviceDetail is a string, not dynamic, which is why q08 converts both
  legs before the union (q05, q08).
  Verified by a human: [ ]

- https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/auditlogs
  AuditLogs column reference: InitiatedBy, TargetResources and AdditionalDetails are dynamic (q06, q07).
  Verified by a human: [ ]

- https://learn.microsoft.com/en-us/entra/identity/monitoring-health/reference-audit-activities
  Audit activity names: "User registered security info", "User changed default security info", "User
  deleted security info", "User updated security info", "User registered all required security info"
  and the "Admin ... security info" activities under Authentication Methods; "Consent to application",
  "Add delegated permission grant" and "Add app role assignment to service principal" under Core
  Directory (scope-mfa-method, audit-mfa-method, scope-consent, audit-consent, q06, q07).
  Verified by a human: [ ]

- https://learn.microsoft.com/en-us/entra/identity/conditional-access/concept-authentication-flows
  Device code flow is described as a high-risk authentication method that can be part of a phishing
  attack or used to access corporate resources on unmanaged devices (device-agent, device-check, q08).
  Verified by a human: [ ]

- https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/protect-against-consent-phishing
  Consent phishing tricks users into granting permissions to malicious applications, which then reach
  the users' data (scope-consent, audit-consent, q07).
  Verified by a human: [ ]

## Community ideas (credit by link only)

The idea to follow one correlation ID across both sign-in tables, to check whether a sign-in had a device ID,
and to look at OAuth consents after a suspected AiTM sign-in came from the community reading listed in
`docs/RESOURCES.md` (Hunting-Queries-Detection-Rules and KustoHawk by Bert-Jan Pals; the links are kept
there). No text or query was copied; the queries here are our own.

## Not verified

Marked "derived from documentation, not verified" wherever they appear in the tree or query text:

- OfficeActivity operation names (`New-InboxRule`, `Set-InboxRule`, `UpdateInboxRules`) and the
  `Parameters` layout.
- Sign-in `ResultType` meanings.
- Entra audit activity names as they appear in a given workspace export (the names are listed in the audit
  activity reference above, but exports and older connectors may differ).
- The JSON paths inside AuditLogs `InitiatedBy` (`user.userPrincipalName`, `user.ipAddress`) and
  `TargetResources` (`[0].userPrincipalName`, `[0].displayName`, the `ConsentAction.Permissions` modified
  property holding the granted scopes).
- That a replayed session keeps the SessionId of the phished sign-in, and how SessionId and CorrelationId
  carry over between token refreshes for different clients.
- That a relayed or replayed sign-in usually carries no device ID, and that a risk level of none on replay
  rows is common.
- That a relay or spray IP is usually shared across many targets and that such addresses rotate.
- The meaning of `ResultType` 50126 (wrong password) used for the relay failures in the scenario.
- That an application grant with mail permissions keeps working after a password reset until it is removed,
  and that removing it belongs to the token-theft clean-up.
- Column types differing between workspaces (for example `LocationDetails` dynamic versus string).
- Sign-in log wording for how MFA was satisfied.
- AiTM mechanics (the proxy relays the user's sign-in and keeps the resulting session) and that a
  relayed sign-in may carry the victim's own user agent.
- That phishing-resistant methods and token protection may make a relayed sign-in harder or
  impossible.
- That an attacker holding a session may not be asked for MFA again for some time, and that
  persistence may be logged under other audit activity names.
- That sign-in log locations come from an IP lookup (documented above for risk detections only).

Claims that are verified carry an inline `(source: <URL>)` marker pointing at a page listed above;
`tests/test_content.py` checks that the doubt-heavy node fields carry either that marker or the
unverified label.
