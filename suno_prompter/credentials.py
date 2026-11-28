"""Sichere Ablage des Gemini-API-Schlüssels in der Windows-Anmeldeinformationsverwaltung.

Für Suno wird kein Passwort gespeichert: Die Anmeldung bleibt im eigenen
Browserprofil (siehe config.browser_profile_dir) erhalten.
"""
from __future__ import annotations

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

SERVICE = "SunoPrompter"
GEMINI_ENTRY = "gemini_api_key"


def get_gemini_key() -> str | None:
    try:
        return keyring.get_password(SERVICE, GEMINI_ENTRY)
    except KeyringError:
        return None


def set_gemini_key(key: str) -> None:
    keyring.set_password(SERVICE, GEMINI_ENTRY, key.strip())


def delete_gemini_key() -> None:
    try:
        keyring.delete_password(SERVICE, GEMINI_ENTRY)
    except PasswordDeleteError:
        pass
