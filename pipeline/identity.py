"""Fixed fictional identity. Nothing here refers to a real tenant."""
from __future__ import annotations

import ipaddress
import uuid
from dataclasses import dataclass

TENANT_DOMAIN = "contoso.com"
TENANT_ID = "00000000-1111-2222-3333-444444444444"

_ALLOWED_NETWORKS = tuple(
    ipaddress.ip_network(n)
    for n in ("198.51.100.0/24", "203.0.113.0/24", "192.0.2.0/24", "2001:db8::/32")
)


@dataclass(frozen=True)
class User:
    upn: str
    display: str
    user_id: str
    role: str  # "normal" | "admin" | "service"


def _user(name: str, display: str, role: str) -> User:
    upn = f"{name}@{TENANT_DOMAIN}"
    return User(upn, display, str(uuid.uuid5(uuid.NAMESPACE_DNS, upn)), role)


USERS: tuple[User, ...] = (
    _user("alice.martin", "Alice Martin", "normal"),
    _user("bob.keller", "Bob Keller", "normal"),
    _user("carol.nguyen", "Carol Nguyen", "normal"),
    _user("dan.ortega", "Dan Ortega", "normal"),
    _user("erin.walsh", "Erin Walsh", "normal"),
    _user("frank.novak", "Frank Novak", "normal"),
    _user("grace.liu", "Grace Liu", "normal"),
    _user("henry.baker", "Henry Baker", "normal"),
    _user("irene.costa", "Irene Costa", "normal"),
    _user("admin.jordan", "Jordan Admin", "admin"),
    _user("admin.sam", "Sam Admin", "admin"),
    _user("svc.backup", "Backup Service", "service"),
)


def is_allowed_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip.strip())
    except ValueError:
        return False
    return any(addr in net for net in _ALLOWED_NETWORKS if net.version == addr.version)
