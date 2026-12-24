"""
Tests for the real transcription service.

Uses 2-second synthetic silence generated via ffmpeg. Silence tests
the pipeline mechanics (model loads, no crash, valid shape) without
depending on speech-recognition accuracy.

The model load is expensive (~30-60s on first call). This test file
pays that cost once; subsequent test runs are fast because the model
is cached in memory.

Real-speech accuracy tests would require fixture audio files. That's
a Phase 10 QA concern, not 4D-2.
"""

import subprocess
from pathlib import Path

import pytest

from app.services.transcription_service import (
    TRANSCRIPTION_MODEL_NAME,
    TranscriptionError,
    transcribe_audio,
)


@pytest.fixture(scope="module")
def silent_audio(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Generate a 2-second silent WAV file once per module."""
    tmp_dir = tmp_path_factory.mktemp("audio")
    out = tmp_dir / "silent.wav"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", "anullsrc=channel_layout=mono:sample_rate=16000",
            "-t", "2",
            "-ar", "16000",
            "-ac", "1",
            "-c:a", "pcm_s16le",
            str(out),
        ],
        check=True,
        capture_output=True,
    )
    return out


def test_model_name_is_real_implementation() -> None:
    """The constant identifies the real backend, not the stub."""
    assert TRANSCRIPTION_MODEL_NAME == "faster-whisper-small"


def test_transcribe_missing_file_raises(tmp_path: Path) -> None:
    """A missing file raises before the model is touched."""
    missing = tmp_path / "does-not-exist.wav"
    with pytest.raises(TranscriptionError):
        transcribe_audio(missing)


@pytest.mark.slow
def test_transcribe_silent_audio(silent_audio: Path) -> None:
    """Transcribing silence returns a valid, non-crashing result.

    Silence may produce zero segments (VAD filters it) or segments
    with empty/whitespace text (which we skip). Either is valid.

    Loads the model — slow on first run. Marked `slow` so it can be
    deselected with `-m "not slow"` when iterating quickly.
    """
    result = transcribe_audio(silent_audio)

    assert isinstance(result.language, str)
    assert len(result.language) > 0

    assert isinstance(result.segments, list)

    for seg in result.segments:
        assert seg.start_ms >= 0
        assert seg.end_ms >= seg.start_ms
        assert isinstance(seg.text, str)
        assert len(seg.text) > 0
        if seg.confidence is not None:
            assert 0.0 <= seg.confidence <= 1.0

    if result.segments:
        assert result.full_text
    else:
        assert result.full_text == ""# ----------------------------------------------------------------------
# Segment merging (post-processing)
# ----------------------------------------------------------------------

def test_merge_joins_adjacent_short_segments(monkeypatch) -> None:
    from app.services.transcription_service import (
        SegmentResult,
        _merge_segments,
    )

    monkeypatch.setenv("TRANSCRIPTION_MAX_SEGMENT_SECONDS", "15")
    monkeypatch.setenv("TRANSCRIPTION_MAX_SEGMENT_GAP_MS", "1500")

    segs = [
        SegmentResult(0, 5000, "one", 0.9),
        SegmentResult(5200, 10000, "two", 0.8),
        SegmentResult(10200, 15000, "three", 0.7),
    ]
    out = _merge_segments(segs)

    assert len(out) == 1
    assert out[0].start_ms == 0
    assert out[0].end_ms == 15000
    assert out[0].text == "one two three"
    assert out[0].confidence is not None


def test_merge_respects_gap(monkeypatch) -> None:
    from app.services.transcription_service import (
        SegmentResult,
        _merge_segments,
    )

    monkeypatch.setenv("TRANSCRIPTION_MAX_SEGMENT_SECONDS", "30")
    monkeypatch.setenv("TRANSCRIPTION_MAX_SEGMENT_GAP_MS", "1000")

    segs = [
        SegmentResult(0, 5000, "one", None),
        SegmentResult(8000, 12000, "two", None),  # 3 s gap > 1 s
    ]
    out = _merge_segments(segs)
    assert len(out) == 2


def test_merge_respects_max_span(monkeypatch) -> None:
    from app.services.transcription_service import (
        SegmentResult,
        _merge_segments,
    )

    monkeypatch.setenv("TRANSCRIPTION_MAX_SEGMENT_SECONDS", "10")
    monkeypatch.setenv("TRANSCRIPTION_MAX_SEGMENT_GAP_MS", "1500")

    segs = [
        SegmentResult(0, 6000, "one", None),
        SegmentResult(6500, 11000, "two", None),    # 11 s span > 10 s -> split
        SegmentResult(11500, 16000, "three", None),  # 9.5 s from 6.5 -> merges with two
    ]
    out = _merge_segments(segs)

    assert len(out) == 2
    assert out[0].text == "one"
    assert out[1].text == "two three"


def test_merge_empty() -> None:
    from app.services.transcription_service import _merge_segments

    assert _merge_segments([]) == []
