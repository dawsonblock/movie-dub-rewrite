# movie-dub

A lean, modular, Mac-first dubbing engine. Five swappable async stages
(ingest → stt → translate → voice → mux) wired through an immutable payload
and a backpressure-safe runner.

## Install

```bash
python -m pip install ./          # core (pyyaml only)
python -m pip install -e ".[dev]" # + pytest, ruff, black, mypy
python -m pip install -e ".[full]" # + whisper, mlx-audio, librosa (model host)
```

## Use

```python
import asyncio
from pathlib import Path
from engine import Transcriber, Payload

async def main():
    t = Transcriber(config="configs/default.yaml")
    result = await t.dub(Payload(video_path=Path("input.mp4"), output_path=Path("out.mp4")))
    print(result.payload.final_video, result.stage_timings)

asyncio.run(main())
```

CLI:

```bash
movie-dub --input video.mp4 --output dubbed.mp4 --config configs/default.yaml
movie-dub --list-stages
movie-dub --input video.mp4 --profile-memory   # tracemalloc top-20 at stage boundaries
movie-dub --input video.mp4 --no-progress       # silent mode (no rich/plain progress UI)
```

## Swap a backend (D5)

Each stage is resolved by name from YAML config or the `engine.stages`
entry-point group. To swap STT for a mock and TTS for f5-tts:

```yaml
# configs/swap_test.yaml
stt: stt_mock
voice: voice_f5tts
```

```bash
movie-dub --input video.mp4 --config configs/swap_test.yaml
```

Third-party plugins register new stages via entry points in their own
`pyproject.toml` under `[project.entry-points."engine.stages"]`.

## Architecture

- `src/engine/payload.py` — frozen `Payload` + `Segment` dataclasses.
- `src/engine/stages/` — `Stage` protocol, registry, built-in implementations.
- `src/engine/runner.py` — async runner with `asyncio.Queue(maxsize)` backpressure
  and optional `tracemalloc` profiling at stage boundaries.
- `src/engine/config.py` — YAML stage-selection loader.
- `src/engine/cli.py` — `movie-dub` CLI.

## Verification

```bash
make check                      # ruff + mypy + pytest (full gate)
make test                       # pytest only (39 tests, 1 skipped soak)
make soak                       # 10k-segment soak test (RUN_SLOW=1)
make fix                        # auto-fix lint + format
```

CI (`.github/workflows/ci.yml`) runs the full gate on a
`{ubuntu-22.04, macos-14}` matrix with warnings-as-errors.

## Status

- **D1** pip-installable `src/engine/` package ✅
- **D2** ≤ 70 dependencies (41 installed, core = pyyaml) ✅
- **D3** CI matrix green (lint + type + unit, warnings-as-errors) ✅
- **D4** backpressure + `--profile-memory` + large-file soak test ✅ (real 60-min 4K RSS bound pending model-host)
- **D5** modular 5-stage pipeline, YAML + entry-point swappable, f5-tts swap-test passing ✅
- **Stretch** rich progress UI, GPU/MPS batcher utility ✅

### Pending (next sessions)

- Run the real 60-min 4K transcode soak and tune `queue_maxsize` empirically.
- Phase 2 dependency surgery on the vendored pyvt dep set (250+ pins → minimal core).
- Enable the CI proof gate once the default stages are exercised end-to-end on a model host.
