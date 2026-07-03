# Dependency reduction analysis

## Original state (pyvideotrans-main/pyproject.toml)

- **250+ pinned dependencies** (`==` pins)
- Includes: 30+ TTS engines, Qt GUI (PySide6), cloud SDKs (Alibaba, Tencent,
  Google, Azure, Deepgram, ElevenLabs), pyannote diarization, PyInstaller,
  Keras, datasets, accelerate, diffusers, peft, and many transitive deps.

## Engine's actual code paths

The engine calls pyvt via **subprocess**, so deps live in two environments:

1. **pyvt venv (Python 3.10)** — `cli.py --task stt` + `cli.py --task sts`
2. **Engine venv (Python 3.12)** — Qwen3 bridge (`mlx-audio`) + build_audio

### Minimal pyvt core (`requirements-pyvt-core.txt`)

| Category | Packages | Count |
|----------|----------|-------|
| STT | openai-whisper, faster-whisper, zhconv, pydub | 4 |
| STS | requests, tenacity, ctranslate2, sentencepiece | 4 |
| Shared ML | torch, torchaudio, transformers, huggingface-hub | 4 |
| Audio | numpy, soundfile, ffmpeg-python | 3 |
| Infra | pydantic, pyyaml, tqdm, packaging, filelock, fsspec | 6 |
| **Total** | | **21** |

### Engine full (`[full]` extra in pyproject.toml)

| Category | Packages | Count |
|----------|----------|-------|
| Qwen3 TTS | mlx-audio, mlx | 2 |
| Audio | soundfile, librosa, numpy, srt | 4 |
| **Total** | | **6** |

### Excluded (optional extras or not needed)

| Category | Packages | Why excluded |
|----------|----------|-------------|
| Qt GUI | PySide6, shiboken6, qdarkstyle | CLI-only; no webui |
| Cloud TTS | edge-tts, piper-tts, elevenlabs, azure-cognitive, gtts, etc. | Only qwen3-local used |
| Cloud translate | openai, deepl, dashscope, alibabacloud-*, tencentcloud-* | `[cloud-translate]` extra |
| Diarization | pyannote-audio, hdbscan, kaldiio, pytorch-wpe, resampy, soxr | `[diarization]` extra |
| Build | pyinstaller, pyinstaller-hooks-contrib | Not runtime |
| Unused ML | keras, datasets, accelerate, diffusers, peft, grpcio, protobuf, h5py | Not imported in STT/STS/Qwen3 paths |
| Audio extras | scipy, numba, llvmlite, scikit-learn, imageio | Not in core paths |
| TTS engines | sherpa-onnx, onnxruntime, gradio-client, chatterbox-tts, cosyvoice, etc. | Only qwen3-local used |

## Result

- **Original:** 250+ pinned deps
- **Minimal core:** 21 (pyvt) + 6 (engine) = **27 packages**
- **Reduction:** ~89% dep count reduction for the default pipeline
- **Unpinned:** all use `>=` (lower bound) instead of `==` (exact pin),
  except torch/torchaudio which stay version-aligned.

## Verification

```bash
# Engine venv (Python 3.12)
pip install -e ".[dev]"          # 19 packages (core + dev)
pip install -e ".[full]"         # + 6 Qwen3/audio packages

# pyvt venv (Python 3.10)
pyvt-venv/bin/pip install -r requirements-pyvt-core.txt  # 21 packages

# Audit
pip-audit --strict
```
