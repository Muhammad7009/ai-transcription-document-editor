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
        assert result.full_text == ""