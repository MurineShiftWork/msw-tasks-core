"""Settings model and level-0 defaults of the PulsePal connection test (``_test_pulsepal_connect``).

No typed model yet: its block keeps the v2 keys (permissive model, flat view).
"""

from murineshiftwork.task_models import TaskModel

TASK_MODEL = TaskModel.flat_task(
    "_test_pulsepal_connect",
    "murineshiftwork.tasks._test_pulsepal_connect",
    bound=["serial_port_pulsepal"],  # the pulsepal device's port
    session_type="test_pulsepal_connect",
)
