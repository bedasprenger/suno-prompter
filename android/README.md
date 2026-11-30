# Suno Prompter für Android

Die Android-App analysiert eine Klavieraufnahme mit Google Gemini und erzeugt **Titel**, **Style**,
**Lyrics** und **Ausschließen** (Sunos Feld „Exclude styles“) für eine Begleitung. Jedes Feld hat einen
Knopf **Kopieren**, damit du es in der Suno-App einfügen kannst. Suno wird nicht ferngesteuert.

Es gelten dieselben Regeln wie im Windows-Programm: Die Begleitung folgt Melodie, Harmonik und Form der
Aufnahme, enthält kein Klavier und keine Soli, weil du live dazu spielst.

## Installieren

1. Auf dem Handy im Browser die Seite
   **https://github.com/bedasprenger/suno-prompter/releases/tag/android-latest** öffnen
   (falls GitHub fragt: mit deinem GitHub-Konto anmelden).
2. Auf **SunoPrompter.apk** tippen. Die Datei wird heruntergeladen.
3. Die heruntergeladene Datei öffnen (Benachrichtigung oder App „Dateien“ → „Downloads“).
4. Android fragt beim ersten Mal, ob der Browser Apps installieren darf. Auf **Einstellungen** tippen,
   **„Dieser Quelle vertrauen“** (oder „Unbekannte Apps installieren erlauben“) einschalten, zurück gehen
   und **Installieren** tippen.
5. Falls Google Play Protect warnt („Unbekannte App“), **Trotzdem installieren** wählen.
   Die Warnung kommt, weil die App nicht aus dem Play Store stammt.

Für ein Update dieselben Schritte wiederholen. Die neue Version installiert sich über die alte,
Schlüssel und Einstellungen bleiben erhalten.

## Benutzung

1. Beim ersten Start den **Gemini-API-Schlüssel** eingeben (derselbe wie am PC, aus
   https://aistudio.google.com/apikey). Er wird verschlüsselt nur auf dem Handy gespeichert.
2. **Aufnahme wählen** (MP3 oder WAV). Alternativ in der Rekorder- oder Dateien-App die Aufnahme
   **Teilen** → **Suno Prompter**.
3. Stil, Unterstil, optional Tempo und Gefühl (Half-Time/Double-Time), Gesang und Wünsche einstellen.
4. **Mit Gemini Prompts erzeugen** (20 bis 60 Sekunden).
5. **Suno öffnen**, dort die Aufnahme als Cover hochladen und die Felder nacheinander über **Kopieren**
   und Einfügen übertragen. Auf Create tippst du selbst.

Für eine neue Variante einfach den Stil ändern und erneut erzeugen. Die Aufnahme bleibt gewählt.

**Stil „Korrektur (Original bereinigen)“:** Hier entsteht keine Begleitung, sondern dein eigenes Stück noch einmal mit Klavier: Melodie und Harmonik bleiben, nur Takt und Metrum werden gleichmäßig und Fehler geglättet. In Suno dafür „Audio Influence“ sehr hoch (etwa 80 bis 95 %) und „Weirdness“ niedrig stellen.

## Technik

Kotlin, ohne Zusatzbibliotheken. Gemini wird direkt über die REST-Schnittstelle aufgerufen, mit
derselben Modellwahl, denselben Wiederholungen bei Überlastung und demselben Prompt wie
`suno_prompter/gemini_analyzer.py`. Die APK baut der Workflow `.github/workflows/build-android.yml`
bei jeder Änderung im Ordner `android/`; auf `main` wird sie zusätzlich als Release `android-latest`
veröffentlicht.
