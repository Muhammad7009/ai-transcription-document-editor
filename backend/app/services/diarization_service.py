"""
Speaker diarization service using pyannote.audio.

Wraps pyannote's speaker-diarization-3.1 pipeline with:
  - A compatibility shim for huggingface-hub 0.23.x (which pyannote
    3.3.2 requires but has an outdated keyword)
  - Lazy loading via lru_cache (model load is ~80s first time, ~15s
    cached)
  - Input/output in our own types (transcribe service uses the same
    pattern)

The pipeline runs on CPU, uses ~170 MB RSS over the torch baseline.
"""

import logging
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

# ----------------------------------------------------------------------
# Compatibility shim: pyannote 3.3.2 calls hf_hub_download with
# use_auth_token=, which huggingface-hub >= 0.24 removed. We pin
# huggingface-hub<0.24, but even on 0.23.5 the parameter path is broken
# in some pyannote versions. The shim translates the keyword before
# huggingface_hub sees it.
#
# Must run BEFORE importing pyannote.audio so that pyannote's own
# `from huggingface_hub import hf_hub_download` binds the shim.
# ----------------------------------------------------------------------

import huggingface_hub as _hfh

_orig_hf_hub_download = _hfh.hf_hub_download
_orig_snapshot_download = _hfh.snapshot_download


def _compat_hf_hub_download(*args, **kwargs):
    if "use_auth_token" in kwargs:
        kwargs["token"] = kwargs.pop("use_auth_token")
    # Force shared cache for *every* download (top-level config + inner
    # segmentation/embedding models). Without this, inner Model.from_pretrained
    # calls fall back to huggingface_hub's default resolution and the big
    # segmentation model gets re-downloaded on every worker start.
    if "cache_dir" not in kwargs:
        kwargs["cache_dir"] = os.path.join(
            os.environ.get("HF_HOME", "/app/hf_cache"), "hub"
        )
    return _orig_hf_hub_download(*args, **kwargs)


def _compat_snapshot_download(*args, **kwargs):
    if "use_auth_token" in kwargs:
        kwargs["token"] = kwargs.pop("use_auth_token")
    if "cache_dir" not in kwargs:
        kwargs["cache_dir"] = os.path.join(
            os.environ.get("HF_HOME", "/app/hf_cache"), "hub"
        )
    return _orig_snapshot_download(*args, **kwargs)

_hfh.hf_hub_download = _compat_hf_hub_download
_hfh.snapshot_download = _compat_snapshot_download

# Now it's safe to import pyannote
from pyannote.audio import Pipeline  # noqa: E402

log = logging.getLogger(__name__)


class DiarizationError(Exception):
    """Raised when diarization fails."""


@dataclass(frozen=True)
class DiarizationSegment:
    """A speaker-attributed time span."""

    start_ms: int
    end_ms: int
    speaker: str


def _model_name() -> str:
    return os.environ.get(
        "DIARIZATION_MODEL", "pyannote/speaker-diarization-3.1"
    )


def _hf_token() -> str | None:
    return os.environ.get("HF_TOKEN") or None


@lru_cache(maxsize=1)
def _get_pipeline() -> Pipeline:
    """Load the pyannote pipeline once per process.

    First call downloads/loads the model (~80s including ~32 MB
    download). Subsequent calls return the cached pipeline.
    """
    model_name = _model_name()
    token = _hf_token()

    if not token:
        raise DiarizationError(
            "HF_TOKEN is required for pyannote model access"
        )

    log.info("loading pyannote pipeline model=%s", model_name)
    try:
        # Explicit cache_dir → force pyannote to use the shared HF cache
        # volume. Without this, some pyannote/hf-hub paths resolve to
        # ephemeral container storage, so models get re-downloaded on
        # every worker restart (6+ min load per job).
        hf_home = os.environ.get("HF_HOME", "/app/hf_cache")
        cache_dir = os.path.join(hf_home, "hub")

        pipeline = Pipeline.from_pretrained(
            model_name,
            use_auth_token=token,
            cache_dir=cache_dir,
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("failed to load pyannote pipeline")
        raise DiarizationError(f"pipeline load failed: {exc}") from exc

    import torch

    pipeline.to(torch.device("cpu"))
    log.info("pyannote pipeline loaded")
    return pipeline


def reset_pipeline_cache() -> None:
    """Clear the pipeline cache. Used in tests to free memory."""
    _get_pipeline.cache_clear()


def diarize(audio_path: Path) -> list[DiarizationSegment]:
    """Run diarization on an audio file.

    The audio is expected to be 16 kHz mono WAV (produced by the upload
    endpoint's ffmpeg normalization).

    Returns a list of DiarizationSegment sorted by start_ms.
    Raises DiarizationError on failure.
    """
    audio_path = Path(audio_path)
    if not audio_path.exists():
        raise DiarizationError(f"audio file not found: {audio_path}")

    try:
        pipeline = _get_pipeline()
    except DiarizationError:
        raise
    except Exception as exc:  # noqa: BLE001
        log.exception("unexpected pipeline error")
        raise DiarizationError(f"pipeline unavailable: {exc}") from exc

    try:
        annotation = pipeline(str(audio_path))
    except Exception as exc:  # noqa: BLE001
        log.exception("diarization inference failed for %s", audio_path)
        raise DiarizationError(f"inference failed: {exc}") from exc

    # pyannote returns an Annotation; iterate to get (turn, speaker).
    segments: list[DiarizationSegment] = []
    for turn, _, speaker in annotation.itertracks(yield_label=True):
        segments.append(
            DiarizationSegment(
                start_ms=int(turn.start * 1000),
                end_ms=int(turn.end * 1000),
                speaker=str(speaker),
            )
        )

    segments.sort(key=lambda s: s.start_ms)
    return segments


DIARIZATION_MODEL_NAME = "pyannote/speaker-diarization-3.1"