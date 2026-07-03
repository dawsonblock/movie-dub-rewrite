"""Command-line entry point: ``python -m engine`` / ``movie-dub``.

Usage::

    movie-dub --input video.mp4 --output dubbed.mp4 --config configs/default.yaml
    movie-dub --input video.mp4 --profile-memory
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from engine import Payload, Transcriber, available_stages


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="movie-dub", description="Modular dubbing pipeline")
    p.add_argument("--input", type=Path, default=None, help="input video path")
    p.add_argument("--output", type=Path, default=None, help="output dubbed video path")
    p.add_argument("--source-language", default="en")
    p.add_argument("--target-language", default="en")
    p.add_argument("--reference-audio", type=Path, default=None)
    p.add_argument("--config", default=None, help="YAML stage config (default: built-ins)")
    p.add_argument(
        "--profile-memory", action="store_true", help="dump tracemalloc top-20 at stage boundaries"
    )
    p.add_argument("--queue-maxsize", type=int, default=8, help="backpressure bound (D4)")
    p.add_argument(
        "--no-progress", action="store_true", help="disable live progress display (rich/plain)"
    )
    p.add_argument(
        "--list-stages", action="store_true", help="list available stage implementations and exit"
    )
    p.add_argument("-v", "--verbose", action="count", default=0)
    return p


async def _run(args: argparse.Namespace) -> int:
    if args.list_stages:
        for name in available_stages():
            print(name)
        return 0
    if args.input is None:
        build_parser().error("the following arguments are required: --input")
    t = Transcriber(
        config=args.config,
        queue_maxsize=args.queue_maxsize,
        profile_memory=args.profile_memory,
        progress=not args.no_progress,
    )
    payload = Payload(
        video_path=args.input,
        output_path=args.output,
        source_language=args.source_language,
        target_language=args.target_language,
        reference_audio=args.reference_audio,
    )
    result = await t.dub(payload)
    print(f"done: {result.payload.final_video}")
    for stage, secs in result.stage_timings.items():
        print(f"  {stage:9s} {secs:.3f}s")
    if result.memory_snapshots:
        for i, snap in enumerate(result.memory_snapshots):
            print(f"  mem[{i}] top={snap.get('top20', [])[:3] if snap else 'n/a'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    level = logging.WARNING - 10 * args.verbose
    logging.basicConfig(
        level=max(level, logging.DEBUG), format="%(levelname)s %(name)s: %(message)s"
    )
    return asyncio.run(_run(args))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
