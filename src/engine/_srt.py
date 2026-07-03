"""Minimal SRT parser — no third-party deps.

Used by the STT and translate stages to convert pyvt-produced SRT files
into :class:`~engine.payload.Segment` tuples.
"""

from __future__ import annotations

import re
from pathlib import Path

from engine.payload import Segment

_TS_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)


def _ts_to_seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def parse_srt(path: Path) -> list[Segment]:
    """Parse an SRT file into a list of :class:`Segment` objects.

    Each cue becomes a Segment with ``index`` (0-based), ``start``, ``end``
    (seconds), and ``text``. ``translated_text`` is left empty — the
    translate stage fills it.
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    blocks = re.split(r"\n\s*\n", text.strip())
    segments: list[Segment] = []
    idx = 0
    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 2:
            continue
        # Skip the cue number line if present (first line is often just digits)
        ts_line_idx = 0
        if not _TS_RE.search(lines[0]):
            ts_line_idx = 1
        if ts_line_idx >= len(lines):
            continue
        m = _TS_RE.search(lines[ts_line_idx])
        if not m:
            continue
        start = _ts_to_seconds(m.group(1), m.group(2), m.group(3), m.group(4))
        end = _ts_to_seconds(m.group(5), m.group(6), m.group(7), m.group(8))
        cue_text = "\n".join(lines[ts_line_idx + 1 :]).strip()
        segments.append(Segment(index=idx, start=start, end=end, text=cue_text))
        idx += 1
    return segments


def merge_translated(source: list[Segment], translated_srt: Path) -> list[Segment]:
    """Merge translated text from ``translated_srt`` onto source segments.

    Matches by index (cue order). If the translated SRT has fewer cues,
    unmatched segments keep their original text as the translation.
    """
    translated = parse_srt(translated_srt)
    result: list[Segment] = []
    for i, seg in enumerate(source):
        t_text = translated[i].text if i < len(translated) else seg.text
        result.append(seg.evolve(translated_text=t_text))
    return result
