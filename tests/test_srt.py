from engine._srt import merge_translated, parse_srt
from engine.payload import Segment

_SAMPLE_SRT = """1
00:00:01,000 --> 00:00:03,500
Hello world

2
00:00:04,000 --> 00:00:06,200
Second segment here
"""

_TRANSLATED_SRT = """1
00:00:01,000 --> 00:00:03,500
Hola mundo

2
00:00:04,000 --> 00:00:06,200
Segundo segmento
"""


def test_parse_srt(tmp_path):
    p = tmp_path / "source.srt"
    p.write_text(_SAMPLE_SRT)
    segs = parse_srt(p)
    assert len(segs) == 2
    assert segs[0].index == 0
    assert segs[0].start == 1.0
    assert segs[0].end == 3.5
    assert segs[0].text == "Hello world"
    assert segs[1].index == 1
    assert segs[1].start == 4.0
    assert segs[1].end == 6.2
    assert segs[1].text == "Second segment here"


def test_parse_srt_empty(tmp_path):
    p = tmp_path / "empty.srt"
    p.write_text("")
    assert parse_srt(p) == []


def test_merge_translated(tmp_path):
    source = [
        Segment(index=0, start=1.0, end=3.5, text="Hello world"),
        Segment(index=1, start=4.0, end=6.2, text="Second segment here"),
    ]
    tp = tmp_path / "translated.srt"
    tp.write_text(_TRANSLATED_SRT)
    merged = merge_translated(source, tp)
    assert merged[0].translated_text == "Hola mundo"
    assert merged[1].translated_text == "Segundo segmento"
    # Original text preserved
    assert merged[0].text == "Hello world"


def test_merge_translated_fewer_cues(tmp_path):
    source = [
        Segment(index=0, start=0.0, end=1.0, text="first"),
        Segment(index=1, start=1.0, end=2.0, text="second"),
    ]
    tp = tmp_path / "t.srt"
    tp.write_text("1\n00:00:00,000 --> 00:00:01,000\nonly one\n")
    merged = merge_translated(source, tp)
    assert merged[0].translated_text == "only one"
    # Unmatched segment falls back to original text
    assert merged[1].translated_text == "second"
