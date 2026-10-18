"""
Tests for the transcription service stub.

Real Whisper integration tests arrive in Batch 4D.
"""

from pathlib import Path

import pytest

from app.services.transcription_service import (
    TRANSCRIPTION_MODEL_NAME,
    TranscriptionError,
    transcribe_audio,
)


def test_transcribe_returns_three_segments(tmp_path: Path) -> None:
    audio = tmp_path / "fake.wav"
    audio.write_bytes(b"fake audio bytes" * 100)

    result = transcribe_audio(audio)

    assert len(result.segments) == 3
    assert result.language == "en"
    assert "stub" in result.full_text.lower()


def test_transcribe_segments_are_ordered(tmp_path: Path) -> None:
    audio = tmp_path / "fake.wav"
    audio.write_bytes(b"x")

    result = transcribe_audio(audio)

    starts = [s.start_ms for s in result.segments]
    ends = [s.end_ms for s in result.segments]

    assert starts == sorted(starts)
    assert ends == sorted(ends)


def test_transcribe_missing_file_raises(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist.wav"
    with pytest.raises(TranscriptionError):
        transcribe_audio(missing)


def test_model_name_is_defined() -> None:
    assert isinstance(TRANSCRIPTION_MODEL_NAME, str)
    assert TRANSCRIPTION_MODEL_NAME != ""
    