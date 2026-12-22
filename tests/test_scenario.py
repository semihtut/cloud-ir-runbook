from pathlib import Path

import pytest
import yaml

from pipeline.identity import USERS, is_allowed_ip
from pipeline.scenario import Scenario, ScenarioError, load_scenario

SCENARIO = Path(__file__).resolve().parent.parent / "scenarios" / "aitm_unfamiliar_signin.yml"


def _step(**over):
    step = {"kind": "signin", "at_minutes": 10, "user": USERS[0].upn, "ip": "198.51.100.10"}
    step.update(over)
    return step


def _write(tmp_path, steps, **over):
    doc = {"name": "t", "seed": 1, "window_days": 30, "steps": steps}
    doc.update(over)
    path = tmp_path / "s.yml"
    path.write_text(yaml.safe_dump(doc))
    return path


def test_loads_aitm_scenario():
    sc = load_scenario(SCENARIO)
    assert isinstance(sc, Scenario)
    assert (sc.name, sc.seed, sc.window_days) == ("aitm_unfamiliar_signin", 1, 30)
    assert {s.kind for s in sc.steps} == {"signin", "noninteractive", "audit", "office"}
    tags = {s.tag for s in sc.steps}
    assert {"aitm_phish_click", "aitm_replay", "aitm_inbox_rule", "aitm_persistence"} <= tags
    assert all(is_allowed_ip(s.ip) for s in sc.steps)
    attack = [s for s in sc.steps if s.tag.startswith("aitm_")]
    assert all(s.at_minutes >= (sc.window_days - 3) * 1440 for s in attack)
    inbox = next(s for s in sc.steps if s.tag == "aitm_inbox_rule")
    assert inbox.extra["unverified"] is True


def test_unknown_user_names_step(tmp_path):
    path = _write(tmp_path, [_step(), _step(), _step(user="nobody@contoso.com")])
    with pytest.raises(ScenarioError) as e:
        load_scenario(path)
    assert "step 2" in str(e.value) and "user" in str(e.value)


def test_ip_outside_doc_range_rejected(tmp_path):
    with pytest.raises(ScenarioError, match=r"step 0.*ip"):
        load_scenario(_write(tmp_path, [_step(ip="198.51." + "101.1")]))


def test_unknown_kind_rejected(tmp_path):
    with pytest.raises(ScenarioError, match=r"step 0.*kind"):
        load_scenario(_write(tmp_path, [_step(kind="dns")]))


def test_at_minutes_outside_window_rejected(tmp_path):
    with pytest.raises(ScenarioError, match=r"step 0.*at_minutes"):
        load_scenario(_write(tmp_path, [_step(at_minutes=30 * 1440)], window_days=30))
    with pytest.raises(ScenarioError, match=r"step 0.*at_minutes"):
        load_scenario(_write(tmp_path, [_step(at_minutes=-1)]))


def _raw(tmp_path, text):
    path = tmp_path / "raw.yml"
    path.write_text(text)
    return path


@pytest.mark.parametrize("field", ["kind", "at_minutes", "user", "ip"])
def test_missing_required_step_key(tmp_path, field):
    step = _step()
    del step[field]
    with pytest.raises(ScenarioError, match=rf"step 0.*{field}"):
        load_scenario(_write(tmp_path, [step]))


@pytest.mark.parametrize("key", ["name", "seed", "window_days", "steps"])
def test_missing_top_level_key(tmp_path, key):
    path = _write(tmp_path, [_step()])
    doc = yaml.safe_load(path.read_text())
    del doc[key]
    path.write_text(yaml.safe_dump(doc))
    with pytest.raises(ScenarioError, match=key):
        load_scenario(path)


@pytest.mark.parametrize(
    "field,value",
    [("result_type", "0"), ("ip", 5), ("user", ["x"]), ("user", {"a": 1}),
     ("kind", ["signin"]), ("at_minutes", True), ("result_type", True)],
)
def test_wrong_types_name_step_and_field(tmp_path, field, value):
    with pytest.raises(ScenarioError, match=rf"step 1.*{field}"):
        load_scenario(_write(tmp_path, [_step(), _step(**{field: value})]))


def test_bool_seed_rejected(tmp_path):
    with pytest.raises(ScenarioError, match="seed"):
        load_scenario(_write(tmp_path, [_step()], seed=True))


def test_non_mapping_top_level(tmp_path):
    with pytest.raises(ScenarioError, match="mapping"):
        load_scenario(_raw(tmp_path, "- a\n- b\n"))


def test_empty_steps_rejected(tmp_path):
    with pytest.raises(ScenarioError, match="steps"):
        load_scenario(_write(tmp_path, []))


def test_unknown_step_field_rejected(tmp_path):
    with pytest.raises(ScenarioError, match=r"step 0.*bogus"):
        load_scenario(_write(tmp_path, [_step(bogus=1)]))


def test_missing_file_names_path(tmp_path):
    path = tmp_path / "nope.yml"
    with pytest.raises(ScenarioError, match="nope.yml"):
        load_scenario(path)


def test_malformed_yaml_names_path(tmp_path):
    path = _raw(tmp_path, "name: [unclosed\n")
    with pytest.raises(ScenarioError, match="raw.yml"):
        load_scenario(path)


def test_session_and_device_extras_must_be_guids(tmp_path):
    ok = "b92b9844-8948-5938-a48d-2e9a9b71c41c"
    load_scenario(_write(tmp_path, [_step(extra={"session_id": ok, "correlation_id": ok, "device_id": ok})]))
    for key in ("session_id", "correlation_id", "device_id"):
        with pytest.raises(ScenarioError, match=f"extra.{key}"):
            load_scenario(_write(tmp_path, [_step(extra={key: "not-a-guid"})]))


def test_auth_protocol_extra_must_be_documented_value(tmp_path):
    load_scenario(_write(tmp_path, [_step(extra={"auth_protocol": "deviceCode"})]))
    with pytest.raises(ScenarioError, match="auth_protocol"):
        load_scenario(_write(tmp_path, [_step(extra={"auth_protocol": "magic"})]))
