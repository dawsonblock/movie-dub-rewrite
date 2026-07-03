import pytest

import engine.stages as stages
from engine.stages import (
    StageError,
    _builtin,  # noqa: F401 - ensures built-ins register
    available_stages,
    get_stage,
)


def test_builtin_stages_registered():
    names = available_stages()
    for required in (
        "ingest",
        "stt_default",
        "translate_default",
        "voice_qwen3",
        "mux_default",
        "stt_mock",
        "voice_mock",
        "voice_f5tts",
    ):
        assert required in names, f"missing built-in stage: {required}"


def test_get_stage_unknown_raises():
    with pytest.raises(StageError, match="unknown stage implementation"):
        get_stage("does_not_exist")


def test_get_stage_returns_callable():
    stage = get_stage("stt_mock")
    assert callable(stage)


def test_pipeline_order_canonical():
    assert stages.PIPELINE_ORDER == ("ingest", "stt", "translate", "voice", "mux")


def test_register_override():
    @stages.register("temp_test_stage")
    def _factory():
        async def run(payload):
            return payload

        return run

    assert "temp_test_stage" in available_stages()
    stage = get_stage("temp_test_stage")
    assert callable(stage)
