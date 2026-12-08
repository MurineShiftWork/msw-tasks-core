"""Settings model and level-0 defaults of the sound latency measurement (``_calibration_sound_latency``).

No typed model yet: its block keeps the v2 keys (permissive model, flat view).
"""

from murineshiftwork.task_models import TaskModel

TASK_MODEL = TaskModel.flat_task(
    "_calibration_sound_latency",
    "murineshiftwork.tasks._calibration_sound_latency",
)
