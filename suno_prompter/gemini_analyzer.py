"""Analyse der Klavieraufnahme mit Gemini und Erzeugung von Titel, Style und Lyrics."""
from __future__ import annotations

import json
import mimetypes
import re
import time
from dataclasses import dataclass
from pathlib import Path

from google import genai
from google.genai import errors, types

from . import songinfo

AUTO = "auto"
# Werden probiert, wenn das eingestellte Modell nicht (mehr) verfügbar ist.
FALLBACK_MODELS = ["gemini-3.8-flash", "gemini-3-flash", "gemini-2.5-flash"]


class KeyInvalid(Exception):
    """Der API-Schlüssel wird von Google abgelehnt."""


class ModelUnavailable(Exception):
    """Kein passendes Gemini-Modell erreichbar."""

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
        "exclude": {"type": "string"},
        "hinweise": {"type": "string"},
    },
    "required": ["analyse", "titel", "style", "lyrics", "exclude", "hinweise"],
}


@dataclass
class PromptResult:
    analyse: dict
    titel: str
    style: str
    lyrics: str
    hinweise: str
    modell: str = ""
    exclude: str = ""


def _err_text(exc: Exception) -> str:
    return f"{getattr(exc, 'message', '') or ''} {exc}"


def _is_model_error(exc: Exception) -> bool:
    if not isinstance(exc, errors.ClientError):
        return False
    text = _err_text(exc).lower()
    return exc.code == 404 or ("model" in text and ("not found" in text or "not supported" in text
                                                     or "no longer available" in text))


def _is_key_error(exc: Exception) -> bool:
    if not isinstance(exc, errors.ClientError):
        return False
    text = _err_text(exc).lower()
    return exc.code in (401, 403) or "api key" in text or "api_key" in text


def _suggested_model(exc: Exception) -> str | None:
    m = re.search(r"use\s+models/([\w.\-]+)", _err_text(exc))
    return m.group(1).rstrip(".") if m else None


def _version_key(name: str) -> tuple:
    m = re.match(r"gemini-(\d+)(?:\.(\d+))?", name)
    major, minor = (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)
    stable = "preview" not in name and "exp" not in name
    return (stable, major, minor, name.endswith("-latest"))


def _model_rank(name: str) -> tuple:
    """Reihenfolge: stabile Flash-Modelle, dann Pro, dann Flash-Lite; jeweils neueste zuerst."""
    family = 0 if re.search(r"-flash(-latest)?$|-flash-\d", name) and "lite" not in name else (1 if "-pro" in name else 2)
    return (-family,) + _version_key(name)


def discover_models(client: genai.Client) -> list[str]:
    """Liefert die verfügbaren Text-Modelle (Flash, Pro, Flash-Lite) in sinnvoller Reihenfolge."""
    names = []
    for model in client.models.list():
        name = (model.name or "").removeprefix("models/")
        actions = model.supported_actions or []
        if actions and "generateContent" not in actions:
            continue
        if not re.match(r"gemini-[\d.]+-(flash|pro)", name):
            continue
        if re.search(r"image|tts|audio|live|thinking|embedding|robotics|computer|customtools", name):
            continue
        names.append(name)
    return sorted(names, key=_model_rank, reverse=True)


class GeminiBusy(Exception):
    """Alle Modelle sind gerade überlastet oder das Kontingent ist erschöpft."""


def _is_busy_error(exc: Exception) -> bool:
    if isinstance(exc, errors.ServerError):
        return True  # 500, 503 (überlastet), 504
    return isinstance(exc, errors.ClientError) and exc.code == 429


RETRY_WAITS = (5, 15)  # Sekunden zwischen Wiederholungen beim selben Modell
MAX_MODELS_ON_BUSY = 4


