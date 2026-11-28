"""Pfade und Einstellungen. Alles liegt unter %APPDATA%\\SunoPrompter."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "SunoPrompter"


def app_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def browser_profile_dir() -> Path:
    """Eigenes Browserprofil nur für Suno. Hier bleibt die Suno-Anmeldung gespeichert."""
    path = app_dir() / "suno-browserprofil"
    path.mkdir(parents=True, exist_ok=True)
    return path


SETTINGS_FILE = "einstellungen.json"


@dataclass
class Settings:
    gemini_model: str = "auto"  # "auto" = neuestes verfügbares Flash-Modell
    browser_channel: str = "msedge"  # "msedge" ist auf Windows 11 vorinstalliert, alternativ "chrome"
    browser_path: str = ""  # optional: voller Pfad zu msedge.exe / chrome.exe
    lyrics_language: str = "Deutsch"
    last_style: str = "Jazz-Trio"  # alt, nicht mehr benutzt
    last_genre: str = "Funk"
    last_substyle: str = "70s Funk"
    last_dir: str = ""
    # Optional eigene CSS/Text-Selektoren für Suno, falls Suno die Seite umbaut
    suno_selectors: dict = field(default_factory=dict)

    @classmethod
    def load(cls) -> "Settings":
        path = app_dir() / SETTINGS_FILE
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self) -> None:
        path = app_dir() / SETTINGS_FILE
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
