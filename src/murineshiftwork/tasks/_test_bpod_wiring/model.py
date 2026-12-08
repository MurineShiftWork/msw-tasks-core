"""Settings model and level-0 defaults of the Bpod port, LED and BNC wiring test (``_test_bpod_wiring``).

No typed model yet: its block keeps the v2 keys (permissive model, flat view).
"""

from murineshiftwork.task_models import TaskModel

TASK_MODEL = TaskModel.flat_task(
    "_test_bpod_wiring",
    "murineshiftwork.tasks._test_bpod_wiring",
    session_type="test_bpod_wiring",
)
