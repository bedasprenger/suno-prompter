package de.beda.sunoprompter

/**
 * Begleitstile mit Unterstilen (gleich wie im Windows-Programm, suno_prompter/styles.py).
 * Alle Besetzungen sind ohne Klavier und ohne Soloinstrument gedacht. Ausnahme ist CORRECTION:
 * Dort bleibt das Klavier erhalten, und Suno spielt das Stück nur taktgenau und ohne Fehler nach.
 */
object Styles {
    const val CUSTOM = "Eigener Stil"
    const val CORRECTION = "Korrektur (Original bereinigen)"

    val GENRES: LinkedHashMap<String, LinkedHashMap<String, String>> = linkedMapOf(
        CORRECTION to linkedMapOf(
            "Nur Klavier, taktgenau" to "solo acoustic piano only, same voicings and register as the recording, " +
                "no other instruments",
            "Klavier + leiser Puls" to "acoustic piano exactly as in the recording, plus a very soft shaker or " +
                "brushed hi-hat that only marks the beat, no bass, no fills",
            "Klavier + dezente Rhythmusgruppe" to "acoustic piano exactly as in the recording, discreet brushed drums " +
                "and soft upright bass that lock the time, no fills, no solos",
        ),
        "Rock" to linkedMapOf(
            "Classic Rock" to "crunchy rhythm guitar, electric bass, punchy rock drums, Hammond organ pads (no lead)",
            "Hard Rock" to "heavy distorted rhythm guitars, driving bass, big drums",
            "Blues Rock" to "overdriven rhythm guitar riffs, shuffle drums, bass",
            "Southern Rock" to "twangy rhythm guitars, slide guitar fills only between phrases, bass, drums",
            "Progressive Rock" to "odd-meter capable drums, melodic bass, layered guitars, mellotron/synth pads",
            "Indie Rock" to "jangly clean guitars, tight drums, melodic bass",
            "Alternative Rock" to "dynamic quiet/loud guitars, solid bass, drums",
            "Post-Rock" to "tremolo and ambient guitars, swelling dynamics, toms-heavy drums, bass",
            "Grunge" to "fuzzy guitars, heavy bass, loose powerful drums",
            "Psychedelic Rock" to "phaser guitars, groovy bass, organ pads, tape echo",
            "Rock-Ballade" to "clean arpeggiated guitars, warm bass, half-time drums, string pads",
            "Soft Rock / AOR" to "clean chorus guitars, smooth bass, polished drums, synth pads",
        ),
        "Funk" to linkedMapOf(
            "70s Funk" to "chicken-scratch guitar, slap and finger bass, tight syncopated drums, horn stabs",
            "P-Funk" to "deep synth bass, wah guitar, heavy groove drums, synth stabs",
            "Jazz-Funk" to "funky clean guitar, fretless or electric bass, ghost-note drums, horn section",
            "Funk-Soul" to "rhythm guitar, bass, drums, horn section, light percussion",
            "Disco-Funk" to "four-on-the-floor drums, octave bass, rhythm guitar, string stabs",
            "Minneapolis Funk" to "drum machine, synth bass, tight muted guitars, synth stabs",
            "Afro-Funk" to "interlocking guitars, polyrhythmic percussion, bass, horn riffs",
            "Neo-Funk" to "dry tight drums, punchy bass, clean muted guitar, minimal horns",
            "Funk-Rock" to "distorted funky guitars, slap bass, hard-hitting drums",
            "Acid Jazz" to "groovy drums, electric bass, wah guitar, light horns, percussion",
            "Fusion" to "complex drums, virtuoso but supportive electric bass, guitar comping, synth pads",
        ),
        "ECM / Nordic Jazz" to linkedMapOf(
            "Kammerjazz" to "double bass, brushed and mallet drums, sparse guitar, lots of space",
            "Nordischer Jazz" to "arco and pizzicato double bass, cymbal textures, soft synth drones",
            "Ambient-Jazz" to "atmospheric guitar swells, deep bass, subtle percussion, reverb",
            "Folk-Jazz" to "nylon guitar, double bass, frame drum, cello",
            "Weltmusik / Ethno-Jazz" to "oud or kora, tabla or frame drums, double bass, drones",
            "Neue Kammermusik" to "string trio (violin, viola, cello), clarinet pads, sparse texture",
            "Freie Improvisation (begleitend)" to "textural percussion, bowed bass, ambient guitar, open form",
            "Elegisch / Choral" to "cello, bass clarinet, double bass, soft mallets, chorale-like pads",
        ),
        "Jazz" to linkedMapOf(
            "Swing-Trio (ohne Klavier)" to "walking double bass, swing drums with brushes, archtop guitar comping",
            "Bebop-Rhythmusgruppe" to "walking bass, ride cymbal driven drums, guitar comping",
            "Modal Jazz" to "double bass ostinato, spacious drums, tenor sax pads only (no solo)",
            "Ballade" to "double bass, brushes, soft guitar or string pad",
            "Bossa Nova" to "nylon guitar, soft percussion (shaker, rimshot), mellow bass",
            "Samba-Jazz" to "samba drums, pandeiro, bass, nylon guitar",
            "Big Band" to "sax, trumpet and trombone sections (backgrounds only), swing drums, walking bass",
            "Latin-Jazz" to "congas, timbales, tumbao bass, horn backgrounds",
            "Smooth Jazz" to "smooth electric bass, clean guitar, polished drums, pads",
        ),
        "Soul / R&B / Gospel" to linkedMapOf(
            "Classic Soul" to "rhythm guitar, bass, drums, horn section, strings",
            "Neo-Soul" to "laid-back drums, warm bass, Rhodes-free pads, clean guitar",
            "Gospel" to "Hammond organ, gospel choir pads (oohs/aahs), bass, drums",
            "Motown" to "tambourine, bass, drums, rhythm guitar, strings",
            "Modern R&B" to "trap-influenced drums, sub bass, pads",
        ),
        "Pop" to linkedMapOf(
            "Pop-Band" to "electric bass, pop drums, guitars, synth pads",
            "Akustik-Pop" to "acoustic guitar, cajon, bass, light strings",
            "Synth-Pop" to "analog synths, drum machine, synth bass",
            "80s Pop" to "gated reverb drums, synth bass, chorus guitars",
            "Chanson" to "accordion, double bass, brushes, nylon guitar",
        ),
        "Latin" to linkedMapOf(
            "Salsa" to "congas, timbales, tumbao bass, horn backgrounds, tres guitar",
            "Tango" to "bandoneon, violin, double bass",
            "Cumbia" to "güira, congas, bass, accordion",
            "Flamenco" to "flamenco guitar rasgueado, cajon, palmas",
            "Afro-Cuban" to "batá drums, congas, bass, horns",
        ),
        "Blues / Country / Folk" to linkedMapOf(
            "Chicago Blues" to "shuffle drums, bass, rhythm guitar, harmonica fills between phrases",
            "Slow Blues" to "slow 12/8 drums, bass, rhythm guitar",
            "Country" to "acoustic guitar, pedal steel pads, fiddle backgrounds, bass, drums",
            "Bluegrass" to "banjo rolls, upright bass, mandolin chop, fiddle backgrounds",
            "Singer-Songwriter" to "acoustic guitar, cajon, light bass",
            "Celtic Folk" to "bodhrán, acoustic guitar, fiddle backgrounds, bass",
        ),
        "Klassik / Film" to linkedMapOf(
            "Streichquartett" to "two violins, viola, cello",
            "Kammerorchester" to "strings, woodwinds, horns",
            "Filmorchester" to "full orchestra, strings, horns, timpani, cinematic",
            "Barock-Ensemble" to "strings, harpsichord-free continuo with cello and theorbo",
            "Minimal Music" to "pulsing strings, marimba, clarinets",
        ),
        "Elektronisch / Urban" to linkedMapOf(
            "Ambient" to "evolving synth pads, soft textures",
            "Chillout / Downtempo" to "laid-back beats, warm bass, pads",
            "Lo-Fi Hip-Hop" to "vinyl crackle, relaxed boom-bap drums, warm bass",
            "Trip-Hop" to "slow breakbeats, deep bass, dark pads",
            "House" to "four-on-the-floor, house bass, pads",
            "Drum & Bass" to "fast breakbeats, reese bass, pads",
            "Reggae" to "offbeat guitar skank, one-drop drums, deep bass",
        ),
        "Eigener Stil" to linkedMapOf(
            "—" to "",
        ),
    )

    val TEMPO_FEELS = listOf("wie Aufnahme", "Half-Time", "Double-Time")
    val LANGUAGES = listOf("Deutsch", "Englisch", "Französisch", "Italienisch", "Spanisch", "Schweizerdeutsch")

    fun isCorrection(genre: String): Boolean = genre == CORRECTION

    fun substyles(genre: String): List<String> = GENRES[genre]?.keys?.toList() ?: emptyList()

    fun hint(genre: String, substyle: String): String = GENRES[genre]?.get(substyle) ?: ""
}
