"""Settings model and level-0 defaults of the TTL barcode in the ITI test (``_test_barcode_iti``).

No typed model yet: its block keeps the v2 keys (permissive model, flat view).
"""

from murineshiftwork.task_models import TaskModel

TASK_MODEL = TaskModel.flat_task(
    "_test_barcode_iti",
    "murineshiftwork.tasks._test_barcode_iti",
    bound=["HARDWARE_BNC_CHANNEL"],  # the box's sync_out BNC channel
    session_type="test_barcode_iti",
)
