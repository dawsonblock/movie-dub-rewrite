"""Progress reporting for the pipeline runner.

Uses ``rich`` when available for a live progress display; falls back to
plain logging when ``rich`` is not installed (e.g. in CI without the extra).

The reporter is a context manager that wraps the pipeline run and emits
per-stage progress events. Stages can call ``reporter.update(stage_name,
description)`` to show what they're currently doing.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

log = logging.getLogger(__name__)


class ProgressReporter:
    """Abstract progress reporter. Subclasses implement the display."""

    def __enter__(self) -> ProgressReporter:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.finish()

    def start_stage(self, name: str, total: int | None = None) -> None:
        log.info("stage %s started (total=%s)", name, total)

    def update(self, stage: str, description: str, advance: int = 1) -> None:
        log.debug("stage %s: %s (+%d)", stage, description, advance)

    def finish_stage(self, name: str, elapsed: float) -> None:
        log.info("stage %s done (%.3fs)", name, elapsed)

    def finish(self) -> None:
        pass


class RichProgressReporter(ProgressReporter):
    """Rich-based progress display with a live task bar per stage."""

    def __init__(self) -> None:
        from rich.console import Console
        from rich.progress import (
            BarColumn,
            Progress,
            SpinnerColumn,
            TextColumn,
            TimeElapsedColumn,
        )

        self._console = Console(stderr=True)
        self._progress = Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}" if False else ""),
            TimeElapsedColumn(),
            console=self._console,
        )
        self._tasks: dict[str, Any] = {}

    def __enter__(self) -> RichProgressReporter:
        self._progress.__enter__()
        return self

    def start_stage(self, name: str, total: int | None = None) -> None:
        task_id = self._progress.add_task(name, total=total or 1)
        self._tasks[name] = task_id

    def update(self, stage: str, description: str, advance: int = 1) -> None:
        if stage in self._tasks:
            self._progress.update(self._tasks[stage], description=description, advance=advance)

    def finish_stage(self, name: str, elapsed: float) -> None:
        if name in self._tasks:
            self._progress.update(
                self._tasks[name], completed=self._progress.tasks[self._tasks[name]].total
            )

    def finish(self) -> None:
        self._progress.stop()


class PlainProgressReporter(ProgressReporter):
    """Plain stderr reporter for when rich is not installed."""

    def start_stage(self, name: str, total: int | None = None) -> None:
        print(f"  ▶ {name}...", file=sys.stderr, flush=True)

    def update(self, stage: str, description: str, advance: int = 1) -> None:
        print(f"    {stage}: {description}", file=sys.stderr, flush=True)

    def finish_stage(self, name: str, elapsed: float) -> None:
        print(f"  ✓ {name} ({elapsed:.2f}s)", file=sys.stderr, flush=True)


def create_reporter(use_rich: bool = True) -> ProgressReporter:
    """Create a progress reporter. Falls back to plain if rich is missing."""
    if use_rich:
        try:
            return RichProgressReporter()
        except ImportError:
            pass
    return PlainProgressReporter()
