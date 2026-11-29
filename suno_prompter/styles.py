"""Begleitstile mit Unterstilen. Der Hinweis (Besetzung/Charakter) geht an Gemini als Leitplanke.

Wichtig: Alle Besetzungen sind ohne Klavier und ohne Soloinstrument gedacht, weil die
Begleitung für einen live spielenden Pianisten ist. Ausnahme ist CORRECTION: Dort bleibt das
Klavier erhalten, und Suno spielt das Stück nur taktgenau und ohne Fehler nach.
"""

CORRECTION = "Korrektur (Original bereinigen)"

GENRES: dict[str, dict[str, str]] = {
    CORRECTION: {
        "Nur Klavier, taktgenau": "solo acoustic piano only, same voicings and register as the recording, "
                                  "no other instruments",
        "Klavier + leiser Puls": "acoustic piano exactly as in the recording, plus a very soft shaker or "
                                 "brushed hi-hat that only marks the beat, no bass, no fills",
        "Klavier + dezente Rhythmusgruppe": "acoustic piano exactly as in the recording, discreet brushed drums "
                                            "and soft upright bass that lock the time, no fills, no solos",
    },
    "Rock": {
        "Classic Rock": "crunchy rhythm guitar, electric bass, punchy rock drums, Hammond organ pads (no lead)",
        "Hard Rock": "heavy distorted rhythm guitars, driving bass, big drums",
        "Blues Rock": "overdriven rhythm guitar riffs, shuffle drums, bass",
        "Southern Rock": "twangy rhythm guitars, slide guitar fills only between phrases, bass, drums",
        "Progressive Rock": "odd-meter capable drums, melodic bass, layered guitars, mellotron/synth pads",
        "Indie Rock": "jangly clean guitars, tight drums, melodic bass",
        "Alternative Rock": "dynamic quiet/loud guitars, solid bass, drums",
        "Post-Rock": "tremolo and ambient guitars, swelling dynamics, toms-heavy drums, bass",
        "Grunge": "fuzzy guitars, heavy bass, loose powerful drums",
        "Psychedelic Rock": "phaser guitars, groovy bass, organ pads, tape echo",
        "Rock-Ballade": "clean arpeggiated guitars, warm bass, half-time drums, string pads",
        "Soft Rock / AOR": "clean chorus guitars, smooth bass, polished drums, synth pads",
    },
    "Funk": {
        "70s Funk": "chicken-scratch guitar, slap and finger bass, tight syncopated drums, horn stabs",
        "P-Funk": "deep synth bass, wah guitar, heavy groove drums, synth stabs",
        "Jazz-Funk": "funky clean guitar, fretless or electric bass, ghost-note drums, horn section",
        "Funk-Soul": "rhythm guitar, bass, drums, horn section, light percussion",
        "Disco-Funk": "four-on-the-floor drums, octave bass, rhythm guitar, string stabs",
        "Minneapolis Funk": "drum machine, synth bass, tight muted guitars, synth stabs",
        "Afro-Funk": "interlocking guitars, polyrhythmic percussion, bass, horn riffs",
        "Neo-Funk": "dry tight drums, punchy bass, clean muted guitar, minimal horns",
        "Funk-Rock": "distorted funky guitars, slap bass, hard-hitting drums",
        "Acid Jazz": "groovy drums, electric bass, wah guitar, light horns, percussion",
        "Fusion": "complex drums, virtuoso but supportive electric bass, guitar comping, synth pads",
    },
    "ECM / Nordic Jazz": {
        "Kammerjazz": "double bass, brushed and mallet drums, sparse guitar, lots of space",
        "Nordischer Jazz": "arco and pizzicato double bass, cymbal textures, soft synth drones",
        "Ambient-Jazz": "atmospheric guitar swells, deep bass, subtle percussion, reverb",
        "Folk-Jazz": "nylon guitar, double bass, frame drum, cello",
        "Weltmusik / Ethno-Jazz": "oud or kora, tabla or frame drums, double bass, drones",
        "Neue Kammermusik": "string trio (violin, viola, cello), clarinet pads, sparse texture",
        "Freie Improvisation (begleitend)": "textural percussion, bowed bass, ambient guitar, open form",
        "Elegisch / Choral": "cello, bass clarinet, double bass, soft mallets, chorale-like pads",
    },
    "Jazz": {
        "Swing-Trio (ohne Klavier)": "walking double bass, swing drums with brushes, archtop guitar comping",
        "Bebop-Rhythmusgruppe": "walking bass, ride cymbal driven drums, guitar comping",
        "Modal Jazz": "double bass ostinato, spacious drums, tenor sax pads only (no solo)",
        "Ballade": "double bass, brushes, soft guitar or string pad",
        "Bossa Nova": "nylon guitar, soft percussion (shaker, rimshot), mellow bass",
        "Samba-Jazz": "samba drums, pandeiro, bass, nylon guitar",
        "Big Band": "sax, trumpet and trombone sections (backgrounds only), swing drums, walking bass",
        "Latin-Jazz": "congas, timbales, tumbao bass, horn backgrounds",
        "Smooth Jazz": "smooth electric bass, clean guitar, polished drums, pads",
    },
    "Soul / R&B / Gospel": {
        "Classic Soul": "rhythm guitar, bass, drums, horn section, strings",
        "Neo-Soul": "laid-back drums, warm bass, Rhodes-free pads, clean guitar",
        "Gospel": "Hammond organ, gospel choir pads (oohs/aahs), bass, drums",
        "Motown": "tambourine, bass, drums, rhythm guitar, strings",
        "Modern R&B": "trap-influenced drums, sub bass, pads",
    },
    "Pop": {
        "Pop-Band": "electric bass, pop drums, guitars, synth pads",
        "Akustik-Pop": "acoustic guitar, cajon, bass, light strings",
        "Synth-Pop": "analog synths, drum machine, synth bass",
        "80s Pop": "gated reverb drums, synth bass, chorus guitars",
        "Chanson": "accordion, double bass, brushes, nylon guitar",
    },
    "Latin": {
        "Salsa": "congas, timbales, tumbao bass, horn backgrounds, tres guitar",
        "Tango": "bandoneon, violin, double bass",
        "Cumbia": "güira, congas, bass, accordion",
        "Flamenco": "flamenco guitar rasgueado, cajon, palmas",
        "Afro-Cuban": "batá drums, congas, bass, horns",
    },
    "Blues / Country / Folk": {
        "Chicago Blues": "shuffle drums, bass, rhythm guitar, harmonica fills between phrases",
        "Slow Blues": "slow 12/8 drums, bass, rhythm guitar",
        "Country": "acoustic guitar, pedal steel pads, fiddle backgrounds, bass, drums",
        "Bluegrass": "banjo rolls, upright bass, mandolin chop, fiddle backgrounds",
        "Singer-Songwriter": "acoustic guitar, cajon, light bass",
        "Celtic Folk": "bodhrán, acoustic guitar, fiddle backgrounds, bass",
    },
    "Klassik / Film": {
        "Streichquartett": "two violins, viola, cello",
        "Kammerorchester": "strings, woodwinds, horns",
        "Filmorchester": "full orchestra, strings, horns, timpani, cinematic",
        "Barock-Ensemble": "strings, harpsichord-free continuo with cello and theorbo",
        "Minimal Music": "pulsing strings, marimba, clarinets",
    },
    "Elektronisch / Urban": {
        "Ambient": "evolving synth pads, soft textures",
        "Chillout / Downtempo": "laid-back beats, warm bass, pads",
        "Lo-Fi Hip-Hop": "vinyl crackle, relaxed boom-bap drums, warm bass",
        "Trip-Hop": "slow breakbeats, deep bass, dark pads",
        "House": "four-on-the-floor, house bass, pads",
        "Drum & Bass": "fast breakbeats, reese bass, pads",
        "Reggae": "offbeat guitar skank, one-drop drums, deep bass",
    },
    "Eigener Stil": {"—": ""},
}

TEMPO_FEELS = ["wie Aufnahme", "Half-Time", "Double-Time"]


def is_correction(genre: str) -> bool:
    return genre == CORRECTION


def substyles(genre: str) -> list[str]:
    return list(GENRES.get(genre, {}))


def hint(genre: str, substyle: str) -> str:
    return GENRES.get(genre, {}).get(substyle, "")
