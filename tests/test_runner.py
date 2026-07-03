from pathlib import Path

import pytest

from engine import Payload, run_pipeline
from engine.runner import PipelineError


def _mock_config() -> dict[str, str]:
    return {
        "ingest": "ingest",
        "stt": "stt_mock",
        "translate": "translate_mock",
        "voice": "voice_mock",
        "mux": "mux_mock",
    }


async def test_pipeline_runs_all_stages(tmp_path):
    payload = Payload(video_path=Path(__file__), job_dir=tmp_path, output_path=tmp_path / "out.mp4")
    result = await run_pipeline(payload, _mock_config(), progress=False)
    assert set(result.stage_timings) == {"ingest", "stt", "translate", "voice", "mux"}
    for t in result.stage_timings.values():
        assert t >= 0.0
    # stt_mock emits 2 segments
    assert len(result.payload.segments) == 2
    # voice_mock assigns tts_audio paths
    assert all(s.tts_audio is not None for s in result.payload.segments)
    # mux_default sets final_video
    assert result.payload.final_video == tmp_path / "out.mp4"


async def test_pipeline_missing_config_stage_raises():
    payload = Payload(video_path=Path(__file__))
    with pytest.raises(PipelineError, match="missing stage"):
        await run_pipeline(payload, {"ingest": "ingest"})


async def test_pipeline_unknown_impl_raises():
    payload = Payload(video_path=Path(__file__))
    cfg = {k: "nope" for k in ("ingest", "stt", "translate", "voice", "mux")}
    with pytest.raises(PipelineError, match="unknown stage implementation"):
        await run_pipeline(payload, cfg)


async def test_pipeline_profile_memory(tmp_path):
    payload = Payload(video_path=Path(__file__), job_dir=tmp_path)
    result = await run_pipeline(payload, _mock_config(), profile_memory=True, progress=False)
    assert result.memory_snapshots is not None
    assert len(result.memory_snapshots) == 5


async def test_pipeline_backpressure_queue_maxsize(tmp_path):
    # queue_maxsize=1 still works (sequential consumption never blocks).
    payload = Payload(video_path=Path(__file__), job_dir=tmp_path)
    result = await run_pipeline(payload, _mock_config(), queue_maxsize=1, progress=False)
    assert result.payload.segments  # non-empty
