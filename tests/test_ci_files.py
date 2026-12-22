"""Structure checks for CI files (the workflow itself can only run on GitHub)."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "build.yml"
HOOK = ROOT / "scripts" / "pre-commit"


def load():
    doc = yaml.safe_load(WORKFLOW.read_text())
    triggers = doc.get(True, doc.get("on"))  # PyYAML parses the key `on` as boolean True
    return doc, triggers


def steps():
    return load()[0]["jobs"]["build"]["steps"]


def idx(substr: str) -> int:
    for i, s in enumerate(steps()):
        if substr in (s.get("run") or "") or substr in (s.get("uses") or ""):
            return i
    raise AssertionError(f"no step containing {substr!r}")


def test_triggers():
    _, on = load()
    assert "workflow_dispatch" in on
    assert on["push"]["branches"] == ["main"]
    assert "pull_request" in on


def test_workflow_runs_guard_before_build():
    guard = idx("pipeline guard")
    for later in ("pipeline generate", "pipeline record", "pipeline export-queries", "npm --prefix site run build", "upload-pages-artifact"):
        assert guard < idx(later), later
    assert guard > idx("pytest -q -m \"not kustainer\"")


def test_step_order():
    order = ["pip install", "not kustainer", "pipeline guard", "pipeline contract", "pipeline generate",
             "pipeline record", "pytest -q -m kustainer", "export-queries", "npm --prefix site ci",
             "npm --prefix site run build", "npm --prefix site test", "upload-pages-artifact"]
    idxs = [idx(o) for o in order]
    assert idxs == sorted(idxs) and len(set(idxs)) == len(idxs)


def test_kustainer_service_container():
    svc = load()[0]["jobs"]["build"]["services"]
    k = next(v for v in svc.values() if "kustainer" in v["image"])
    assert k["image"] == "mcr.microsoft.com/azuredataexplorer/kustainer-linux:latest"
    assert k["env"]["ACCEPT_EULA"] == "Y"
    assert any(str(p).split(":")[-1] == "8080" for p in k["ports"])


def test_integration_step_requires_kustainer():
    s = steps()[idx("pytest -q -m kustainer")]
    assert str(s["env"]["REQUIRE_KUSTAINER"]) == "1"


def test_deploy_job():
    deploy = load()[0]["jobs"]["deploy"]
    needs = deploy["needs"]
    assert "build" in ([needs] if isinstance(needs, str) else needs)
    cond = deploy["if"]
    assert "refs/heads/main" in cond and "pull_request" in cond and "!=" in cond
    assert deploy["permissions"] == {"pages": "write", "id-token": "write"}
    assert deploy["environment"]["name"] == "github-pages"
    assert any("actions/deploy-pages@" in (s.get("uses") or "") for s in deploy["steps"])


def test_site_build_uses_site_base_and_never_fixtures():
    s = steps()[idx("npm --prefix site run build")]
    assert s["env"]["SITE_BASE"] == "/${{ github.event.repository.name }}"
    text = WORKFLOW.read_text()
    assert "FIXTURES" not in text and "RESULTS_DIR" not in text


def test_pre_commit_calls_guard():
    text = HOOK.read_text()
    assert text.startswith("#!")
    assert "-m pipeline guard" in text
    assert ".venv/bin/python" in text and "python3" in text
    assert "\npython " not in text
