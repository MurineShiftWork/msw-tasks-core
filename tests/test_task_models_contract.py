"""The task-model contract: conversions, the flat view, the permissive model, discovery."""

from __future__ import annotations

import sys
import textwrap
from importlib.metadata import EntryPoint

import pytest
from pydantic import ValidationError

from murineshiftwork.task_models import (
    CONVERSIONS,
    FlatView,
    FlatViewError,
    Rename,
    SharedSettings,
    TaskModel,
    TaskModelError,
    discover_task_models,
    flat_settings_model,
    load_task_model,
)
from murineshiftwork.task_models import spec as spec_module

GOOD = "murineshiftwork.tasks._test_bpod_connect.model:TASK_MODEL"


@pytest.mark.parametrize(
    ("name", "v2", "v3"),
    [
        ("ms_to_s", 35.0, 0.035),
        ("ms_to_s", 1.1, 0.0011),
        ("min_to_s", 60, 3600.0),
        ("percent_to_fraction", [[10, 90], [100, 0]], [[0.1, 0.9], [1.0, 0.0]]),
        ("amount_ul", 2.5, {"amount": 2.5, "unit": "ul"}),
        ("amounts_ul", [0, 1.8], {"unit": "ul", "amounts": [0, 1.8]}),
        (
            "distribution_ul",
            {4: [{"amount_ul": None, "probability": 0.5}]},
            {"unit": "ul", "by_position": {4: [{"amount": None, "probability": 0.5}]}},
        ),
        ("sound_kind", -1, {"kind": "noise"}),
        ("sound_kind", 10000, {"kind": "tone", "frequency_hz": 10000}),
    ],
)
def test_conversions_are_exact_inverses(name, v2, v3):
    forward, inverse = CONVERSIONS[name]
    assert forward(v2) == v3
    assert inverse(v3) == v2


def test_percent_out_of_range_is_refused():
    with pytest.raises(ValueError, match="percentage"):
        CONVERSIONS["percent_to_fraction"][0]([[10, 120]])


@pytest.mark.parametrize(
    ("name", "v3"),
    [
        ("amount_ul", {"amount": 2, "unit": "mg"}),
        ("amounts_ul", {"unit": "count", "amounts": [1]}),
        ("sound_kind", {"kind": "chirp"}),
    ],
)
def test_values_without_a_v2_spelling_are_refused(name, v3):
    with pytest.raises(FlatViewError):
        CONVERSIONS[name][1](v3)


def test_unknown_conversion_is_refused():
    with pytest.raises(ValueError, match="unknown conversion"):
        Rename("a", "settings.tasks.t.a", "furlongs")


VIEW = FlatView.for_task(
    "demo",
    renames=[
        Rename("reward_ul", "settings.tasks.demo.reward", "amount_ul"),
        Rename(
            "stop.minutes.value", "settings.tasks.demo.stop.time.value_s", "min_to_s"
        ),
        Rename("stop.minutes.enabled", "settings.tasks.demo.stop.time.enabled"),
        Rename("sound.frequency", "settings.sound.reward", "sound_kind"),
        Rename("sound.amplitude", "settings.sound.reward.amplitude"),
    ],
    bound=["HARDWARE_PORT", "wiring.bnc"],
)

V2 = {
    "n_trials": 10,
    "empty": {},
    "reward_ul": 2.0,
    "stop": {"minutes": {"value": 60, "enabled": True}, "trials": 5},
    "sound": {"frequency": -1, "amplitude": 0.1},
    "barcode_bit_duration_ms": 35.0,
    "record_video": True,
    "HARDWARE_PORT": 3,
    "wiring": {"bnc": 1},
    "required_devices": ["bpod"],
}

V3 = {
    "barcode": {"bit_duration_s": 0.035},
    "cameras": {"record": {"video": True}},
    "sound": {"reward": {"kind": "noise", "amplitude": 0.1}},
    "tasks": {
        "demo": {
            "n_trials": 10,
            "empty": {},
            "reward": {"amount": 2.0, "unit": "ul"},
            "stop": {"time": {"value_s": 3600.0, "enabled": True}, "trials": 5},
        }
    },
}


def test_from_flat_moves_converts_and_drops_bound_keys():
    assert VIEW.from_flat(V2) == V3


def test_to_flat_reads_v3_back_without_bound_keys():
    expected = {k: v for k, v in V2.items() if k not in VIEW.bound and k != "wiring"}
    assert VIEW.to_flat(V3) == expected


