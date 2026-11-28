"""Oberfläche des Suno-Prompters (tkinter)."""
from __future__ import annotations

import shutil
import threading
import tkinter as tk
import webbrowser
from concurrent.futures import Future
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import credentials, gemini_analyzer
from .config import Settings, app_dir, browser_profile_dir
from . import styles
from .suno_browser import NeedLogin, SunoBrowser

LANGUAGES = ["Deutsch", "Englisch", "Französisch", "Italienisch", "Spanisch", "Schweizerdeutsch"]
AI_STUDIO_URL = "https://aistudio.google.com/apikey"


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Suno-Prompter – Begleitung zur Klavieraufnahme")
        self.geometry("1060x880")
        self.minsize(820, 700)
        self.settings = Settings.load()
        self.suno: SunoBrowser | None = None
        self.result: gemini_analyzer.PromptResult | None = None
        self._bg_status: str | None = None  # Statusmeldungen aus Hintergrund-Threads
        if self.settings.gemini_model == "gemini-2.5-flash":  # für neue Nutzer abgeschaltet
            self.settings.gemini_model = "auto"
            self.settings.save()

        self._build_menu()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(300, self._ensure_api_key)

    # ------------------------------------------------------------------ UI
    def _build_menu(self) -> None:
        menubar = tk.Menu(self)
        m = tk.Menu(menubar, tearoff=False)
        m.add_command(label="Gemini-API-Schlüssel ändern …", command=lambda: self._ask_api_key(force=True))
        m.add_command(label="Gemini-API-Schlüssel löschen", command=self._delete_api_key)
        m.add_command(label="Gemini-Modell ändern …", command=self._change_model)
        m.add_separator()
        m.add_command(label="Suno-Anmeldung zurücksetzen", command=self._reset_suno_login)
        m.add_command(label="Suno-Seite prüfen (Diagnose)", command=self._diagnose)
        m.add_command(label="Einstellungsordner öffnen", command=lambda: webbrowser.open(app_dir().as_uri()))
        menubar.add_cascade(label="Einstellungen", menu=m)
        self.config(menu=menubar)

    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 4}
        root = ttk.Frame(self, padding=10)
        root.pack(fill="both", expand=True)
        root.columnconfigure(1, weight=1)

        # Datei
        ttk.Label(root, text="Klavieraufnahme:").grid(row=0, column=0, sticky="w", **pad)
        self.file_var = tk.StringVar()
        ttk.Entry(root, textvariable=self.file_var).grid(row=0, column=1, sticky="ew", **pad)
        ttk.Button(root, text="Durchsuchen …", command=self._choose_file).grid(row=0, column=2, **pad)

        # Stil: Genre + Unterstil
        ttk.Label(root, text="Begleitstil:").grid(row=1, column=0, sticky="w", **pad)
        style_row = ttk.Frame(root)
        style_row.grid(row=1, column=1, columnspan=2, sticky="ew", **pad)
        genre = self.settings.last_genre if self.settings.last_genre in styles.GENRES else "Funk"
        self.genre_var = tk.StringVar(value=genre)
        self.genre_box = ttk.Combobox(style_row, textvariable=self.genre_var, values=list(styles.GENRES),
                                      state="readonly", width=24)
        self.genre_box.pack(side="left")
        self.genre_box.bind("<<ComboboxSelected>>", lambda e: self._on_genre())
        ttk.Label(style_row, text="  Unterstil:").pack(side="left")
        sub = self.settings.last_substyle if self.settings.last_substyle in styles.substyles(genre) else styles.substyles(genre)[0]
        self.substyle_var = tk.StringVar(value=sub)
        self.substyle_box = ttk.Combobox(style_row, textvariable=self.substyle_var, values=styles.substyles(genre),
                                         state="readonly", width=32)
        self.substyle_box.pack(side="left", fill="x", expand=True)

        ttk.Label(root, text="Eigener Stil:").grid(row=2, column=0, sticky="w", **pad)
        self.custom_var = tk.StringVar()
        self.custom_entry = ttk.Entry(root, textvariable=self.custom_var)
        self.custom_entry.grid(row=2, column=1, columnspan=2, sticky="ew", **pad)

        opts = ttk.Frame(root)
        opts.grid(row=3, column=1, columnspan=2, sticky="w", **pad)
        self.instrumental_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="Instrumental (ohne Gesang)", variable=self.instrumental_var,
                        command=self._toggle_custom).pack(side="left")
        ttk.Label(opts, text="  Sprache:").pack(side="left")
        self.lang_var = tk.StringVar(value=self.settings.lyrics_language)
        self.lang_box = ttk.Combobox(opts, textvariable=self.lang_var, values=LANGUAGES, width=11)
        self.lang_box.pack(side="left")
        ttk.Label(opts, text="  Tempo BPM (leer = Aufnahme):").pack(side="left")
        self.tempo_var = tk.StringVar()
        ttk.Spinbox(opts, textvariable=self.tempo_var, from_=30, to=260, width=6).pack(side="left")
        ttk.Label(opts, text=" ").pack(side="left")
        self.feel_var = tk.StringVar(value=styles.TEMPO_FEELS[0])
        ttk.Combobox(opts, textvariable=self.feel_var, values=styles.TEMPO_FEELS, state="readonly",
                     width=12).pack(side="left")

        ttk.Label(root, text="Zusätzliche Wünsche:").grid(row=4, column=0, sticky="w", **pad)
        self.extra_var = tk.StringVar()
        ttk.Entry(root, textvariable=self.extra_var).grid(row=4, column=1, columnspan=2, sticky="ew", **pad)

        self.analyze_btn = ttk.Button(root, text="Mit Gemini analysieren und Prompt erstellen", command=self._analyze)
        self.analyze_btn.grid(row=5, column=1, sticky="w", **pad)

        ttk.Separator(root).grid(row=6, column=0, columnspan=3, sticky="ew", pady=8)

        # Ergebnis
        ttk.Label(root, text="Analyse:").grid(row=7, column=0, sticky="nw", **pad)
        self.analysis_var = tk.StringVar(value="–")
        ttk.Label(root, textvariable=self.analysis_var, wraplength=760, justify="left").grid(
            row=7, column=1, columnspan=2, sticky="w", **pad)

        ttk.Label(root, text="Titel:").grid(row=8, column=0, sticky="w", **pad)
        self.title_var = tk.StringVar()
        ttk.Entry(root, textvariable=self.title_var).grid(row=8, column=1, sticky="ew", **pad)
        ttk.Button(root, text="Kopieren", command=lambda: self._copy(self.title_var.get())).grid(row=8, column=2, **pad)

        ttk.Label(root, text="Style:").grid(row=9, column=0, sticky="nw", **pad)
        self.style_text = tk.Text(root, height=5, wrap="word")
        self.style_text.grid(row=9, column=1, sticky="nsew", **pad)
        ttk.Button(root, text="Kopieren", command=lambda: self._copy(self._text(self.style_text))).grid(row=9, column=2, sticky="n", **pad)

        ttk.Label(root, text="Lyrics:").grid(row=10, column=0, sticky="nw", **pad)
        self.lyrics_text = tk.Text(root, height=14, wrap="word")
        self.lyrics_text.grid(row=10, column=1, sticky="nsew", **pad)
        ttk.Button(root, text="Kopieren", command=lambda: self._copy(self._text(self.lyrics_text))).grid(row=10, column=2, sticky="n", **pad)
        root.rowconfigure(10, weight=1)

        ttk.Label(root, text="Ausschließen:").grid(row=11, column=0, sticky="w", **pad)
        self.exclude_var = tk.StringVar(value=gemini_analyzer.DEFAULT_EXCLUDE)
        ttk.Entry(root, textvariable=self.exclude_var).grid(row=11, column=1, sticky="ew", **pad)
        ttk.Button(root, text="Kopieren", command=lambda: self._copy(self.exclude_var.get())).grid(row=11, column=2, **pad)

        self.hint_var = tk.StringVar()
        ttk.Label(root, textvariable=self.hint_var, wraplength=760, foreground="#555").grid(
            row=12, column=1, columnspan=2, sticky="w", **pad)

        # Suno
        bar = ttk.Frame(root)
        bar.grid(row=13, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        ttk.Button(bar, text="Suno öffnen / anmelden", command=self._open_suno).pack(side="left", padx=4)
        ttk.Button(bar, text="1. Audio hochladen", command=self._upload).pack(side="left", padx=4)
        ttk.Button(bar, text="2. Felder ausfüllen", command=self._fill).pack(side="left", padx=4)
        ttk.Button(bar, text="Alles an Suno senden", command=self._send_all).pack(side="left", padx=4)
        ttk.Button(bar, text="Neue Variante (Audio bleibt)", command=self._new_variant).pack(side="left", padx=4)

        self.status_var = tk.StringVar(value="Bereit.")
        ttk.Label(self, textvariable=self.status_var, relief="sunken", anchor="w", padding=4).pack(fill="x", side="bottom")
        self._toggle_custom()

    # ------------------------------------------------------------- helpers
    def _status(self, text: str) -> None:
        self.status_var.set(text)

    @staticmethod
    def _text(widget: tk.Text) -> str:
        return widget.get("1.0", "end").strip()

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        widget.delete("1.0", "end")
        widget.insert("1.0", value)

    def _copy(self, value: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(value)
        self._status("In die Zwischenablage kopiert.")

    def _on_genre(self) -> None:
        subs = styles.substyles(self.genre_var.get())
        self.substyle_box.configure(values=subs)
        self.substyle_var.set(subs[0] if subs else "")
        self._toggle_custom()

    def _toggle_custom(self) -> None:
        self.custom_entry.configure(state="normal" if self.genre_var.get() == "Eigener Stil" else "disabled")
        self.lang_box.configure(state="disabled" if self.instrumental_var.get() else "normal")

    def _wait(self, fut: Future, on_ok, on_err=None) -> None:
        """Wartet ohne die Oberfläche zu blockieren."""
        if self._bg_status:
            self._status(self._bg_status)
            self._bg_status = None
        if not fut.done():
            self.after(200, lambda: self._wait(fut, on_ok, on_err))
            return
        exc = fut.exception()
        if exc is None:
            on_ok(fut.result())
        elif on_err is not None:
            on_err(exc)
        else:
            self._status("Fehler.")
            messagebox.showerror("Fehler", str(exc))

    def _progress(self, msg: str) -> None:
        """Wird aus dem Hintergrund-Thread aufgerufen; die Anzeige erfolgt in _wait."""
        self._bg_status = msg

    def _run_bg(self, fn, *args) -> Future:
        fut: Future = Future()

        def worker():
            try:
                fut.set_result(fn(*args))
            except Exception as exc:
                fut.set_exception(exc)
        threading.Thread(target=worker, daemon=True).start()
        return fut

    # --------------------------------------------------------- credentials
    def _ensure_api_key(self) -> None:
        if not credentials.get_gemini_key():
            self._ask_api_key(force=False)

    def _ask_api_key(self, force: bool) -> None:
        if not force:
            if messagebox.askyesno(
                "Gemini-API-Schlüssel",
                "Für die Analyse wird einmalig ein Gemini-API-Schlüssel benötigt.\n\n"
                "Soll Google AI Studio geöffnet werden, um einen kostenlosen Schlüssel zu erstellen?",
            ):
                webbrowser.open(AI_STUDIO_URL)
        key = simpledialog.askstring("Gemini-API-Schlüssel", "API-Schlüssel einfügen:", show="*", parent=self)
        if not key:
            return
        self._status("Prüfe Schlüssel …")

        def ok(model: str):
            credentials.set_gemini_key(key)
            self._remember_model(model)
            self._status(f"Schlüssel gespeichert (Windows-Anmeldeinformationsverwaltung). Modell: {model}")
            messagebox.showinfo("Gemini", f"Der Schlüssel funktioniert und wurde sicher gespeichert.\nModell: {model}")

        def err(exc):
            if isinstance(exc, gemini_analyzer.KeyInvalid):
                self._status("Schlüssel ungültig.")
                messagebox.showerror("Gemini", f"Google hat den Schlüssel abgelehnt:\n{exc}")
            elif isinstance(exc, gemini_analyzer.GeminiBusy):
                credentials.set_gemini_key(key)
                self._status("Schlüssel gespeichert. Gemini ist gerade ausgelastet.")
                messagebox.showinfo("Gemini", "Der Schlüssel ist gültig und wurde gespeichert.\n\n" + str(exc))
            elif isinstance(exc, gemini_analyzer.ModelUnavailable):
                credentials.set_gemini_key(key)
                self._status("Schlüssel gespeichert, aber kein Gemini-Modell erreichbar.")
                messagebox.showwarning(
                    "Gemini", "Der Schlüssel wurde gespeichert, aber kein Gemini-Modell hat geantwortet. "
                    "Unter Einstellungen → 'Gemini-Modell ändern' kann ein Modellname eingetragen werden.\n\n"
                    f"{exc}")
            else:
                self._status("Prüfung fehlgeschlagen.")
                messagebox.showerror("Gemini", f"Die Prüfung ist fehlgeschlagen (Netzwerk oder Dienst):\n{exc}")

        self._wait(self._run_bg(gemini_analyzer.check_key, key.strip(), self.settings.gemini_model, self._progress), ok, err)

    def _delete_api_key(self) -> None:
        if messagebox.askyesno("Löschen", "Gespeicherten Gemini-Schlüssel wirklich löschen?"):
            credentials.delete_gemini_key()
            self._status("Gemini-Schlüssel gelöscht.")

    def _remember_model(self, model: str) -> None:
        if model and model != self.settings.gemini_model:
            self.settings.gemini_model = model
            self.settings.save()

    def _change_model(self) -> None:
        model = simpledialog.askstring(
            "Gemini-Modell", "Modellname (oder 'auto' für das neueste verfügbare Flash-Modell):",
            initialvalue=self.settings.gemini_model, parent=self)
        if model:
            self.settings.gemini_model = model.strip()
            self.settings.save()

    def _reset_suno_login(self) -> None:
        if not messagebox.askyesno("Suno", "Gespeicherte Suno-Anmeldung löschen? Du musst dich danach neu anmelden."):
            return
        if self.suno:
            self.suno.close()
            self.suno = None
        shutil.rmtree(browser_profile_dir(), ignore_errors=True)
        self._status("Suno-Anmeldung zurückgesetzt.")

    # ------------------------------------------------------------ actions
    def _choose_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Klavieraufnahme wählen",
            initialdir=self.settings.last_dir or str(Path.home()),
            filetypes=[("Audio", "*.mp3 *.wav"), ("Alle Dateien", "*.*")],
        )
        if path:
            self.file_var.set(path)
            self.settings.last_dir = str(Path(path).parent)
            self.settings.save()

    def _analyze(self, then=None) -> None:
        key = credentials.get_gemini_key()
        if not key:
            self._ask_api_key(force=False)
            return
        path = self.file_var.get().strip()
        if not path or not Path(path).exists():
            messagebox.showwarning("Datei", "Bitte zuerst eine MP3- oder WAV-Datei wählen.")
            return
        genre, sub = self.genre_var.get(), self.substyle_var.get()
        tempo_txt = self.tempo_var.get().strip()
        tempo = None
        if tempo_txt:
            try:
                tempo = int(float(tempo_txt.replace(",", ".")))
            except ValueError:
                messagebox.showwarning("Tempo", "Bitte eine Zahl (BPM) eingeben oder das Feld leer lassen.")
                return
        self.settings.last_genre, self.settings.last_substyle = genre, sub
        self.settings.lyrics_language = self.lang_var.get()
        self.settings.save()
        style_name = "" if genre == "Eigener Stil" else f"{genre} – {sub}"
        self.analyze_btn.configure(state="disabled")
        self._status("Gemini hört zu und analysiert … (kann 20 bis 60 Sekunden dauern)")
        # Werte hier im Hauptthread auslesen (Tk darf nicht aus dem Hintergrund-Thread benutzt werden)
        kwargs = dict(
            custom_style=self.custom_var.get(), instrumental=self.instrumental_var.get(),
            language=self.lang_var.get(), extra=self.extra_var.get(), progress=self._progress,
            tempo_bpm=tempo, tempo_feel=self.feel_var.get(),
        )
        args = (key, self.settings.gemini_model, path, style_name, styles.hint(genre, sub))
        fut = self._run_bg(lambda: gemini_analyzer.analyze(*args, **kwargs))

        def ok(res: gemini_analyzer.PromptResult):
            self.analyze_btn.configure(state="normal")
            self.result = res
            a = res.analyse
            self.analysis_var.set(
                f"Tonart {a.get('tonart', '?')} · {a.get('tempo_bpm', '?')} BPM · {a.get('taktart', '?')} · "
                f"{a.get('stimmung', '')}\nForm: {a.get('form', '')}"
                + (f"\nHarmonik: {a['harmonik']}" if a.get("harmonik") else "")
            )
            self.title_var.set(res.titel)
            self._set_text(self.style_text, res.style)
            self._set_text(self.lyrics_text, res.lyrics)
            self.exclude_var.set(res.exclude)
            self.hint_var.set(res.hinweise)
            self._status(f"Prompt erstellt ({res.modell}). Du kannst die Felder vor dem Senden noch anpassen.")
            if then:
                then()

        def err(exc):
            self.analyze_btn.configure(state="normal")
            self._status("Analyse fehlgeschlagen.")
            if isinstance(exc, gemini_analyzer.GeminiBusy):
                messagebox.showwarning("Gemini ist ausgelastet", str(exc))
            elif isinstance(exc, gemini_analyzer.KeyInvalid):
                messagebox.showerror("Gemini", f"Google hat den gespeicherten Schlüssel abgelehnt. "
                                     f"Bitte unter Einstellungen einen neuen eintragen.\n\n{exc}")
            else:
                messagebox.showerror("Gemini", f"Die Analyse ist fehlgeschlagen:\n{exc}")

        self._wait(fut, ok, err)

    def _browser(self) -> SunoBrowser:
        if self.suno is None:
            self.suno = SunoBrowser(self.settings.browser_channel, self.settings.suno_selectors,
                                    self.settings.browser_path)
        return self.suno

    def _suno_error(self, exc) -> None:
        if isinstance(exc, NeedLogin):
            self._status("Bitte bei Suno anmelden.")
            messagebox.showinfo("Suno", str(exc))
        else:
            self._status("Suno-Schritt fehlgeschlagen.")
            messagebox.showerror(
                "Suno", f"{exc}\n\nDu kannst Titel, Style und Lyrics jederzeit über 'Kopieren' von Hand einfügen.")

    def _open_suno(self) -> None:
        self._status("Öffne Suno …")
        self._wait(self._browser().open(),
                   lambda _: self._status("Suno ist geöffnet. Beim ersten Mal bitte im Browserfenster anmelden."),
                   self._suno_error)

    def _upload(self, then=None) -> None:
        path = self.file_var.get().strip()
        if not path:
            messagebox.showwarning("Datei", "Bitte zuerst eine Datei wählen.")
            return
        self._status("Lade Audio zu Suno hoch …")

        def ok(_):
            self._status("Audio übergeben. Bitte den Upload-Dialog in Suno bestätigen.")
            if then:
                then()

        self._wait(self._browser().upload(path), ok, self._suno_error)

    def _fill(self) -> None:
        title, style, lyrics = self.title_var.get(), self._text(self.style_text), self._text(self.lyrics_text)
        if not (title or style or lyrics):
            messagebox.showwarning("Leer", "Bitte zuerst einen Prompt erstellen.")
            return
        self._status("Fülle Suno-Felder aus …")

        def ok(res: dict):
            names = {"title": "Titel", "style": "Style", "lyrics": "Lyrics"}
            missing = [label for k, label in names.items() if not res.get(k)]
            if missing:
                self._status("Nicht alle Felder gefunden.")
                diag = res.get("diagnose")
                extra = (f"\n\nEine Diagnose wurde gespeichert:\n{diag}\n(dazu ein Bildschirmfoto suno_diagnose.png)\n"
                         "Bitte beide Dateien schicken, dann passe ich die Erkennung an.") if diag else ""
                messagebox.showwarning(
                    "Suno", "Diese Felder wurden nicht gefunden: " + ", ".join(missing)
                    + ".\nBitte über 'Kopieren' von Hand einfügen." + extra)
                if diag:
                    webbrowser.open(app_dir().as_uri())
            else:
                self._status("Fertig. Prüfe die Eingaben in Suno und klicke dort selbst auf 'Create'.")

        self._wait(self._browser().fill(title, style, lyrics, self.exclude_var.get().strip() or None),
                   ok, self._suno_error)

    def _clear_results(self) -> None:
        self.result = None
        self.analysis_var.set("–")
        self.title_var.set("")
        self._set_text(self.style_text, "")
        self._set_text(self.lyrics_text, "")
        self.hint_var.set("")

    def _new_variant(self) -> None:
        """Neue Analyse und neue Felder, das Audio in Suno bleibt unverändert."""
        if not self.file_var.get().strip():
            messagebox.showwarning("Datei", "Bitte die Klavieraufnahme wählen (sie wird nur an Gemini geschickt).")
            return
        self._clear_results()
        if self.suno is not None:
            self._status("Leere Titel, Style und Lyrics in Suno …")
            self._wait(self.suno.clear_fields(), lambda _: None, lambda exc: None)
        self._analyze(then=self._fill)

    def _send_all(self) -> None:
        def after_upload():
            messagebox.showinfo(
                "Suno",
                "Die Datei wurde an Suno übergeben.\n\nBitte im Suno-Fenster den Upload-Dialog abschließen "
                "(z. B. Nutzungsbedingungen bestätigen, Ausschnitt wählen, 'Cover' oder 'Add Instrumental' wählen).\n\n"
                "Klicke danach hier auf OK, dann werden Titel, Style und Lyrics eingetragen.")
            self._fill()

        def checked(has_audio: bool):
            if has_audio and messagebox.askyesno(
                    "Suno", "In Suno ist bereits ein Audio eingesetzt.\n\nNur die Felder ausfüllen und das Audio behalten?"):
                self._fill()
            else:
                self._upload(then=after_upload)

        self._wait(self._browser().has_audio(), checked, lambda exc: self._upload(then=after_upload))

    def _diagnose(self) -> None:
        self._wait(self._browser().diagnose(),
                   lambda p: messagebox.showinfo("Diagnose", f"Gespeichert unter:\n{p}\n\nSchick mir den Inhalt, "
                                                 "dann passe ich die Felderkennung an."),
                   self._suno_error)

    def _on_close(self) -> None:
        if self.suno:
            self.suno.close()
        self.destroy()


def main() -> None:
    App().mainloop()
