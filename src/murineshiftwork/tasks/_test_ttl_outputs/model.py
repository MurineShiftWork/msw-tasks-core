"""Settings model and level-0 defaults of the BNC TTL output test (``_test_ttl_outputs``).

No typed model yet: its block keeps the v2 keys (permissive model, flat view).
"""

from murineshiftwork.task_models import TaskModel

TASK_MODEL = TaskModel.flat_task(
    "_test_ttl_outputs",
    "murineshiftwork.tasks._test_ttl_outputs",
)
