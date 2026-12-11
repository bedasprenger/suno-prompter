# Suno-Prompter

Windows-Programm, das eine Klavieraufnahme (MP3 oder WAV) mit Google Gemini analysiert und daraus
**Titel**, **Style** und **Lyrics** für eine Begleitung in einem wählbaren Stil erzeugt. Anschließend
lädt es die Aufnahme in Suno hoch und trägt die Felder ein. Auf „Create“ klickst du selbst.

## Erster Start

1. `SunoPrompter.exe` starten.
2. Das Programm fragt nach dem **Gemini-API-Schlüssel**. Diesen bekommst du kostenlos unter
   https://aistudio.google.com/apikey (mit deinem Google-Konto anmelden, „Create API key“).
   Der Schlüssel wird in der Windows-Anmeldeinformationsverwaltung gespeichert, nicht in einer Datei.
3. **„Suno öffnen / anmelden“** klicken. Es öffnet sich ein eigenes, ganz normal gestartetes Edge-Fenster.
   Dort einmal bei Suno anmelden (auch „Mit Google anmelden“ funktioniert). Die Anmeldung bleibt in einem eigenen Browserprofil gespeichert
   (`%APPDATA%\SunoPrompter\suno-browserprofil`), ein Passwort wird nicht gespeichert.

## Benutzung

1. Klavieraufnahme wählen, Genre und Unterstil wählen (oder „Eigener Stil“), optional Tempo in BPM
   (leer = Tempo der Aufnahme) und Gefühl (Half-Time/Double-Time), optional Gesang und Sprache.
   Die Begleitung folgt immer Melodie, Harmonik und Form der Aufnahme und enthält kein Klavier und keine
   Soli, da sie für einen live spielenden Pianisten gedacht ist. „Ausschließen“ wird in Sunos Feld
   „Exclude styles“ eingetragen.
2. **„Mit Gemini analysieren und Prompt erstellen“**. Nach 20 bis 60 Sekunden erscheinen Analyse,
   Titel, Style und Lyrics. Alles ist frei editierbar.
3. **„Alles an Suno senden“**: Die Datei wird hochgeladen. Schließe im Suno-Fenster den Upload-Dialog ab
   (z. B. „Cover“ oder „Add Instrumental“ wählen) und bestätige dann im Programm mit OK.
   Titel, Style und Lyrics werden eingetragen.
4. In Suno prüfen und selbst auf **Create** klicken.

**Neue Variante (Audio bleibt)**: leert Titel, Style und Lyrics in Suno, analysiert neu mit dem
aktuell gewählten Stil und füllt die Felder wieder, ohne das Audio erneut hochzuladen.

**Stil „Korrektur (Original bereinigen)“:** Hier entsteht keine Begleitung, sondern dein eigenes Stück noch einmal mit Klavier: Melodie und Harmonik bleiben, nur Takt und Metrum werden gleichmäßig und Fehler geglättet. In Suno dafür „Audio Influence“ sehr hoch (etwa 80 bis 95 %) und „Weirdness“ niedrig stellen.

Die Schritte gehen auch einzeln („1. Audio hochladen“, „2. Felder ausfüllen“). Jedes Feld lässt sich
außerdem über „Kopieren“ von Hand einfügen.

## Zusammenspiel mit dem Beda Stil-Komponisten

Der Beda Stil-Komponist (Windows) hat bei jedem Song den Knopf **„Begleitband mit Suno“**. Er rendert das Klavierstück
als WAV, legt daneben eine `<name>.songinfo.json` (Tonart, Tempo, Takt, Stil, Form mit Akkorden pro Takt) und startet
`SunoPrompter.exe "<name>.wav"`. Der SunoPrompter übernimmt dann die Datei, belegt Tempo und Begleitstil vor und gibt
Gemini Tonart, Form und Akkorde als verbindliche Fakten mit, statt sie aus dem Audio zu erraten.
Das funktioniert auch, wenn man die WAV-Datei von Hand wählt, solange die `.songinfo.json` daneben liegt.

## Einstellungen

Menü **Einstellungen**: Gemini-Schlüssel ändern oder löschen, Gemini-Modell ändern
(Standard `auto`: das neueste verfügbare Flash-Modell wird automatisch gewählt und gemerkt), Suno-Anmeldung zurücksetzen, **Suno-Seite prüfen**.

Wenn Suno seine Seite umbaut und ein Feld nicht mehr gefunden wird: Suno-Fenster auf der Create-Seite
offen lassen, „Suno-Seite prüfen“ ausführen und die erzeugte Datei `suno_diagnose.txt` schicken.
Eigene Selektoren können in `%APPDATA%\SunoPrompter\einstellungen.json` unter `suno_selectors`
ergänzt werden, z. B. `{"lyrics": ["textarea[placeholder*='Songtext' i]"]}`.

## Wichtige Hinweise

- **Suno hat keine offizielle API.** Das Programm steuert die Suno-Webseite wie ein Mensch, der Felder
  ausfüllt. Sunos Nutzungsbedingungen untersagen automatisierten Zugriff. Deshalb klickt das Programm
  nie selbst auf „Create“. Ein Restrisiko für das Konto bleibt.
- Im **kostenlosen Gemini-Kontingent** darf Google gesendete Daten zur Produktverbesserung nutzen.

## Entwicklung

```
pip install -r requirements.txt
python run_app.py
```

Die EXE wird bei jedem Push auf `main` über GitHub Actions gebaut
(`.github/workflows/build-windows.yml`, Download unter „Actions“ → letzter Lauf → „SunoPrompter-Windows“).

## Android

Eine Android-Version (Prompts erzeugen und zum Einfügen in die Suno-App kopieren) liegt im Ordner
`android/`. Installation und Benutzung: [android/README.md](android/README.md).