def _generate(client: genai.Client, preferred: str, contents, config=None, progress=None):
    """Ruft Gemini auf, wiederholt bei Überlastung und weicht auf andere Modelle aus.

    Gibt (Antwort, benutztes Modell) zurück.
    """
    say = progress or (lambda _msg: None)
    tried: list[str] = []
    queue = [preferred] if preferred and preferred != AUTO else []
    discovered = False
    last_exc: Exception | None = None
    busy_models = 0
    while True:
        if not queue and not discovered:
            discovered = True
            try:
                queue.extend(discover_models(client))
            except errors.ClientError as exc:
                if _is_key_error(exc):
                    raise KeyInvalid(str(exc)) from exc
            except errors.ServerError:
                pass
            queue.extend(FALLBACK_MODELS)
        queue = [m for m in queue if m not in tried]
        if not queue or busy_models >= MAX_MODELS_ON_BUSY:
            break
        model = queue.pop(0)
        tried.append(model)
        busy_attempts = 0
        while True:
            try:
                say(f"Frage {model} …")
                return client.models.generate_content(model=model, contents=contents, config=config), model
            except (errors.ClientError, errors.ServerError) as exc:
                last_exc = exc
                if _is_busy_error(exc):
                    busy_attempts += 1
                    # Bei erschöpftem Kontingent (429) nur einmal kurz warten, dann wechseln
                    limit = 1 if isinstance(exc, errors.ClientError) else len(RETRY_WAITS)
                    if busy_attempts <= limit:
                        pause = RETRY_WAITS[busy_attempts - 1]
                        say(f"{model} ist gerade überlastet, neuer Versuch in {pause} s …")
                        time.sleep(pause)
                        continue
                    busy_models += 1
                    say(f"{model} bleibt überlastet, wechsle das Modell …")
                    if not discovered:
                        queue.clear()  # erzwingt die Suche nach weiteren Modellen
                    break
                if _is_key_error(exc) and not _is_model_error(exc):
                    raise KeyInvalid(str(exc)) from exc
                if not _is_model_error(exc):
                    raise
                hint = _suggested_model(exc)
                if hint and hint not in tried:
                    queue.insert(0, hint)
                break
    if last_exc is not None and _is_busy_error(last_exc):
        raise GeminiBusy(
            "Google Gemini ist gerade überlastet oder das kostenlose Kontingent ist für den Moment aufgebraucht "
            f"(probiert: {', '.join(tried)}). Das liegt an Google, nicht an deinem Schlüssel. "
            "Bitte in ein paar Minuten erneut versuchen."
        )
    raise ModelUnavailable(
        "Kein passendes Gemini-Modell erreichbar (probiert: " + ", ".join(tried) + f"). Letzter Fehler: {last_exc}"
    )


DEFAULT_EXCLUDE = "piano, keys, solo, lead melody, lead instrument"
# Für den Stil "Korrektur": Klavier bleibt, verhindert werden freies Timing und neue Ideen.
CORRECTION_EXCLUDE = "rubato, tempo changes, loose timing, improvisation, improvised solo, vocals"


def _build_correction_instruction(style_name: str, style_hint: str, instrumental: bool, language: str,
                                  extra: str, tempo_bpm: int | None = None) -> str:
    hint = f" Besetzung: {style_hint}." if style_hint else ""
    if tempo_bpm:
        tempo_rule = (f"Zieltempo: durchgehend {tempo_bpm} BPM (vom Nutzer vorgegeben). "
                      "Nenne dieses Tempo im Style-Feld.")
    else:
        tempo_rule = ("Zieltempo: das Grundtempo, das der Pianist anstrebt (nicht seine Schwankungen), "
                      "durchgehend gleich. Nenne es im Style-Feld.")
    if instrumental:
        lyrics_rule = (
            "Das Stück bleibt instrumental. Schreibe in 'lyrics' KEINEN gesungenen Text, sondern nur "
            "Suno-Strukturtags in eckigen Klammern, die exakt der Form der Aufnahme folgen (gleiche Abschnitte, "
            "gleiche Reihenfolge, gleiche Längen in Takten), jeweils mit kurzer englischer Angabe wie "
            "[Verse: solo piano, strict tempo, same melody]. Ende mit [End]."
        )
    else:
        lyrics_rule = (
            f"Schreibe singbare Lyrics auf {language}, deren Silbenzahl und Phrasierung genau zur Melodie "
            "und Form der Aufnahme passen. Gliedere mit Suno-Strukturtags wie [Verse], [Chorus], "
            "[Bridge], [Outro]."
        )
    return f"""Du bist ein erfahrener Pianist, Arrangeur und Experte für Suno-Prompts.
Die angehängte Aufnahme spielt ein Pianist. Ziel ist eine KORRIGIERTE Fassung GENAU DIESES Stücks: Suno soll
es so wiedergeben, als hätte der Pianist es fehlerfrei und taktgenau eingespielt (Suno Cover mit hohem
Audio-Einfluss). Daraus folgen feste Regeln:
- Melodie, Harmonik (Akkordfolge und Voicings), Tonart, Form, Register, Dynamik und Charakter bleiben so nah
  wie möglich an der Aufnahme. Keine Reharmonisierung, kein neues Arrangement, keine zusätzlichen Melodien,
  keine Verzierungen, keine Improvisation, keine Solos.
- Korrigiert werden nur Fehler: Takt und Metrum werden stringent, also ein stabiles, durchgehendes Tempo,
  ein gleichmäßiges Metrum, jeder Takt vollständig, keine Stockungen, Verzögerungen, verschluckten oder
  zusätzlichen Schläge. Offensichtliche Fehlgriffe und unsaubere Stellen werden geglättet.
  Eindeutig gewollte Gestaltung (z. B. ein Ritardando ganz am Schluss) darf bleiben.
- Das Klavier ist hier das Hauptinstrument und bleibt erhalten. Andere Instrumente nur, wenn die Besetzung
  sie nennt, und dann ganz dezent und nur zur Stabilisierung des Pulses.

Aufgaben:
1. Analysiere die Aufnahme: Tonart, Grundtempo (BPM), Taktart, Stimmung, Form/Abschnitte mit ungefähren
   Zeitpunkten, Akkordfolge/Harmonik, Dauer. Achte besonders darauf, wo das Timing ungenau ist.
2. Variante: "{style_name}".{hint}
   {tempo_rule}
3. Erzeuge daraus Felder für Suno (Advanced Mode, Audio im Modus Cover):
   - 'titel': kurzer, passender Titel, höchstens {MAX_TITLE} Zeichen.
   - 'style': kommagetrennte ENGLISCHE Style-Beschreibung für Suno, höchstens {MAX_STYLE} Zeichen.
     Enthalte die Besetzung (z. B. "solo piano"), Tempo in BPM, Tonart, Taktart, Stimmung sowie
     "strict steady tempo, tight timing, metronomic, clean precise performance, faithful to the original
     melody, harmony and form, same arrangement". Keine Künstler- oder Labelnamen.
   - 'lyrics': {lyrics_rule} Höchstens {MAX_LYRICS} Zeichen.
   - 'exclude': kommagetrennte englische Begriffe für Sunos Feld "Exclude styles", mindestens
     "{CORRECTION_EXCLUDE}", ergänzt um alle Instrumente, die nicht in der Besetzung stehen
     (z. B. drums, bass, strings, synth, guitar). Nie "piano" ausschließen.
   - 'hinweise': 1 bis 3 Sätze auf Deutsch für den Nutzer: nenne kurz, wo die Aufnahme im Timing ungenau war,
     und empfiehl Audio Influence sehr hoch (etwa 80 bis 95 %) und Weirdness niedrig.
{('Zusätzliche Wünsche des Nutzers: ' + extra.strip()) if extra.strip() else ''}
Antworte ausschließlich im vorgegebenen JSON-Format."""


