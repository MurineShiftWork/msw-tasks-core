"""Settings model and level-0 defaults of the minimal state-machine task (``_test_minimal_task``).

No typed model yet: its block keeps the v2 keys (permissive model, flat view).
"""

from murineshiftwork.task_models import TaskModel

TASK_MODEL = TaskModel.flat_task(
    "_test_minimal_task",
    "murineshiftwork.tasks._test_minimal_task",
    bound=["test_argument"],  # no setting: the task reads none
)
