"""Stil "Korrektur": Klavier bleibt, nur Takt und Metrum werden sauber."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from suno_prompter import gemini_analyzer as g  # noqa: E402
from suno_prompter import styles  # noqa: E402


class CorrectionTest(unittest.TestCase):
    def test_genre_exists_with_substyles(self):
        self.assertTrue(styles.is_correction(styles.CORRECTION))
        self.assertIn(styles.CORRECTION, styles.GENRES)
        self.assertGreaterEqual(len(styles.substyles(styles.CORRECTION)), 2)
        self.assertFalse(styles.is_correction("Funk"))

    def test_instruction_keeps_piano_and_fixes_timing(self):
        text = g._build_correction_instruction(f"{styles.CORRECTION} – Nur Klavier, taktgenau",
                                               "solo acoustic piano only", True, "Deutsch", "", 88)
        self.assertIn("88 BPM", text)
        self.assertIn("Takt und Metrum", text)
        self.assertIn("Klavier ist hier das Hauptinstrument", text)
        self.assertNotIn("KEIN Klavier", text)
        self.assertIn(g.CORRECTION_EXCLUDE, text)

    def test_exclude_never_removes_piano_in_correction(self):
        ex = g._ensure_exclude("drums, piano, Keys", correction=True)
        items = [i.lower() for i in ex.split(", ")]
        self.assertNotIn("piano", items)
        self.assertNotIn("keys", items)
        self.assertIn("drums", items)
        self.assertIn("rubato", items)

    def test_normal_mode_unchanged(self):
        self.assertIn("piano", g._ensure_exclude("vocals").split(", "))
        self.assertEqual(g._clean_style("funk, solo piano, bass"), "funk, bass")


if __name__ == "__main__":
    unittest.main()
