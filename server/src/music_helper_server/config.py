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
    # model weights, downloaded by scripts/fetch-models.ps1 (gitignored)
    models_dir: Path = Path(__file__).resolve().parents[2] / "models"
    # the tablet web app, built by `npm --prefix web run build`; served at / when present
    web_dist: Path = Path(__file__).resolve().parents[3] / "web" / "dist"
    # MIDI keyboard: the input port whose name contains this (Roland JUNO-DS88: "JUNO-DS")
    midi_port: str = "JUNO"
    midi_enabled: bool = True

    @property
    def cert_files(self) -> tuple[Path, Path] | None:
        """(certificate, key) written by scripts/make-cert.ps1, or None (then the server uses HTTP)."""
        cert, key = (
            self.data_dir / "certs" / "server.pem",
            self.data_dir / "certs" / "server-key.pem",
        )
        return (cert, key) if cert.exists() and key.exists() else None

    @property
    def btc_weights(self) -> Path:
        return self.models_dir / "btc" / "btc_model_large_voca.pt"

    @property
    def beat_this_checkpoint(self) -> Path:
        return self.models_dir / "beat_this" / "final0.ckpt"


@lru_cache
def get_settings() -> Settings:
    return Settings()
