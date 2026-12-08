"""The flat view: a task's v3 settings read back as the v2 keys its code reads.

A task without a typed v3 model keeps its v2 key names in its v3 block
(``settings.tasks.<task>``). Only three kinds of key change on the way to v3:

- **shared keys** move out of the task block to the shared blocks
  (``barcode_bit_duration_ms`` to ``barcode.bit_duration_s``, ``record_video`` to
  ``cameras.record.video``);
- **unit renames**: milliseconds and minutes become seconds, percentages become
  fractions, reward volumes become ``{amount, unit}``;
- **bound keys** leave the settings: wiring, ports and devices are facts of the box
  and machine that bind derives (``HARDWARE_BNC_TRIAL_START`` from the box's
  ``sync_out`` channel), and ``required_devices`` becomes the task's ``requires``.

A :class:`FlatView` holds a task's list of :class:`Rename` entries. ``to_flat`` turns
resolved v3 settings into the v2 dict the task code reads, applying each conversion's
exact inverse; the caller adds the bound keys bind derived. ``from_flat`` is the
forward direction, for converting v2 defaults and checking the two agree.

:func:`flat_settings_model` builds the permissive model of such a task's block: any
key is kept, except the v2 spellings of keys that moved or changed unit, which are
refused with the key's v3 path, so a v2 value never passes as a v3 one.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, ClassVar, Final, Self

from murineshiftwork.components import ms_to_s, to_seconds
from pydantic import BaseModel, ConfigDict, create_model, model_validator


class FlatViewError(ValueError):
    """A v3 value has no v2 spelling (a reward in another unit, a sound kind)."""


Converter = Callable[[Any], Any]


def _decimal(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"expected a number, got {value!r}")
    return Decimal(str(value))


def _s_to_ms(value: Any) -> float:
    return float(_decimal(value) * 1000)


def _s_to_min(value: Any) -> float:
    return float(_decimal(value) / 60)


def _scale_nested(value: Any, factor: Decimal) -> Any:
    if isinstance(value, list | tuple):
        return [_scale_nested(v, factor) for v in value]
    return float(_decimal(value) * factor)


def _percent_to_fraction(value: Any) -> Any:
    for leaf in _leaves(value):
        if not 0 <= leaf <= 100:
            raise ValueError(f"percentage must be from 0 to 100, got {leaf!r}")
    return _scale_nested(value, Decimal("0.01"))


def _fraction_to_percent(value: Any) -> Any:
    return _scale_nested(value, Decimal(100))


def _leaves(value: Any) -> Iterable[Any]:
    if isinstance(value, list | tuple):
        for v in value:
            yield from _leaves(v)
    else:
        yield value


def _amount_ul(value: Any) -> dict[str, Any]:
    return {"amount": value, "unit": "ul"}


def _need_ul(value: Mapping[str, Any], what: str) -> None:
    if value.get("unit") != "ul":
        raise FlatViewError(
            f"{what} is in {value.get('unit')!r}; the v2 keys hold microlitres only"
        )


def _from_amount_ul(value: Any) -> Any:
    _need_ul(value, "a reward")
    return value["amount"]


def _amounts_ul(value: Any) -> dict[str, Any]:
    return {"unit": "ul", "amounts": list(value)}


def _from_amounts_ul(value: Any) -> Any:
    _need_ul(value, "a reward list")
    return list(value["amounts"])


def _distribution_ul(value: Any) -> dict[str, Any]:
    return {
        "unit": "ul",
        "by_position": {
            key: [
                {"amount": o["amount_ul"], "probability": o["probability"]}
                for o in options
            ]
            for key, options in value.items()
        },
    }


def _from_distribution_ul(value: Any) -> Any:
    _need_ul(value, "a reward distribution")
    return {
        key: [
            {"amount_ul": o["amount"], "probability": o["probability"]} for o in options
        ]
        for key, options in value["by_position"].items()
    }


NOISE_FREQUENCY: Final = -1
"""The v2 reward sound frequency that meant the sound server's default sound."""


