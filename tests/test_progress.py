"""Tests for the progress reporter (rich + plain fallback)."""

from __future__ import annotations

from engine.progress import (
    PlainProgressReporter,
    ProgressReporter,
    create_reporter,
)


def test_create_reporter_plain():
    """create_reporter(use_rich=False) returns a PlainProgressReporter."""
    r = create_reporter(use_rich=False)
    assert isinstance(r, PlainProgressReporter)


def test_create_reporter_rich_fallback():
    """create_reporter(use_rich=True) returns rich if installed, else plain."""
    r = create_reporter(use_rich=True)
    assert isinstance(r, ProgressReporter)


def test_plain_reporter_context_manager(capsys):
    """PlainProgressReporter works as a context manager and prints to stderr."""
    r = create_reporter(use_rich=False)
    with r as rep:
        rep.start_stage("test_stage", total=10)
        rep.update("test_stage", "doing thing", advance=1)
        rep.finish_stage("test_stage", 0.5)
    # Should not raise; output goes to stderr.


def test_reporter_is_protocol_compliant():
    """All reporters implement the ProgressReporter protocol."""
    r = create_reporter(use_rich=False)
    assert hasattr(r, "start_stage")
    assert hasattr(r, "update")
    assert hasattr(r, "finish_stage")
    assert hasattr(r, "finish")
