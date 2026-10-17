"""
Audio validation and normalization.

Responsibilities:
  - Probe an audio file with ffprobe to verify it's real audio.
  - Extract duration.
  - Normalize to 16 kHz mono PCM WAV with ffmpeg.

This module is deliberately synchronous. FastAPI runs sync handlers
in a threadpool; using `async def` here would not make subprocess
calls non-blocking — it would just move the blocking to the event
loop, which is worse.
"""

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings


class AudioError(Exception):
    """Base class for audio processing errors."""


class AudioProbeError(AudioError):
    """Raised when ffprobe cannot identify a file as audio."""


class AudioDurationError(AudioError):
    """Raised when audio exceeds the configured duration limit."""


class AudioNormalizationError(AudioError):
    """Raised when ffmpeg fails to produce the normalized output."""


@dataclass(frozen=True)
class AudioInfo:
    duration_seconds: float
    format_name: str
    codec_name: str
    sample_rate: int | None
    channels: int | None


def probe(path: str | Path) -> AudioInfo:
    """Run ffprobe on `path` and return audio metadata.

    Raises AudioProbeError if the file is not recognizable as audio.
    Raises AudioDurationError if it exceeds MAX_AUDIO_DURATION_MINUTES.
    """
    settings = get_settings()

    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-print_format", "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioProbeError(f"ffprobe invocation failed: {exc}") from exc

    if result.returncode != 0:
        raise AudioProbeError(
            f"ffprobe rejected file: {result.stderr.strip()[:200]}"
        )

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise AudioProbeError("ffprobe produced invalid JSON") from exc

    audio_stream = next(
        (s for s in data.get("streams", []) if s.get("codec_type") == "audio"),
        None,
    )
    if audio_stream is None:
        raise AudioProbeError("no audio stream found")

    try:
        duration = float(data.get("format", {}).get("duration", 0))
    except (TypeError, ValueError) as exc:
        raise AudioProbeError("could not determine duration") from exc

    if duration <= 0:
        raise AudioProbeError("zero-duration audio")

    max_seconds = settings.max_audio_duration_minutes * 60
    if duration > max_seconds:
        raise AudioDurationError(
            f"audio duration {duration:.1f}s exceeds limit "
            f"of {max_seconds}s"
        )

    return AudioInfo(
        duration_seconds=duration,
        format_name=str(data.get("format", {}).get("format_name", "")),
        codec_name=str(audio_stream.get("codec_name", "")),
        sample_rate=_as_int(audio_stream.get("sample_rate")),
        channels=_as_int(audio_stream.get("channels")),
    )


def normalize_to_wav(input_path: str | Path, output_path: str | Path) -> None:
    """Convert any audio file to 16 kHz mono PCM WAV.

    Raises AudioNormalizationError on ffmpeg failure.
    The output file is created with mode 0o600.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        result = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i", str(input_path),
                "-ar", "16000",
                "-ac", "1",
                "-c:a", "pcm_s16le",
                "-loglevel", "error",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioNormalizationError(
            f"ffmpeg invocation failed: {exc}"
        ) from exc

    if result.returncode != 0:
        raise AudioNormalizationError(
            f"ffmpeg failed: {result.stderr.strip()[:200]}"
        )

    # Never trust the process to set restrictive permissions.
    os.chmod(output_path, 0o600)


def _as_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None