def test_partial_settings_convert():
    assert VIEW.from_flat({"stop": {"minutes": {"value": 1}}}) == {
        "tasks": {"demo": {"stop": {"time": {"value_s": 60.0}}}}
    }
    assert VIEW.to_flat({"barcode": {"bit_duration_s": 0.1}}) == {
        "barcode_bit_duration_ms": 100.0
    }


def test_a_task_rename_wins_over_a_common_one():
    view = FlatView.for_task("t", [Rename("record_video", "settings.tasks.t.video_on")])
    assert view.from_flat({"record_video": False}) == {
        "tasks": {"t": {"video_on": False}}
    }


def test_a_task_rename_to_a_shared_path_replaces_the_common_one():
    view = FlatView.for_task(
        "t", [Rename("video.record", "settings.cameras.record.video")]
    )
    settings = {"cameras": {"record": {"video": True}}}
    assert view.to_flat(settings) == {"video": {"record": True}}
    assert view.from_flat({"video": {"record": True}}) == settings | {
        "tasks": {"t": {}}
    }


def test_procedure_view_has_no_shared_keys():
    view = FlatView.for_procedure(
        "flush", [Rename("OPEN_MS", "procedures.flush.settings.open_s", "ms_to_s")]
    )
    assert view.from_flat({"OPEN_MS": 50.0, "N": 2}) == {"open_s": 0.05, "N": 2}
    assert view.to_flat({"open_s": 0.05, "N": 2}) == {"OPEN_MS": 50.0, "N": 2}


def test_flat_model_keeps_unknown_keys_and_refuses_v2_spellings():
    model = flat_settings_model("DemoSettings", VIEW)
    kept = model.model_validate({"n_trials": 3, "SOMETHING_NEW": [1]})
    assert kept.model_extra == {"n_trials": 3, "SOMETHING_NEW": [1]}
    for v2_key in ({"reward_ul": 1}, {"stop": {"minutes": {"value": 1}}}):
        with pytest.raises(ValidationError, match="v2 keys"):
            model.model_validate(v2_key)
    with pytest.raises(ValidationError, match="now settings.barcode.bit_duration_s"):
        model.model_validate({"barcode_bit_duration_ms": 35.0})
    with pytest.raises(ValidationError, match="bound"):
        model.model_validate({"HARDWARE_PORT": 1})


def test_flat_model_refuses_retired_suffixes_but_not_minimum():
    model = flat_settings_model("DemoSettings", VIEW)
    with pytest.raises(ValidationError, match="retired unit suffix"):
        model.model_validate({"PULSE_MS": 10})
    assert model.model_validate({"VALVE_TIME_MIN": 0.01}).model_extra


def test_shared_blocks_are_typed_and_other_shared_keys_pass():
    shared = SharedSettings.model_validate(
        {
            "barcode": {"bit_duration_s": 0.1},
            "sound": {
                "reward": {
                    "kind": "tone",
                    "frequency_hz": 5000,
                    "enabled": True,
                    "duration_s": 0.1,
                    "amplitude": 0.2,
                }
            },
            "hooks": {"some_plugin": {"phase": "post_task"}},
        }
    )
    assert shared.barcode.bit_duration_s == 0.1
    with pytest.raises(ValidationError):
        SharedSettings.model_validate({"barcode": {"bit_duration_ms": 35.0}})
    with pytest.raises(ValidationError):
        SharedSettings.model_validate(
            {
                "sound": {
                    "reward": {
                        "kind": "noise",
                        "frequency_hz": 5000,
                        "enabled": True,
                        "duration_s": 0.1,
                        "amplitude": 0.2,
                    }
                }
            }
        )


def _package(tmp_path, monkeypatch, name, text):
    pkg = tmp_path / name
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    if text is not None:
        (pkg / "task.v3.yaml").write_text(textwrap.dedent(text))
    monkeypatch.syspath_prepend(str(tmp_path))
    sys.modules.pop(name, None)
    return name


def _model(package, name="demo"):
    return TaskModel.flat_task(name, package)


def test_level0_file_missing_names_the_task(tmp_path, monkeypatch):
    pkg = _package(tmp_path, monkeypatch, "pkg_missing", None)
    with pytest.raises(TaskModelError, match="'demo': no level-0 file"):
        _model(pkg).defaults()