def _sound_kind(value: Any) -> dict[str, Any]:
    if value == NOISE_FREQUENCY:
        return {"kind": "noise"}
    return {"kind": "tone", "frequency_hz": value}


def _from_sound_kind(value: Any) -> Any:
    kind = value.get("kind")
    if kind == "noise":
        return NOISE_FREQUENCY
    if kind == "tone":
        return value["frequency_hz"]
    raise FlatViewError(f"reward sound kind {kind!r} has no v2 frequency")


CONVERSIONS: Final[dict[str, tuple[Converter, Converter]]] = {
    "ms_to_s": (ms_to_s, _s_to_ms),
    "min_to_s": (lambda v: to_seconds(v, "min"), _s_to_min),
    "percent_to_fraction": (_percent_to_fraction, _fraction_to_percent),
    "amount_ul": (_amount_ul, _from_amount_ul),
    "amounts_ul": (_amounts_ul, _from_amounts_ul),
    "distribution_ul": (_distribution_ul, _from_distribution_ul),
    "sound_kind": (_sound_kind, _from_sound_kind),
}
"""Conversion name to ``(v2 to v3, v3 to v2)``; each pair is an exact inverse."""


@dataclass(frozen=True)
class Rename:
    """One v2 key with a new home, name or unit.

    Attributes:
        v2: the key in the v2 flat settings, dotted for nested keys.
        to: its v3 path: ``settings.<shared key>...``, ``settings.tasks.<task>...``
            or ``procedures.<procedure>.settings...``.
        convert: the name of the conversion in :data:`CONVERSIONS`, if the value
            changes. A conversion that returns a mapping is merged into the target,
            so two keys can fill one block (the sound kind beside its amplitude).
    """

    v2: str
    to: str
    convert: str | None = None

    def __post_init__(self) -> None:
        if self.convert is not None and self.convert not in CONVERSIONS:
            raise ValueError(f"unknown conversion {self.convert!r}")


COMMON_RENAMES: Final[tuple[Rename, ...]] = (
    Rename("barcode_bit_duration_ms", "settings.barcode.bit_duration_s", "ms_to_s"),
    Rename("barcode_init_duration_ms", "settings.barcode.init_duration_s", "ms_to_s"),
    Rename("barcode_bits", "settings.barcode.bits"),
    Rename("barcode_tolerance", "settings.barcode.tolerance"),
    Rename("record_video", "settings.cameras.record.video"),
    Rename("record_cameras", "settings.cameras.record.cameras"),
)
"""Renames every task shares: the flat barcode keys and the camera switches."""

COMMON_BOUND: Final[frozenset[str]] = frozenset(
    {
        "required_devices",  # the task's ``requires``
        "reward_type",  # the substance of the box's reward ports
        "HARDWARE_BNC_TRIAL_START",  # the box's ``sync_out`` BNC channel
    }
)
"""v2 keys every task leaves to bind (or to the task's metadata)."""


def _split(path: str) -> list[str]:
    return path.split(".") if path else []


def _get(tree: Mapping[str, Any], keys: list[str]) -> tuple[bool, Any]:
    node: Any = tree
    for key in keys:
        if not isinstance(node, Mapping):
            return False, None
        found = _lookup(node, key)
        if found is None:
            return False, None
        node = node[found]
    return True, node


def _lookup(node: Mapping[Any, Any], key: str) -> Any:
    """The key of ``node`` that is ``key`` or reads as it (``4`` for ``"4"``)."""
    if key in node:
        return key
    for k in node:
        if str(k) == key:
            return k
    return None


