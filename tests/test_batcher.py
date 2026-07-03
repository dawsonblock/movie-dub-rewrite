"""Tests for the GPU/MPS batcher utility."""

from __future__ import annotations

from engine.batcher import batch_inference, select_device


def test_select_device_returns_string():
    """select_device returns a valid device string (cpu/mps/cuda)."""
    dev = select_device()
    assert dev in ("cpu", "mps", "cuda")


async def test_batch_inference_empty():
    """Empty input returns empty output."""
    result = await batch_inference([], lambda b: b, batch_size=4)
    assert result == []


async def test_batch_inference_batches():
    """Items are processed in batches of the specified size."""
    calls: list[int] = []

    def infer(batch: list[int]) -> list[int]:
        calls.append(len(batch))
        return [x * 2 for x in batch]

    result = await batch_inference(list(range(10)), infer, batch_size=4)
    assert result == [0, 2, 4, 6, 8, 10, 12, 14, 16, 18]
    # 10 items / batch_size 4 = 3 batches (4, 4, 2)
    assert calls == [4, 4, 2]


async def test_batch_inference_preserves_order():
    """Results are returned in the same order as input."""

    def infer(batch: list[str]) -> list[str]:
        return [s.upper() for s in batch]

    items = ["a", "b", "c", "d", "e"]
    result = await batch_inference(items, infer, batch_size=2)
    assert result == ["A", "B", "C", "D", "E"]


async def test_batch_inference_batch_size_1():
    """batch_size=1 processes one item at a time."""

    def infer(batch: list[int]) -> list[int]:
        return [batch[0] + 100]

    result = await batch_inference([1, 2, 3], infer, batch_size=1)
    assert result == [101, 102, 103]
