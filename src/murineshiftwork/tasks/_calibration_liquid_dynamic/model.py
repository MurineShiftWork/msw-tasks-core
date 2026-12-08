"""Settings model and level-0 defaults of the dynamic liquid calibration (``_calibration_liquid_dynamic``).

A calibration procedure in v3 (``procedures.calibrate_liquid_dynamic``). Its keys keep
their v2 names; the valves it calibrates are the box's, so ``VALVES_TO_CALIBRATE`` is
left to bind.
"""

from murineshiftwork.task_models import TaskModel

TASK_MODEL = TaskModel.flat_procedure(
    "_calibration_liquid_dynamic",
    "murineshiftwork.tasks._calibration_liquid_dynamic",
    "calibrate_liquid_dynamic",
    bound=["VALVES_TO_CALIBRATE"],
    session_type="calibration_liquid_dynamic",
)
