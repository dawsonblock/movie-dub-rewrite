"""Tests for the subprocess bridge path resolution + async runner.

These tests mock the filesystem checks so they pass in CI without the
original repo or pyvt venv installed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from engine._subprocess import BridgeError, resolve_paths


def test_resolve_paths_caches(monkeypatch):
    """resolve_paths() caches its result after the first call."""
    # Force a clean cache
    import engine._subprocess as sub

    monkeypatch.setattr(sub, "_cache", None)

    call_count = 0

    def fake_find():
        nonlocal call_count
        call_count += 1
        return Path("/fake")

    def fake_is_file(self):
        return True  # all path checks pass

    monkeypatch.setattr(sub, "_find_repo_root", fake_find)
    monkeypatch.setattr(Path, "is_file", fake_is_file)

    p1 = resolve_paths()
    p2 = resolve_paths()
    assert p1 is p2  # same cached object
    assert call_count == 1  # only resolved once


def test_resolve_paths_missing_repo(monkeypatch):
    import engine._subprocess as sub

    monkeypatch.setattr(sub, "_cache", None)
    monkeypatch.setattr(sub, "_find_repo_root", lambda: (_ for _ in ()).throw(BridgeError("nope")))
    with pytest.raises(BridgeError, match="nope"):
        resolve_paths()


async def test_run_async_success(tmp_path):
    from engine._subprocess import run_async

    proc = await run_async(["true"], label="test-true")
    assert proc.returncode == 0


async def test_run_async_failure():
    from engine._subprocess import run_async

    with pytest.raises(BridgeError, match="exit"):
        await run_async(["false"], label="test-false")
