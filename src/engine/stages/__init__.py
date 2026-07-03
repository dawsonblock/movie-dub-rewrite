"""Stage protocol + registry.

A *stage* is an async callable ``(Payload) -> Payload``.  The five canonical
stages are: ``ingest``, ``stt``, ``translate``, ``voice``, ``mux``.

Stages are resolved by name from two sources, in priority order:

1. Entry points declared under the ``engine.stages`` group in ``pyproject.toml``.
2. The built-in defaults registered in :data:`BUILTIN_STAGES`.

A YAML config file (see ``configs/default.yaml``) selects which implementation
of each stage name runs, e.g.::

    stt: whisper_cpu
    voice: qwen3_local

The selected implementation name is resolved through the same registry.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Protocol, runtime_checkable

from engine.payload import Payload

log = logging.getLogger(__name__)

#: A stage is an async callable that transforms a payload.
Stage = Callable[[Payload], Awaitable[Payload]]


@runtime_checkable
class StageFunc(Protocol):
    def __call__(self, payload: Payload) -> Awaitable[Payload]: ...


class StageError(RuntimeError):
    """Raised when a stage cannot be resolved or fails fatally."""


# Registry: stage_impl_name -> async factory() -> Stage
_REGISTRY: dict[str, Callable[[], Stage]] = {}


def register(name: str) -> Callable[[Callable[[], Stage]], Callable[[], Stage]]:
    """Decorator: register a stage implementation under ``name``."""

    def deco(factory: Callable[[], Stage]) -> Callable[[], Stage]:
        if name in _REGISTRY:
            log.debug("stage '%s' re-registered", name)
        _REGISTRY[name] = factory
        return factory

    return deco


def get_stage(name: str) -> Stage:
    """Instantiate and return the stage registered under ``name``."""
    try:
        factory = _REGISTRY[name]
    except KeyError as exc:
        available = ", ".join(sorted(_REGISTRY)) or "(none)"
        raise StageError(f"unknown stage implementation '{name}'. available: {available}") from exc
    return factory()


def available_stages() -> list[str]:
    return sorted(_REGISTRY)


# Canonical pipeline order. YAML config may swap the *implementation* behind
# each name but not the order itself.
PIPELINE_ORDER: tuple[str, ...] = ("ingest", "stt", "translate", "voice", "mux")


def load_entry_points() -> None:
    """Load stages declared via the ``engine.stages`` entry-point group.

    Safe to call when no entry points are installed (e.g. running from source
    without ``pip install``).  Entry-point stages override built-ins of the
    same name.
    """
    try:
        from importlib.metadata import entry_points
    except ModuleNotFoundError:  # pragma: no cover - py<3.8 only
        return
    try:
        eps = entry_points(group="engine.stages")
    except TypeError:  # older importlib.metadata API
        eps = entry_points().get("engine.stages", [])  # type: ignore[attr-defined]
    for ep in eps:
        try:
            factory = ep.load()
            _REGISTRY[ep.name] = factory
            log.debug("loaded entry-point stage '%s'", ep.name)
        except Exception as exc:
            log.warning("failed to load stage '%s': %s", ep.name, exc)


# Re-export so ``from engine.stages import ingest`` triggers registration.
from . import _builtin  # noqa: E402,F401  (side-effect: registers built-ins)
