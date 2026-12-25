"""What a task package registers per task, and how the registrations are loaded.

A task package registers one :class:`TaskModel` per task in the ``msw.task_models``
entry-point group, named by the task::

    [project.entry-points."msw.task_models"]
    my_task = "my_package.tasks.my_task.model:TASK_MODEL"

The record carries the task's settings model and points at its level-0 file, the
task's defaults in the v3 document shape: the lowest settings level, below the
machine. The module an entry point names imports only pydantic, msw-io and this
contract, never the task code, so a host without the task's hardware stack (a
resolving server) can validate the task's settings.

Level-0 file of a task (``task.v3.yaml`` next to the task's code)::

    schema_version: 3
    tasks:
      <task>:
        version: 3            # the task logic version every run records
        requires: [bpod, box] # roles the setup must fill
        settings: {...}       # shared keys plain, the task's own under tasks.<task>
        modes: {<name>: {...}}

A maintenance or calibration task is a procedure: its file holds
``procedures.<procedure>`` with ``version``, ``requires``, ``settings`` and ``presets``
(the procedure's settings directly, no shared keys).

Discovery (:func:`discover_task_models`) loads every entry point on its own: one
that fails to import, loads something else, registers a name twice or ships a level-0
file that does not validate is reported and left out, and the other tasks load. A
task name registered by two distributions is a conflict naming both; neither is used.
Every loaded model carries the name and version of the distribution that registered
it, so a run can record where its task model came from.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from functools import cached_property
from importlib.metadata import entry_points
from importlib.resources import files
from typing import Any, Final, Literal, NamedTuple

from murineshiftwork.config import ConfigDocument, defaults_sha256, load_yaml
from murineshiftwork.config.merge import deep_merge
from murineshiftwork.config.models import Role, Settings
from murineshiftwork.session_model import Trial
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    TypeAdapter,
    ValidationError,
)

from murineshiftwork.task_models.flat import FlatView, Rename, flat_settings_model
from murineshiftwork.task_models.shared import SharedSettings

ENTRY_POINT_GROUP: Final = "msw.task_models"
"""Entry-point group under which task packages register their task models."""

LEVEL0_FILE: Final = "task.v3.yaml"
"""Name of a task's level-0 file, next to its code."""


_SETTINGS: Final = TypeAdapter(Settings)


class TaskModelError(ValueError):
    """A task's registration cannot be used; the message names the task."""


class _Procedure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: PositiveInt | None = None
    requires: list[Role] = Field(default_factory=list)
    settings: dict[str, Any] = Field(default_factory=dict)
    presets: dict[str, dict[str, Any]] = Field(default_factory=dict)


class _ProcedureDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[3]
    procedures: dict[str, _Procedure]


class Validated(NamedTuple):
    """A run's settings for one task, validated: the shared blocks and the task's own."""

    shared: BaseModel
    task: BaseModel


