"""D5 acceptance test: any stage can be replaced via YAML and still pass.

Loads ``configs/swap_test.yaml`` which swaps STT -> ``stt_mock`` and
voice -> ``voice_f5tts``.  Asserts the pipeline still completes with sane
timing and the swapped stages actually produced their characteristic output.
"""

from __future__ import annotations

from pathlib import Path

from engine import Payload, load_config, run_pipeline

REPO = Path(__file__).resolve().parents[2]
SWAP_CONFIG = REPO / "configs" / "swap_test.yaml"


async def test_swap_stages_pass_timing_asserts(tmp_path):
    assert SWAP_CONFIG.exists(), f"missing swap config: {SWAP_CONFIG}"
    cfg = load_config(SWAP_CONFIG)
    assert cfg["stt"] == "stt_mock"
    assert cfg["voice"] == "voice_f5tts"

    payload = Payload(video_path=Path(__file__), job_dir=tmp_path, output_path=tmp_path / "dub.mp4")
    result = await run_pipeline(payload, cfg, progress=False)

    # All five stages ran.
    assert set(result.stage_timings) == {"ingest", "stt", "translate", "voice", "mux"}
    # Timing asserts: each stage completes in under 5s (mocks are instant).
    for stage, secs in result.stage_timings.items():
        assert secs < 5.0, f"stage {stage} too slow: {secs}s"

    # Swapped STT mock emitted its two fixed segments.
    assert len(result.payload.segments) == 2
    texts = [s.text for s in result.payload.segments]
    assert texts == ["hello world", "second segment"]

    # Swapped f5-tts voice stage assigned f5-prefixed wav paths.
    for s in result.payload.segments:
        assert s.tts_audio is not None
        assert s.tts_audio.name.startswith("f5_seg_")

    # Mux produced a final video path.
    assert result.payload.final_video == tmp_path / "dub.mp4"


async def test_swap_to_voice_mock(tmp_path):
    """Second swap: voice -> voice_mock proves the swap is not hardcoded."""
    cfg = load_config(SWAP_CONFIG)
    cfg["voice"] = "voice_mock"
    payload = Payload(video_path=Path(__file__), job_dir=tmp_path)
    result = await run_pipeline(payload, cfg, progress=False)
    for s in result.payload.segments:
        assert s.tts_audio is not None
        assert s.tts_audio.name.startswith("seg_")  # mock naming, not f5_
