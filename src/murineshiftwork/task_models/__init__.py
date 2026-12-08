"""The task-model contract: how a task package declares its v3 settings and defaults.

Every task registers a :class:`TaskModel` in the ``msw.task_models`` entry-point
group: its settings model, its level-0 defaults file (the v3 document shape), and,
until it has a typed model, a :class:`FlatView` that reads its v3 settings back as the
v2 keys its code reads. The modules here import only pydantic and msw-io, so a host
without hardware packages can resolve and validate any installed task.

- ``spec``: :class:`TaskModel`, :func:`discover_task_models`, :func:`load_task_model`
- ``shared``: the shared settings blocks tasks read (barcode, cameras, reward sound)
- ``flat``: :class:`FlatView`, :class:`Rename`, the unit conversions and the
  permissive model of a task block without a typed model
"""

from murineshiftwork.task_models.flat import (
    COMMON_BOUND,
    COMMON_RENAMES,
    CONVERSIONS,
    FlatSettings,
    FlatView,
    FlatViewError,
    Rename,
    flat_settings_model,
)
from murineshiftwork.task_models.shared import (
    BarcodeSettings,
    CameraRecord,
    CamerasSettings,
    NoiseRewardSound,
    PositiveSeconds,
    RewardSound,
    SharedSettings,
    SoundSettings,
    Strict,
    ToneRewardSound,
)
from murineshiftwork.task_models.spec import (
    ENTRY_POINT_GROUP,
    LEVEL0_FILE,
    TaskModel,
    TaskModelError,
    TaskModelProblem,
    Validated,
    discover_task_models,
    load_task_model,
)

__all__ = [
    "COMMON_BOUND",
    "COMMON_RENAMES",
    "CONVERSIONS",
    "ENTRY_POINT_GROUP",
    "LEVEL0_FILE",
    "BarcodeSettings",
    "CameraRecord",
    "CamerasSettings",
    "FlatSettings",
    "FlatView",
    "FlatViewError",
    "NoiseRewardSound",
    "PositiveSeconds",
    "Rename",
    "RewardSound",
    "SharedSettings",
    "SoundSettings",
    "Strict",
    "TaskModel",
    "TaskModelError",
    "TaskModelProblem",
    "ToneRewardSound",
    "Validated",
    "discover_task_models",
    "flat_settings_model",
    "load_task_model",
]
