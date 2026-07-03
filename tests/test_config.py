import pytest

from engine.config import ConfigError, load_config


def test_default_config_has_all_stages():
    cfg = load_config(None)
    assert set(cfg) == {"ingest", "stt", "translate", "voice", "mux"}
    assert cfg["stt"] == "stt_default"


def test_load_yaml_config(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text(
        "ingest: ingest\nstt: stt_mock\ntranslate: translate_default\n"
        "voice: voice_f5tts\nmux: mux_default\n"
    )
    cfg = load_config(p)
    assert cfg["stt"] == "stt_mock"
    assert cfg["voice"] == "voice_f5tts"


def test_missing_stage_raises(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("ingest: ingest\n")
    with pytest.raises(ConfigError, match="missing stage 'stt'"):
        load_config(p)


def test_missing_file_raises():
    with pytest.raises(ConfigError, match="not found"):
        load_config("/nonexistent/path.yaml")
