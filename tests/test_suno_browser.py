"""Edge muss ohne Automatisierungs-Flags gestartet werden, sonst blockiert Google die Anmeldung."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from suno_prompter import suno_browser  # noqa: E402


class StartBrowserTest(unittest.TestCase):
    def test_edge_started_without_automation_flags(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ, {"APPDATA": tmp, "SUNO_PROMPTER_TEST_BROWSER_ARGS": ""}), \
             mock.patch.object(suno_browser, "find_browser", return_value="msedge.exe"), \
             mock.patch.object(suno_browser, "_cdp_alive", side_effect=[True]), \
             mock.patch.object(suno_browser.subprocess, "Popen") as popen:
            b = suno_browser.SunoBrowser()
            try:
                port = b._start_browser()
            finally:
                b.close()
        args = popen.call_args.args[0]
        self.assertEqual(args[0], "msedge.exe")
        self.assertIn(f"--remote-debugging-port={port}", args)
        self.assertTrue(any(a.startswith("--user-data-dir=") for a in args))
        for bad in ("--enable-automation", "--no-sandbox", "--headless"):
            self.assertFalse(any(a.startswith(bad) for a in args), bad)


if __name__ == "__main__":
    unittest.main()