def _merged(base: Mapping[str, Any], top: Mapping[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(dict(base))
    deep_merge(out, top, {}, "", inherit="keep")
    return out


@dataclass(frozen=True)
class TaskModel:
    """One task's registration: settings model, level-0 defaults, metadata.

    Attributes:
        name: the task name (the entry-point name, the ``msw run -t`` name).
        package: the importable package that holds the level-0 file.
        settings_model: validates the task's own block (``settings.tasks.<name>``,
            or a procedure's settings).
        shared_model: validates the shared blocks the task reads.
        flat_view: how the v3 settings read back as the v2 keys the task code
            reads; ``None`` for a task whose code reads its typed model.
        session_type: the acquisition type its sessions record (default: name).
        procedure: the procedure name, for a maintenance or calibration task.
        trial_model: the model of its trial rows.
        level0_file: the level-0 file name inside ``package``.
        distribution, distribution_version: the installed distribution that
            registers the task; filled in by discovery, ``None`` before.
    """

    name: str
    package: str
    settings_model: type[BaseModel]
    shared_model: type[BaseModel] = SharedSettings
    flat_view: FlatView | None = None
    session_type: str | None = None
    procedure: str | None = None
    trial_model: type[Trial] = Trial
    level0_file: str = LEVEL0_FILE
    distribution: str | None = None
    distribution_version: str | None = None

    @classmethod
    def flat_task(
        cls,
        name: str,
        package: str,
        *,
        renames: Iterable[Rename] = (),
        bound: Iterable[str] = (),
        fields: Mapping[str, Any] | None = None,
        session_type: str | None = None,
    ) -> TaskModel:
        """Register a task without a typed model: a permissive model and a flat view.

        Args:
            name: the task name.
            package: the package holding the level-0 file.
            renames: the task's own renames (the common ones are added).
            bound: the task's own v2 keys left to bind (the common ones are added).
            fields: typed fields for renamed keys, as ``{name: (type, default)}``.
            session_type: the acquisition type, when it differs from ``name``.
        """
        view = FlatView.for_task(name, renames, bound)
        model = flat_settings_model(_class_name(name), view, fields)
        return cls(
            name=name,
            package=package,
            settings_model=model,
            flat_view=view,
            session_type=session_type,
        )

    @classmethod
    def flat_procedure(
        cls,
        name: str,
        package: str,
        procedure: str,
        *,
        renames: Iterable[Rename] = (),
        bound: Iterable[str] = (),
        fields: Mapping[str, Any] | None = None,
        session_type: str | None = None,
    ) -> TaskModel:
        """Register a maintenance or calibration task as a procedure, flat."""
        view = FlatView.for_procedure(procedure, renames, bound)
        model = flat_settings_model(_class_name(procedure), view, fields)
        return cls(
            name=name,
            package=package,
            settings_model=model,
            flat_view=view,
            session_type=session_type,
            procedure=procedure,
        )

    @property
    def kind(self) -> Literal["task", "procedure"]:
        """``procedure`` for a maintenance or calibration task, else ``task``."""
        return "procedure" if self.procedure else "task"

    @cached_property
    def _level0(self) -> dict[str, Any]:
        label = f"{self.package}/{self.level0_file}"
        try:
            text = (files(self.package) / self.level0_file).read_text(encoding="utf-8")
        except (FileNotFoundError, ModuleNotFoundError) as exc:
            raise TaskModelError(
                f"task {self.name!r}: no level-0 file {label}"
            ) from exc
        try:
            data = load_yaml(text, label)
            if self.procedure:
                doc = _ProcedureDocument.model_validate(data)
                section, key = doc.procedures, self.procedure
            else:
                tasks = ConfigDocument.model_validate(data).tasks
                section, key = tasks, self.name
        except (ValueError, ValidationError) as exc:
            raise TaskModelError(f"task {self.name!r}: {label}: {exc}") from exc
        if set(section) != {key}:
            raise TaskModelError(
                f"task {self.name!r}: {label} must define exactly "
                f"{'procedures' if self.procedure else 'tasks'}.{key}, "
                f"found {sorted(section)}"
            )
        entry = section[key].model_dump(mode="json")
        return {"entry": entry, "document": data}

    def level0(self) -> dict[str, Any]:
        """Return the level-0 file as read (a copy).

        Raises:
            TaskModelError: the file is missing, not strict YAML, or not the shape
                above.
        """
        return copy.deepcopy(self._level0["document"])

    def _entry(self) -> dict[str, Any]:
        return self._level0["entry"]

    @property
    def version(self) -> int | None:
        """The task logic version from the level-0 file."""
        return self._entry()["version"]

    @property
    def requires(self) -> list[str]:
        """The roles the setup must fill."""
        return list(self._entry()["requires"])

    def defaults(self) -> dict[str, Any]:
        """Return the level-0 settings: the package defaults a resolver merges first."""
        return copy.deepcopy(self._entry()["settings"])

    def modes(self) -> dict[str, dict[str, Any]]:
        """Return the package's named modes (a procedure's presets)."""
        entry = self._entry()
        return copy.deepcopy(entry["presets" if self.procedure else "modes"])

    def defaults_sha256(self) -> str:
        """Return the hash of the level-0 settings, as a resolved run records it."""
        return defaults_sha256(self.defaults())

    def task_block(self, settings: Mapping[str, Any]) -> dict[str, Any]:
        """Return the task's own block of a run's settings."""
        if self.procedure:
            return dict(settings)
        return dict(((settings.get("tasks") or {}).get(self.name)) or {})

    def validate_settings(self, settings: Mapping[str, Any]) -> Validated:
        """Validate a run's settings for this task: shared blocks and the task block.

        Raises:
            TaskModelError: the settings do not validate; the message names the task.
        """
        try:
            # a procedure's settings are its own keys, not the settings envelope
            if not self.procedure:
                _SETTINGS.validate_python(dict(settings))
            shared = {} if self.procedure else _without_tasks(settings)
            return Validated(
                shared=self.shared_model.model_validate(shared),
                task=self.settings_model.model_validate(self.task_block(settings)),
            )
        except (ValueError, ValidationError) as exc:
            raise TaskModelError(f"task {self.name!r}: {exc}") from exc

    def validate_level0(self) -> dict[str, Validated]:
        """Validate the defaults and every mode merged onto them.

        Returns ``{"defaults": ..., "<mode>": ...}``.

        Raises:
            TaskModelError: the defaults or a mode do not validate.
        """
        defaults = self.defaults()
        out = {"defaults": self.validate_settings(defaults)}
        for name, mode in self.modes().items():
            try:
                out[name] = self.validate_settings(_merged(defaults, mode))
            except TaskModelError as exc:
                raise TaskModelError(f"mode {name!r}: {exc}") from exc
        return out

    def to_flat(self, settings: Mapping[str, Any]) -> dict[str, Any]:
        """Return a run's settings as the v2 flat dict the task code reads.

        Bound keys (wiring, ports, devices) are not included: bind adds them.

        Raises:
            TaskModelError: the task has no flat view.
        """
        if self.flat_view is None:
            raise TaskModelError(f"task {self.name!r} has no flat view")
        return self.flat_view.to_flat(settings)


def _class_name(name: str) -> str:
    return "".join(part.title() for part in name.split("_") if part) + "Settings"


def _without_tasks(settings: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in settings.items() if k != "tasks"}


@dataclass(frozen=True)
class TaskModelProblem:
    """A registration that cannot be used.

    Attributes:
        name: the entry-point name (the task).
        entry_point: the entry point's value (``module:attr``); for a conflict,
            every value, comma-separated.
        message: why it is left out.
        distributions: the distributions that register the name (two or more
            for a conflict).
    """

    name: str
    entry_point: str
    message: str
    distributions: tuple[str, ...] = ()

    @property
    def conflict(self) -> bool:
        """Whether more than one distribution registers this task name."""
        return len(self.distributions) > 1


def _dist_of(ep: Any) -> tuple[str, str | None]:
    dist = getattr(ep, "dist", None)
    if dist is None:
        return "unknown distribution", None
    return dist.name, dist.version


def _label(ep: Any) -> str:
    name, version = _dist_of(ep)
    return f"{name} {version}" if version else name


def _check(ep: Any) -> TaskModel:
    obj = ep.load()
    if not isinstance(obj, TaskModel):
        raise TypeError(f"loads {type(obj).__name__}, not a TaskModel")
    if obj.name != ep.name:
        raise ValueError(f"registered as {ep.name!r} but the model is for {obj.name!r}")
    obj.validate_level0()
    distribution, version = _dist_of(ep)
    return replace(obj, distribution=distribution, distribution_version=version)


def _conflict_message(name: str, eps: list[Any]) -> str:
    owners = " and ".join(f"{_label(ep)} ({ep.value})" for ep in eps)
    return f"task {name!r} is registered by more than one package: {owners}"


def _grouped(eps: Iterable[Any]) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = {}
    for ep in eps:
        out.setdefault(ep.name, []).append(ep)
    return out


def discover_task_models() -> tuple[dict[str, TaskModel], list[TaskModelProblem]]:
    """Load every installed task model, keyed by task name.

    Returns ``(models, problems)``. A task name registered more than once is a
    conflict: none of its registrations is used, and the problem names every
    distribution that registers it (nothing is dropped or overwritten silently).
    An entry point that fails to import, does not load a :class:`TaskModel` for its
    own name, or whose level-0 file is missing or does not validate is listed in
    ``problems`` and left out. Never raises because of a task package. Each model
    returned carries the distribution name and version that registered it.
    """
    models: dict[str, TaskModel] = {}
    problems: list[TaskModelProblem] = []
    for name, eps in sorted(_grouped(entry_points(group=ENTRY_POINT_GROUP)).items()):
        dists = tuple(_label(ep) for ep in eps)
        if len(eps) > 1:
            problems.append(
                TaskModelProblem(
                    name,
                    ", ".join(ep.value for ep in eps),
                    _conflict_message(name, eps),
                    dists,
                )
            )
            continue
        try:
            models[name] = _check(eps[0])
        except Exception as exc:
            problems.append(
                TaskModelProblem(
                    name, eps[0].value, f"{type(exc).__name__}: {exc}", dists
                )
            )
    return models, problems


def load_task_model(name: str) -> TaskModel:
    """Load one task's model, with the distribution that registers it.

    Raises:
        TaskModelError: no package registers the task, more than one does (the
            message names each), or its registration cannot be used.
    """
    eps = [ep for ep in entry_points(group=ENTRY_POINT_GROUP) if ep.name == name]
    if not eps:
        raise TaskModelError(
            f"task {name!r}: no installed package registers a settings model "
            f"(entry-point group {ENTRY_POINT_GROUP})"
        )
    if len(eps) > 1:
        raise TaskModelError(_conflict_message(name, eps))
    try:
        return _check(eps[0])
    except TaskModelError:
        raise
    except Exception as exc:
        raise TaskModelError(
            f"task {name!r}: cannot load {eps[0].value} from {_label(eps[0])}: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