def _pop(tree: dict[str, Any], keys: list[str]) -> tuple[bool, Any]:
    """Remove the value at ``keys``; remove parents the removal left empty."""
    trail: list[tuple[dict[Any, Any], Any]] = []
    node: Any = tree
    for key in keys:
        if not isinstance(node, dict):
            return False, None
        found = _lookup(node, key)
        if found is None:
            return False, None
        trail.append((node, found))
        node = node[found]
    parent, key = trail.pop()
    value = parent.pop(key)
    while trail and not parent:
        parent, key = trail.pop()
        del parent[key]
    return True, value


def _put(tree: dict[str, Any], keys: list[str], value: Any) -> None:
    node = tree
    for key in keys[:-1]:
        node = node.setdefault(key, {})
        if not isinstance(node, dict):
            raise FlatViewError(f"{'.'.join(keys)}: {key} is not a mapping")
    last = keys[-1]
    if isinstance(value, dict) and isinstance(node.get(last), dict):
        node[last].update(value)
    else:
        node[last] = value


def _merge(dst: dict[str, Any], src: Mapping[str, Any]) -> None:
    for key, value in src.items():
        if isinstance(value, Mapping) and isinstance(dst.get(key), dict):
            _merge(dst[key], value)
        else:
            dst[key] = copy.deepcopy(value)


@dataclass(frozen=True)
class FlatView:
    """A task's v2 keys, read from and written to its v3 settings.

    Attributes:
        block: the v3 path of the task's own block, ``settings.tasks.<task>`` or
            ``procedures.<procedure>.settings``. Keys not renamed stay there with
            their v2 name and value.
        renames: the keys that move or convert; the common ones first. A task's
            own entry replaces a common one with the same v2 key or the same v3
            path, so every v3 value reads back as exactly one v2 key.
        bound: v2 keys that are not settings in v3 (derived at bind, task
            metadata, or dropped). ``from_flat`` leaves them out; ``to_flat``
            does not produce them.
    """

    block: str
    renames: tuple[Rename, ...] = ()
    bound: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        roots = ("settings.tasks.", "procedures.")
        if not self.block.startswith(roots):
            raise ValueError(f"block must start with one of {roots}: {self.block!r}")
        kept: list[Rename] = []
        for (
            rename
        ) in self.renames:  # a later entry replaces one with the same key or path
            kept = [r for r in kept if rename.v2 != r.v2 and rename.to != r.to]
            kept.append(rename)
        object.__setattr__(self, "renames", tuple(kept))
        object.__setattr__(self, "bound", frozenset(self.bound))

    @classmethod
    def for_task(
        cls,
        task: str,
        renames: Iterable[Rename] = (),
        bound: Iterable[str] = (),
    ) -> Self:
        """The view of a task's block, with the common renames and bound keys."""
        return cls(
            block=f"settings.tasks.{task}",
            renames=(*COMMON_RENAMES, *renames),
            bound=COMMON_BOUND | frozenset(bound),
        )

    @classmethod
    def for_procedure(
        cls,
        procedure: str,
        renames: Iterable[Rename] = (),
        bound: Iterable[str] = (),
    ) -> Self:
        """The view of a procedure's settings (no shared keys)."""
        return cls(
            block=f"procedures.{procedure}.settings",
            renames=tuple(renames),
            bound=frozenset({"required_devices"}) | frozenset(bound),
        )

    @property
    def root(self) -> str:
        """The v3 path the settings mapping given to the view starts at."""
        return "settings" if self.block.startswith("settings.") else self.block

    def _relative(self, path: str) -> list[str]:
        prefix = self.root + "."
        if path == self.root:
            return []
        if not path.startswith(prefix):
            raise ValueError(f"{path!r} is not under {self.root!r}")
        return _split(path[len(prefix) :])

    def legacy_keys(self) -> dict[str, str]:
        """v2 keys of the block that are wrong in a v3 block, to their v3 path.

        A key whose name stays and only its value converts (``probabilities``) is
        not listed: its v3 model checks the value instead.
        """
        block = self._relative(self.block)
        out = {}
        for rename in self.renames:
            if self._relative(rename.to) != [*block, *_split(rename.v2)]:
                out[rename.v2] = rename.to
        for key in self.bound:
            out[key] = "bound from the box, machine or task package, not a setting"
        return out

    def from_flat(self, flat: Mapping[str, Any]) -> dict[str, Any]:
        """Convert v2 flat settings to v3 settings (rooted at :attr:`root`).

        Renamed keys move and convert, bound keys are left out, every other key
        stays in the task's block unchanged. Works on partial settings (a mode).
        """
        remaining = copy.deepcopy(dict(flat))
        out: dict[str, Any] = {}
        for key in self.bound:
            _pop(remaining, _split(key))
        for rename in self.renames:
            found, value = _pop(remaining, _split(rename.v2))
            if not found:
                continue
            if rename.convert is not None:
                value = CONVERSIONS[rename.convert][0](value)
            _put(out, self._relative(rename.to), value)
        block = self._relative(self.block)
        if remaining or block:
            target = out
            for key in block:
                target = target.setdefault(key, {})
            _merge(target, remaining)
        return out

    def to_flat(self, settings: Mapping[str, Any]) -> dict[str, Any]:
        """Read v3 settings (rooted at :attr:`root`) as the task's v2 flat dict.

        Keys of the task's block keep their names; renamed keys are read from
        their v3 path and converted back. Bound keys are not produced.

        Raises:
            FlatViewError: a value has no v2 spelling.
        """
        block_keys = self._relative(self.block)
        found, block = _get(settings, block_keys)
        flat: dict[str, Any] = copy.deepcopy(dict(block)) if found and block else {}
        rest = copy.deepcopy(dict(settings))
        for rename in self.renames:
            path = self._relative(rename.to)
            inside = path[: len(block_keys)] == block_keys
            if inside:
                present, value = _pop(flat, path[len(block_keys) :])
            else:
                present, value = _get(rest, path)
            if not present:
                continue
            if rename.convert is not None:
                value = CONVERSIONS[rename.convert][1](value)
            _put(flat, _split(rename.v2), copy.deepcopy(value))
        return flat


