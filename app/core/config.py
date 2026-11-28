"""Application configuration, read from environment variables and `.env`.

All settings have safe defaults so the app runs with no `.env` at all.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repository root, resolved from this file - works regardless of the current
# working directory and on paths containing spaces.
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Smart Campus Room Assistant"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    host: str = "127.0.0.1"
    port: int = 8000
    timezone: str = "Europe/Vienna"

    database_path: Path = Path("data/campus.db")
    # False = real use: only bookings people make are stored. True = add fake demo
    # bookings around "now" on every start (ghost-booking demo).
    demo_seed_bookings: bool = False

    sensor_mode: Literal["simulated", "ingest"] = "simulated"
    sensor_fallback_to_simulation: bool = False
    sensor_stale_after_seconds: int = Field(default=120, ge=1)
    # Empty = ingest endpoint disabled. Set your own value in .env.
    ingest_token: str = ""
    presence_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    # Flag a started booking as a possible no-show after this many minutes with nobody
    # detected. The booking stays active; it is not cancelled or released.
    no_show_grace_minutes: int = Field(default=20, ge=0)
    # Label stored on readings pushed to the ingest endpoint. "simulated_board" for
    # the simulated Velxio room board, "hardware" only for a real physical board.
    ingest_source_label: Literal["hardware", "simulated_board"] = "hardware"
    # Grace period before a booking nobody showed up for may be released. The room
    # board decides with its own copy (GHOST_GRACE_SECONDS in config.h); this value is
    # only used for seconds_until_ghost_release. Keep both equal (60 s for the demo).
    ghost_grace_seconds: int = Field(default=1200, ge=1)

    ai_provider: Literal["rule_based", "ollama"] = "rule_based"
    # Local Ollama server, only for AI_PROVIDER=ollama. No API key needed.
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_timeout_seconds: float = Field(default=30.0, gt=0)

    @property
    def resolved_database_path(self) -> Path:
        """Database path; relative paths are resolved against the repo root."""
        path = self.database_path
        return path if path.is_absolute() else PROJECT_ROOT / path


@lru_cache
def get_settings() -> Settings:
    return Settings()
