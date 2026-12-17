"""
Verifies that faster-whisper is installed and the 'small' model is
available at the expected cache path.

This does NOT run transcription. It only checks:
  - the Python package imports
  - a WhisperModel can be instantiated
  - the model's files exist in the HF_HOME cache

If the model isn't pre-downloaded, this test will download it on
first run. That's acceptable in the container but makes the test
slow (~2-5 min). The pre-download step before this test avoids that.
"""

import os
from pathlib import Path


def test_faster_whisper_imports() -> None:
    """Package is installed and importable."""
    import faster_whisper  # noqa: F401


def test_ctranslate2_imports() -> None:
    """The compiled backend is present (the hard part of the install)."""
    import ctranslate2  # noqa: F401

    assert hasattr(ctranslate2, "__version__")


def test_hf_home_is_set() -> None:
    """HF_HOME should be /app/hf_cache (set by Dockerfile)."""
    assert os.environ.get("HF_HOME") == "/app/hf_cache"


def _model_id() -> str:
    return os.environ.get("WHISPER_MODEL", "small")


def test_model_loads() -> None:
    from faster_whisper import WhisperModel

    model_id = _model_id()
    if os.path.isdir(model_id):
        model = WhisperModel(model_id, device="cpu", compute_type="int8")
    else:
        model = WhisperModel(
            model_id,
            device="cpu",
            compute_type="int8",
            download_root=os.environ["HF_HOME"],
        )
    assert model is not None
    del model


def test_model_files_exist_in_cache() -> None:
    model_id = _model_id()
    root = Path(model_id) if os.path.isdir(model_id) else Path(os.environ["HF_HOME"])
    assert root.exists(), f"Model root does not exist: {root}"
    bin_files = list(root.rglob("*.bin"))
    assert bin_files, f"No model weights found under {root}"