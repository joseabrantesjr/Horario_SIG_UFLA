"""Configuracao por variaveis de ambiente SIGAGENDA_* (guia, Secao 4.6)."""
from __future__ import annotations
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path


def default_data_dir() -> Path:
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "sigagenda"
    if sys.platform.startswith("win"):
        return Path(os.environ.get("APPDATA", home)) / "sigagenda"
    return Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share")) / "sigagenda"


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("SIGAGENDA_DATA_DIR", default_data_dir())))
    port: int = int(os.environ.get("SIGAGENDA_PORT", "0"))
    log_level: str = os.environ.get("SIGAGENDA_LOG_LEVEL", "INFO")
    sig_base_url: str = os.environ.get("SIGAGENDA_SIG_BASE_URL", "https://sig.ufla.br")
    google_client_id: str = os.environ.get("SIGAGENDA_GOOGLE_CLIENT_ID", "")
    google_client_secret: str = os.environ.get("SIGAGENDA_GOOGLE_CLIENT_SECRET", "")

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.data_dir, 0o700)
        except OSError:
            pass

    @property
    def db_path(self) -> Path:
        return self.data_dir / "sigagenda.db"
