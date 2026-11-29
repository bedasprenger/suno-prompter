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
    /** Für den Stil "Korrektur": Klavier bleibt, verhindert werden freies Timing und neue Ideen. */
    const val CORRECTION_EXCLUDE = "rubato, tempo changes, loose timing, improvisation, improvised solo, vocals"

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

    /** Anweisung für den Stil "Korrektur" (wie _build_correction_instruction im Windows-Programm). */
    fun buildCorrectionInstruction(
        styleName: String,
        styleHint: String,
        instrumental: Boolean,
        language: String,
        extra: String,
        tempoBpm: Int? = null,
    ): String {
        val hint = if (styleHint.isNotEmpty()) " Besetzung: $styleHint." else ""
        val tempoRule = if (tempoBpm != null) {
            "Zieltempo: durchgehend $tempoBpm BPM (vom Nutzer vorgegeben). Nenne dieses Tempo im Style-Feld."
        } else {
            "Zieltempo: das Grundtempo, das der Pianist anstrebt (nicht seine Schwankungen), " +
                "durchgehend gleich. Nenne es im Style-Feld."
        }
        val lyricsRule = if (instrumental) {
            "Das Stück bleibt instrumental. Schreibe in 'lyrics' KEINEN gesungenen Text, sondern nur " +
                "Suno-Strukturtags in eckigen Klammern, die exakt der Form der Aufnahme folgen (gleiche Abschnitte, " +
                "gleiche Reihenfolge, gleiche Längen in Takten), jeweils mit kurzer englischer Angabe wie " +
                "[Verse: solo piano, strict tempo, same melody]. Ende mit [End]."
        } else {
            "Schreibe singbare Lyrics auf $language, deren Silbenzahl und Phrasierung genau zur Melodie " +
                "und Form der Aufnahme passen. Gliedere mit Suno-Strukturtags wie [Verse], [Chorus], " +
                "[Bridge], [Outro]."
        }
        val extraLine = if (extra.isNotBlank()) "Zusätzliche Wünsche des Nutzers: ${extra.trim()}" else ""
        return """Du bist ein erfahrener Pianist, Arrangeur und Experte für Suno-Prompts.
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
2. Variante: "$styleName".$hint
   $tempoRule
3. Erzeuge daraus Felder für Suno (Advanced Mode, Audio im Modus Cover):
   - 'titel': kurzer, passender Titel, höchstens $MAX_TITLE Zeichen.
   - 'style': kommagetrennte ENGLISCHE Style-Beschreibung für Suno, höchstens $MAX_STYLE Zeichen.
     Enthalte die Besetzung (z. B. "solo piano"), Tempo in BPM, Tonart, Taktart, Stimmung sowie
     "strict steady tempo, tight timing, metronomic, clean precise performance, faithful to the original
     melody, harmony and form, same arrangement". Keine Künstler- oder Labelnamen.
   - 'lyrics': $lyricsRule Höchstens $MAX_LYRICS Zeichen.
   - 'exclude': kommagetrennte englische Begriffe für Sunos Feld "Exclude styles", mindestens
     "$CORRECTION_EXCLUDE", ergänzt um alle Instrumente, die nicht in der Besetzung stehen
     (z. B. drums, bass, strings, synth, guitar). Nie "piano" ausschließen.
   - 'hinweise': 1 bis 3 Sätze auf Deutsch für den Nutzer: nenne kurz, wo die Aufnahme im Timing ungenau war,
     und empfiehl Audio Influence sehr hoch (etwa 80 bis 95 %) und Weirdness niedrig.
$extraLine
Antworte ausschließlich im vorgegebenen JSON-Format."""
    }

    private val PIANO_WORDS = Regex("piano|klavier|keys\\b", RegexOption.IGNORE_CASE)

    private val FORBIDDEN_IN_STYLE = Regex("piano|klavier|keys\\b|solo", RegexOption.IGNORE_CASE)

    /** Entfernt Begriffe mit Klavier/Solo aus dem Style-Feld (Suno liest Verneinungen oft falsch). */
    fun cleanStyle(style: String): String =
        style.split(",").map { it.trim() }.filter { it.isNotEmpty() && !FORBIDDEN_IN_STYLE.containsMatchIn(it) }
            .joinToString(", ")

    fun ensureExclude(exclude: String, correction: Boolean = false): String {
        val items = exclude.split(",").map { it.trim() }.filter { it.isNotEmpty() }
            .filter { !correction || !PIANO_WORDS.containsMatchIn(it) }  // im Korrektur-Modus ist Klavier gewollt
            .toMutableList()
        for (must in (if (correction) CORRECTION_EXCLUDE else DEFAULT_EXCLUDE).split(", ")) {
            if (items.none { it.equals(must, ignoreCase = true) }) items.add(0, must)
        }
        return items.distinct().joinToString(", ")
    }
}
