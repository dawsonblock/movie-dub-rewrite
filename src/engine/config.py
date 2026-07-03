"""YAML config loader for stage selection.

Config schema (see ``configs/default.yaml``)::

    stt: whisper_cpu
    translate: translate_default
    voice: qwen3_local
    mux: mux_default
    ingest: ingest

Only the five canonical stage names are read; unknown keys are ignored so
extra metadata can live in the same file without breaking the loader.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from engine.stages import PIPELINE_ORDER


class ConfigError(ValueError):
    """Raised when a config file is malformed or missing required stages."""


def load_config(path: str | Path | None = None) -> dict[str, str]:
    """Load a stage-selection config from YAML.

    If ``path`` is None, returns the built-in defaults.
    """
    if path is None:
        return {
            "ingest": "ingest",
            "stt": "stt_default",
            "translate": "translate_default",
            "voice": "voice_qwen3",
            "mux": "mux_default",
        }
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"config file not found: {p}")
    try:
        import yaml  # deferred: not needed for default config
    except ModuleNotFoundError as exc:
        raise ConfigError("pyyaml required to load YAML config") from exc
    raw: dict[str, Any] = yaml.safe_load(p.read_text()) or {}
    if not isinstance(raw, dict):
        raise ConfigError(f"config root must be a mapping, got {type(raw).__name__}")
    cfg: dict[str, str] = {}
    for stage_name in PIPELINE_ORDER:
        impl = raw.get(stage_name)
        if impl is None:
            raise ConfigError(f"config '{p}' missing stage '{stage_name}'")
        if not isinstance(impl, str):
            raise ConfigError(
                f"config '{p}': stage '{stage_name}' must be a string, got {type(impl).__name__}"
            )
        cfg[stage_name] = impl
    return cfg
