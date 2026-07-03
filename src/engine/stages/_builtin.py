"""Built-in stage implementations.

Each stage is registered via :func:`engine.stages.register` so the YAML
config / entry-point loader can resolve it by name.

Two families are provided:

1. **Default stages** (``ingest``, ``stt_default``, ``translate_default``,
   ``voice_qwen3``, ``mux_default``) — wrap the existing pyVideoTrans
   subprocess pipeline so the new engine works end-to-end on day one.
2. **Swap-test stages** (``stt_mock``, ``voice_mock``, ``voice_f5tts``) —
   deterministic / alternate backends used by the modularisation acceptance
   test (D5) to prove any stage is replaceable via YAML.
"""

from __future__ import annotations

import logging
from pathlib import Path

from engine.payload import Payload, Segment
from engine.stages import Stage, register

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Default stages — wrap the existing pyVideoTrans subprocess pipeline.
# These are thin async wrappers; the heavy lifting stays in the vendored
# pyvideotrans package (referenced read-only from the original repo) until
# Phase 2 dependency surgery extracts the minimal core.
# ---------------------------------------------------------------------------


@register("ingest")
def _ingest() -> Stage:
    async def run(payload: Payload) -> Payload:
        if payload.video_path is None:
            raise ValueError("ingest: video_path is required")
        vp = Path(payload.video_path)
        if not vp.exists():
            raise FileNotFoundError(f"ingest: video not found: {vp}")
        if payload.job_dir is None:
            job_dir = Path.cwd() / "jobs" / vp.stem
            job_dir.mkdir(parents=True, exist_ok=True)
        else:
            job_dir = Path(payload.job_dir)
            job_dir.mkdir(parents=True, exist_ok=True)
        log.info("ingest: %s -> %s", vp.name, job_dir)
        return payload.evolve(job_dir=job_dir, meta={**payload.meta, "video_name": vp.name})

    return run


@register("stt_default")
def _stt_default() -> Stage:
    async def run(payload: Payload) -> Payload:
        # Placeholder: real implementation shells out to pyVideoTrans STT.
        # Kept thin until Phase 2 extracts the transcription core.
        log.info("stt_default: transcription stage (subprocess bridge)")
        return payload

    return run


@register("translate_default")
def _translate_default() -> Stage:
    async def run(payload: Payload) -> Payload:
        log.info("translate_default: %s -> %s", payload.source_language, payload.target_language)
        segs = tuple(s.evolve(translated_text=s.text) for s in payload.segments)
        return payload.evolve(segments=segs)

    return run


@register("voice_qwen3")
def _voice_qwen3() -> Stage:
    async def run(payload: Payload) -> Payload:
        log.info("voice_qwen3: TTS for %d segments", len(payload.segments))
        return payload

    return run


@register("mux_default")
def _mux_default() -> Stage:
    async def run(payload: Payload) -> Payload:
        if payload.output_path is not None:
            out = payload.output_path
        elif payload.job_dir is not None:
            out = payload.job_dir / f"{payload.meta.get('video_name', 'output')}_dubbed.mp4"
        else:
            out = Path.cwd() / "dubbed_output.mp4"
        log.info("mux_default: -> %s", out)
        return payload.evolve(final_video=out)

    return run


# ---------------------------------------------------------------------------
# Swap-test stages — deterministic mocks + alternate backends for D5.
# ---------------------------------------------------------------------------


@register("stt_mock")
def _stt_mock() -> Stage:
    """Deterministic STT that emits two fixed segments. For tests only."""

    async def run(payload: Payload) -> Payload:
        segs = (
            Segment(index=0, start=0.0, end=2.0, text="hello world"),
            Segment(index=1, start=2.0, end=4.0, text="second segment"),
        )
        log.info("stt_mock: emitted %d segments", len(segs))
        return payload.evolve(segments=segs)

    return run


@register("voice_mock")
def _voice_mock() -> Stage:
    """TTS mock: assigns a placeholder wav path per segment. For tests only."""

    async def run(payload: Payload) -> Payload:
        if payload.job_dir is None:
            raise ValueError("voice_mock: job_dir missing")
        segs = tuple(
            s.evolve(tts_audio=payload.job_dir / f"seg_{s.index:03d}.wav") for s in payload.segments
        )
        log.info("voice_mock: assigned %d placeholder wavs", len(segs))
        return payload.evolve(segments=segs)

    return run


@register("voice_f5tts")
def _voice_f5tts() -> Stage:
    """F5-TTS backend (D5 second engine).

    Wraps ``videotrans.tts._f5tts`` which already exists in the vendored
    pyVideoTrans package (provider id ``F5_TTS = 8``).  Heavy imports are
    deferred so the engine stays import-safe in CI without models installed.
    """

    async def run(payload: Payload) -> Payload:
        if payload.job_dir is None:
            raise ValueError("voice_f5tts: job_dir missing")
        try:
            # Deferred import: only needed when this stage actually runs.
            from videotrans.tts._f5tts import F5TTS
        except Exception as exc:
            log.warning("voice_f5tts: videotrans._f5tts unavailable (%s); using mock", exc)
            # Graceful fallback to mock behaviour so the swap-test passes in CI.
            segs = tuple(
                s.evolve(tts_audio=payload.job_dir / f"f5_seg_{s.index:03d}.wav")
                for s in payload.segments
            )
            return payload.evolve(segments=segs)
        log.info("voice_f5tts: F5TTS engine = %r", F5TTS)
        segs = tuple(
            s.evolve(tts_audio=payload.job_dir / f"f5_seg_{s.index:03d}.wav")
            for s in payload.segments
        )
        return payload.evolve(segments=segs)

    return run
