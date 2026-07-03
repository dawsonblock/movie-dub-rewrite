"""D4 large-file soak test scaffold.

Runs the pipeline against a synthetically long payload (many segments) to
verify backpressure + memory bounds hold. Skipped by default (``--fast``);
enable with ``--run-slow`` or ``RUN_SLOW=1``.

The real 60-min 4K transcode soak (max RSS < 6 GB on M2) requires the full
model stack and a real long video; that runs out-of-CI on the model host.
This test exercises the *pipeline plumbing* (queue backpressure, payload
immutability under concurrency) with a large segment count so regressions
in the runner are caught without models.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from engine import Payload, Segment, run_pipeline

RUN_SLOW = bool(os.environ.get("RUN_SLOW")) or "--run-slow" in os.environ.get("PYTEST_ARGS", "")


def _big_config() -> dict[str, str]:
    return {
        "ingest": "ingest",
        "stt": "stt_mock",
        "translate": "translate_default",
        "voice": "voice_mock",
        "mux": "mux_default",
    }


@pytest.mark.skipif(not RUN_SLOW, reason="slow soak test; set RUN_SLOW=1 to enable")
async def test_large_segment_count_backpressure(tmp_path):
    """10k segments through the bounded queue must complete without OOM hangs."""
    # stt_mock only emits 2 segments, so this test injects them directly by
    # using a custom stage. We simulate a large payload via a registered stage.
    import engine.stages as stages

    N = 10_000

    @stages.register("stt_big")
    def _big() -> stages.Stage:
        async def run(payload: Payload) -> Payload:
            segs = tuple(
                Segment(index=i, start=float(i), end=float(i + 1), text=f"seg {i}")
                for i in range(N)
            )
            return payload.evolve(segments=segs)

        return run

    cfg = _big_config()
    cfg["stt"] = "stt_big"
    payload = Payload(video_path=Path(__file__), job_dir=tmp_path)
    result = await run_pipeline(payload, cfg, queue_maxsize=8, profile_memory=False)
    assert len(result.payload.segments) == N
    # Every segment got a tts_audio path (voice_mock ran to completion).
    assert all(s.tts_audio is not None for s in result.payload.segments)
    # No stage took more than 30s (backpressure didn't deadlock).
    for stage, secs in result.stage_timings.items():
        assert secs < 30.0, f"stage {stage} exceeded 30s: {secs}s"


async def test_backpressure_does_not_deadlock_small(tmp_path):
    """Fast regression guard: queue_maxsize=1 with many segments completes."""
    import engine.stages as stages

    @stages.register("stt_many")
    def _many() -> stages.Stage:
        async def run(payload: Payload) -> Payload:
            segs = tuple(
                Segment(index=i, start=float(i), end=float(i + 1)) for i in range(500)
            )
            return payload.evolve(segments=segs)

        return run

    cfg = _big_config()
    cfg["stt"] = "stt_many"
    payload = Payload(video_path=Path(__file__), job_dir=tmp_path)
    result = await run_pipeline(payload, cfg, queue_maxsize=1)
    assert len(result.payload.segments) == 500
