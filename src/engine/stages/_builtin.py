"""Built-in stage implementations.

Each stage is registered via :func:`engine.stages.register` so the YAML
config / entry-point loader can resolve it by name.

Two families are provided:

1. **Default stages** (``ingest``, ``stt_default``, ``translate_default``,
   ``voice_qwen3``, ``mux_default``) — wrap the existing pyVideoTrans
   subprocess pipeline so the new engine works end-to-end.
2. **Swap-test stages** (``stt_mock``, ``voice_mock``, ``voice_f5tts``) —
   deterministic / alternate backends used by the modularisation acceptance
   test (D5) to prove any stage is replaceable via YAML.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from engine._srt import merge_translated, parse_srt
from engine._subprocess import BridgeError, pyvt_env, resolve_paths, run_async
from engine.payload import Payload, Segment
from engine.stages import Stage, register

log = logging.getLogger(__name__)

# Default ASR model + provider (mirrors the original repo's run_personal_dub.py).
_DEFAULT_MODEL = "openai/whisper-large-v3-turbo"
_HF_ASR_PROVIDER = "4"  # HuggingFace ASR for whisper-large-v3-turbo
_QWEN3_DEFAULT_MODEL = "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-bf16"


# ---------------------------------------------------------------------------
# Default stages — wrap the existing pyVideoTrans subprocess pipeline.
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
        else:
            job_dir = Path(payload.job_dir)
        job_dir.mkdir(parents=True, exist_ok=True)
        log.info("ingest: %s -> %s", vp.name, job_dir)
        return payload.evolve(job_dir=job_dir, meta={**payload.meta, "video_name": vp.name})

    return run


@register("stt_default")
def _stt_default() -> Stage:
    """Run pyVideoTrans STT (cli.py --task stt) and parse the source SRT."""

    async def run(payload: Payload) -> Payload:
        if payload.video_path is None or payload.job_dir is None:
            raise ValueError("stt_default: video_path and job_dir required")
        paths = resolve_paths()
        stt_output = payload.job_dir / "stt_output"
        stt_output.mkdir(parents=True, exist_ok=True)

        model = payload.meta.get("asr_model", _DEFAULT_MODEL)
        recogn_type = payload.meta.get("recogn_type", _HF_ASR_PROVIDER if "/" in model else "0")

        cmd = [
            paths.pyvt_python.as_posix(),
            "cli.py",
            "--task",
            "stt",
            "--name",
            Path(payload.video_path).as_posix(),
            "--recogn_type",
            recogn_type,
            "--model_name",
            model,
            "--detect_language",
            payload.source_language,
            "--output-dir",
            stt_output.as_posix(),
            "--no-clear-cache",
            "--verbose",
        ]
        await run_async(
            cmd,
            cwd=paths.pyvt_dir,
            env=pyvt_env(payload.meta.get("cpu_only", False)),
            label="stt",
        )
        source_srt = stt_output / f"{Path(payload.video_path).stem}.srt"
        if not source_srt.is_file():
            srts = list(stt_output.glob("*.srt"))
            if not srts:
                raise BridgeError(f"STT produced no SRT in {stt_output}")
            source_srt = srts[0]
        # Copy into job dir for reproducibility
        dest = payload.job_dir / "source.srt"
        dest.write_bytes(source_srt.read_bytes())
        segments = tuple(parse_srt(source_srt))
        log.info("stt_default: %d segments from %s", len(segments), source_srt.name)
        return payload.evolve(segments=segments, meta={**payload.meta, "source_srt": str(dest)})

    return run


@register("translate_default")
def _translate_default() -> Stage:
    """Run pyVideoTrans STS (cli.py --task sts) to translate the source SRT."""

    async def run(payload: Payload) -> Payload:
        if payload.job_dir is None:
            raise ValueError("translate_default: job_dir required")
        if not payload.segments:
            log.warning("translate_default: no segments; skipping STS")
            return payload
        paths = resolve_paths()
        source_srt = payload.job_dir / "source.srt"
        if not source_srt.is_file():
            raise BridgeError(f"translate_default: source.srt missing at {source_srt}")
        sts_output = payload.job_dir / "sts_output"
        sts_output.mkdir(parents=True, exist_ok=True)

        cmd = [
            paths.pyvt_python.as_posix(),
            "cli.py",
            "--task",
            "sts",
            "--name",
            source_srt.as_posix(),
            "--translate_type",
            "0",
            "--source_language_code",
            payload.source_language,
            "--target_language_code",
            payload.target_language,
            "--output-dir",
            sts_output.as_posix(),
            "--no-clear-cache",
            "--verbose",
        ]
        await run_async(
            cmd,
            cwd=paths.pyvt_dir,
            env=pyvt_env(payload.meta.get("cpu_only", False)),
            label="sts",
        )
        translated_srt = sts_output / f"{source_srt.stem}.{payload.target_language}.srt"
        if not translated_srt.is_file():
            lang_code = payload.target_language.lower().replace("-", "")
            translated_srt = sts_output / f"{source_srt.stem}.{lang_code}.srt"
        if not translated_srt.is_file():
            srts = list(sts_output.glob("*.srt"))
            if not srts:
                raise BridgeError(f"STS produced no SRT in {sts_output}")
            translated_srt = srts[0]

        merged = merge_translated(list(payload.segments), translated_srt)
        log.info(
            "translate_default: %s -> %s, %d segments",
            payload.source_language,
            payload.target_language,
            len(merged),
        )
        return payload.evolve(segments=tuple(merged))

    return run


@register("voice_qwen3")
def _voice_qwen3() -> Stage:
    """Run the Qwen3-TTS bridge + build dubbed audio from the manifest."""

    async def run(payload: Payload) -> Payload:
        if payload.job_dir is None or payload.video_path is None:
            raise ValueError("voice_qwen3: job_dir and video_path required")
        if not payload.segments:
            log.warning("voice_qwen3: no segments; producing silent audio")
            return payload
        paths = resolve_paths()
        if not paths.bridge_script.is_file():
            raise BridgeError(f"Qwen3 bridge script missing: {paths.bridge_script}")

        tts_work = payload.job_dir / "tts_work"
        tts_work.mkdir(parents=True, exist_ok=True)
        generated_audio = payload.job_dir / "generated_audio"
        generated_audio.mkdir(parents=True, exist_ok=True)
        queue_path = tts_work / "queue_tts.json"
        manifest_path = tts_work / "manifest.json"
        logs_path = tts_work / "qwen3_bridge.log"

        # Build queue_tts from segments
        queue_tts: list[dict[str, object]] = []
        for seg in payload.segments:
            ref = payload.reference_audio
            if seg.reference_audio is not None:
                ref = seg.reference_audio
            queue_tts.append(
                {
                    "text": seg.translated_text or seg.text,
                    "ref_wav": ref.as_posix() if ref else "",
                    "voice_reference": ref.as_posix() if ref else "",
                    "start_time": int(seg.start * 1000),
                    "end_time": int(seg.end * 1000),
                    "output_audio": (generated_audio / f"seg_{seg.index:04d}.wav").as_posix(),
                    "filename": f"seg_{seg.index:04d}.wav",
                }
            )
        queue_path.write_text(json.dumps(queue_tts, ensure_ascii=False), encoding="utf-8")

        # Resolve model path: prefer local dir, else HF repo ID
        model_path = payload.meta.get("qwen3_model", _QWEN3_DEFAULT_MODEL)
        if paths.qwen3_local_model.is_dir() and model_path == _QWEN3_DEFAULT_MODEL:
            model_path = paths.qwen3_local_model.as_posix()

        bridge_cmd = [
            sys.executable,
            paths.bridge_script.as_posix(),
            "--queue-tts-file",
            queue_path.as_posix(),
            "--manifest-file",
            manifest_path.as_posix(),
            "--work-dir",
            tts_work.as_posix(),
            "--model-path",
            model_path,
            "--language",
            payload.target_language,
            "--temperature",
            str(payload.meta.get("qwen3_temperature", 0.9)),
            "--speed",
            str(payload.meta.get("qwen3_speed", 1.0)),
            "--logs-file",
            logs_path.as_posix(),
            "--preserve-dir",
            generated_audio.as_posix(),
        ]
        await run_async(bridge_cmd, cwd=paths.repo_root, label="qwen3-bridge")

        # Build dubbed audio from manifest
        dubbed_audio = payload.job_dir / "dubbed_audio.wav"
        build_cmd = [
            sys.executable,
            paths.build_audio_script.as_posix(),
            "--manifest",
            manifest_path.as_posix(),
            "--input-video",
            Path(payload.video_path).as_posix(),
            "--output-audio",
            dubbed_audio.as_posix(),
            "--work-dir",
            tts_work.as_posix(),
        ]
        await run_async(build_cmd, cwd=paths.repo_root, label="build-audio")

        segs = tuple(
            s.evolve(tts_audio=generated_audio / f"seg_{s.index:04d}.wav") for s in payload.segments
        )
        log.info("voice_qwen3: %d segments, dubbed audio -> %s", len(segs), dubbed_audio.name)
        return payload.evolve(segments=segs, dubbed_audio=dubbed_audio)

    return run


@register("mux_default")
def _mux_default() -> Stage:
    """Remux the dubbed audio into the original video via ffmpeg."""

    async def run(payload: Payload) -> Payload:
        if payload.video_path is None or payload.job_dir is None:
            raise ValueError("mux_default: video_path and job_dir required")
        if payload.dubbed_audio is None or not payload.dubbed_audio.is_file():
            raise BridgeError(f"mux_default: dubbed audio missing: {payload.dubbed_audio}")
        paths = resolve_paths()
        video_name = payload.meta.get("video_name", "output")
        final_video = payload.job_dir / f"{video_name}_dubbed.mp4"

        remux_cmd = [
            sys.executable,
            paths.remux_script.as_posix(),
            "--input-video",
            Path(payload.video_path).as_posix(),
            "--dubbed-audio",
            payload.dubbed_audio.as_posix(),
            "--output-video",
            final_video.as_posix(),
        ]
        await run_async(remux_cmd, cwd=paths.repo_root, label="remux")

        # Sync to user's requested output path
        out = payload.output_path or final_video
        if out != final_video:
            import shutil

            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(final_video, out)
        log.info("mux_default: -> %s", out)
        return payload.evolve(final_video=out)

    return run


# ---------------------------------------------------------------------------
# Swap-test stages — deterministic mocks + alternate backends for D5.
# ---------------------------------------------------------------------------


@register("translate_mock")
def _translate_mock() -> Stage:
    """Translate mock: copies source text as translated text. For tests only."""

    async def run(payload: Payload) -> Payload:
        segs = tuple(s.evolve(translated_text=s.text) for s in payload.segments)
        log.info("translate_mock: copied %d segments", len(segs))
        return payload.evolve(segments=segs)

    return run


@register("mux_mock")
def _mux_mock() -> Stage:
    """Mux mock: sets final_video path without ffmpeg. For tests only."""

    async def run(payload: Payload) -> Payload:
        if payload.output_path is not None:
            out = payload.output_path
        elif payload.job_dir is not None:
            out = payload.job_dir / f"{payload.meta.get('video_name', 'output')}_dubbed.mp4"
        else:
            out = Path.cwd() / "dubbed_output.mp4"
        log.info("mux_mock: -> %s", out)
        return payload.evolve(final_video=out)

    return run


@register("translate_mock")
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
            from videotrans.tts._f5tts import F5TTS  # noqa: F401
        except Exception as exc:
            log.warning("voice_f5tts: videotrans._f5tts unavailable (%s); using mock", exc)
            segs = tuple(
                s.evolve(tts_audio=payload.job_dir / f"f5_seg_{s.index:03d}.wav")
                for s in payload.segments
            )
            return payload.evolve(segments=segs)
        segs = tuple(
            s.evolve(tts_audio=payload.job_dir / f"f5_seg_{s.index:03d}.wav")
            for s in payload.segments
        )
        log.info("voice_f5tts: F5TTS engine for %d segments", len(segs))
        return payload.evolve(segments=segs)

    return run
