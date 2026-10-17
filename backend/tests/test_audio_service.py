"""
Tests for audio validation and normalization.

These use real ffmpeg/ffprobe — no mocks. Synthetic audio is generated
at test time via ffmpeg's lavfi source, so no fixture binaries are
committed to the repo.
"""

import subprocess
from pathlib import Path

import pytest

from app.services.audio_service import (
    AudioNormalizationError,
    AudioProbeError,
    normalize_to_wav,
    probe,
)


@pytest.fixture
def valid_wav(tmp_path: Path) -> Path:
    """Generate a 1-second 440 Hz sine wave WAV file via ffmpeg."""
    out = tmp_path / "sine.wav"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", "sine=frequency=440:duration=1",
            "-ar", "16000",
            "-ac", "1",
            "-c:a", "pcm_s16le",
            str(out),
        ],
        check=True,
        capture_output=True,
    )
    return out


def test_probe_valid_wav(valid_wav: Path) -> None:
    info = probe(valid_wav)
    assert 0.9 <= info.duration_seconds <= 1.1
    assert info.codec_name == "pcm_s16le"
    assert info.sample_rate == 16000
    assert info.channels == 1


def test_probe_rejects_non_audio(tmp_path: Path) -> None:
    fake = tmp_path / "fake.wav"
    fake.write_bytes(b"this is not audio at all, just text bytes")
    with pytest.raises(AudioProbeError):
        probe(fake)


def test_probe_rejects_empty(tmp_path: Path) -> None:
    empty = tmp_path / "empty.wav"
    empty.write_bytes(b"")
    with pytest.raises(AudioProbeError):
        probe(empty)


def test_normalize_creates_16k_mono(valid_wav: Path, tmp_path: Path) -> None:
    out = tmp_path / "normalized.wav"
    normalize_to_wav(valid_wav, out)
    assert out.exists()
    info = probe(out)
    assert info.sample_rate == 16000
    assert info.channels == 1
    assert info.codec_name == "pcm_s16le"


def test_normalize_rejects_garbage(tmp_path: Path) -> None:
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"not audio")
    out = tmp_path / "out.wav"
    with pytest.raises(AudioNormalizationError):
        normalize_to_wav(bad, out)