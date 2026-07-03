"""Immutable payload object passed through every pipeline stage.

A :class:`Payload` is the single value that flows through the dubbing
pipeline.  It is a *frozen* dataclass: stages never mutate it in place.
Instead, a stage produces a new payload via :meth:`Payload.evolve`
(a thin wrapper around :func:`dataclasses.replace`).

Design rationale
----------------
- Immutability makes backpressure-safe async pipelines trivial: there are
  no shared mutable state races between producer/consumer stages.
- ``evolve`` keeps the call sites readable (``return payload.evolve(segments=...)``)
  while preserving the "stages return payloads" contract.
- Optional fields default to ``None`` so early stages (ingest) can produce a
  valid payload before later stages (stt/translate/voice) fill their outputs.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class Segment:
    """One timed text/audio unit emitted by STT and consumed by TTS/mux.

    Times are in **seconds** (float) to keep unit conversions in one place.
    """

    index: int
    start: float
    end: float
    text: str = ""
    translated_text: str = ""
    speaker: str | None = None
    reference_audio: Path | None = None
    tts_audio: Path | None = None

    def evolve(self, **changes: Any) -> Segment:
        return replace(self, **changes)


@dataclass(frozen=True, slots=True)
class Payload:
    """The immutable value threaded through the 5-stage pipeline.

    Stage order: ingest -> stt -> translate -> voice -> mux.
    Each stage receives the current payload and returns a new one with its
    outputs populated.
    """

    # --- inputs (ingest) -------------------------------------------------
    video_path: Path | None = None
    source_language: str = "en"
    target_language: str = "en"
    output_path: Path | None = None
    reference_audio: Path | None = None
    job_dir: Path | None = None

    # --- stage outputs ---------------------------------------------------
    segments: tuple[Segment, ...] = field(default_factory=tuple)
    dubbed_audio: Path | None = None
    final_video: Path | None = None

    # --- free-form metadata bag (engine config, run id, etc.) ------------
    meta: dict[str, Any] = field(default_factory=dict)

    # --- diagnostics -----------------------------------------------------
    timings: dict[str, float] = field(default_factory=dict)

    def evolve(self, **changes: Any) -> Payload:
        """Return a new payload with ``changes`` applied (immutable update)."""
        return replace(self, **changes)
