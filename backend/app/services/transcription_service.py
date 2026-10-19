"""
Transcription service.

Uses faster-whisper (CTranslate2 backend) with the `small` model by
default, CPU int8. This is the real implementation. Batch 4D-1 set up
the infrastructure; Batch 4D-2 enables it.

The interface is stable:

    transcribe_audio(path, language_hint=None) -> TranscriptResult

The worker and the API layer depend on this signature, not on the
implementation. When we upgrade the model or swap libraries, only
this file changes.
"""

import logging
import math
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

log = logging.getLogger(__name__)


class TranscriptionError(Exception):
    """Raised when transcription of a specific file fails."""


@dataclass(frozen=True)
class SegmentResult:
    """One recognized text span.

    Timestamps are in milliseconds. Empty segments (no speech) are
    not returned — the caller receives only segments with text.
    """

    start_ms: int
    end_ms: int
    text: str
    confidence: float | None


@dataclass(frozen=True)
class TranscriptResult:
    """Full result of transcribing one audio file."""

    language: str
    full_text: str
    segments: list[SegmentResult]


# ----------------------------------------------------------------------
# Model loading (process-wide singleton)
# ----------------------------------------------------------------------

def _model_name() -> str:
    """Read the model name from environment, fallback to 'small'."""
    return os.environ.get("WHISPER_MODEL", "small")


def _device() -> str:
    return os.environ.get("WHISPER_DEVICE", "cpu")


def _compute_type() -> str:
    return os.environ.get("WHISPER_COMPUTE_TYPE", "int8")


@lru_cache(maxsize=1)
def _get_model():
    """Return a process-wide WhisperModel singleton.

    Loading the model takes 30–60s on CPU (quantization) but only
    happens once per process. Subsequent transcriptions reuse it.

    Raises ImportError if faster-whisper isn't installed, or a
    runtime error if the model can't be loaded.
    """
    from faster_whisper import WhisperModel  # local import to avoid
    # loading the heavy dependency for tests that don't need it

    name = _model_name()
    device = _device()
    compute_type = _compute_type()

    log.info(
        "loading faster-whisper model name=%s device=%s compute_type=%s",
        name,
        device,
        compute_type,
    )

    try:
        model = WhisperModel(
            name,
            device=device,
            compute_type=compute_type,
            download_root=os.environ.get("HF_HOME"),
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("failed to load whisper model")
        raise TranscriptionError(f"model load failed: {exc}") from exc

    log.info("whisper model loaded")
    return model


def reset_model_cache() -> None:
    """Clear the model cache. Used in tests to free memory."""
    _get_model.cache_clear()


# ----------------------------------------------------------------------
# Transcription
# ----------------------------------------------------------------------

def transcribe_audio(
    audio_path: Path,
    language_hint: str | None = None,
) -> TranscriptResult:
    """Transcribe an audio file.

    The audio is expected to be 16 kHz mono PCM WAV (guaranteed by
    the upload endpoint's ffmpeg normalization).

    Raises TranscriptionError on failure.
    """
    audio_path = Path(audio_path)
    if not audio_path.exists():
        raise TranscriptionError(f"audio file not found: {audio_path}")

    try:
        model = _get_model()
    except ImportError as exc:
        raise TranscriptionError(
            f"faster-whisper not available: {exc}"
        ) from exc

    try:
        segments_iter, info = model.transcribe(
            str(audio_path),
            language=language_hint,
            beam_size=5,
            vad_filter=True,
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("whisper transcribe() failed for %s", audio_path)
        raise TranscriptionError(
            f"transcription failed: {exc}"
        ) from exc

    # Consume the generator into a list. Model returns a generator;
    # iterating triggers actual inference.
    result_segments: list[SegmentResult] = []
    texts: list[str] = []

    try:
        for seg in segments_iter:
            text = (seg.text or "").strip()
            if not text:
                # Skip empty segments (Whisper may emit "" for pure
                # noise; not useful to persist)
                continue

            result_segments.append(
                SegmentResult(
                    start_ms=int(seg.start * 1000),
                    end_ms=int(seg.end * 1000),
                    text=text,
                    confidence=_logprob_to_confidence(
                        getattr(seg, "avg_logprob", None)
                    ),
                )
            )
            texts.append(text)
    except Exception as exc:  # noqa: BLE001
        log.exception("error while iterating segments for %s", audio_path)
        raise TranscriptionError(
            f"segment iteration failed: {exc}"
        ) from exc

    full_text = " ".join(texts).strip()

    # info.language is the detected language. If language_hint was
    # passed, faster-whisper will still report it in info.language.
    detected_language = getattr(info, "language", None) or (
        language_hint or "unknown"
    )

    return TranscriptResult(
        language=detected_language,
        full_text=full_text,
        segments=result_segments,
    )


def _logprob_to_confidence(avg_logprob: float | None) -> float | None:
    """Map Whisper's avg_logprob to a rough [0, 1] confidence.

    avg_logprob is the mean log-probability per token, typically in
    [-2, 0]. exp(avg_logprob) gives a number in (0, 1].

    This is a **heuristic**, not a calibrated probability. It's
    useful for relative comparison between segments, not absolute
    trust. Documented in docs/architecture.md.
    """
    if avg_logprob is None:
        return None
    try:
        val = math.exp(float(avg_logprob))
    except (TypeError, ValueError, OverflowError):
        return None
    # Clamp to [0, 1] defensively — exp() of a positive number could
    # exceed 1, though avg_logprob is always ≤ 0 in practice.
    return max(0.0, min(1.0, val))


TRANSCRIPTION_MODEL_NAME = "faster-whisper-small"