"""Column lists for the four log tables the project uses.

SigninLogs and AADNonInteractiveUserSignInLogs share one column list. AuditLogs follows the
documented Log Analytics schema. OfficeActivity columns come from Microsoft documentation only
and are not verified against a real export. TestScenario is a synthetic-only column that tags
every row with its origin ("baseline" or the scenario name).
"""
from __future__ import annotations

UNVERIFIED_TABLES = {"OfficeActivity"}

SIGNIN_COLUMNS = [
    "TimeGenerated", "TenantId", "Id", "CorrelationId", "UserPrincipalName", "UserDisplayName",
    "UserId", "AppDisplayName", "AppId", "ResourceDisplayName", "ResultType", "ResultDescription",
    "IPAddress", "Location", "LocationDetails", "DeviceDetail", "UserAgent", "ClientAppUsed",
    "IsInteractive", "ConditionalAccessStatus", "AuthenticationRequirement",
    "AuthenticationProcessingDetails", "IncomingTokenType", "SessionId", "UniqueTokenIdentifier",
    "AuthenticationProtocol", "RiskLevelDuringSignIn", "RiskState", "Category", "OperationName", "Type", "TestScenario",
]

AUDIT_COLUMNS = [
    "TimeGenerated", "TenantId", "Id", "CorrelationId", "OperationName", "Category", "Result",
    "ResultReason", "LoggedByService", "InitiatedBy", "TargetResources", "AdditionalDetails",
    "Type", "TestScenario",
]

OFFICE_COLUMNS = [
    "TimeGenerated", "TenantId", "Id", "RecordType", "Operation", "OrganizationId", "UserType",
    "UserKey", "UserId", "ClientIP", "Workload", "OfficeWorkload", "ResultStatus",
    "OfficeObjectId", "Parameters", "Type", "TestScenario",
]

TABLE_COLUMNS: dict[str, list[str]] = {
    "SigninLogs": SIGNIN_COLUMNS,
    "AADNonInteractiveUserSignInLogs": SIGNIN_COLUMNS,
    "AuditLogs": AUDIT_COLUMNS,
    "OfficeActivity": OFFICE_COLUMNS,
}