_RETIRED: Final = ("_ms", "_pct", "_percent")


class FlatSettings(BaseModel):
    """Permissive model of a task block that has no typed model yet.

    Keeps every key, refuses the v2 spellings listed in ``legacy`` and top-level
    keys ending in ``_ms``, ``_pct`` or ``_percent`` (any case). ``_min`` is not
    refused on its own: in these blocks it often means a minimum
    (``VALVE_TIME_MIN``), not minutes.
    """

    model_config = ConfigDict(extra="allow", frozen=True)

    legacy: ClassVar[Mapping[str, str]] = {}

    @model_validator(mode="before")
    @classmethod
    def _refuse_v2_keys(cls, data: Any) -> Any:
        if not isinstance(data, Mapping):
            return data
        problems = []
        for key, to in cls.legacy.items():
            if _get(data, _split(key))[0]:
                problems.append(f"{key} (now {to})")
        for key in data:
            lowered = str(key).lower()
            if str(key) not in cls.legacy and lowered.endswith(_RETIRED):
                problems.append(f"{key} (retired unit suffix; use _s or a fraction)")
        if problems:
            raise ValueError("v2 keys in a v3 block: " + "; ".join(sorted(problems)))
        return data


def flat_settings_model(
    name: str,
    view: FlatView,
    fields: Mapping[str, Any] | None = None,
) -> type[FlatSettings]:
    """Build the permissive settings model of a task block.

    Args:
        name: class name of the model.
        view: the task's flat view; its legacy keys are refused.
        fields: typed fields for keys whose value changed unit or shape, as
            ``{name: (type, default)}``; every other key is kept as given.
    """
    model = create_model(
        name,
        __base__=FlatSettings,
        __doc__=f"Permissive v3 settings of {view.block}.",
        **dict(fields or {}),
    )
    model.legacy = view.legacy_keys()
    return model
