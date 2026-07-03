from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from engine.payload import Payload, Segment


def test_payload_is_frozen():
    p = Payload(video_path=Path("x.mp4"))
    with pytest.raises(FrozenInstanceError):
        p.video_path = Path("y.mp4")  # type: ignore[misc]


def test_evolve_returns_new_instance():
    p = Payload(video_path=Path("x.mp4"))
    p2 = p.evolve(source_language="fr")
    assert p2.source_language == "fr"
    assert p.source_language == "en"  # original unchanged
    assert p2 is not p


def test_segment_evolve():
    s = Segment(index=0, start=0.0, end=1.0, text="hi")
    s2 = s.evolve(translated_text="salut")
    assert s2.translated_text == "salut"
    assert s.translated_text == ""


def test_payload_defaults():
    p = Payload()
    assert p.segments == ()
    assert p.source_language == "en"
    assert p.meta == {}


def test_segments_are_tuple():
    segs = (Segment(index=0, start=0.0, end=1.0), Segment(index=1, start=1.0, end=2.0))
    p = Payload(segments=segs)
    assert isinstance(p.segments, tuple)
    assert len(p.segments) == 2
