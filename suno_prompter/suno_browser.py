"""Halbautomatische Steuerung von suno.com über Playwright und den installierten Edge-Browser.

Suno hat keine offizielle API. Dieses Modul öffnet ein eigenes Browserfenster mit einem
eigenen Profil, damit die Suno-Anmeldung erhalten bleibt. Es lädt die Audiodatei hoch und
füllt Titel, Style und Lyrics aus. Auf "Create" klickt immer der Nutzer selbst.

Playwright (sync) darf nur aus einem Thread benutzt werden, daher läuft alles in einem
eigenen Worker-Thread mit Auftragswarteschlange.
"""
from __future__ import annotations

import queue
import re
import threading
from concurrent.futures import Future
from pathlib import Path

from .config import app_dir, browser_profile_dir

CREATE_URL = "https://suno.com/create"

# Kandidaten für die Felder. Suno ändert seine Seite gelegentlich; eigene Selektoren
# können in einstellungen.json unter "suno_selectors" ergänzt werden (werden zuerst probiert).
DEFAULT_SELECTORS: dict[str, list[str]] = {
    "custom_toggle": [
        "role=button[name=/^custom$/i]",
        "role=tab[name=/custom/i]",
        "text=/^Custom$/i",
        "role=button[name=/advanced/i]",
    ],
    "upload_button": [
        "role=button[name=/upload audio/i]",
        "role=button[name=/^\\+?\\s*audio$/i]",
        "role=button[name=/upload/i]",
    ],
    "file_input": [
        "input[type=file][accept*=audio]",
        "input[type=file]",
    ],
    "lyrics": [
        "textarea[data-testid*=lyrics i]",
        "textarea[placeholder*=lyrics i]",
        "textarea[placeholder*=songtext i]",
        "textarea[aria-label*=lyrics i]",
    ],
    "style": [
        "textarea[data-testid*=style i]",
        "textarea[placeholder*=style i]",
        "input[placeholder*=style i]",
        "textarea[placeholder*=genre i]",
        "textarea[aria-label*=style i]",
    ],
    "title": [
        "input[data-testid*=title i]",
        "input[placeholder*=title i]",
        "input[placeholder*=titel i]",
        "input[aria-label*=title i]",
    ],
}


class SunoError(Exception):
    pass


class NeedLogin(SunoError):
    pass


