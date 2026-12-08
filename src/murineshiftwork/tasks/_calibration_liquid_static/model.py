"""Settings model and level-0 defaults of the static liquid calibration (``_calibration_liquid_static``).

A calibration procedure in v3 (``procedures.calibrate_liquid_static``). Its keys keep
their v2 names; the valves it calibrates are the box's, so ``VALVES_TO_CALIBRATE`` is
left to bind.
"""

from murineshiftwork.task_models import TaskModel

TASK_MODEL = TaskModel.flat_procedure(
    "_calibration_liquid_static",
    "murineshiftwork.tasks._calibration_liquid_static",
    "calibrate_liquid_static",
    bound=["VALVES_TO_CALIBRATE"],
    session_type="calibration_liquid_static",
)
