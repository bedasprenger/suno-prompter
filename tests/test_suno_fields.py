"""Felderkennung an nachgebauten Suno-Varianten, mit echtem Browser (Edge unter Windows)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suno_prompter import suno_browser  # noqa: E402

PAGES = ROOT / "tests" / "pages"


class FieldDetectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        exe = os.environ.get("SUNO_PROMPTER_TEST_BROWSER") or suno_browser.find_browser()
        if not exe:
            raise unittest.SkipTest("Kein Browser vorhanden")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = mock.patch.dict(os.environ, {"APPDATA": cls.tmp.name})
        cls.env.start()
        cls.browser = suno_browser.SunoBrowser(browser_path=exe)

    @classmethod
    def tearDownClass(cls):
        def shutdown():
            try:
                cls.browser._browser.close()
            except Exception:
                pass
        cls.browser._submit(lambda: cls._kill()).result(timeout=30)
        cls.browser.close()
        cls.env.stop()
        try:
            cls.tmp.cleanup()
        except Exception:
            pass

    @classmethod
    def _kill(cls):
        b = cls.browser
        try:
            cdp = b._ctx.pages[0].context.new_cdp_session(b._ctx.pages[0])
            cdp.send("Browser.close")
        except Exception:
            pass

    def _load(self, name):
        html = (PAGES / name).read_text(encoding="utf-8")

        def setup():
            page = self.browser._page()
            ctx = self.browser._ctx
            ctx.unroute("**/*")
            ctx.route("https://suno.com/**", lambda r: r.fulfill(body=html, content_type="text/html"))
            page.goto(suno_browser.CREATE_URL)
            return True
        self.browser._submit(setup).result(timeout=60)

    def _values(self):
        def read():
            page = self.browser._page()
            return page.evaluate(
                "() => [...document.querySelectorAll('textarea, input:not([type=file]), [contenteditable=true]')]"
                ".map(e => (e.value !== undefined ? e.value : e.innerText).trim())")
        return self.browser._submit(read).result(timeout=30)

    def _check(self, name):
        self._load(name)
        res = self.browser.fill("Mein Titel", "jazz trio, 92 bpm", "[Intro]\n[Verse]").result(timeout=120)
        self.assertTrue(res["lyrics"] and res["style"] and res["title"], res)
        values = self._values()
        self.assertIn("[Intro]\n[Verse]", values)
        self.assertIn("jazz trio, 92 bpm", values)
        self.assertIn("Mein Titel", values)

    def test_placeholders(self):
        self._check("variant_placeholder.html")

    def test_headings_and_contenteditable(self):
        self._check("variant_headings.html")

    def test_suno_layout_2026_11(self):
        self._check("variant_suno_2026_11.html")
        self.assertNotIn("jazz trio, 92 bpm", self._values()[1:2])  # nicht in "Exclude styles"

    def test_clear_keeps_audio_and_fills_exclude(self):
        self._load("variant_suno_2026_11.html")
        self.assertTrue(self.browser.has_audio().result(timeout=60))
        res = self.browser.fill("T", "funk, 96 bpm", "[Intro]", "piano, solo").result(timeout=120)
        self.assertTrue(res.get("exclude"), res)
        self.assertIn("piano, solo", self._values())
        res = self.browser.clear_fields().result(timeout=120)
        self.assertTrue(res["lyrics"] and res["style"] and res["title"], res)
        values = self._values()
        self.assertNotIn("funk, 96 bpm", values)
        self.assertNotIn("[Intro]", values)
        self.assertNotIn("T", values)
        self.assertTrue(self.browser.has_audio().result(timeout=60))

    def test_collapsed_sections(self):
        self._check("variant_collapsed.html")


if __name__ == "__main__":
    unittest.main()
