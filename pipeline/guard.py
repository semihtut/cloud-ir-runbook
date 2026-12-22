"""Data guard: keep the repo free of anything that is not the fixed fictional identity."""
from __future__ import annotations

import csv
import hashlib
import io
import ipaddress
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from pipeline.identity import TENANT_DOMAIN, TENANT_ID, is_allowed_ip

ALLOWED_DOMAINS = (TENANT_DOMAIN, "microsoft.com", "microsoftonline.com", "learn.microsoft.com", "creativecommons.org", "sts.windows.net", "localhost")
SKIP_DIRS = {".git", "node_modules", "dist", ".venv", "__pycache__", ".pytest_cache", ".superpowers"}
SKIP_PREFIXES = ("docs/superpowers/",)
SKIP_FILES = {"guard/denylist.sha256", "guard/denylist.local.sha256", "tests/test_guard.py",
              "site/package-lock.json",
              # hand-written list of public third-party links (github.com, kqlquery.com, ...)
              "docs/RESOURCES.md", "site/src/pages/resources.astro"}
DENYLIST_PATH = "guard/denylist.sha256"
LOCAL_DENYLIST_PATH = "guard/denylist.local.sha256"

_IPV4 = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w]|\.\d)")
_IPV6 = re.compile(r"(?<![\w:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])")
_EMAIL = re.compile(r"[\w.+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
_URL = re.compile(r"https?://(?:[^/\s@]*@)?([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)")
_G = r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
_TENANT_KEY = re.compile(r"tenant_?id?[\"']?\s*[:=]\s*[\"']?" + _G, re.I)
_TENANT_URL = re.compile(r"(?:login\.microsoftonline\.com|sts\.windows\.net)/" + _G, re.I)
_TOKEN = re.compile(r"[a-z0-9]{4,}")


@dataclass
class Finding:
    path: str
    line: int
    rule: str
    text: str


def _domain_ok(host: str) -> bool:
    host = host.lower().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS)


def _ip_candidates(line: str):
    for m in _IPV4.finditer(line):
        yield m.group(0)
    for m in _IPV6.finditer(line):
        tok = m.group(0)
        try:
            ipaddress.IPv6Address(tok)
        except ValueError:
            continue
        yield tok


def scan_text(path: str, text: str, denylist_hashes: set[str]) -> list[Finding]:
    findings: list[Finding] = []
    for no, line in enumerate(text.splitlines(), 1):
        def add(rule: str, hit: str) -> None:
            findings.append(Finding(path, no, rule, hit))

        for ip in _ip_candidates(line):
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                continue
            if not is_allowed_ip(ip):
                add("ip", ip)
        for rx in (_EMAIL, _URL):
            for m in rx.finditer(line):
                if not _domain_ok(m.group(1)):
                    add("domain", m.group(0))
        for rx in (_TENANT_KEY, _TENANT_URL):
            for m in rx.finditer(line):
                if m.group(1).lower() != TENANT_ID:
                    add("tenant", m.group(1))
        if denylist_hashes:
            for tok in _TOKEN.findall(line.lower()):
                digest = hashlib.sha256(tok.encode()).hexdigest()
                if digest in denylist_hashes:
                    # never echo the matched token: the denylist protects it
                    add("denylist", f"(hash {digest[:8]})")
    if path.lower().endswith(".csv"):
        findings.extend(_scan_csv_tenant(path, text))
    return findings


def _scan_csv_tenant(path: str, text: str) -> list[Finding]:
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if not header:
        return []
    cols = [i for i, h in enumerate(header) if h.strip().lower() in ("tenantid", "tenant_id")]
    out: list[Finding] = []
    for row in reader:
        for i in cols:
            if i < len(row) and row[i].strip() and row[i].strip().lower() != TENANT_ID:
                out.append(Finding(path, reader.line_num, "tenant", row[i].strip()))
    return out


def _read_hashes(f: Path) -> set[str]:
    return {
        ln.strip().lower()
        for ln in f.read_text().splitlines()
        if ln.strip() and not ln.lstrip().startswith("#")
    }


def load_denylist(root: Path) -> set[str] | None:
    """Return the hash set, or None when the committed denylist file is absent.

    The optional untracked local file (LOCAL_DENYLIST_PATH) is merged in silently when present.
    """
    f = root / DENYLIST_PATH
    local = root / LOCAL_DENYLIST_PATH
    hashes = _read_hashes(local) if local.is_file() else set()
    if not f.is_file():
        return hashes or None
    return hashes | _read_hashes(f)


def scan_repo(root: Path) -> list[Finding]:
    root = Path(root)
    hashes = load_denylist(root) or set()
    findings: list[Finding] = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if not p.is_file() or set(p.relative_to(root).parts[:-1]) & SKIP_DIRS:
            continue
        if rel in SKIP_FILES or rel.startswith(SKIP_PREFIXES):
            continue
        try:
            text = p.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        findings.extend(scan_text(rel, text, hashes))
    return findings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else Path(__file__).resolve().parent.parent
    if not (root / DENYLIST_PATH).is_file():
        print(f"denylist missing: {DENYLIST_PATH} not found, token check skipped")
    findings = scan_repo(root)
    for f in findings:
        print(f"{f.path}:{f.line}: [{f.rule}] {f.text}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
