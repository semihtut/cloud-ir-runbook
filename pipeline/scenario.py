"""Scenario file schema: a list of timed steps that the generator turns into log rows."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import re

import yaml

from pipeline.identity import USERS, is_allowed_ip

KINDS = ("signin", "noninteractive", "audit", "office")
_KNOWN_UPNS = {u.upn for u in USERS}
_GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_GUID_EXTRAS = ("session_id", "correlation_id", "device_id")
# AuthenticationProtocol values listed in the SigninLogs table reference.
AUTH_PROTOCOLS = ("none", "oAuth2", "ropc", "wsFederation", "saml20", "deviceCode")


class ScenarioError(ValueError):
    """Raised for an invalid scenario; the message names the step index and field."""


@dataclass
class Step:
    kind: Literal["signin", "noninteractive", "audit", "office"]
    at_minutes: int  # minutes since the start of the window
    user: str
    ip: str
    app: str = ""
    result_type: int = 0
    user_agent: str = ""
    operation: str = ""
    tag: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Scenario:
    name: str
    seed: int
    window_days: int
    steps: list[Step]


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _parse_step(i: int, raw: Any, window_days: int) -> Step:
    def fail(field_name: str, msg: str) -> ScenarioError:
        return ScenarioError(f"step {i}: field '{field_name}' {msg}")

    if not isinstance(raw, dict):
        raise ScenarioError(f"step {i}: must be a mapping")
    unknown = set(raw) - Step.__dataclass_fields__.keys()
    if unknown:
        raise fail(sorted(unknown)[0], "is not a known field")
    for req in ("kind", "at_minutes", "user", "ip"):
        if req not in raw:
            raise fail(req, "is required")
    if not isinstance(raw["kind"], str) or raw["kind"] not in KINDS:
        raise fail("kind", f"must be one of {', '.join(KINDS)}, got {raw['kind']!r}")
    at = raw["at_minutes"]
    if not _is_int(at) or not 0 <= at < window_days * 1440:
        raise fail("at_minutes", f"must be an integer inside the {window_days}-day window, got {at!r}")
    if not isinstance(raw["user"], str) or raw["user"] not in _KNOWN_UPNS:
        raise fail("user", f"is not one of the fixed users: {raw['user']!r}")
    if not isinstance(raw["ip"], str) or not is_allowed_ip(raw["ip"]):
        raise fail("ip", f"is not in a documentation range: {raw['ip']!r}")
    for key in ("app", "user_agent", "operation", "tag"):
        if not isinstance(raw.get(key, ""), str):
            raise fail(key, "must be a string")
    if not _is_int(raw.get("result_type", 0)):
        raise fail("result_type", "must be an integer")
    extra = raw.get("extra", {})
    if not isinstance(extra, dict):
        raise fail("extra", "must be a mapping")
    for key in _GUID_EXTRAS:
        if key in extra and not (isinstance(extra[key], str) and _GUID.match(extra[key])):
            raise fail(f"extra.{key}", f"must be a lowercase GUID string, got {extra[key]!r}")
    if "auth_protocol" in extra and extra["auth_protocol"] not in AUTH_PROTOCOLS:
        raise fail("extra.auth_protocol", f"must be one of {', '.join(AUTH_PROTOCOLS)}, got {extra['auth_protocol']!r}")
    return Step(**raw)


def load_scenario(path: Path) -> Scenario:
    try:
        doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise ScenarioError(f"{path}: cannot read scenario file: {e.strerror or e}") from e
    except yaml.YAMLError as e:
        raise ScenarioError(f"{path}: malformed YAML: {e}") from e
    if not isinstance(doc, dict):
        raise ScenarioError("scenario must be a mapping")
    for key, typ in (("name", str), ("seed", int), ("window_days", int), ("steps", list)):
        if not isinstance(doc.get(key), typ) or isinstance(doc.get(key), bool):
            raise ScenarioError(f"field '{key}' is missing or not a {typ.__name__}")
    if not doc["steps"]:
        raise ScenarioError("field 'steps' must not be empty")
    if doc["window_days"] < 1:
        raise ScenarioError("field 'window_days' must be at least 1")
    steps = [_parse_step(i, raw, doc["window_days"]) for i, raw in enumerate(doc["steps"])]
    return Scenario(doc["name"], doc["seed"], doc["window_days"], steps)