@pytest.mark.parametrize(
    ("text", "match"),
    [
        ("schema_version: 3\ntasks:\n  other: {}\n", r"exactly tasks\.demo"),
        ("schema_version: 2\ntasks:\n  demo: {}\n", "schema_version"),
        ("schema_version: 3\ntasks:\n  demo: {colour: red}\n", "colour"),
        ("schema_version: 3\ntasks:\n  demo: {}\n  demo: {}\n", "duplicate"),
        ("schema_version: 3\ntasks:\n  demo: {settings: {x: yes}}\n", "yes"),
    ],
)
def test_level0_file_shape_is_checked(tmp_path, monkeypatch, text, match):
    pkg = _package(tmp_path, monkeypatch, "pkg_bad", text)
    with pytest.raises(TaskModelError, match=match):
        _model(pkg).defaults()


def test_modes_are_validated_merged_onto_the_defaults(tmp_path, monkeypatch):
    text = """\
        schema_version: 3
        tasks:
          demo:
            settings: {tasks: {demo: {n: 1}}}
            modes:
              ok: {tasks: {demo: {n: 2}}}
              bad: {tasks: {demo: {reward_ul: 2}}}
    """
    view = FlatView.for_task("demo", [Rename("reward_ul", "settings.tasks.demo.r")])
    pkg = _package(tmp_path, monkeypatch, "pkg_modes", text)
    model = TaskModel("demo", pkg, flat_settings_model("D", view), flat_view=view)
    with pytest.raises(TaskModelError, match="(?s)mode 'bad'.*reward_ul"):
        model.validate_level0()


class _Dist:
    def __init__(self, name):
        self.name, self.version = name, "1.2.3"


def _fake_entry_points(monkeypatch, *triples):
    eps = []
    for name, value, *dist in triples:
        ep = EntryPoint(name, value, spec_module.ENTRY_POINT_GROUP)
        eps.append(ep._for(_Dist(dist[0] if dist else "pkg-a")))
    monkeypatch.setattr(spec_module, "entry_points", lambda group: eps)


def test_discovery_leaves_out_broken_registrations_only(monkeypatch):
    _fake_entry_points(
        monkeypatch,
        ("_test_bpod_connect", GOOD),
        ("broken_import", "no_such_module_for_tests:TASK_MODEL"),
        ("not_a_model", "murineshiftwork.task_models:LEVEL0_FILE"),
        ("wrong_name", GOOD),
    )
    models, problems = discover_task_models()
    assert sorted(models) == ["_test_bpod_connect"]
    model = models["_test_bpod_connect"]
    assert (model.distribution, model.distribution_version) == ("pkg-a", "1.2.3")
    messages = {p.name: p.message for p in problems}
    assert "ModuleNotFoundError" in messages["broken_import"]
    assert "not a TaskModel" in messages["not_a_model"]
    assert "'_test_bpod_connect'" in messages["wrong_name"]
    assert not any(p.conflict for p in problems)


def test_a_name_registered_twice_is_a_conflict_naming_both(monkeypatch):
    _fake_entry_points(
        monkeypatch,
        ("_test_bpod_connect", GOOD, "pkg-a"),
        ("_test_bpod_connect", GOOD, "pkg-b"),
        (
            "_test_minimal_task",
            "murineshiftwork.tasks._test_minimal_task.model:TASK_MODEL",
        ),
    )
    models, problems = discover_task_models()
    assert sorted(models) == ["_test_minimal_task"]
    (problem,) = problems
    assert problem.conflict
    assert problem.distributions == ("pkg-a 1.2.3", "pkg-b 1.2.3")
    assert "pkg-a 1.2.3" in problem.message and "pkg-b 1.2.3" in problem.message
    with pytest.raises(TaskModelError, match="pkg-a 1.2.3.*pkg-b 1.2.3"):
        load_task_model("_test_bpod_connect")


def test_a_conflict_is_reported_even_when_one_side_is_broken(monkeypatch):
    _fake_entry_points(
        monkeypatch,
        ("_test_bpod_connect", GOOD, "pkg-a"),
        ("_test_bpod_connect", "no_such_module_for_tests:TASK_MODEL", "pkg-b"),
    )
    models, problems = discover_task_models()
    assert models == {}
    assert problems[0].conflict


def test_load_task_model_fails_for_that_task_only(monkeypatch):
    _fake_entry_points(
        monkeypatch,
        ("_test_bpod_connect", GOOD),
        ("broken", "no_such_module_for_tests:TASK_MODEL"),
    )
    loaded = load_task_model("_test_bpod_connect")
    assert (loaded.name, loaded.distribution) == ("_test_bpod_connect", "pkg-a")
    with pytest.raises(TaskModelError, match="task 'broken': cannot load .* pkg-a"):
        load_task_model("broken")
    with pytest.raises(TaskModelError, match="no installed package registers"):
        load_task_model("absent")
