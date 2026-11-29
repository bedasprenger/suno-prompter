package de.beda.sunoprompter

/**
 * Anweisung an Gemini und Nachbearbeitung der Antwort.
 * Inhaltlich identisch mit suno_prompter/gemini_analyzer.py (Windows-Programm).
 */
object Prompt {
    const val MAX_TITLE = 80
    const val MAX_STYLE = 1000
    const val MAX_LYRICS = 5000
    const val DEFAULT_EXCLUDE = "piano, keys, solo, lead melody, lead instrument"
    const val FEEL_AS_RECORDING = "wie Aufnahme"

    /** JSON-Schema der Antwort (wie RESPONSE_SCHEMA im Windows-Programm). */
    const val RESPONSE_SCHEMA = """{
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
        "dauer_sekunden": {"type": "integer"}
      },
      "required": ["tonart", "tempo_bpm", "taktart", "stimmung", "form"]
    },
    "titel": {"type": "string"},
    "style": {"type": "string"},
    "lyrics": {"type": "string"},
    "exclude": {"type": "string"},
    "hinweise": {"type": "string"}
  },
  "required": ["analyse", "titel", "style", "lyrics", "exclude", "hinweise"]
}"""

    fun buildInstruction(
        styleName: String,
        styleHint: String,
        customStyle: String,
        instrumental: Boolean,
        language: String,
        extra: String,
        tempoBpm: Int? = null,
        tempoFeel: String = FEEL_AS_RECORDING,
    ): String {
        val wunsch = customStyle.trim().ifEmpty { styleName }
        val hint = if (styleHint.isNotEmpty()) " Typische Besetzung: $styleHint." else ""
        var tempoRule = if (tempoBpm != null) {
            "Tempo der Begleitung: $tempoBpm BPM (vom Nutzer vorgegeben). Nenne dieses Tempo im Style-Feld."
        } else {
            "Tempo der Begleitung: wie in der Aufnahme gemessen. Nenne es im Style-Feld."
        }
        if (tempoFeel.isNotEmpty() && tempoFeel != FEEL_AS_RECORDING) {
            tempoRule += " Rhythmisches Gefühl: $tempoFeel relativ zur Aufnahme."
        }
        val lyricsRule = if (instrumental) {
            "Das Stück bleibt instrumental. Schreibe in 'lyrics' KEINEN gesungenen Text, sondern nur " +
                "Suno-Strukturtags in eckigen Klammern, die exakt der Form der Aufnahme folgen (gleiche Abschnitte, " +
                "gleiche Reihenfolge, gleiche Längen), z. B. [Intro], [Verse], [Chorus], [Bridge], [Outro], jeweils " +
                "mit kurzer englischer Begleit-Angabe wie [Verse: brushed drums, walking bass]. Erwähne darin nie " +
                "Klavier und nie ein Solo. Ende mit [End]."
        } else {
            "Schreibe singbare Lyrics auf $language, deren Silbenzahl und Phrasierung genau zur Melodie " +
                "und Form der Aufnahme passen. Gliedere mit Suno-Strukturtags wie [Verse], [Chorus], " +
                "[Bridge], [Outro]."
        }
        val extraLine = if (extra.isNotBlank()) "Zusätzliche Wünsche des Nutzers: ${extra.trim()}" else ""
        return """Du bist ein erfahrener Arrangeur und Experte für Suno-Prompts.
Die angehängte Aufnahme spielt ein Pianist. Die von Suno erzeugte Musik ist eine BEGLEITUNG (Backing Track),
zu der dieser Pianist später LIVE spielt. Daraus folgen feste Regeln:
- Melodie, Harmonik (Akkordfolge), Tonart, Taktart und Form richten sich IMMER exakt nach der Aufnahme.
  Keine Reharmonisierung, keine Modulationen, keine zusätzlichen oder fehlenden Takte.
- KEIN Klavier, keine Keyboards, die wie ein Klavier klingen, keine Soloinstrumente, keine Solos und
  keine führende Melodiestimme. Die Begleitung lässt dem Pianisten Raum (Rhythmusgruppe, Pads, Hintergrundsätze).

Aufgaben:
1. Analysiere die Aufnahme: Tonart, Tempo (BPM), Taktart, Stimmung, Form/Abschnitte mit ungefähren
   Zeitpunkten, Akkordfolge/Harmonik, Dauer.
2. Entwirf die Begleitung im Stil "$wunsch".$hint
   $tempoRule
3. Erzeuge daraus Felder für Suno (Advanced Mode, Audio im Modus Cover):
   - 'titel': kurzer, passender Titel, höchstens $MAX_TITLE Zeichen.
   - 'style': kommagetrennte ENGLISCHE Style-Beschreibung für Suno, höchstens $MAX_STYLE Zeichen.
     Enthalte Genre und Unterstil, die Besetzung der Begleitung, Tempo in BPM, Tonart, Taktart, Stimmung,
     Produktionscharakter sowie "backing track, accompaniment only, follows the original chords and form".
     Verwende das Wort "piano" im Style-Feld NICHT (auch nicht verneint). Keine Künstler- oder Labelnamen.
   - 'lyrics': $lyricsRule Höchstens $MAX_LYRICS Zeichen.
   - 'exclude': kommagetrennte englische Begriffe für Sunos Feld "Exclude styles", mindestens
     "$DEFAULT_EXCLUDE", ergänzt um stilfremde Elemente.
   - 'hinweise': 1 bis 3 Sätze auf Deutsch für den Nutzer, z. B. sinnvolle Einstellung für Audio Influence.
$extraLine
Antworte ausschließlich im vorgegebenen JSON-Format."""
    }

    private val FORBIDDEN_IN_STYLE = Regex("piano|klavier|keys\\b|solo", RegexOption.IGNORE_CASE)

    /** Entfernt Begriffe mit Klavier/Solo aus dem Style-Feld (Suno liest Verneinungen oft falsch). */
    fun cleanStyle(style: String): String =
        style.split(",").map { it.trim() }.filter { it.isNotEmpty() && !FORBIDDEN_IN_STYLE.containsMatchIn(it) }
            .joinToString(", ")

    fun ensureExclude(exclude: String): String {
        val items = exclude.split(",").map { it.trim() }.filter { it.isNotEmpty() }.toMutableList()
        for (must in DEFAULT_EXCLUDE.split(", ")) {
            if (items.none { it.equals(must, ignoreCase = true) }) items.add(0, must)
        }
        return items.distinct().joinToString(", ")
    }
}
