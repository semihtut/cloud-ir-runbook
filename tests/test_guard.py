import hashlib
import importlib

from pipeline import guard, identity
from pipeline.guard import scan_repo, scan_text


def rules(text, hashes=frozenset()):
    return [f.rule for f in scan_text("x.txt", text, set(hashes))]


def test_allows_doc_ipv4():
    for ip in ("198.51.100.10", "203.0.113.45", "192.0.2.66"):
        assert rules(f"ip {ip}") == []


def test_rejects_ip_outside_doc_ranges():
    for ip in ("198.51.101.1", "203.0.114.1", "8.8.8.8"):
        assert rules(f"ip {ip}") == ["ip"]


def test_allows_doc_ipv6():
    assert rules("ip 2001:db8::1") == []


def test_rejects_real_ipv6():
    assert rules("ip 2600:1234:5678::1") == ["ip"]


def test_times_are_not_ips():
    assert rules("at 12:30:45 and 2026-12-20T10:00:00Z") == []


def test_rejects_foreign_domain():
    assert rules("mail user@example.org") == ["domain"]
    assert rules("see https://login.example.net/x") == ["domain"]


def test_allows_contoso_and_microsoft_domains():
    assert rules("a@contoso.com https://login.microsoftonline.com/ https://learn.microsoft.com/x") == []


def test_filenames_are_not_domains():
    assert rules("see tree.yml and site.test and results.json") == []


def test_rejects_foreign_tenant_id():
    other = "11111111-2222-3333-4444-555555555555"
    assert rules(f'"TenantId": "{other}"') == ["tenant"]
    assert rules(f'"TenantId": "{identity.TENANT_ID}"') == []
    assert rules(f'"CorrelationId": "{other}"') == []
    assert rules(f'TenantId={other}') == ["tenant"]


OTHER = "11111111-2222-3333-4444-555555555555"


def test_one_line_json_with_random_correlation_passes():
    line = f'{{"TenantId":"{identity.TENANT_ID}","CorrelationId":"{OTHER}"}}'
    assert rules(line) == []


def test_foreign_guid_in_tenantid_key_flags_on_one_line():
    line = f'{{"CorrelationId":"{identity.TENANT_ID}","TenantId":"{OTHER}"}}'
    assert rules(line) == ["tenant"]


def test_foreign_guid_in_login_url_flags():
    assert rules(f"https://login.microsoftonline.com/{OTHER}/oauth2/v2.0/token") == ["tenant"]
    assert rules(f"https://sts.windows.net/{OTHER}/") == ["tenant"]
    assert rules(f"https://login.microsoftonline.com/{identity.TENANT_ID}/oauth2") == []


def test_csv_tenant_column_checked():
    ok = f"TenantId,CorrelationId,Note\n{identity.TENANT_ID},{OTHER},hi\n"
    bad = f"TenantId,CorrelationId,Note\n{identity.TENANT_ID},{OTHER},hi\n{OTHER},{OTHER},x\n"
    assert [f.rule for f in scan_text("d.csv", ok, set())] == []
    found = scan_text("d.csv", bad, set())
    assert [(f.rule, f.line) for f in found] == [("tenant", 3)]


def test_denylist_hash_match():
    h = hashlib.sha256(b"secretword").hexdigest()
    assert rules("a SecretWord here", {h}) == ["denylist"]
    assert rules("nothing here", {h}) == []


def test_denylist_finding_does_not_echo_token(tmp_path, capsys):
    h = hashlib.sha256(b"secretword").hexdigest()
    found = scan_text("x.txt", "a SecretWord here", {h})
    assert [f.text for f in found] == [f"(hash {h[:8]})"]
    (tmp_path / "guard").mkdir()
    (tmp_path / "guard/denylist.sha256").write_text(h + "\n")
    (tmp_path / "a.txt").write_text("a SecretWord here\n")
    assert guard.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "secretword" not in out.lower() and h[:8] in out and "[denylist]" in out


def test_local_denylist_is_enforced_and_silent_when_absent(tmp_path, capsys):
    (tmp_path / "guard").mkdir()
    (tmp_path / "guard/denylist.sha256").write_text("# examples only\n")
    (tmp_path / "a.txt").write_text("a localonly here\n")
    assert guard.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "denylist missing" not in out and "local" not in out
    h = hashlib.sha256(b"localonly").hexdigest()
    (tmp_path / "guard/denylist.local.sha256").write_text(h + "\n")
    assert guard.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "localonly" not in out and h[:8] in out


def test_local_denylist_without_committed_file_still_notices(tmp_path, capsys):
    (tmp_path / "guard").mkdir()
    h = hashlib.sha256(b"localonly").hexdigest()
    (tmp_path / "guard/denylist.local.sha256").write_text(h + "\n")
    (tmp_path / "a.txt").write_text("localonly\n")
    assert guard.main([str(tmp_path)]) == 1
    assert "denylist missing" in capsys.readouterr().out


def test_missing_denylist_reports_notice(tmp_path, capsys):
    (tmp_path / "ok.txt").write_text("a@contoso.com 198.51.100.1\n")
    assert guard.main([str(tmp_path)]) == 0
    assert "denylist missing" in capsys.readouterr().out


def test_missing_denylist_still_enforces_rules(tmp_path, capsys):
    (tmp_path / "bad.txt").write_text("8.8.8.8\n")
    assert guard.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "denylist missing" in out and "[ip]" in out


def test_scan_repo_skips_foreign_dirs(tmp_path):
    (tmp_path / "docs/superpowers").mkdir(parents=True)
    (tmp_path / "docs/superpowers/s.md").write_text("8.8.8.8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules/x.js").write_text("8.8.8.8")
    (tmp_path / "src.txt").write_text("8.8.8.8")
    assert [f.path for f in scan_repo(tmp_path)] == ["src.txt"]


def test_users_are_twelve_and_stable():
    assert len(identity.USERS) == 12
    assert len({u.upn for u in identity.USERS}) == 12
    assert all(u.upn.endswith("@contoso.com") for u in identity.USERS)
    assert {u.role for u in identity.USERS} <= {"normal", "admin", "service"}
    ids = [u.user_id for u in identity.USERS]
    importlib.reload(identity)
    assert ids == [u.user_id for u in identity.USERS]


def test_repo_itself_is_clean():
    from pathlib import Path
    assert scan_repo(Path(__file__).resolve().parent.parent) == []
