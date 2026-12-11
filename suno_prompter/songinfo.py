"""Songinfo aus dem Beda Stil-Komponisten.

Der Stil-Komponist legt neben die Audiodatei (z. B. ``lied.wav``) eine ``lied.songinfo.json`` mit den
gesicherten Fakten des Stücks: Tonart, Tempo, Takt, Stil, Feel und Form mit den Akkorden pro Takt.
Ist sie vorhanden, muss Gemini diese Werte nicht erraten: sie werden der Anweisung als verbindliche
Fakten mitgegeben, und Tempo und Stil werden in der Oberfläche vorbelegt.
"""
from __future__ import annotations

import json
from pathlib import Path

FORMAT_PREFIX = "beda-songinfo/"

# Stil des Stücks -> passende Begleitung (Genre, Unterstil) aus styles.GENRES
GENRE_FOR_STYLE = {
    "pop": ("Pop", "Pop-Band"),
    "rock": ("Rock", "Classic Rock"),
    "piano ballad": ("Rock", "Rock-Ballade"),
    "blues / funk": ("Funk", "70s Funk"),
    "jazz": ("Jazz", "Swing-Trio (ohne Klavier)"),
}


def path_for(audio_path: str | Path) -> Path:
    p = Path(audio_path)
    return p.with_name(p.stem + ".songinfo.json")


def load(audio_path: str | Path | None) -> dict | None:
    """Liest die Songinfo neben der Audiodatei; None, wenn keine (gültige) vorhanden ist."""
    if not audio_path:
        return None
    p = path_for(audio_path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not str(data.get("format", "")).startswith(FORMAT_PREFIX):
        return None
    return data


def suggested_genre(info: dict | None) -> tuple[str, str] | None:
    if not info:
        return None
    style = str(info.get("style", "")).lower()
    feel = str(info.get("feel", "")).lower()
    if style == "jazz" and "triplet" in feel:
        return ("Jazz", "Ballade")
    if style == "blues / funk" and ("swing" in feel or "triplet" in feel):
        return ("Blues / Country / Folk", "Chicago Blues")
    return GENRE_FOR_STYLE.get(style)


def summary(info: dict) -> str:
    """Kurzzeile für die Oberfläche."""
    return (f"{info.get('key_de') or info.get('key', '?')} · {info.get('tempo_bpm', '?')} BPM · "
            f"{info.get('time_signature', '4/4')} · {info.get('style', '')}, {info.get('feel', '')}")


def facts_text(info: dict) -> str:
    """Verbindliche Fakten für die Gemini-Anweisung (deutsch, Akkorde pro Takt)."""
    lines = [
        "GESICHERTE FAKTEN ZUR AUFNAHME (aus der Notendatei, nicht geschätzt – diese Werte gelten, "
        "auch wenn das Hören etwas anderes nahelegt):",
        f"- Titel: {info.get('title', '')}",
        f"- Tonart: {info.get('key', '')}",
        f"- Tempo: {info.get('tempo_bpm', '')} BPM (Grundtempo; Ritardandi/Accelerandi sind Ausdruck, "
        "die Begleitung hält das Grundtempo)",
        f"- Taktart: {info.get('time_signature', '4/4')}",
        f"- Stil des Klavierstücks: {info.get('style', '')}, Feel: {info.get('feel', '')}",
        f"- Dauer: etwa {info.get('duration_s', '')} Sekunden",
        "- Form mit Akkorden (ein Eintrag pro Takt, zwei Akkorde = halber Takt je Akkord):",
    ]
    for sec in info.get("sections", []):
        chords = " | ".join(str(c) for c in sec.get("chords", []))
        lines.append(f"  [{sec.get('part', sec.get('name', ''))}] {sec.get('name', '')}, "
                     f"{sec.get('bars', '?')} Takte: {chords}")
    lines.append("Übernimm genau diese Form (gleiche Abschnitte, Reihenfolge und Taktzahlen) in die "
                 "Strukturtags und nenne Tempo, Tonart und Taktart im Style-Feld.")
    return "\n".join(lines)
