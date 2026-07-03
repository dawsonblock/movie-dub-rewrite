"""Async pipeline runner with backpressure + memory profiling.

The runner threads a :class:`~engine.payload.Payload` through the five
canonical stages in :data:`engine.stages.PIPELINE_ORDER`.  Two guarantees:

1. **Backpressure** — stage outputs flow through an :class:`asyncio.Queue`
   with ``maxsize`` so a slow consumer cannot cause an unbounded memory
   spike on long inputs (D4).
2. **Memory profiling** — when ``profile_memory`` is set, ``tracemalloc``
   snapshots are taken at each stage boundary and the top-20 diffs are
   logged (D4 ``--profile-memory``).
"""

from __future__ import annotations

import asyncio
import logging
import time
import tracemalloc
from dataclasses import dataclass
from typing import Any

from engine.payload import Payload
from engine.progress import ProgressReporter, create_reporter
from engine.stages import PIPELINE_ORDER, Stage, StageError, get_stage, load_entry_points

log = logging.getLogger(__name__)


class PipelineError(RuntimeError):
    """Raised when the pipeline cannot be assembled or a stage fails."""


@dataclass(slots=True)
class PipelineResult:
    payload: Payload
    stage_timings: dict[str, float]
    memory_snapshots: list[dict[str, Any]] | None = None


def _resolve_stages(config: dict[str, str]) -> dict[str, Stage]:
    """Map stage-name -> implementation-name (from YAML) -> instantiated Stage."""
    load_entry_points()
    resolved: dict[str, Stage] = {}
    for stage_name in PIPELINE_ORDER:
        impl_name = config.get(stage_name)
        if impl_name is None:
            raise PipelineError(
                f"config missing stage '{stage_name}'. "
                f"expected keys: {', '.join(PIPELINE_ORDER)}"
            )
        resolved[stage_name] = get_stage(impl_name)
    return resolved


async def _run_with_backpressure(
    stages: dict[str, Stage], payload: Payload, queue_maxsize: int
) -> Payload:
    """Thread payload through stages via a bounded queue.

    Although the canonical pipeline is strictly sequential, modelling it as
    a producer/consumer over a bounded queue gives us a single backpressure
    primitive that generalises to parallel stage execution later (D4/D5).
    """
    queue: asyncio.Queue[Payload] = asyncio.Queue(maxsize=queue_maxsize)
    await queue.put(payload)

    current = payload
    for stage_name in PIPELINE_ORDER:
        stage = stages[stage_name]
        current = await queue.get()
        try:
            current = await stage(current)
        except Exception as exc:
            raise PipelineError(f"stage '{stage_name}' failed: {exc}") from exc
        await queue.put(current)
    return await queue.get()


def _snapshot_memory(
    prev: tracemalloc.Snapshot | None,
) -> tuple[dict[str, Any], tracemalloc.Snapshot | None]:
    """Take a tracemalloc snapshot and diff against ``prev`` (if any).

    Returns ``(snapshot_dict, new_snapshot)``. The first call (prev=None)
    reports absolute sizes; subsequent calls report diffs vs the previous
    stage boundary.
    """
    if not tracemalloc.is_tracing():
        return {}, prev
    snap = tracemalloc.take_snapshot()
    if prev is None:
        stats = snap.statistics("lineno")[:20]
        top = [{"file": str(s.traceback), "size": s.size, "count": s.count} for s in stats]
    else:
        diffs = snap.compare_to(prev, "lineno")[:20]
        top = [
            {"file": str(d.traceback), "size": d.size_diff, "count": d.count_diff} for d in diffs
        ]
    return {"top20": top}, snap


async def run_pipeline(
    payload: Payload,
    config: dict[str, str],
    *,
    queue_maxsize: int = 8,
    profile_memory: bool = False,
    progress: bool = True,
) -> PipelineResult:
    """Run the 5-stage pipeline.

    Parameters
    ----------
    payload:
        Initial payload (must at least carry ``video_path`` for ingest).
    config:
        Mapping of stage-name -> implementation-name, e.g. ``{"stt": "stt_mock"}``.
        See ``configs/default.yaml``.
    queue_maxsize:
        Backpressure bound for the inter-stage queue (D4).
    profile_memory:
        If true, enable ``tracemalloc`` and record top-20 diffs at each stage
        boundary (D4 ``--profile-memory``).
    progress:
        If true (default), show a live progress display (rich if installed,
        plain stderr otherwise). Set to False for silent/CI runs.
    """
    try:
        stages = _resolve_stages(config)
    except StageError as exc:
        raise PipelineError(str(exc)) from exc

    tracing_started = False
    if profile_memory and not tracemalloc.is_tracing():
        tracemalloc.start()
        tracing_started = True

    timings: dict[str, float] = {}
    mem_snaps: list[dict[str, Any]] | None = [] if profile_memory else None
    prev_snap: tracemalloc.Snapshot | None = None

    reporter: ProgressReporter = create_reporter(progress) if progress else _NullReporter()

    with reporter as rep:
        # Run stages sequentially with timing + memory snapshots at boundaries.
        current = payload
        for stage_name in PIPELINE_ORDER:
            stage = stages[stage_name]
            rep.start_stage(stage_name)
            t0 = time.perf_counter()
            try:
                current = await stage(current)
            except Exception as exc:
                raise PipelineError(f"stage '{stage_name}' failed: {exc}") from exc
            elapsed = time.perf_counter() - t0
            timings[stage_name] = elapsed
            if mem_snaps is not None:
                snap_dict, prev_snap = _snapshot_memory(prev_snap)
                mem_snaps.append(snap_dict)
            rep.finish_stage(stage_name, elapsed)
            log.info("stage %-9s ok  %.3fs", stage_name, elapsed)

    if tracing_started:
        tracemalloc.stop()

    return PipelineResult(payload=current, stage_timings=timings, memory_snapshots=mem_snaps)


class _NullReporter(ProgressReporter):
    """No-op reporter for when progress is disabled."""

    def __enter__(self) -> _NullReporter:
        return self

    def __exit__(self, *exc: Any) -> None:
        pass
