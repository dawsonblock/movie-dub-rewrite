# movie-dub-rewrite — agent notes

Clean-room rewrite of Movie-dub v0.7-audio-quality. The original repo
(`/Users/dawsonblock/Movie-dub`) is kept read-only as reference.

## Verification commands

- **Install (editable):** `python -m pip install -e ".[dev]"`
- **Unit + swap tests:** `python -m pytest -q` (23 items, no models)
- **Lint:** `ruff check src tests` (must be clean)
- **Format:** `black --check src tests`
- **Type:** `mypy src/engine` (strict, must be clean)
- **Compile:** `python -m compileall -q src tests`
- **Soak (slow):** `RUN_SLOW=1 python -m pytest -q tests/e2e/test_large_file.py`
- **D1 smoke:** `python -c "from engine import Transcriber"` + `movie-dub --list-stages`
- **CI:** `.github/workflows/ci.yml` — `lint-type-test` job on `{ubuntu-22.04, macos-14}` matrix.

## Architecture

- 5-stage async pipeline: `ingest → stt → translate → voice → mux`
  (canonical order in `engine.stages.PIPELINE_ORDER`).
- `Payload` and `Segment` are **frozen** dataclasses; stages return new
  payloads via `payload.evolve(**changes)` (wraps `dataclasses.replace`).
- `Stage = Callable[[Payload], Awaitable[Payload]]`.
- Stages registered by name via `@register("name")` decorator or
  `[project.entry-points."engine.stages"]` in pyproject.toml.
- YAML config (`configs/*.yaml`) maps canonical stage name → impl name.
- Runner threads payload through `asyncio.Queue(maxsize=8)` for backpressure.
- `--profile-memory` enables `tracemalloc` and records top-20 diffs at each
  stage boundary.

## Conventions

- Core runtime deps stay minimal (currently just `pyyaml`). Heavy ML deps
  (torch, whisper, mlx-audio) live in optional `[full]` / `[f5tts]` extras
  so CI runs without models.
- All engine modules are import-safe (no heavy imports at module top level).
- `mypy --strict` must pass on `src/engine`.
- Built-in stage impls live in `src/engine/stages/_builtin.py`; the
  `@register` decorator runs at import time (side-effect registration).

## Dependency reduction (Phase 2)

The original pyvt pyproject.toml has 250+ pinned deps. The engine's actual
code paths need only 27:

- **pyvt venv (Python 3.10):** 21 packages — see `requirements-pyvt-core.txt`
- **engine venv (Python 3.12):** 6 packages — see `[full]` extra in pyproject.toml

Excluded categories (optional extras or not needed):
- Qt GUI (PySide6) — CLI-only, no webui
- 30+ TTS engines — only qwen3-local used
- Cloud SDKs (Alibaba, Tencent, Azure, Google, Deepgram, ElevenLabs) — `[cloud-translate]` extra
- Diarization (pyannote-audio + deps) — `[diarization]` extra
- PyInstaller, Keras, datasets, accelerate, diffusers, peft — not imported in core paths

Full analysis: `docs/dep-reduction.md`.

## Pending work

- `stt_default`, `translate_default`, `voice_qwen3`, `mux_default` are now
  wired to the pyVideoTrans subprocess bridge. They require:
  - `MOVIE_DUB_ROOT` env var pointing to the original Movie-dub repo (or
    the repo at `../Movie-dub` as a sibling).
  - The pyvt venv at `$MOVIE_DUB_ROOT/pyvideotrans-main/.venv/` (from `make setup-pyvt`).
  - ffmpeg in pyvt bundle, PATH, or Homebrew.
  - The Qwen3 bridge at `$MOVIE_DUB_ROOT/bridge/qwen3_segment_tts.py`.
  - The Qwen3 model (local dir or HF download).
- `voice_f5tts` gracefully falls back to mock behaviour when
  `videotrans.tts._f5tts` is unavailable (CI has no models). The real
  f5-tts path activates once the pyvt package is vendored/installed.
- Mock stages (`stt_mock`, `translate_mock`, `voice_mock`, `mux_mock`) are
  for tests/CI only. The `configs/swap_test.yaml` uses mocks + `voice_f5tts`
  so the D5 swap-test passes without models.
- Run the real 60-min 4K transcode soak and tune `queue_maxsize` empirically.
- Enable the CI proof gate once the default stages are exercised end-to-end on a model host.
