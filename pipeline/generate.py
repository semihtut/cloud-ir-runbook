"""Deterministic synthetic baseline log generator.

Only random.Random(seed) is used. GUIDs come from uuid5 of seed and a counter. The window start
is fixed, so the same scenario seed gives byte-identical output on any machine or day.
ResultType meanings and OfficeActivity operations are derived from documentation, not verified.
"""
from __future__ import annotations

import csv
import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pipeline.identity import TENANT_DOMAIN, TENANT_ID, USERS, User
from pipeline.scenario import Scenario, Step
from pipeline.schemas import TABLE_COLUMNS, UNVERIFIED_TABLES  # noqa: F401  (re-exported)

WINDOW_START = datetime(2026, 11, 3, 6, 0, 0, tzinfo=timezone.utc)
BASELINE = "baseline"
SCENARIO = "scenario"
_NS = uuid.UUID("6f1d1b0e-5a4c-4c6e-9d57-1f0a2b3c4d5e")

# (country, cities). A user stays in one country; the city varies among its cities.
_GEO = [
    ("US", ["Seattle", "Portland", "Denver"]),
    ("GB", ["London", "Manchester", "Leeds"]),
    ("DE", ["Berlin", "Munich", "Hamburg"]),
    ("CA", ["Toronto", "Montreal", "Ottawa"]),
]
_DECOY_IPS = ("203.0.113.250", "203.0.113.251")
_DECOY_GEO = (("NL", "Amsterdam"), ("SG", "Singapore"))

_APPS = ["Office365", "SharePoint Online", "Teams", "Outlook", "Azure Portal"]
_RESOURCES = {
    "Office365": "Office 365 Exchange Online", "SharePoint Online": "SharePoint Online",
    "Teams": "Teams Services", "Outlook": "Office 365 Exchange Online",
    "Azure Portal": "Azure Resource Manager",
}
_UAS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.6099.109 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148",
    "Microsoft Office/16.0 (Windows NT 10.0; Microsoft Outlook 16.0.16731; Pro)",
    "Dalvik/2.1.0 (Linux; U; Android 13; Pixel 7 Build/TQ3A.230901.001)",
]
_OS = ["Windows 10", "MacOs", "Windows 10", "iOS", "Windows 10", "Android"]
_BROWSERS = ["Chrome 120.0.6099", "Safari 17.2", "Firefox 121.0", "Mobile Safari", "Outlook 16.0", "Chrome Mobile"]

# Benign sign-in errors; meanings derived from documentation, not verified.
_ERRORS = {
    "70043": "The refresh token has expired or is invalid due to sign-in frequency checks by conditional access.",
    "70044": "The session has expired or is invalid due to sign-in frequency checks by conditional access.",
    "50173": "The provided grant has expired due to it being revoked; a fresh authentication is required.",
    "700082": "The refresh token has expired due to inactivity.",
}
# Scenario-only failure: a wrong password typed into the relay page (derived from documentation, not verified).
_ERRORS["50126"] = "Error validating credentials due to invalid username or password."
_INTERACTIVE_ERRORS = ("70043", "70044", "50173")
_NONINTERACTIVE_ERRORS = ("700082", "50173", "70043")
_ERROR_RATE = 0.03

_AUDIT_OPS = [
    ("Change password (self-service)", "UserManagement"),
    ("User registered security info", "UserManagement"),
    ("Update user", "UserManagement"),
    ("Add member to group", "GroupManagement"),
]
# Activity names and services follow the Entra audit activity reference; the InitiatedBy and
# TargetResources JSON shapes below are derived from documentation, not verified.
_SECURITY_INFO_OPS = {
    "User registered security info", "User changed default security info", "User deleted security info",
    "User updated security info", "User registered all required security info",
    "Admin registered security info", "Admin updated security info", "Admin deleted security info",
}
_CONSENT_OPS = {"Consent to application", "Add delegated permission grant",
                "Add app role assignment to service principal"}
# Browsers and Outlook on managed laptops carry a device ID; personal phones (iPhone, Android) do not.
_MANAGED_UA = {0, 1, 2, 4}

_OFFICE_OPS = [
    ("MailItemsAccessed", "Exchange"), ("FileAccessed", "SharePoint"),
    ("FileModified", "SharePoint"), ("MessageSent", "Exchange"),
]


