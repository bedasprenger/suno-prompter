"""Prüft den echten Weg von der Oberfläche bis zur Gemini-Anfrage (Gemini selbst ist simuliert)."""
import gc
import inspect
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from google.genai import errors  # noqa: E402

from suno_prompter import app as app_module  # noqa: E402
from suno_prompter import gemini_analyzer  # noqa: E402

ANSWER = {
    "analyse": {"tonart": "C-Dur", "tempo_bpm": 92, "taktart": "4/4", "stimmung": "ruhig", "form": "AABA"},
    "titel": "Abendlicht", "style": "jazz trio, brushed drums, 92 bpm", "lyrics": "[Intro]\n[End]",
    "exclude": "vocals",
    "hinweise": "Cover verwenden.",
}


def _fake_response():
    r = mock.MagicMock()
    r.parsed = None
    r.text = json.dumps(ANSWER)
    return r


def _make_app():
    try:
        return app_module.App()
    except Exception as exc:  # kein Bildschirm (z. B. Linux ohne X)
        raise unittest.SkipTest(f"Keine Oberfläche verfügbar: {exc}")


class AnalyzeSignatureTest(unittest.TestCase):
    def test_app_call_matches_analyze_signature(self):
        """Die Argumente, die die Oberfläche übergibt, müssen zu analyze() passen."""
        sig = inspect.signature(gemini_analyzer.analyze)
        sig.bind("key", "auto", "a.mp3", "Funk – 70s Funk", "hint", custom_style="", instrumental=True,
                 language="Deutsch", extra="", progress=lambda m: None, tempo_bpm=96, tempo_feel="Half-Time")


class AppFlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"APPDATA": self.tmp.name})
        self.env.start()
        self.audio = Path(self.tmp.name) / "klavier.mp3"
        self.audio.write_bytes(b"ID3" + b"\0" * 100)
        self.patches = [
            mock.patch.object(app_module.credentials, "get_gemini_key", return_value="test-key"),
            mock.patch.object(app_module.messagebox, "showerror"),
            mock.patch.object(app_module.messagebox, "showwarning"),
            mock.patch.object(app_module.messagebox, "showinfo"),
            mock.patch("time.sleep"),
        ]
        self.mocks = [p.start() for p in self.patches]

    def tearDown(self):
        gc.collect()  # Tk-Objekte im Hauptthread aufräumen, nicht später in einem anderen Thread
        for p in self.patches:
            p.stop()
        self.env.stop()
        self.tmp.cleanup()

    def _run_analyze(self, generate):
        app = _make_app()
        try:
            app.file_var.set(str(self.audio))
            with mock.patch("google.genai.models.Models.generate_content", generate), \
                 mock.patch("google.genai.models.Models.list", lambda self, **k: []):
                app._analyze()
                deadline = time.time() + 15
                while str(app.analyze_btn.cget("state")) == "disabled" and time.time() < deadline:
                    app.update()
            app.update()
            return app
        except Exception:
            app.destroy()
            raise

    def test_analyze_fills_fields(self):
        app = self._run_analyze(lambda self, model, contents, config=None: _fake_response())
        try:
            self.mocks[1].assert_not_called()  # keine Fehlermeldung
            self.assertEqual(app.title_var.get(), "Abendlicht")
            self.assertIn("jazz trio", app._text(app.style_text))
            self.assertIn("C-Dur", app.analysis_var.get())
        finally:
            app.destroy()

    def test_prompt_contains_rules_tempo_and_substyle(self):
        seen = {}

        def gen(self, model, contents, config=None):
            seen["prompt"] = contents[1]
            return _fake_response()

        app = _make_app()
        try:
            app.file_var.set(str(self.audio))
            app.genre_var.set("ECM / Nordic Jazz")
            app._on_genre()
            app.substyle_var.set("Kammerjazz")
            app.tempo_var.set("84")
            with mock.patch("google.genai.models.Models.generate_content", gen), \
                 mock.patch("google.genai.models.Models.list", lambda self, **k: []):
                app._analyze()
                deadline = time.time() + 15
                while "prompt" not in seen or str(app.analyze_btn.cget("state")) == "disabled":
                    app.update()
                    if time.time() > deadline:
                        break
            prompt = seen["prompt"]
            self.assertIn("ECM / Nordic Jazz – Kammerjazz", prompt)
            self.assertIn("84 BPM", prompt)
            self.assertIn("KEIN Klavier", prompt)
            self.assertIn("Harmonik", prompt)
            self.assertIn("piano", app.exclude_var.get())
        finally:
            app.destroy()

    def test_small_window_can_scroll(self):
        app = _make_app()
        try:
            app.state("normal")
            app.geometry("800x500")
            for _ in range(20):
                app.update()
            canvas = app.scroll_canvas
            self.assertLess(canvas.yview()[1], 1.0)  # nicht alles sichtbar, also Scrollleiste aktiv
            canvas.yview_scroll(100, "units")
            app.update()
            self.assertEqual(canvas.yview()[1], 1.0)  # bis ganz nach unten erreichbar
        finally:
            app.destroy()

    def test_correction_style_keeps_piano(self):
        seen = {}

        def gen(self, model, contents, config=None):
            seen["prompt"] = contents[1]
            return _fake_response()

        app = _make_app()
        try:
            app.file_var.set(str(self.audio))
            app.genre_var.set(app_module.styles.CORRECTION)
            app._on_genre()
            self.assertIn("Korrektur", app.mode_var.get())
            self.assertEqual(app.exclude_var.get(), gemini_analyzer.CORRECTION_EXCLUDE)
            with mock.patch("google.genai.models.Models.generate_content", gen), \
                 mock.patch("google.genai.models.Models.list", lambda self, **k: []):
                app._analyze()
                deadline = time.time() + 15
                while "prompt" not in seen or str(app.analyze_btn.cget("state")) == "disabled":
                    app.update()
                    if time.time() > deadline:
                        break
            prompt = seen["prompt"]
            self.assertIn("Hauptinstrument", prompt)
            self.assertNotIn("KEIN Klavier", prompt)
            self.assertNotIn("piano", app.exclude_var.get().split(", "))
            self.assertIn("rubato", app.exclude_var.get())
        finally:
            app.destroy()

    def test_new_variant_clears_suno_and_refills_without_upload(self):
        app = _make_app()
        try:
            app.file_var.set(str(self.audio))
            app.title_var.set("Alt")
            fake = mock.MagicMock()
            from concurrent.futures import Future

            def done(value):
                f = Future()
                f.set_result(value)
                return f
            fake.clear_fields.return_value = done({})
            fake.fill.return_value = done({"title": True, "style": True, "lyrics": True})
            app.suno = fake
            with mock.patch("google.genai.models.Models.generate_content",
                            lambda self, model, contents, config=None: _fake_response()), \
                 mock.patch("google.genai.models.Models.list", lambda self, **k: []):
                app._new_variant()
                self.assertEqual(app.title_var.get(), "")  # sofort geleert
                deadline = time.time() + 15
                while not fake.fill.called and time.time() < deadline:
                    app.update()
            fake.clear_fields.assert_called_once()
            fake.upload.assert_not_called()
            args = fake.fill.call_args.args
            self.assertEqual(args[0], "Abendlicht")
            app.suno = None
        finally:
            app.destroy()

    def test_overload_then_success(self):
        calls = []

        def gen(self, model, contents, config=None):
            calls.append(model)
            if len(calls) < 3:
                raise errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})
            return _fake_response()

        app = self._run_analyze(gen)
        try:
            self.mocks[1].assert_not_called()
            self.assertEqual(app.title_var.get(), "Abendlicht")
            self.assertEqual(len(calls), 3)
        finally:
            app.destroy()

    def test_all_busy_shows_friendly_warning(self):
        def gen(self, model, contents, config=None):
            raise errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})

        app = self._run_analyze(gen)
        try:
            self.mocks[1].assert_not_called()  # kein Rohfehler
            self.mocks[2].assert_called_once()
            self.assertIn("überlastet", self.mocks[2].call_args.args[1])
        finally:
            app.destroy()


if __name__ == "__main__":
    unittest.main()
