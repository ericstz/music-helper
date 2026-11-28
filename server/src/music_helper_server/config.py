"""Settings, from environment variables (prefix MH_) or server/.env (gitignored)."""

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "MusicHelper"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MH_", env_file=".env", extra="ignore")

    # 0.0.0.0 so the tablet can reach it on the LAN (firewall rule: story A1)
    host: str = "0.0.0.0"
    port: int = 8443
    data_dir: Path = _default_data_dir()


@lru_cache
def get_settings() -> Settings:
    return Settings()