class _Ids:
    def __init__(self, seed: int) -> None:
        self._seed, self._n = seed, 0

    def guid(self) -> str:
        self._n += 1
        return str(uuid.uuid5(_NS, f"{self._seed}:{self._n}"))


def _ts(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.0000000Z")


def _ip_pools(rng: random.Random) -> dict[str, list[str]]:
    """Per-user stable pool of 2-3 unique documentation IPs (decoy hosts excluded)."""
    free = [f"{net}.{h}" for net in ("198.51.100", "203.0.113", "192.0.2") for h in range(10, 200)]
    rng.shuffle(free)
    return {u.upn: [free.pop() for _ in range(rng.randint(2, 3))] for u in USERS}


def _device_id(user: User, ua_idx: int) -> str:
    """Stable per-user, per-client device ID (no rng use, so baseline randomness is unchanged)."""
    return str(uuid.uuid5(_NS, f"device:{user.upn}:{ua_idx}")) if ua_idx in _MANAGED_UA else ""


def _signin_row(ids: _Ids, rng: random.Random, user: User, t: datetime, ip: str, country: str,
                city: str, interactive: bool, app: str, ua_idx: int, result: str) -> dict[str, str]:
    table = "SigninLogs" if interactive else "AADNonInteractiveUserSignInLogs"
    success = result == "0"
    return {
        "TimeGenerated": _ts(t), "TenantId": TENANT_ID, "Id": ids.guid(), "CorrelationId": ids.guid(),
        "UserPrincipalName": user.upn, "UserDisplayName": user.display, "UserId": user.user_id,
        "AppDisplayName": app, "AppId": str(uuid.uuid5(_NS, f"app:{app}")),
        "ResourceDisplayName": _RESOURCES[app], "ResultType": result,
        "ResultDescription": "" if success else _ERRORS[result],
        "IPAddress": ip, "Location": country,
        "LocationDetails": json.dumps({"city": city, "state": "", "countryOrRegion": country,
                                       "geoCoordinates": {}}, separators=(",", ":")),
        "DeviceDetail": json.dumps({"deviceId": _device_id(user, ua_idx), "operatingSystem": _OS[ua_idx],
                                    "browser": _BROWSERS[ua_idx]}, separators=(",", ":")),
        "UserAgent": _UAS[ua_idx],
        "ClientAppUsed": "Browser" if interactive else "Mobile Apps and Desktop clients",
        "IsInteractive": "true" if interactive else "false",
        "ConditionalAccessStatus": "success" if success else "notApplied",
        "AuthenticationRequirement": "multiFactorAuthentication" if interactive else "singleFactorAuthentication",
        "AuthenticationProcessingDetails": json.dumps([{"key": "Login Hint Present", "value": "true"}],
                                                      separators=(",", ":")),
        "IncomingTokenType": "none" if interactive else "primaryRefreshToken",
        "SessionId": ids.guid(), "UniqueTokenIdentifier": ids.guid(),
        "AuthenticationProtocol": "none", "RiskLevelDuringSignIn": "none", "RiskState": "none",
        "Category": "SignInLogs" if interactive else "NonInteractiveUserSignInLogs",
        "OperationName": "Sign-in activity", "Type": table, "TestScenario": BASELINE,
    }


def _audit_row(ids: _Ids, user: User, t: datetime, op: str, cat: str) -> dict[str, str]:
    return {
        "TimeGenerated": _ts(t), "TenantId": TENANT_ID, "Id": ids.guid(), "CorrelationId": ids.guid(),
        "OperationName": op, "Category": cat, "Result": "success", "ResultReason": "",
        "LoggedByService": "Authentication Methods" if op in _SECURITY_INFO_OPS else "Core Directory",
        "InitiatedBy": json.dumps({"user": {"id": user.user_id, "userPrincipalName": user.upn}},
                                  separators=(",", ":")),
        "TargetResources": json.dumps([{"id": user.user_id, "type": "User",
                                        "userPrincipalName": user.upn}], separators=(",", ":")),
        "AdditionalDetails": "[]", "Type": "AuditLogs", "TestScenario": BASELINE,
    }


def _office_row(ids: _Ids, rng: random.Random, user: User, t: datetime, ip: str,
                op: str, workload: str) -> dict[str, str]:
    return {
        "TimeGenerated": _ts(t), "TenantId": TENANT_ID, "Id": ids.guid(),
        "RecordType": "ExchangeItemAggregated" if workload == "Exchange" else "SharePointFileOperation",
        "Operation": op, "OrganizationId": TENANT_ID, "UserType": "Regular",
        "UserKey": user.user_id, "UserId": user.upn, "ClientIP": ip, "Workload": workload,
        "OfficeWorkload": workload, "ResultStatus": "Succeeded",
        "OfficeObjectId": f"https://{TENANT_DOMAIN}/documents/file{rng.randint(1, 40)}.docx",
        "Parameters": "[]", "Type": "OfficeActivity", "TestScenario": BASELINE,
    }


_OFFICE_WORKLOAD = dict(_OFFICE_OPS)
_AUDIT_CATEGORY = {"Add member to role": "RoleManagement", **{op: "ApplicationManagement" for op in _CONSENT_OPS}}


def _parameters(raw: str) -> str:
    """'A=b; C=d' -> OfficeActivity-style [{"Name":"A","Value":"b"},...] JSON."""
    pairs = [p.strip().split("=", 1) for p in raw.split(";") if p.strip()]
    return json.dumps([{"Name": k.strip(), "Value": v.strip()} for k, v in
                       (p if len(p) == 2 else (p[0], "") for p in pairs)], separators=(",", ":"))


def _inject(step: Step, ids: _Ids, rng: random.Random, tables: dict[str, list[dict[str, str]]]) -> None:
    """Append one scenario step as a row built by the baseline row builders."""
    user = next(u for u in USERS if u.upn == step.user)
    t = WINDOW_START + timedelta(minutes=step.at_minutes)
    tag = step.tag or SCENARIO
    extra = step.extra
    if step.kind in ("signin", "noninteractive"):
        interactive = step.kind == "signin"
        app = step.app or "Office365"
        row = _signin_row(ids, rng, user, t, step.ip, extra.get("location", "US"), extra.get("city", ""),
                          interactive, app if app in _RESOURCES else "Office365", 0, "0")
        if app not in _RESOURCES:
            row["AppDisplayName"] = app
            row["ResourceDisplayName"] = app
        if step.user_agent:
            row["UserAgent"] = step.user_agent
            row["DeviceDetail"] = json.dumps({"deviceId": str(extra.get("device_id", "")),
                                              "operatingSystem": str(extra.get("os", "")),
                                              "browser": str(extra.get("browser", ""))}, separators=(",", ":"))
        # Session chain: steps that share a session_id / correlation_id carry the same values.
        for key, col in (("session_id", "SessionId"), ("correlation_id", "CorrelationId"),
                         ("auth_protocol", "AuthenticationProtocol"), ("risk_level", "RiskLevelDuringSignIn"),
                         ("risk_state", "RiskState"), ("auth_requirement", "AuthenticationRequirement")):
            if key in extra:
                row[col] = str(extra[key])
        if step.result_type:
            row["ResultType"] = str(step.result_type)
            row["ResultDescription"] = _ERRORS.get(str(step.result_type), "")
            row["ConditionalAccessStatus"] = "notApplied"
        name = "SigninLogs" if interactive else "AADNonInteractiveUserSignInLogs"
    elif step.kind == "audit":
        op = step.operation or "Update user"
        row = _audit_row(ids, user, t, op, _AUDIT_CATEGORY.get(op, "UserManagement"))
        row["InitiatedBy"] = json.dumps({"user": {"id": user.user_id, "userPrincipalName": user.upn,
                                                  "ipAddress": step.ip}}, separators=(",", ":"))
        if "target" in extra:
            row["TargetResources"] = json.dumps([{"type": "User", "userPrincipalName": extra["target"]}],
                                                separators=(",", ":"))
        if "app_name" in extra:
            row["TargetResources"] = json.dumps([{
                "id": str(uuid.uuid5(_NS, f"app:{extra['app_name']}")), "type": "ServicePrincipal",
                "displayName": str(extra["app_name"]),
                "modifiedProperties": [{"displayName": "ConsentAction.Permissions",
                                        "newValue": str(extra.get("permissions", ""))}],
            }], separators=(",", ":"))
        if "method" in extra:
            row["AdditionalDetails"] = json.dumps([{"key": "method", "value": str(extra["method"])}],
                                                  separators=(",", ":"))
        name = "AuditLogs"
    else:
        op = step.operation or "MailItemsAccessed"
        row = _office_row(ids, rng, user, t, step.ip, op, _OFFICE_WORKLOAD.get(op, "Exchange"))
        if "Parameters" in extra:
            row["Parameters"] = _parameters(str(extra["Parameters"]))
        name = "OfficeActivity"
    row["TestScenario"] = tag
    tables[name].append(row)


def generate(scenario: Scenario) -> dict[str, list[dict[str, str]]]:
    """Baseline rows plus the scenario steps, each tagged with step.tag (or "scenario")."""
    rng = random.Random(scenario.seed)
    ids = _Ids(scenario.seed)
    pools = _ip_pools(rng)
    geo = {u.upn: _GEO[i % len(_GEO)] for i, u in enumerate(USERS)}
    tables: dict[str, list[dict[str, str]]] = {name: [] for name in TABLE_COLUMNS}

    def at(day: int, minute_of_day: int) -> datetime:
        return WINDOW_START + timedelta(days=day, minutes=minute_of_day, seconds=rng.randint(0, 59))

    def signin(user: User, t: datetime, interactive: bool, decoy: bool = False) -> None:
        country, cities = geo[user.upn]
        if decoy:
            ip = rng.choice(_DECOY_IPS)
            country, city = _DECOY_GEO[_DECOY_IPS.index(ip)]
        else:
            ip, city = rng.choice(pools[user.upn]), rng.choice(cities)
        result = "0"
        if rng.random() < _ERROR_RATE:
            result = rng.choice(_INTERACTIVE_ERRORS if interactive else _NONINTERACTIVE_ERRORS)
        name = "SigninLogs" if interactive else "AADNonInteractiveUserSignInLogs"
        tables[name].append(_signin_row(ids, rng, user, t, ip, country, city, interactive,
                                        rng.choice(_APPS), rng.randrange(len(_UAS)), result))

    for day in range(scenario.window_days):
        weekend = (WINDOW_START + timedelta(days=day)).weekday() >= 5
        for user in USERS:
            service = user.role == "service"
            n_inter = 0 if service else (rng.randint(0, 1) if weekend else rng.randint(1, 3))
            n_non = n_inter * 6 + rng.randint(2, 6)
            for _ in range(n_inter):
                signin(user, at(day, rng.randint(0, 600)), True)
            for _ in range(n_non):
                signin(user, at(day, rng.randint(0, 900)), False)
            if rng.random() < 0.05:
                op, cat = rng.choice(_AUDIT_OPS)
                tables["AuditLogs"].append(_audit_row(ids, user, at(day, rng.randint(0, 600)), op, cat))
            for _ in range(0 if service else rng.randint(0, 2)):
                op, workload = rng.choice(_OFFICE_OPS)
                tables["OfficeActivity"].append(
                    _office_row(ids, rng, user, at(day, rng.randint(0, 600)), rng.choice(pools[user.upn]),
                                op, workload))
            # Decoy relay/VPN usage: occasional single use, plus guaranteed city jumps.
            if not service and rng.random() < 0.03:
                signin(user, at(day, rng.randint(0, 600)), True, decoy=True)
        # Guaranteed city jump: a normal sign-in then a decoy sign-in 30 seconds later.
        if day % 7 == 2:
            user = USERS[(day // 7) % 9]
            t = at(day, rng.randint(0, 600)).replace(second=0)
            signin(user, t, True)
            signin(user, t + timedelta(seconds=30), True, decoy=True)

    for step in scenario.steps:
        _inject(step, ids, rng, tables)

    for rows in tables.values():
        rows.sort(key=lambda r: (r["TimeGenerated"], r["Id"]))
    return tables


def write_csv(tables: dict[str, list[dict]], out_dir: Path) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        with open(out_dir / f"{name}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=TABLE_COLUMNS[name], lineterminator="\n",
                               quoting=csv.QUOTE_MINIMAL)
            w.writeheader()
            w.writerows(rows)
