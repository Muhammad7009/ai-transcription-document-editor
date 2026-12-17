"""
Tests for the diarization service.

Uses synthetic 2-tone audio to test pipeline mechanics. Real-speech
accuracy requires fixture audio and is Phase 10 QA territory.

These tests load pyannote, which is slow on first run (~80s) but
cached afterward (~15s). Marked `slow` so `-m "not slow"` skips them.
"""

import os
import subprocess
from pathlib import Path

import pytest

from app.services.diarization_service import (
    DIARIZATION_MODEL_NAME,
    DiarizationError,
    diarize,
)


pytestmark = pytest.mark.skipif(
    not os.environ.get("HF_TOKEN"),
    reason="HF_TOKEN not set; diarization requires HF access",
)



@pytest.fixture(scope="module")
def two_speaker_audio(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Generate 6-second audio with 2 different tones.

    Whisper and pyannote will likely cluster these into the same
    speaker (they're synthetic). The test verifies pipeline mechanics,
    not speaker accuracy.
    """
    tmp_dir = tmp_path_factory.mktemp("diarization_audio")
    a = tmp_dir / "a.wav"
    b = tmp_dir / "b.wav"
    out = tmp_dir / "two-speakers.wav"

    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi",
         "-i", "sine=frequency=200:duration=3",
         "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(a)],
        check=True, capture_output=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi",
         "-i", "sine=frequency=800:duration=3",
         "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(b)],
        check=True, capture_output=True,
    )

    # Concatenate via ffmpeg concat demuxer
    concat_file = tmp_dir / "concat.txt"
    concat_file.write_text(f"file '{a}'\nfile '{b}'\n")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
         "-i", str(concat_file),
         "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(out)],
        check=True, capture_output=True,
    )

    return out


def test_model_name_is_defined() -> None:
    assert isinstance(DIARIZATION_MODEL_NAME, str)
    assert DIARIZATION_MODEL_NAME != ""


def test_diarize_missing_file_raises(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist.wav"
    with pytest.raises(DiarizationError):
        diarize(missing)



@pytest.mark.slow
@pytest.mark.skipif(
    os.environ.get("DIARIZATION_ENABLED", "false").lower() != "true",
    reason="DIARIZATION_ENABLED is not true in this environment",)

@pytest.mark.slow
def test_diarize_two_speakers(two_speaker_audio: Path) -> None:
    """Run diarization on synthetic 2-tone audio.

    Verifies:
      - The pipeline runs without error
      - Output is well-formed (non-negative timings, non-empty
        speaker strings)
      - Segments are sorted by start_ms
    """
    segments = diarize(two_speaker_audio)

    assert isinstance(segments, list)

    for seg in segments:
        assert seg.start_ms >= 0
        assert seg.end_ms > seg.start_ms
        assert isinstance(seg.speaker, str)
        assert len(seg.speaker) > 0

    starts = [s.start_ms for s in segments]
    assert starts == sorted(starts)