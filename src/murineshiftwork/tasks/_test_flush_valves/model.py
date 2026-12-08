"""Settings model and level-0 defaults of the valve flush (``_test_flush_valves``).

A maintenance procedure in v3 (``procedures.flush``), its modes are presets. The valves
it opens are the box's, never a setting, so ``VALVE_NUMBERS`` is left to bind.
"""

from murineshiftwork.components import Seconds

from murineshiftwork.task_models import Rename, TaskModel

_TO = "procedures.flush.settings."

TASK_MODEL = TaskModel.flat_procedure(
    "_test_flush_valves",
    "murineshiftwork.tasks._test_flush_valves",
    "flush",
    renames=[
        Rename("VALVE_OPENING_TIME_MS", _TO + "open_s", "ms_to_s"),
        Rename("N_FLUSH_CYCLES", _TO + "cycles"),
        Rename("INTER_FLUSH_INTERVAL_S", _TO + "pause_s"),
        Rename("FLUSH_VALVES_SEQUENTIALLY", _TO + "sequential"),
    ],
    bound=["VALVE_NUMBERS"],
    fields={
        "open_s": (Seconds | None, None),
        "cycles": (int | None, None),
        "pause_s": (Seconds | None, None),
        "sequential": (bool | None, None),
    },
    session_type="test_flush_valves",
)
