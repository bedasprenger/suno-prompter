"""Halbautomatische Steuerung von suno.com über Playwright und den installierten Edge-Browser.

Edge wird als normaler Prozess gestartet (ohne --enable-automation oder --no-sandbox) und Playwright
hängt sich nur über den Debug-Port an. Sonst blockiert Google die Anmeldung mit
"Dieser Browser oder diese App ist unter Umständen nicht sicher".

Suno hat keine offizielle API. Dieses Modul öffnet ein eigenes Browserfenster mit einem
eigenen Profil, damit die Suno-Anmeldung erhalten bleibt. Es lädt die Audiodatei hoch und
füllt Titel, Style und Lyrics aus. Auf "Create" klickt immer der Nutzer selbst.

Playwright (sync) darf nur aus einem Thread benutzt werden, daher läuft alles in einem
eigenen Worker-Thread mit Auftragswarteschlange.
"""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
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
        "role=tab[name=/advanced/i]",
    ],
    "upload_button": [
        "role=button[name=/^add audio/i]",
        "role=button[name=/upload audio/i]",
        "role=button[name=/^\\+?\\s*audio$/i]",
        "role=button[name=/upload/i]",
    ],
    "file_input": [
        "input[type=file][accept*=audio]",
        "input[type=file]",
    ],
    "lyrics": [
        "[aria-label='Lyrics editor' i][contenteditable]",
        "[aria-label='Lyrics editor' i] [contenteditable]",
        "[aria-label='Lyrics editor' i]",
        "textarea[data-testid*=lyric i]",
        "textarea[placeholder*=lyric i]",
        "textarea[placeholder*=songtext i]",
        "textarea[aria-label*=lyric i]",
        "[contenteditable=true][data-testid*=lyric i]",
        "[contenteditable=true][aria-label*=lyric i]",
        "[contenteditable=true][data-placeholder*=lyric i]",
        "[role=textbox][aria-label*=lyric i]",
    ],
    "style": [
        "textarea[aria-label='Styles' i]",
        "textarea[aria-label='Style' i]",
        "textarea[data-testid*=style i]",
        "textarea[data-testid*=tags i]",
        "textarea[placeholder*=style i]",
        "textarea[placeholder*=genre i]",
        "textarea[aria-label*=style i]",
        "[contenteditable=true][data-testid*=style i]",
        "[contenteditable=true][aria-label*=style i]",
        "[contenteditable=true][data-placeholder*=style i]",
        "[role=textbox][aria-label*=style i]",
    ],
    "title": [
        "input[data-testid*=title i]",
        "input[placeholder*=title i]",
        "input[placeholder*=titel i]",
        "input[aria-label*=title i]",
    ],
    "exclude": [
        "input[placeholder*='exclude' i]",
        "textarea[placeholder*='exclude' i]",
        "input[aria-label*='exclude' i]",
    ],
    "more_options": [
        "role=button[name=/more options/i]",
        "text=/^More Options$/i",
    ],
    "audio_present": [
        "role=button[name=/clear audio condition/i]",
        "role=button[name=/change condition type/i]",
    ],
}


