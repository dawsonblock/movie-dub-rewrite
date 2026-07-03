"""Async subprocess bridge to the vendored pyVideoTrans pipeline.

This module locates the original Movie-dub repo (kept read-only as reference)
and its pyVideoTrans venv, then exposes async helpers to run the STT/STS/TTS/
remux subprocesses that the default stages wrap.

Resolution order for the original repo root:
1. ``MOVIE_DUB_ROOT`` env var (absolute path).
2. ``../Movie-dub`` relative to this package (sibling directory).
3. Fail with a clear error.

All subprocess calls use :func:`asyncio.create_subprocess_exec` so they
integrate with the async runner's event loop and don't block other stages.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


class BridgeError(RuntimeError):
    """Raised when the pyvt bridge cannot be located or a subprocess fails."""


@dataclass(slots=True, frozen=True)
class BridgePaths:
    """Resolved paths to the original repo + pyvt venv + scripts."""

    repo_root: Path
    pyvt_dir: Path
    pyvt_python: Path
    ffmpeg: Path
    ffprobe: Path
    bridge_script: Path
    build_audio_script: Path
    remux_script: Path
    analyze_speakers_script: Path
    qwen3_local_model: Path


def _find_repo_root() -> Path:
    env = os.environ.get("MOVIE_DUB_ROOT")
    if env:
        p = Path(env).expanduser().resolve()
        if p.is_dir():
            return p
    # Sibling directory: this repo is at movie-dub-rewrite/, original at Movie-dub/
    sibling = Path(__file__).resolve().parents[3] / "Movie-dub"
    if sibling.is_dir():
        return sibling
    raise BridgeError(
        "Cannot locate the original Movie-dub repo. Set MOVIE_DUB_ROOT to its "
        "absolute path (the repo containing pyvideotrans-main/)."
    )


def _find_ffmpeg(pyvt_dir: Path) -> Path:
    """Find ffmpeg: prefer pyvt-bundled, then PATH, then Homebrew."""
    candidates = [
        pyvt_dir / "ffmpeg" / "ffmpeg",
        Path(shutil.which("ffmpeg") or ""),
        Path("/opt/homebrew/bin/ffmpeg"),
        Path("/usr/local/bin/ffmpeg"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise BridgeError("ffmpeg not found (not in pyvt bundle, PATH, or Homebrew)")


def _find_ffprobe(pyvt_dir: Path) -> Path:
    candidates = [
        pyvt_dir / "ffmpeg" / "ffprobe",
        Path(shutil.which("ffprobe") or ""),
        Path("/opt/homebrew/bin/ffprobe"),
        Path("/usr/local/bin/ffprobe"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise BridgeError("ffprobe not found (not in pyvt bundle, PATH, or Homebrew)")


_cache: BridgePaths | None = None


def resolve_paths() -> BridgePaths:
    """Resolve and cache all bridge paths. Raises BridgeError if missing."""
    global _cache
    if _cache is not None:
        return _cache
    repo = _find_repo_root()
    pyvt = repo / "pyvideotrans-main"
    py_python = pyvt / ".venv" / "bin" / "python"
    if not py_python.is_file():
        raise BridgeError(
            f"pyVideoTrans venv python missing: {py_python}. "
            f"Run `make setup-pyvt` in the original repo."
        )
    paths = BridgePaths(
        repo_root=repo,
        pyvt_dir=pyvt,
        pyvt_python=py_python,
        ffmpeg=_find_ffmpeg(pyvt),
        ffprobe=_find_ffprobe(pyvt),
        bridge_script=repo / "bridge" / "qwen3_segment_tts.py",
        build_audio_script=repo / "scripts" / "build_dubbed_audio_from_manifest.py",
        remux_script=repo / "scripts" / "remux_dubbed_video.py",
        analyze_speakers_script=repo / "scripts" / "analyze_speakers.py",
        qwen3_local_model=repo / "models" / "Qwen3-TTS-12Hz-0.6B-Base-bf16",
    )
    _cache = paths
    log.debug("bridge paths resolved: repo=%s", repo)
    return paths


async def run_async(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    label: str = "subprocess",
) -> asyncio.subprocess.Process:
    """Run a subprocess asynchronously, streaming output to the logger.

    Returns the completed process. Raises BridgeError on non-zero exit.
    """
    log.info("[%s] %s", label, " ".join(cmd[:3]) + " ...")
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=cwd,
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout_b, stderr_b = await proc.communicate()
    stdout = stdout_b.decode("utf-8", errors="replace") if stdout_b else ""
    stderr = stderr_b.decode("utf-8", errors="replace") if stderr_b else ""
    if stdout:
        log.info("[%s] stdout: %s", label, stdout[-2000:])
    if proc.returncode != 0:
        raise BridgeError(f"[{label}] exit {proc.returncode}: {stderr[-1500:]}")
    return proc


def pyvt_env(cpu_only: bool = False) -> dict[str, str]:
    """Build the environment for pyvt subprocesses."""
    env = dict(os.environ)
    if cpu_only:
        env["PYTORCH_MPS_DISABLE"] = "1"
        env["CUDA_VISIBLE_DEVICES"] = ""
    return env
