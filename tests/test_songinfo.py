"""Übergabe aus dem Beda Stil-Komponisten: WAV + <name>.songinfo.json."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from suno_prompter import gemini_analyzer, songinfo, styles  # noqa: E402

INFO = {
    "format": "beda-songinfo/1", "title": "Stille Stunde", "key": "Eb major", "key_de": "Eb Dur",
    "tempo_bpm": 72, "time_signature": "4/4", "style": "piano ballad", "feel": "straight eighths",
    "duration_s": 151.2, "form": "Intro · Strophe 1 · Refrain 1",
    "sections": [
        {"name": "Intro", "part": "Intro", "bars": 2, "chords": ["Eb", "Bb/D"]},
        {"name": "Refrain 1", "part": "Chorus", "bars": 2, "chords": ["Ab Bb", "Eb"]},
    ],
}


class SongInfoTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.wav = self.dir / "Stille Stunde.wav"
        self.wav.write_bytes(b"RIFF0000WAVE")

    def test_load_next_to_audio(self):
        self.assertIsNone(songinfo.load(self.wav))
        (self.dir / "Stille Stunde.songinfo.json").write_text(json.dumps(INFO), encoding="utf-8")
        self.assertEqual(songinfo.load(self.wav)["tempo_bpm"], 72)

    def test_foreign_json_ignored(self):
        (self.dir / "Stille Stunde.songinfo.json").write_text('{"tempo": 1}', encoding="utf-8")
        self.assertIsNone(songinfo.load(self.wav))

    def test_facts_text_lists_form_and_chords(self):
        t = songinfo.facts_text(INFO)
        self.assertIn("72 BPM", t)
        self.assertIn("Eb major", t)
        self.assertIn("[Chorus] Refrain 1, 2 Takte: Ab Bb | Eb", t)

    def test_suggested_genres_exist(self):
        for style in ("pop", "rock", "piano ballad", "blues / funk", "jazz"):
            for feel in ("straight eighths", "swing eighths", "triplet feel (12/8 feel)"):
                g = songinfo.suggested_genre({"style": style, "feel": feel})
                self.assertIn(g[0], styles.GENRES)
                self.assertIn(g[1], styles.substyles(g[0]))

    def test_analyze_appends_facts(self):
        resp = mock.MagicMock(parsed={"analyse": {}, "titel": "x", "style": "pop band", "lyrics": "[End]",
                                      "exclude": "", "hinweise": ""})
        with mock.patch.object(gemini_analyzer, "genai"), \
                mock.patch.object(gemini_analyzer, "_audio_part", return_value="AUDIO"), \
                mock.patch.object(gemini_analyzer, "_generate", return_value=(resp, "m")) as gen:
            gemini_analyzer.analyze("k", "m", str(self.wav), "Pop – Pop-Band", "", song_info=INFO)
        instruction = gen.call_args[0][2][1]
        self.assertIn("GESICHERTE FAKTEN", instruction)
        self.assertIn("Bb/D", instruction)

    def test_main_takes_audio_argument(self):
        try:
            from suno_prompter import app as app_module
        except ImportError as exc:  # kein tkinter
            raise unittest.SkipTest(str(exc))
        with mock.patch.object(app_module, "App") as App:
            app_module.main([str(self.wav)])
            App.assert_called_once_with(audio_path=str(self.wav))
            App.reset_mock()
            app_module.main(["--egal", str(self.dir / "fehlt.wav")])
            App.assert_called_once_with(audio_path=None)


if __name__ == "__main__":
    unittest.main()