def find_browser(channel: str = "msedge", explicit_path: str = "") -> str | None:
    """Sucht die exe von Edge (oder Chrome) auf Windows."""
    if explicit_path and Path(explicit_path).exists():
        return explicit_path
    roots = [os.environ.get(k, "") for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    rel = {
        "msedge": [r"Microsoft\Edge\Application\msedge.exe"],
        "chrome": [r"Google\Chrome\Application\chrome.exe"],
    }
    order = [channel] + [c for c in rel if c != channel]
    for ch in order:
        for root in roots:
            for r in rel.get(ch, []):
                cand = Path(root) / r if root else None
                if cand and cand.exists():
                    return str(cand)
    for name in ("msedge", "chrome", "chromium"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _cdp_alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1) as r:
            return r.status == 200
    except Exception:
        return False


# Überschriften, unter denen Suno die Felder anzeigt (für die Suche ohne Platzhalter)
HEADINGS = {
    "lyrics": r"^(lyrics|songtext|text)$",
    "style": r"^(styles?|style of music|genre|tags)$",
    "title": r"^(song )?(title|titel)$",
}

_NEAREST_FIELD_JS = """
([pattern, anyHeading, marker]) => {
  const re = new RegExp(pattern, 'i');
  const anyRe = new RegExp(anyHeading, 'i');
  const visible = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const FOLLOWS = Node.DOCUMENT_POSITION_FOLLOWING;
  const isLabel = (e, rx) => e.children.length <= 2 && visible(e)
      && !e.matches('textarea, input, [contenteditable=true]') && rx.test((e.innerText || '').trim());
  const all = [...document.querySelectorAll('body *')];
  // nur die innersten passenden Elemente (nicht deren Container)
  const innermost = list => list.filter(e => !list.some(o => o !== e && e.contains(o)));
  const labels = innermost(all.filter(e => isLabel(e, re)));
  const otherLabels = innermost(all.filter(e => isLabel(e, anyRe)));
  const fields = [...document.querySelectorAll('textarea, input, [contenteditable=true], [contenteditable=""], [role=textbox]')]
      .filter(f => visible(f) && !['file', 'hidden', 'checkbox', 'radio', 'range', 'button', 'submit'].includes(f.type));
  for (const label of labels) {
    const inner = fields.find(f => label.contains(f));
    if (inner) { inner.setAttribute('data-suno-prompter', marker); return true; }
    const next = fields.find(f => label.compareDocumentPosition(f) & FOLLOWS);
    if (!next) continue;
    // Kein anderer Abschnitt (z. B. "Styles") darf zwischen Überschrift und Feld liegen
    const between = otherLabels.some(o => o !== label && !o.contains(label) && !label.contains(o)
        && (label.compareDocumentPosition(o) & FOLLOWS) && (o.compareDocumentPosition(next) & FOLLOWS));
    if (between) continue;
    next.setAttribute('data-suno-prompter', marker);
    return true;
  }
  return false;
}
"""


class SunoError(Exception):
    pass


class NeedLogin(SunoError):
    pass


class SunoBrowser:
    def __init__(self, channel: str = "msedge", extra_selectors: dict | None = None, browser_path: str = ""):
        self.channel = channel
        self.browser_path = browser_path
        self.selectors = {k: list(v) for k, v in DEFAULT_SELECTORS.items()}
        for key, values in (extra_selectors or {}).items():
            if isinstance(values, str):
                values = [values]
            self.selectors[key] = list(values) + self.selectors.get(key, [])
        self._jobs: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._pw = None
        self._browser = None
        self._ctx = None

    # ---- öffentliche API (thread-sicher, liefert Futures) ----
    def open(self) -> Future:
        return self._submit(self._open)

    def upload(self, audio_path: str) -> Future:
        return self._submit(self._upload, audio_path)

    def fill(self, title: str, style: str, lyrics: str, exclude: str | None = None) -> Future:
        return self._submit(self._fill, title, style, lyrics, exclude)

    def clear_fields(self) -> Future:
        """Leert Titel, Style und Lyrics in Suno. Das hochgeladene Audio bleibt erhalten."""
        return self._submit(self._fill, "", "", "", None)

    def has_audio(self) -> Future:
        """True, wenn in Suno bereits ein Audio (z. B. als Cover) eingesetzt ist."""
        return self._submit(self._has_audio)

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
        # Nur die Verbindung trennen, das Edge-Fenster bleibt für den Nutzer offen.
        try:
            if self._browser:
                self._browser.close()
            if self._pw:
                self._pw.stop()
        except Exception:
            pass

    def _port_file(self) -> Path:
        return app_dir() / "edge_port.json"

    def _start_browser(self) -> int:
        """Startet Edge ganz normal (ohne Automatisierungs-Flags) mit eigenem Profil und Debug-Port.

        So lässt Google die Anmeldung zu, weil der Browser nicht als ferngesteuert markiert ist.
        """
        try:
            port = json.loads(self._port_file().read_text())["port"]
            if _cdp_alive(port):
                return port
        except Exception:
            pass
        exe = find_browser(self.channel, self.browser_path)
        if not exe:
            raise SunoError("Microsoft Edge wurde nicht gefunden. Bitte Edge installieren.")
        port = _free_port()
        args = [
            exe,
            f"--user-data-dir={browser_profile_dir()}",
            f"--remote-debugging-port={port}",
            "--remote-allow-origins=http://127.0.0.1",
            "--no-first-run",
            "--no-default-browser-check",
            "--start-maximized",
            CREATE_URL,
        ]
        # Nur für Tests unter Linux (z. B. als root nötig); im normalen Betrieb leer.
        extra = os.environ.get("SUNO_PROMPTER_TEST_BROWSER_ARGS", "").split()
        args[1:1] = extra
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(args, creationflags=flags, close_fds=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 20
        while time.time() < deadline:
            if _cdp_alive(port):
                self._port_file().write_text(json.dumps({"port": port}))
                return port
            time.sleep(0.3)
        raise SunoError(
            "Edge wurde gestartet, aber das Programm konnte sich nicht verbinden. "
            "Bitte alle Fenster dieses Suno-Edge schließen und erneut versuchen."
        )

    def _page(self):
        if self._browser is not None and not self._browser.is_connected():
            self._browser = self._ctx = None
        if self._ctx is None:
            from playwright.sync_api import sync_playwright
            if self._pw is None:
                self._pw = sync_playwright().start()
            port = self._start_browser()
            try:
                self._browser = self._pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
            except Exception as exc:
                raise SunoError(f"Verbindung zu Edge fehlgeschlagen: {exc}") from exc
            self._ctx = self._browser.contexts[0] if self._browser.contexts else self._browser.new_context()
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
        """Probiert alle Selektoren für key gleichzeitig, bis einer passt oder die Zeit abläuft."""
        deadline = time.time() + timeout_ms / 1000
        while True:
            for sel in self.selectors.get(key, []):
                loc = page.locator(sel).first
                try:
                    if state == "attached" and loc.count() > 0:
                        return loc
                    if state == "visible" and loc.is_visible():
                        return loc
                except Exception:
                    continue
            if time.time() >= deadline:
                return None
            page.wait_for_timeout(200)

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

    def _find_field(self, page, key: str):
        """Sucht ein Eingabefeld mit mehreren Strategien, robust gegen Umbauten bei Suno."""
        loc = self._find(page, key, timeout_ms=2500)
        if loc is not None:
            return loc
        names = {"lyrics": r"^(lyrics?( editor)?|songtext)$", "style": r"^(styles?|genre|tags)$", "title": r"title|titel"}
        # 1. Über sichtbare Beschriftung oder zugänglichen Namen
        for cand in (page.get_by_label(re.compile(names[key], re.I)),
                     page.get_by_role("textbox", name=re.compile(names[key], re.I)),
                     page.get_by_placeholder(re.compile(names[key], re.I))):
            try:
                c = cand.first
                if c.is_visible(timeout=500):
                    return c
            except Exception:
                pass
        # 2. Über die Überschrift des Abschnitts (z. B. "Lyrics", "Styles") und das Feld darunter
        marker = f"field-{key}"
        for attempt in range(2):
            try:
                if page.evaluate(_NEAREST_FIELD_JS, [HEADINGS[key], "|".join(HEADINGS.values()), marker]):
                    return page.locator(f"[data-suno-prompter='{marker}']").first
            except Exception:
                pass
            if attempt == 0:
                # Abschnitt ist evtl. eingeklappt: Überschrift anklicken und erneut suchen
                try:
                    head = page.get_by_text(re.compile(HEADINGS[key], re.I)).first
                    if head.is_visible(timeout=500):
                        head.click()
                        page.wait_for_timeout(600)
                except Exception:
                    break
        return None

    @staticmethod
    def _set_value(loc, value: str) -> bool:
        page = loc.page
        loc.scroll_into_view_if_needed(timeout=3000)
        loc.click(timeout=3000)
        try:
            loc.fill(value, timeout=3000)
        except Exception:
            # Editoren wie der Suno-Lyrics-Editor: alles markieren, löschen, Text einfügen
            page.keyboard.press("Control+A")
            page.keyboard.press("Delete")
            page.keyboard.insert_text(value)
        page.wait_for_timeout(200)
        current = loc.evaluate(
            "e => { const t = (e.value !== undefined ? e.value : e.innerText) || '';"
            " return t.replace(/\\s+/g, ' ').trim(); }")
        probe = " ".join(value.split())[:25]
        return probe in current

    def _has_audio(self) -> bool:
        page = self._ensure_create_page()
        return self._find(page, "audio_present", timeout_ms=1500) is not None

    def _fill(self, title: str, style: str, lyrics: str, exclude: str | None = None) -> dict:
        page = self._ensure_create_page()
        page.evaluate("() => document.querySelectorAll('[data-suno-prompter]').forEach(e => e.removeAttribute('data-suno-prompter'))")
        result = {}
        for key, value in (("lyrics", lyrics), ("style", style), ("title", title)):
            loc = self._find_field(page, key)
            if loc is None:
                result[key] = False
                continue
            try:
                result[key] = self._set_value(loc, value)
            except Exception:
                result[key] = False
        extras = {}
        if exclude is not None:
            # Optional: "Exclude styles" liegt evtl. unter "More Options"; fehlt es, ist das kein Fehler
            loc = self._find(page, "exclude", timeout_ms=800)
            if loc is None:
                more = self._find(page, "more_options", timeout_ms=500)
                if more is not None:
                    try:
                        more.click()
                        page.wait_for_timeout(500)
                    except Exception:
                        pass
                    loc = self._find(page, "exclude", timeout_ms=1000)
            try:
                extras["exclude"] = bool(loc) and self._set_value(loc, exclude)
            except Exception:
                extras["exclude"] = False
        if not all(result.values()):
            try:
                result["diagnose"] = self._diagnose()
            except Exception:
                pass
        result.update(extras)
        return result

    def _diagnose(self) -> str:
        """Schreibt Eingabefelder und Beschriftungen der Suno-Seite in eine Datei und macht einen Screenshot."""
        page = self._page()
        info = page.evaluate(
            """() => {
              const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 ? 'sichtbar' : 'versteckt'; };
              const fields = [...document.querySelectorAll('textarea,input,button,[role=tab],[role=textbox],[contenteditable]')]
                .map(e => ['FELD', e.tagName, e.type || '', 'ph=' + (e.placeholder || e.getAttribute('data-placeholder') || ''),
                           'aria=' + (e.getAttribute('aria-label') || ''), 'testid=' + (e.getAttribute('data-testid') || ''),
                           'name=' + (e.getAttribute('name') || ''), 'ce=' + (e.getAttribute('contenteditable') || ''),
                           vis(e), (e.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 50)].join(' | '));
              const labels = [...document.querySelectorAll('body *')]
                .filter(e => e.children.length <= 1 && /^(lyrics|styles?|title|custom|simple|advanced|instrumental)/i.test((e.innerText || '').trim()))
                .slice(0, 40).map(e => ['TEXT', e.tagName, (e.innerText || '').trim().slice(0, 40), vis(e)].join(' | '));
              return fields.concat(labels);
            }"""
        )
        out = app_dir() / "suno_diagnose.txt"
        out.write_text(page.url + "\n" + "\n".join(info), encoding="utf-8")
        try:
            page.screenshot(path=str(app_dir() / "suno_diagnose.png"), full_page=True)
        except Exception:
            pass
        return str(out)
