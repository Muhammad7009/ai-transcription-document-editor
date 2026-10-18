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


def test_model_loads() -> None:
    """WhisperModel('small') instantiates without error.

    This loads the model weights from disk into memory. It will
    download them first if they're not cached — make sure the
    pre-download step has been run to avoid slow test runs.
    """
    from faster_whisper import WhisperModel

    model = WhisperModel(
        "small",
        device="cpu",
        compute_type="int8",
        download_root=os.environ["HF_HOME"],
    )

    assert model is not None
    del model


def test_model_files_exist_in_cache() -> None:
    """The model's files are on disk under HF_HOME."""
    cache = Path(os.environ["HF_HOME"])
    assert cache.exists(), f"HF_HOME does not exist: {cache}"

    bin_files = list(cache.rglob("*.bin"))
    config_files = list(cache.rglob("config.json"))

    assert bin_files, f"No model weights found under {cache}"
    assert config_files, f"No config.json found under {cache}"

    total_size = sum(f.stat().st_size for f in bin_files)
    print(
        f"\n[faster-whisper-small] weights: {len(bin_files)} files, "
        f"{total_size / 1_000_000:.1f} MB total"
    )