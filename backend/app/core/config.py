"""
Application configuration.

All settings are loaded from environment variables, with `.env` as a
fallback during local development. No secrets are hardcoded here.

Reference: https://docs.pydantic.dev/latest/concepts/pydantic_settings/
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings.

    Field names map to environment variable names case-insensitively.
    E.g. `app_name` reads `APP_NAME`.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application ---
    app_name: str = "ai-transcription-document-editor"
    app_env: str = "development"
    app_debug: bool = True
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # --- Security ---
    secret_key: str = "change-me"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # --- CORS ---
    cors_origins: str = "http://localhost:5173"

    # --- Database ---
    database_url: str = (
        "mysql+pymysql://user:password@localhost:3306/transcription_db"
    )

    # --- File storage (Phase 4+) ---
    upload_dir: str = "./uploads"
    export_dir: str = "./exports"
    max_upload_size_mb: int = 200
    max_audio_duration_minutes: int = 120

    # --- Machine learning (Phase 4+) ---
    whisper_model: str = "small"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"

    # --- Diarization (Phase 6+) ---
    huggingface_token: str = ""
    diarization_enabled: bool = False

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse the comma-separated CORS origins into a list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance.

    `lru_cache` means the `.env` file is read once per process. Tests
    that need different settings can clear the cache via
    `get_settings.cache_clear()`.
    """
    return Settings()