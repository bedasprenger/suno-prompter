"""Analyse der Klavieraufnahme mit Gemini und Erzeugung von Titel, Style und Lyrics."""
from __future__ import annotations

import mimetypes
import time
from dataclasses import dataclass
from pathlib import Path

from google import genai
from google.genai import types

# Suno-Grenzen (Stand 2026, bei Bedarf anpassen)
MAX_TITLE = 80
MAX_STYLE = 1000
MAX_LYRICS = 5000

INLINE_LIMIT_BYTES = 15 * 1024 * 1024  # darüber wird die Datei-API genutzt

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "analyse": {
            "type": "object",
            "properties": {
                "tonart": {"type": "string"},
                "tempo_bpm": {"type": "integer"},
                "taktart": {"type": "string"},
                "stimmung": {"type": "string"},
                "form": {"type": "string"},
                "harmonik": {"type": "string"},
                "dauer_sekunden": {"type": "integer"},
            },
            "required": ["tonart", "tempo_bpm", "taktart", "stimmung", "form"],
        },
        "titel": {"type": "string"},
        "style": {"type": "string"},
        "lyrics": {"type": "string"},
        "hinweise": {"type": "string"},
    },
    "required": ["analyse", "titel", "style", "lyrics", "hinweise"],
}


@dataclass
class PromptResult:
    analyse: dict
    titel: str
    style: str
    lyrics: str
    hinweise: str


def _build_instruction(style_name: str, style_hint: str, custom_style: str,
                       instrumental: bool, language: str, extra: str) -> str:
    wunsch = custom_style.strip() or style_name
    hint = f" Typische Besetzung: {style_hint}." if style_hint else ""
    if instrumental:
        lyrics_rule = (
            "Das Stück bleibt instrumental. Schreibe in 'lyrics' KEINEN gesungenen Text, sondern nur "
            "Suno-Strukturtags in eckigen Klammern, die dem Verlauf der Aufnahme folgen, z. B. "
            "[Intro], [Verse], [Chorus], [Bridge], [Instrumental Break], [Outro], jeweils optional mit "
            "kurzer englischer Besetzungsangabe wie [Verse: brushed drums enter]. Ende mit [End]."
        )
    else:
        lyrics_rule = (
            f"Schreibe singbare Lyrics auf {language}, deren Silbenzahl und Phrasierung zur Melodie "
            "und Form der Aufnahme passen. Gliedere mit Suno-Strukturtags wie [Verse], [Chorus], "
            "[Bridge], [Outro]."
        )
    return f"""Du bist ein erfahrener Arrangeur und Experte für Suno-Prompts.
Höre dir die angehängte Klavieraufnahme genau an.

1. Analysiere: Tonart, Tempo (BPM), Taktart, Stimmung, Form/Abschnitte mit ungefähren Zeitpunkten, Harmonik, Dauer.
2. Entwirf eine Begleitung im Stil "{wunsch}".{hint} Das Klavier aus der Aufnahme bleibt das führende Instrument;
   die Begleitung muss Tonart, Tempo und Harmonik der Aufnahme respektieren.
3. Erzeuge daraus Felder für Suno (Custom Mode, hochgeladene Audiodatei):
   - 'titel': kurzer, passender Titel, höchstens {MAX_TITLE} Zeichen.
   - 'style': kommagetrennte ENGLISCHE Style-Beschreibung für Suno, höchstens {MAX_STYLE} Zeichen.
     Enthalte Genre, Besetzung, Tempo in BPM, Tonart, Stimmung, Produktionscharakter und den Hinweis,
     dass das Original-Klavier erhalten bleibt (z. B. "keep original piano"). Keine Künstlernamen.
   - 'lyrics': {lyrics_rule} Höchstens {MAX_LYRICS} Zeichen.
   - 'hinweise': 1 bis 3 Sätze auf Deutsch für den Nutzer, z. B. welche Suno-Funktion
     (Cover oder Add Instrumental) sich eignet und welche Einstellung (Audio Influence o. ä.) sinnvoll ist.
{('Zusätzliche Wünsche des Nutzers: ' + extra.strip()) if extra.strip() else ''}
Antworte ausschließlich im vorgegebenen JSON-Format."""


def _audio_part(client: genai.Client, path: Path):
    mime = mimetypes.guess_type(path.name)[0] or ("audio/wav" if path.suffix.lower() == ".wav" else "audio/mpeg")
    if path.suffix.lower() == ".mp3":
        mime = "audio/mp3"
    if path.stat().st_size <= INLINE_LIMIT_BYTES:
        return types.Part.from_bytes(data=path.read_bytes(), mime_type=mime)
    uploaded = client.files.upload(file=str(path), config=types.UploadFileConfig(mime_type=mime))
    for _ in range(60):
        state = getattr(uploaded.state, "name", str(uploaded.state))
        if state == "ACTIVE":
            return uploaded
        if state == "FAILED":
            raise RuntimeError("Gemini konnte die Audiodatei nicht verarbeiten.")
        time.sleep(2)
        uploaded = client.files.get(name=uploaded.name)
    raise TimeoutError("Gemini hat die Audiodatei nicht rechtzeitig verarbeitet.")


def analyze(api_key: str, model: str, audio_path: str, style_name: str, style_hint: str,
            custom_style: str = "", instrumental: bool = True, language: str = "Deutsch",
            extra: str = "") -> PromptResult:
    path = Path(audio_path)
    if path.suffix.lower() not in (".mp3", ".wav"):
        raise ValueError("Bitte eine MP3- oder WAV-Datei wählen.")
    client = genai.Client(api_key=api_key)
    audio = _audio_part(client, path)
    instruction = _build_instruction(style_name, style_hint, custom_style, instrumental, language, extra)
    response = client.models.generate_content(
        model=model,
        contents=[audio, instruction],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=RESPONSE_SCHEMA,
            temperature=0.8,
        ),
    )
    data = response.parsed if isinstance(response.parsed, dict) else None
    if data is None:
        import json
        data = json.loads(response.text)
    return PromptResult(
        analyse=data.get("analyse", {}),
        titel=data.get("titel", "")[:MAX_TITLE],
        style=data.get("style", "")[:MAX_STYLE],
        lyrics=data.get("lyrics", "")[:MAX_LYRICS],
        hinweise=data.get("hinweise", ""),
    )


def check_key(api_key: str, model: str) -> None:
    """Kurzer Test, ob Schlüssel und Modell funktionieren. Wirft bei Fehlern."""
    client = genai.Client(api_key=api_key)
    client.models.generate_content(model=model, contents="Antworte nur mit OK.")
