"""GPU/MPS batcher for Torch inference (Phase 6 stretch goal).

Provides a simple batching utility that groups segments by a configurable
batch size and runs inference in chunks, with automatic device selection
(MPS on Apple Silicon, CUDA on NVIDIA, CPU fallback).

Usage in a stage::

    from engine.batcher import batch_inference

    async def run(payload):
        def _infer(batch: list[Segment]) -> list[Segment]:
            # Your torch model call here
            ...
        segs = await batch_inference(list(payload.segments), _infer, batch_size=8)
        return payload.evolve(segments=tuple(segs))

This is a *stretch goal* utility — the default stages don't use it yet
because they shell out to pyvt subprocesses. It's ready for when stages
are refactored to do in-process Torch inference.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

log = logging.getLogger(__name__)


def select_device() -> str:
    """Select the best available Torch device.

    Returns ``"mps"`` on Apple Silicon, ``"cuda"`` on NVIDIA, ``"cpu`` otherwise.
    Heavy import is deferred so this is safe to call from import-safe modules.
    """
    try:
        import torch
    except ImportError:
        return "cpu"
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


async def batch_inference[T](
    items: list[T],
    infer_fn: Callable[[list[T]], list[T]],
    *,
    batch_size: int = 8,
) -> list[T]:
    """Run ``infer_fn`` on ``items`` in batches of ``batch_size``.

    The inference function is called synchronously (Torch is not async);
    we offload each batch to a thread via ``to_thread`` so the event loop
    stays responsive for progress reporting and backpressure.

    Parameters
    ----------
    items:
        The full list of items to process (e.g. segments).
    infer_fn:
        A sync function that takes a batch (list[T]) and returns a list[T]
        of the same length (processed items).
    batch_size:
        Number of items per inference batch. Tune empirically based on
        available GPU memory.
    """
    if not items:
        return []
    results: list[T] = []
    for i in range(0, len(items), batch_size):
        batch = items[i : i + batch_size]
        log.info(
            "batch_inference: batch %d/%d (%d items)",
            i // batch_size + 1,
            (len(items) - 1) // batch_size + 1,
            len(batch),
        )
        # Offload sync inference to a thread so the async event loop stays free.
        processed = await asyncio.to_thread(infer_fn, batch)
        results.extend(processed)
    return results