def _build_instruction(style_name: str, style_hint: str, custom_style: str,
                       instrumental: bool, language: str, extra: str,
                       tempo_bpm: int | None = None, tempo_feel: str = "wie Aufnahme") -> str:
    wunsch = custom_style.strip() or style_name
    hint = f" Typische Besetzung: {style_hint}." if style_hint else ""
    if tempo_bpm:
        tempo_rule = (f"Tempo der Begleitung: {tempo_bpm} BPM (vom Nutzer vorgegeben). "
                      "Nenne dieses Tempo im Style-Feld.")
    else:
        tempo_rule = "Tempo der Begleitung: wie in der Aufnahme gemessen. Nenne es im Style-Feld."
    if tempo_feel and tempo_feel != "wie Aufnahme":
        tempo_rule += f" Rhythmisches Gefühl: {tempo_feel} relativ zur Aufnahme."
    if instrumental:
        lyrics_rule = (
            "Das Stück bleibt instrumental. Schreibe in 'lyrics' KEINEN gesungenen Text, sondern nur "
            "Suno-Strukturtags in eckigen Klammern, die exakt der Form der Aufnahme folgen (gleiche Abschnitte, "
            "gleiche Reihenfolge, gleiche Längen), z. B. [Intro], [Verse], [Chorus], [Bridge], [Outro], jeweils "
            "mit kurzer englischer Begleit-Angabe wie [Verse: brushed drums, walking bass]. Erwähne darin nie "
            "Klavier und nie ein Solo. Ende mit [End]."
        )
    else:
        lyrics_rule = (
            f"Schreibe singbare Lyrics auf {language}, deren Silbenzahl und Phrasierung genau zur Melodie "
            "und Form der Aufnahme passen. Gliedere mit Suno-Strukturtags wie [Verse], [Chorus], "
            "[Bridge], [Outro]."
        )
    return f"""Du bist ein erfahrener Arrangeur und Experte für Suno-Prompts.
Die angehängte Aufnahme spielt ein Pianist. Die von Suno erzeugte Musik ist eine BEGLEITUNG (Backing Track),
zu der dieser Pianist später LIVE spielt. Daraus folgen feste Regeln:
- Melodie, Harmonik (Akkordfolge), Tonart, Taktart und Form richten sich IMMER exakt nach der Aufnahme.
  Keine Reharmonisierung, keine Modulationen, keine zusätzlichen oder fehlenden Takte.
- KEIN Klavier, keine Keyboards, die wie ein Klavier klingen, keine Soloinstrumente, keine Solos und
  keine führende Melodiestimme. Die Begleitung lässt dem Pianisten Raum (Rhythmusgruppe, Pads, Hintergrundsätze).

Aufgaben:
1. Analysiere die Aufnahme: Tonart, Tempo (BPM), Taktart, Stimmung, Form/Abschnitte mit ungefähren
   Zeitpunkten, Akkordfolge/Harmonik, Dauer.
2. Entwirf die Begleitung im Stil "{wunsch}".{hint}
   {tempo_rule}
3. Erzeuge daraus Felder für Suno (Advanced Mode, Audio im Modus Cover):
   - 'titel': kurzer, passender Titel, höchstens {MAX_TITLE} Zeichen.
   - 'style': kommagetrennte ENGLISCHE Style-Beschreibung für Suno, höchstens {MAX_STYLE} Zeichen.
     Enthalte Genre und Unterstil, die Besetzung der Begleitung, Tempo in BPM, Tonart, Taktart, Stimmung,
     Produktionscharakter sowie "backing track, accompaniment only, follows the original chords and form".
     Verwende das Wort "piano" im Style-Feld NICHT (auch nicht verneint). Keine Künstler- oder Labelnamen.
   - 'lyrics': {lyrics_rule} Höchstens {MAX_LYRICS} Zeichen.
   - 'exclude': kommagetrennte englische Begriffe für Sunos Feld "Exclude styles", mindestens
     "{DEFAULT_EXCLUDE}", ergänzt um stilfremde Elemente.
   - 'hinweise': 1 bis 3 Sätze auf Deutsch für den Nutzer, z. B. sinnvolle Einstellung für Audio Influence.
{('Zusätzliche Wünsche des Nutzers: ' + extra.strip()) if extra.strip() else ''}
Antworte ausschließlich im vorgegebenen JSON-Format."""


