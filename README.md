# msw-tasks-core

Core task set for [Murine Shift Work](https://github.com/MurineShiftWork/murineshiftwork):
liquid and sound calibration protocols, plus minimal hardware test tasks.

Installs as a namespace contributor to `murineshiftwork.tasks.*`.
Tasks are discoverable by the `msw` CLI via both namespace path scan and `msw.tasks` entry points.

## Installation

```bash
pip install msw-tasks-core
```

Requires `murineshiftwork` to be installed.

## Tasks included

**Calibration**
- `_calibration_liquid_dynamic` - dynamic liquid volume calibration
- `_calibration_liquid_static` - static liquid volume calibration
- `_calibration_sound_latency` - sound output latency measurement

**Hardware tests**
- `_test_bpod_connect` - verify Bpod serial connection
- `_test_flush_valves` - flush all Bpod valve ports
- `_test_minimal_task` - minimal state-machine smoke test
- `_test_pulsepal_connect` - verify PulsePal connection
- `_test_stage_move` - exercise one-axis stage movement
- `_test_ttl_barcodes` - TTL barcode encoding/decoding test
- `_test_ttl_outputs` - BNC TTL output test
- `_test_barcode_iti` - barcode-in-ITI timing test
- `_test_video` - video acquisition smoke test

## Config v3 task models

Each task registers its settings model and its level-0 defaults in the `msw.task_models`
entry-point group (`murineshiftwork.tasks.<task>.model:TASK_MODEL`). The level-0 file,
`task.v3.yaml` next to the task, holds the package defaults in the v3 config shape; the
v2 `task.yaml` beside it serves the v2 code path until the cutover, and a test keeps the two
equal through the flat view.

`murineshiftwork.task_models` is the contract other task packages use too:

- `TaskModel`: the registration (settings model, level-0 file, version, required roles,
  modes or presets) and `discover_task_models()`, which loads each entry point on its own,
  so a broken task package fails that task only; a task name registered by two
  packages is a conflict naming both, and each model records its distribution and version.
- shared settings blocks: barcode, cameras and reward sound, durations in seconds.
- `FlatView` and `flat_settings_model()`: for tasks without a typed model, a permissive
  block that keeps the v2 key names, only the shared keys and units renamed, and the way back
  to the v2 keys the task code reads.

These modules import only pydantic and the config models, so a host without the hardware stack can
validate any installed task.

## Development

```bash
# from workspace root
uv sync
```
