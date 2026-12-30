"""Settings model and level-0 defaults of the valve flush (``_test_flush_valves``).

A maintenance procedure in v3 (``procedures.flush``), its modes are presets. A site
preset may name its own ``valves``, flushed in that order when ``sequential``; without
one, bind gives ``VALVE_NUMBERS`` as every valve the box declares (all its connected
valves and pumps), ascending. The package presets (``fill``, ``wash``, ``test``) name
none, so they suit any box.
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
        Rename("VALVE_NUMBERS", _TO + "valves"),
    ],
    fields={
        "open_s": (Seconds | None, None),
        "cycles": (int | None, None),
        "pause_s": (Seconds | None, None),
        "sequential": (bool | None, None),
        "valves": (list[int] | None, None),
    },
    session_type="test_flush_valves",
)