def _clean_style(style: str) -> str:
    """Entfernt Begriffe mit Klavier/Solo aus dem Style-Feld (Suno liest Verneinungen oft falsch)."""
    parts = [p.strip() for p in style.split(",")]
    keep = [p for p in parts if p and not re.search(r"piano|klavier|keys\b|solo", p, re.I)]
    return ", ".join(keep)


def _ensure_exclude(exclude: str, correction: bool = False) -> str:
    items = [x.strip() for x in exclude.split(",") if x.strip()]
    if correction:  # Klavier ist hier gewollt
        items = [i for i in items if not re.search(r"piano|klavier|keys\b", i, re.I)]
    for must in (CORRECTION_EXCLUDE if correction else DEFAULT_EXCLUDE).split(", "):
        if must.lower() not in (i.lower() for i in items):
            items.insert(0, must)
    return ", ".join(dict.fromkeys(items))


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
            extra: str = "", progress=None, tempo_bpm: int | None = None,
            tempo_feel: str = "wie Aufnahme", correction: bool = False,
            song_info: dict | None = None) -> PromptResult:
    path = Path(audio_path)
    if path.suffix.lower() not in (".mp3", ".wav"):
        raise ValueError("Bitte eine MP3- oder WAV-Datei wählen.")
    client = genai.Client(api_key=api_key)
    audio = _audio_part(client, path)
    if correction:
        instruction = _build_correction_instruction(style_name, style_hint, instrumental, language, extra,
                                                    tempo_bpm)
    else:
        instruction = _build_instruction(style_name, style_hint, custom_style, instrumental, language, extra,
                                         tempo_bpm, tempo_feel)
    if song_info:
        instruction += "\n\n" + songinfo.facts_text(song_info)
    response, used = _generate(
        client, model,
        [audio, instruction],
        progress=progress,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=RESPONSE_SCHEMA,
            temperature=0.4 if correction else 0.8,
        ),
    )
    data = response.parsed if isinstance(response.parsed, dict) else None
    if data is None:
        data = json.loads(response.text)
    return PromptResult(
        analyse=data.get("analyse", {}),
        titel=data.get("titel", "")[:MAX_TITLE],
        style=(data.get("style", "") if correction else _clean_style(data.get("style", "")))[:MAX_STYLE],
        lyrics=data.get("lyrics", "")[:MAX_LYRICS],
        hinweise=data.get("hinweise", ""),
        modell=used,
        exclude=_ensure_exclude(data.get("exclude", ""), correction),
    )


def check_key(api_key: str, model: str, progress=None) -> str:
    """Prüft Schlüssel und sucht ein funktionierendes Modell. Gibt dessen Namen zurück.

    Wirft KeyInvalid, wenn der Schlüssel abgelehnt wird, und ModelUnavailable,
    wenn der Schlüssel gültig ist, aber kein Modell antwortet.
    """
    client = genai.Client(api_key=api_key)
    try:
        client.models.list(config={"page_size": 1})
    except errors.ClientError as exc:
        if _is_key_error(exc):
            raise KeyInvalid(str(exc)) from exc
        raise
    _, used = _generate(client, model, "Antworte nur mit OK.", progress=progress)
    return used