class SunoBrowser:
    def __init__(self, channel: str = "msedge", extra_selectors: dict | None = None):
        self.channel = channel
        self.selectors = {k: list(v) for k, v in DEFAULT_SELECTORS.items()}
        for key, values in (extra_selectors or {}).items():
            if isinstance(values, str):
                values = [values]
            self.selectors[key] = list(values) + self.selectors.get(key, [])
        self._jobs: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._pw = None
        self._ctx = None

    # ---- öffentliche API (thread-sicher, liefert Futures) ----
    def open(self) -> Future:
        return self._submit(self._open)

    def upload(self, audio_path: str) -> Future:
        return self._submit(self._upload, audio_path)

    def fill(self, title: str, style: str, lyrics: str) -> Future:
        return self._submit(self._fill, title, style, lyrics)

    def diagnose(self) -> Future:
        return self._submit(self._diagnose)

    def close(self) -> None:
        self._jobs.put(None)

    # ---- intern ----
    def _submit(self, fn, *args) -> Future:
        fut: Future = Future()
        self._jobs.put((fn, args, fut))
        return fut

    def _run(self) -> None:
        while True:
            job = self._jobs.get()
            if job is None:
                break
            fn, args, fut = job
            try:
                fut.set_result(fn(*args))
            except Exception as exc:  # an die Oberfläche weiterreichen
                fut.set_exception(exc)
        try:
            if self._ctx:
                self._ctx.close()
            if self._pw:
                self._pw.stop()
        except Exception:
            pass

    def _page(self):
        if self._ctx is None:
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
            try:
                self._ctx = self._pw.chromium.launch_persistent_context(
                    str(browser_profile_dir()),
                    channel=self.channel or None,
                    headless=False,
                    no_viewport=True,
                    args=["--start-maximized"],
                )
            except Exception as exc:
                raise SunoError(
                    f"Der Browser '{self.channel}' konnte nicht gestartet werden. "
                    f"Ist Microsoft Edge installiert? Details: {exc}"
                ) from exc
        pages = [p for p in self._ctx.pages if not p.is_closed()]
        if not pages:
            return self._ctx.new_page()
        for p in pages:
            if "suno.com" in p.url:
                return p
        return pages[0]

    def _open(self) -> str:
        page = self._page()
        if "suno.com/create" not in page.url:
            page.goto(CREATE_URL, wait_until="domcontentloaded")
        page.bring_to_front()
        return page.url

    def _find(self, page, key: str, timeout_ms: int = 4000, state: str = "visible"):
        for sel in self.selectors.get(key, []):
            loc = page.locator(sel).first
            try:
                loc.wait_for(state=state, timeout=timeout_ms)
                return loc
            except Exception:
                continue
        return None

    def _ensure_create_page(self):
        page = self._page()
        if "suno.com/create" not in page.url:
            page.goto(CREATE_URL, wait_until="domcontentloaded")
        page.bring_to_front()
        page.wait_for_timeout(1500)
        if re.search(r"sign-?in|login|accounts\.", page.url, re.I):
            raise NeedLogin("Bitte im geöffneten Browserfenster bei Suno anmelden und dann erneut versuchen.")
        # Custom-Modus einschalten, falls nur einfache Eingabe sichtbar ist
        if self._find(page, "lyrics", timeout_ms=1500) is None:
            toggle = self._find(page, "custom_toggle", timeout_ms=1500)
            if toggle is not None:
                try:
                    toggle.click()
                    page.wait_for_timeout(800)
                except Exception:
                    pass
        return page

    def _upload(self, audio_path: str) -> str:
        path = Path(audio_path)
        if not path.exists():
            raise SunoError(f"Datei nicht gefunden: {path}")
        page = self._ensure_create_page()
        file_input = self._find(page, "file_input", timeout_ms=1500, state="attached")
        if file_input is not None:
            file_input.set_input_files(str(path))
            return "hochgeladen"
        button = self._find(page, "upload_button", timeout_ms=3000)
        if button is None:
            raise SunoError(
                "Der Upload-Knopf wurde auf der Suno-Seite nicht gefunden. Bitte die Datei einmal "
                "von Hand hochladen und 'Suno-Seite prüfen' ausführen, damit die Erkennung angepasst werden kann."
            )
        try:
            with page.expect_file_chooser(timeout=8000) as chooser_info:
                button.click()
            chooser_info.value.set_files(str(path))
            return "hochgeladen"
        except Exception:
            # Manche Versionen öffnen erst ein Menü, danach erscheint das Datei-Input
            file_input = self._find(page, "file_input", timeout_ms=4000, state="attached")
            if file_input is None:
                raise SunoError("Suno hat kein Dateiauswahlfenster geöffnet. Bitte die Datei von Hand hochladen.")
            file_input.set_input_files(str(path))
            return "hochgeladen"

    def _fill(self, title: str, style: str, lyrics: str) -> dict:
        page = self._ensure_create_page()
        result = {}
        for key, value in (("lyrics", lyrics), ("style", style), ("title", title)):
            loc = self._find(page, key)
            if loc is None:
                result[key] = False
                continue
            try:
                loc.scroll_into_view_if_needed(timeout=3000)
                loc.fill(value)
                result[key] = True
            except Exception:
                result[key] = False
        return result

    def _diagnose(self) -> str:
        """Schreibt die Eingabefelder der Suno-Seite in eine Datei, um Selektoren anzupassen."""
        page = self._page()
        info = page.evaluate(
            """() => [...document.querySelectorAll('textarea,input,button,[role=tab],[contenteditable=true]')]
                .map(e => [e.tagName, e.type || '', e.placeholder || '', e.getAttribute('aria-label') || '',
                           e.getAttribute('data-testid') || '', e.getAttribute('accept') || '',
                           (e.innerText || '').trim().slice(0, 40)].join(' | '))"""
        )
        out = app_dir() / "suno_diagnose.txt"
        out.write_text(page.url + "\n" + "\n".join(info), encoding="utf-8")
        return str(out)
