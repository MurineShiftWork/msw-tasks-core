"""Settings model and level-0 defaults of the stage movement test (``_test_stage_move``).

No typed model yet: its block keeps the v2 keys (permissive model, flat view).
"""

from murineshiftwork.task_models import TaskModel

TASK_MODEL = TaskModel.flat_task(
    "_test_stage_move",
    "murineshiftwork.tasks._test_stage_move",
)
