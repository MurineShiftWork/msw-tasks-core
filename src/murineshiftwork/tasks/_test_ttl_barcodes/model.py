"""Settings model and level-0 defaults of the TTL barcode test (``_test_ttl_barcodes``).

No typed model yet: its block keeps the v2 keys (permissive model, flat view).
"""

from murineshiftwork.task_models import TaskModel

TASK_MODEL = TaskModel.flat_task(
    "_test_ttl_barcodes",
    "murineshiftwork.tasks._test_ttl_barcodes",
)
