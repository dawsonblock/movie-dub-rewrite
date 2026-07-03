"""Movie-dub engine — a modular, swap-friendly dubbing pipeline.

Public API::

    from engine import Transcriber, Payload, Segment, run_pipeline, load_config

The engine is a 5-stage async pipeline (ingest -> stt -> translate -> voice
-> mux).  Each stage is resolvable by name from YAML config or entry points,
so any backend can be swapped without touching pipeline code (D5).
"""

from __future__ import annotations

from .batcher import batch_inference, select_device
from .config import ConfigError, load_config
from .payload import Payload, Segment
from .progress import ProgressReporter, create_reporter
from .runner import PipelineError, PipelineResult, run_pipeline
from .stages import (
    PIPELINE_ORDER,
    Stage,
    StageError,
    available_stages,
    get_stage,
    register,
)

__all__ = [
    "PIPELINE_ORDER",
    "ConfigError",
    "Payload",
    "PipelineError",
    "PipelineResult",
    "ProgressReporter",
    "Segment",
    "Stage",
    "StageError",
    "Transcriber",
    "available_stages",
    "batch_inference",
    "create_reporter",
    "get_stage",
    "load_config",
    "register",
    "run_pipeline",
    "select_device",
]

__version__ = "0.1.0"


class Transcriber:
    """High-level convenience wrapper around :func:`run_pipeline`.

    Example::

        t = Transcriber(config="configs/default.yaml")
        result = await t.dub(Payload(video_path=Path("input.mp4")))
    """

    def __init__(
        self,
        config: str | None = None,
        *,
        queue_maxsize: int = 8,
        profile_memory: bool = False,
        progress: bool = True,
    ) -> None:
        self._config = load_config(config)
        self._queue_maxsize = queue_maxsize
        self._profile_memory = profile_memory
        self._progress = progress

    async def dub(self, payload: Payload) -> PipelineResult:
        return await run_pipeline(
            payload,
            self._config,
            queue_maxsize=self._queue_maxsize,
            profile_memory=self._profile_memory,
            progress=self._progress,
        )

    @property
    def config(self) -> dict[str, str]:
        return dict(self._config)
