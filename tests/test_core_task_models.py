"""Every core task's registration: entry point, level-0 defaults, v2 equivalence."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from importlib.metadata import distribution
from importlib.resources import files

import pytest
import yaml
from murineshiftwork.config import (
    ConfigDocument,
    RunRequest,
    defaults_sha256,
    resolve,
)
from murineshiftwork.config.merge import deep_merge

from murineshiftwork.task_models import (
    ENTRY_POINT_GROUP,
    TaskModel,
    TaskModelError,
    load_task_model,
)

DIST = distribution("msw-tasks-core")
EPS = {ep.name: ep for ep in DIST.entry_points if ep.group == ENTRY_POINT_GROUP}
TASKS = sorted(EPS)

HEAVY = (
    "murineshiftwork.logic",
    "murineshiftwork.hardware",
    "murineshiftwork.cli",
    "pybpodapi",
    "numpy",
    "pandas",
    "serial",
    "sounddevice",
    "one_axis_stage",
    "sshkeyboard",
    "tqdm",
)


def _model(name: str) -> TaskModel:
    return EPS[name].load()


def _v2(name: str) -> dict:
    path = files(f"murineshiftwork.tasks.{name}") / "task.yaml"
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except FileNotFoundError:
        return {}


def _merged(base: dict, top: dict) -> dict:
    out = copy.deepcopy(base)
    deep_merge(out, top, {}, "", inherit="keep")
    return out


def _without(flat: dict, keys) -> dict:
    out = copy.deepcopy(flat)
    for key in keys:
        *parents, last = key.split(".")
        node = out
        for part in parents:
            node = node.get(part, {})
        node.pop(last, None)
    return out


def test_every_task_registers_a_model():
    tasks = {ep.name for ep in DIST.entry_points if ep.group == "msw.tasks"}
    assert set(TASKS) == tasks


@pytest.mark.parametrize("name", TASKS)
def test_entry_point_loads_the_task_model(name):
    model = load_task_model(name)
    assert model.distribution == "msw-tasks-core"
    assert model.distribution_version == DIST.version
    assert isinstance(model, TaskModel)
    assert model.name == name
    assert model.version is not None
    assert model.requires


@pytest.mark.parametrize("name", TASKS)
def test_defaults_and_modes_validate(name):
    validated = _model(name).validate_level0()
    assert "defaults" in validated
    assert set(validated) - {"defaults"} == set(_model(name).modes())


@pytest.mark.parametrize("name", TASKS)
def test_level0_matches_the_v2_task_yaml(name):
    """The v3 file is the v2 file converted: forward, back, and for every mode."""
    model, v2 = _model(name), _v2(name)
    view = model.flat_view
    assert view is not None
    assert model.version == v2.get("version", 1)
    default = v2.get("default") or {}
    assert view.from_flat(default) == model.defaults()
    assert view.to_flat(model.defaults()) == _without(default, view.bound)
    v2_modes = v2.get("mode") or {}
    assert set(v2_modes) == set(model.modes())
    for mode, overrides in v2_modes.items():
        v3 = _merged(model.defaults(), model.modes()[mode])
        expected = _merged(default, overrides or {})
        assert view.to_flat(v3) == _without(expected, view.bound), mode


@pytest.mark.parametrize("name", TASKS)
def test_unknown_keys_are_kept_and_v2_spellings_refused(name):
    model = _model(name)
    block = model.task_block(model.defaults())
    kept = model.settings_model.model_validate(block | {"A_NEW_KEY": 1})
    assert kept.model_extra["A_NEW_KEY"] == 1
    legacy = model.flat_view.legacy_keys()
    for key in legacy:
        if "." not in key:
            with pytest.raises(ValueError, match="v2 keys"):
                model.settings_model.model_validate(block | {key: 1})


def test_flush_presets_are_in_seconds():
    model = _model("_test_flush_valves")
    assert model.kind == "procedure"
    assert model.defaults()["open_s"] == 0.05
    assert model.modes()["fill"]["open_s"] == 8.0
    with pytest.raises(TaskModelError, match="VALVE_OPENING_TIME_MS"):
        model.validate_settings({"VALVE_OPENING_TIME_MS": 50.0})
    with pytest.raises(TaskModelError, match="VALVE_NUMBERS"):
        model.validate_settings({"VALVE_NUMBERS": [1, 3]})


def test_flush_package_presets_take_the_box_valves():
    model = _model("_test_flush_valves")
    expected = {
        "fill": (8.0, 3, 2.0),
        "wash": (2.0, 30, 0.5),
        "test": (2.5, 1, 0.5),
    }
    assert set(model.modes()) == set(expected)
    for name, preset in model.modes().items():
        assert "valves" not in preset, name
        assert preset["sequential"] is True, name
        assert (preset["open_s"], preset["cycles"], preset["pause_s"]) == expected[name]
    for name, block in _v2("_test_flush_valves")["mode"].items():
        assert "VALVE_NUMBERS" not in block, name


def test_barcode_task_reads_the_shared_barcode_block():
    model = _model("_test_barcode_iti")
    settings = _merged(
        model.defaults(), {"barcode": {"bit_duration_s": 0.1, "init_duration_s": 0.1}}
    )
    flat = model.to_flat(settings)
    assert flat["barcode_bit_duration_ms"] == 100.0
    assert flat["barcode_init_duration_ms"] == 100.0
    assert "HARDWARE_BNC_CHANNEL" not in flat  # the box's, added at bind


def test_defaults_resolve_as_level_0():
    model = _model("_test_barcode_iti")
    doc = ConfigDocument.model_validate(
        {
            "machines": {
                "m": {
                    "devices": {"bpod": {"type": "bpod", "port": "COM1"}},
                    "boxes": {"b": {}},
                }
            },
            "setups": {
                "s": {
                    "machine": "m",
                    "uses": {"bpod": "bpod", "box": "b"},
                    "settings": {"barcode": {"bit_duration_s": 0.1}},
                }
            },
            "tasks": {model.name: {"requires": model.requires}},
            "subjects": {"_test_subject": {}},
        }
    )
    run = resolve(
        doc,
        RunRequest.session(setup="s", subject="_test_subject", task=model.name),
        package_defaults=model.defaults(),
        task_version=model.version,
    ).run
    assert run.settings["barcode"]["bit_duration_s"] == 0.1
    assert run.settings["barcode"]["init_duration_s"] == 0.01
    assert run.defaults_sha256 == defaults_sha256(model.defaults())
    model.validate_settings(json.loads(json.dumps(run.settings)))


def _task_code(module: str) -> bool:
    """A task module other than its model (``murineshiftwork.tasks.<t>.task``)."""
    parts = module.split(".")
    return (
        parts[:2] == ["murineshiftwork", "tasks"]
        and len(parts) > 3
        and parts[3] != "model"
    )


def test_entry_points_import_no_task_or_hardware_code():
    code = (
        "import json, sys\n"
        "from importlib.metadata import entry_points\n"
        f"for ep in entry_points(group={ENTRY_POINT_GROUP!r}):\n"
        "    ep.load().validate_level0()\n"
        "print(json.dumps(sorted(sys.modules)))\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    modules = json.loads(out.stdout)
    assert any(m.endswith("._test_minimal_task.model") for m in modules)
    loaded = [m for m in modules if m.startswith(HEAVY) or _task_code(m)]
    assert loaded == []
