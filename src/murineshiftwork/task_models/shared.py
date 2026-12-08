"""The shared settings blocks a task reads: barcode, cameras, reward sound.

Shared keys sit at the top of a run's settings, beside ``tasks.<task>``, so one setup or
subject value reaches every task that reads the block. A block may be set in parts at
several levels (a setup sets only the barcode durations), so every field is optional
here; a task that needs a field complete checks it in its own ``shared_model``.

Only the blocks tasks read are typed. Other shared keys (``hooks``, ``services``,
``calibration_policy``, plugin subsections) belong to the config and plugin models and
pass through unchecked, as do keys inside ``cameras`` and ``sound`` other than
``record`` and ``reward``.

Durations are in seconds (``_s``). The reward sound is a choice of ``kind``: ``noise``
(the sound server's default sound) or ``tone`` with ``frequency_hz``; switching the
kind at a level replaces the whole block, so no tone frequency survives under a noise.
"""

from __future__ import annotations

from typing import Annotated, Literal

from murineshiftwork.components import Seconds
from pydantic import BaseModel, ConfigDict, Field

PositiveSeconds = Annotated[Seconds, Field(gt=0)]
"""A duration in seconds that must be longer than zero."""


class Strict(BaseModel):
    """Frozen model that refuses unknown keys."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Open(BaseModel):
    """Frozen model that keeps keys it does not type."""

    model_config = ConfigDict(extra="allow", frozen=True)


class BarcodeSettings(Strict):
    """TTL barcodes on the sync line: bit count, bit and init durations, tolerance.

    ``enabled`` and ``tolerance`` are left out by tasks that always send barcodes or
    use the decoder's default tolerance.
    """

    enabled: bool | None = None
    bits: int | None = Field(default=None, gt=0)
    bit_duration_s: PositiveSeconds | None = None
    init_duration_s: PositiveSeconds | None = None
    tolerance: float | None = Field(default=None, gt=0)


class CameraRecord(Strict):
    """Whether the run records video, and which cameras (``None``: all)."""

    video: bool | None = None
    cameras: list[str] | None = None


class CamerasSettings(Open):
    """The ``cameras`` block; only ``record`` is a task's concern."""

    record: CameraRecord | None = None


class _RewardSoundBase(Strict):
    enabled: bool
    duration_s: PositiveSeconds
    amplitude: float = Field(ge=0)


class NoiseRewardSound(_RewardSoundBase):
    """The sound server's default sound."""

    kind: Literal["noise"]


class ToneRewardSound(_RewardSoundBase):
    """A pure tone."""

    kind: Literal["tone"]
    frequency_hz: float = Field(gt=0)


RewardSound = Annotated[NoiseRewardSound | ToneRewardSound, Field(discriminator="kind")]
"""The reward sound: ``noise`` or ``tone``, chosen by ``kind``."""


class SoundSettings(Open):
    """The ``sound`` block; only ``reward`` is a task's concern."""

    reward: RewardSound | None = None


class SharedSettings(Open):
    """The shared keys of a run's settings that tasks read.

    ``tasks`` is not part of it: the task's own block is validated by the task's
    settings model.
    """

    barcode: BarcodeSettings | None = None
    cameras: CamerasSettings | None = None
    sound: SoundSettings | None = None
