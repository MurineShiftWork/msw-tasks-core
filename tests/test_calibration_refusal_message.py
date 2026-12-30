"""A calibration that was not written says why, and suggests force only when it helps."""

import importlib

import pytest

TASKS = ["_calibration_liquid_static", "_calibration_liquid_dynamic"]


def _task(name):
    return importlib.import_module(f"murineshiftwork.tasks.{name}.task")


@pytest.mark.parametrize("name", TASKS)
def test_quality_refusal_shows_reason_and_suggests_force(name, monkeypatch):
    task = _task(name)
    monkeypatch.setattr(
        task, "last_calibration_refusal", lambda: "valve 1: r2 0.80 below 0.95"
    )
    msg = task._not_written_message(1, quality_ok=False, force=False)
    assert "r2 0.80 below 0.95" in msg
    assert "force_save_calibration=true" in msg


@pytest.mark.parametrize("name", TASKS)
def test_config_refusal_does_not_suggest_force(name, monkeypatch):
    task = _task(name)
    monkeypatch.setattr(
        task, "last_calibration_refusal", lambda: "valve 3: volume must be > 0"
    )
    msg = task._not_written_message(3, quality_ok=True, force=False)
    assert "volume must be > 0" in msg
    assert "force" not in msg
    assert "validation failed" not in msg


@pytest.mark.parametrize("name", TASKS)
def test_forced_refusal_does_not_suggest_force_again(name, monkeypatch):
    task = _task(name)
    monkeypatch.setattr(task, "last_calibration_refusal", lambda: "valve 1: refused")
    assert "force" not in task._not_written_message(1, quality_ok=False, force=True)


@pytest.mark.parametrize("name", TASKS)
def test_older_core_keeps_the_previous_text(name, monkeypatch):
    task = _task(name)
    monkeypatch.setattr(task, "last_calibration_refusal", None)
    msg = task._not_written_message(1, quality_ok=True, force=False)
    assert "validation failed" in msg


@pytest.fixture
def recorder(monkeypatch):
    """A schema 3 run's state recorder is active (or not, with ``None``)."""
    state_v3 = pytest.importorskip("murineshiftwork.logic.state_v3")

    def install(active):
        monkeypatch.setattr(state_v3, "active_recorder", lambda: active)

    return install


@pytest.mark.parametrize("name", TASKS)
def test_a_schema3_run_without_a_tree_still_records_the_calibration(name, recorder):
    task = _task(name)
    recorder(object())
    assert task._records_calibration("", "setup-x")
    assert "recorded as a state update" in task._written_message(1, "setup-x", 5)


@pytest.mark.parametrize("name", TASKS)
def test_a_v2_run_needs_a_config_dir_and_a_named_setup(name, recorder):
    task = _task(name)
    recorder(None)
    assert task._records_calibration("cfg", "setup-x")
    assert not task._records_calibration("", "setup-x")
    assert not task._records_calibration("cfg", "unknown_setup")
    assert not task._records_calibration("cfg", "")
    assert "written to setup-x.yaml" in task._written_message(1, "setup-x", 5)
