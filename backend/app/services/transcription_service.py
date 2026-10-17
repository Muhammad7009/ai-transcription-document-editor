"""
Transcription service.

In Batch 4C, `transcribe_audio` is a stub that returns a deterministic
placeholder transcript. Batch 4D replaces the body with a call to
faster-whisper.

The interface is stable: given an audio file path, return a transcript
plus segments. Callers (the worker) do not change when 4D lands.
"""

import uuid
from dataclasses import dataclass
from pathlib import Path


class TranscriptionError(Exception):
    """Raised when transcription of a specific file fails."""


@dataclass(frozen=True)
class SegmentResult:
    """One recognized text span."""

    start_ms: int
    end_ms: int
    text: str
    confidence: float | None


@dataclass(frozen=True)
class TranscriptResult:
    """The full result of transcribing one audio file."""

    language: str
    full_text: str
    segments: list[SegmentResult]


def transcribe_audio(
    audio_path: Path,
    language_hint: str | None = None,
) -> TranscriptResult:
    """Transcribe an audio file.

    In Batch 4C, this is a deterministic stub that produces three
    segments with recognizable text. Batch 4D replaces the body with
    a real faster-whisper call.

    Raises TranscriptionError on failure.
    """
    if not audio_path.exists():
        raise TranscriptionError(f"audio file not found: {audio_path}")

    # --- Stub content: three deterministic segments ---
    # The length is derived from the audio file's byte size so that
    # different files produce different fake transcripts. This is
    # clearly fake and easy to spot in the UI, which prevents confusion
    # with real Whisper output in 4D.

    size = audio_path.stat().st_size
    segments = [
        SegmentResult(
            start_ms=0,
            end_ms=1000,
            text="[stub transcript — Batch 4C placeholder]",
            confidence=None,
        ),
        SegmentResult(
            start_ms=1000,
            end_ms=2000,
            text=f"Audio file size: {size} bytes.",
            confidence=None,
        ),
        SegmentResult(
            start_ms=2000,
            end_ms=3000,
            text="Real transcription arrives in Batch 4D.",
            confidence=None,
        ),
    ]

    return TranscriptResult(
        language=language_hint or "en",
        full_text=" ".join(s.text for s in segments),
        segments=segments,
    )


# Marker used by the worker to attribute the transcript to a model.
# Batch 4D sets this to the actual Whisper model name.
TRANSCRIPTION_MODEL_NAME = "stub-4c"