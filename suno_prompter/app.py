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
from . import songinfo, styles
from .suno_browser import NeedLogin, SunoBrowser

LANGUAGES = ["Deutsch", "Englisch", "Französisch", "Italienisch", "Spanisch", "Schweizerdeutsch"]
AI_STUDIO_URL = "https://aistudio.google.com/apikey"
FONT = "Segoe UI"

COLORS = {
    "bg": "#ECEAF6",          # Fensterhintergrund (helles Lavendel)
    "card": "#FFFFFF",
    "header": "#2B2160",      # tiefes Violett
    "text": "#1C1A2E",
    "muted": "#5A5770",
    "border": "#B9B4D6",
    "focus": "#7C4DFF",
    "disabled": "#E6E5EE",
    "primary": "#6C2BD9", "primary_active": "#5320B0",
    "neutral_btn": "#3D5A80", "neutral_btn_active": "#2C4462",
    "suno": "#E8590C", "suno_active": "#C24A08",
    "suno_alt": "#F08C00", "suno_alt_active": "#C77400",
    "copy": "#0B8A6B", "copy_active": "#086B53",
    "hint_bg": "#FFF4D6", "hint_fg": "#5C4400",
    "info_bg": "#E3F2FF", "info_fg": "#0B4A80",
}
SECTION_COLORS = {"Blue": "#1C6DD0", "Violet": "#6C2BD9", "Teal": "#0B8A6B", "Orange": "#E8590C"}
# Zarte Hintergründe der Abschnitte, damit die weißen Eingabefelder deutlich hervortreten
SECTION_TINTS = {"Blue": "#E6F0FC", "Violet": "#EFE8FC", "Teal": "#E2F4EE", "Orange": "#FDEBDD"}

CORRECTION_INFO = ("Korrektur-Modus: Suno spielt dein Stück mit Klavier nach, Melodie und Harmonik bleiben, "
                   "nur Takt und Metrum werden sauber und gleichmäßig. In Suno Audio Influence sehr hoch stellen.")


class App(tk.Tk):
    def __init__(self, audio_path: str | None = None) -> None:
        super().__init__()
        self.title("Suno-Prompter – Begleitung zur Klavieraufnahme")
        self.geometry("1120x960")
        self.minsize(720, 420)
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
        try:
            self.state("zoomed")  # Windows: gleich bildschirmfüllend, damit alles gut lesbar Platz hat
        except tk.TclError:
            pass
        self.after(300, self._ensure_api_key)
        if audio_path:
            self._set_audio(audio_path)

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

    def _setup_theme(self) -> None:
        """Kontrastreiche, farbige Gestaltung (ttk-Thema "clam", das Farben zuverlässig übernimmt)."""
        C = COLORS
        self.configure(background=C["bg"])
        st = ttk.Style(self)
        st.theme_use("clam")
        base = (FONT, 11)
        st.configure(".", font=base, background=C["bg"], foreground=C["text"])
        st.configure("TFrame", background=C["bg"])
        st.configure("Card.TFrame", background=C["card"])
        st.configure("Header.TFrame", background=C["header"])
        st.configure("TLabel", background=C["card"], foreground=C["text"])
        st.configure("Header.TLabel", background=C["header"], foreground="white", font=(FONT, 18, "bold"))
        st.configure("Sub.TLabel", background=C["header"], foreground="#D9D4FF", font=(FONT, 10))
        st.configure("Muted.TLabel", background=C["card"], foreground=C["muted"])
        st.configure("Hint.TLabel", background=C["hint_bg"], foreground=C["hint_fg"], font=(FONT, 10, "italic"),
                     padding=8)
        st.configure("Info.TLabel", background=C["info_bg"], foreground=C["info_fg"], font=(FONT, 10, "bold"),
                     padding=6)
        st.configure("Analysis.TLabel", background=C["card"], foreground=C["text"], font=(FONT, 11, "bold"))
        st.configure("Status.TLabel", background=C["header"], foreground="white", padding=6, font=(FONT, 10))
        for name, color in SECTION_COLORS.items():
            tint = SECTION_TINTS[name]
            st.configure(f"{name}.TLabel", background=tint, foreground=color, font=(FONT, 13, "bold"))
            st.configure(f"{name}.Bar.TFrame", background=color)
            st.configure(f"{name}.Card.TFrame", background=tint)
            st.configure(f"{name}.Plain.TLabel", background=tint, foreground=C["text"])
            st.configure(f"{name}.Analysis.TLabel", background=tint, foreground=C["text"], font=(FONT, 11, "bold"))
            st.configure(f"{name}.TCheckbutton", background=tint, foreground=C["text"])
            st.map(f"{name}.TCheckbutton", background=[("active", tint)])
        st.configure("TEntry", fieldbackground="white", foreground=C["text"], bordercolor=C["border"],
                     lightcolor=C["border"], padding=5)
        st.map("TEntry", bordercolor=[("focus", C["focus"])], lightcolor=[("focus", C["focus"])],
               fieldbackground=[("disabled", C["disabled"])])
        st.configure("TCombobox", fieldbackground="white", foreground=C["text"], padding=4, arrowsize=16)
        st.map("TCombobox", fieldbackground=[("readonly", "white"), ("disabled", C["disabled"])],
               selectbackground=[("readonly", "white")], selectforeground=[("readonly", C["text"])])
        self.option_add("*TCombobox*Listbox.font", base)
        self.option_add("*TCombobox*Listbox.selectBackground", C["focus"])
        st.configure("TSpinbox", fieldbackground="white", padding=4, arrowsize=14)
        st.configure("TCheckbutton", background=C["card"], foreground=C["text"])
        st.map("TCheckbutton", background=[("active", C["card"])])

        def button(name: str, bg: str, active: str, fg: str = "white", size: int = 11, pad=(14, 7)):
            st.configure(name, background=bg, foreground=fg, font=(FONT, size, "bold"), padding=pad,
                         borderwidth=0, focusthickness=2, focuscolor=fg)
            st.map(name, background=[("disabled", "#B8B8C4"), ("pressed", active), ("active", active)],
                   foreground=[("disabled", "#F2F2F2")])

        button("TButton", C["neutral_btn"], C["neutral_btn_active"])
        button("Primary.TButton", C["primary"], C["primary_active"], size=13, pad=(22, 11))
        button("Suno.TButton", C["suno"], C["suno_active"], pad=(12, 7))
        button("SunoAlt.TButton", C["suno_alt"], C["suno_alt_active"], pad=(12, 7))
        button("Copy.TButton", C["copy"], C["copy_active"], size=10, pad=(10, 4))

    def _card(self, parent, row: int, number: str, title: str, color_name: str) -> ttk.Frame:
        """Weiße Karte mit farbigem Streifen links und farbiger Überschrift."""
        outer = ttk.Frame(parent, style=f"{color_name}.Card.TFrame")
        outer.grid(row=row, column=0, sticky="nsew", pady=(0, 8))
        ttk.Frame(outer, style=f"{color_name}.Bar.TFrame", width=8).pack(side="left", fill="y")
        inner = ttk.Frame(outer, style=f"{color_name}.Card.TFrame", padding=(14, 6, 14, 8))
        inner.pack(side="left", fill="both", expand=True)
        ttk.Label(inner, text=f"{number}  {title}", style=f"{color_name}.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 2))
        inner.columnconfigure(1, weight=1)
        return inner

    @staticmethod
    def _auto_wrap(label: ttk.Label) -> None:
        """Zeilenumbruch passend zur aktuellen Breite (das Fenster ist frei skalierbar)."""
        label.bind("<Configure>", lambda e: label.configure(wraplength=max(200, e.width - 20)))

    def _scroll_area(self) -> ttk.Frame:
        """Inhaltsbereich mit senkrechter Scrollleiste; passt sich der Fenstergröße an."""
        holder = ttk.Frame(self)
        holder.pack(fill="both", expand=True)
        canvas = tk.Canvas(holder, background=COLORS["bg"], highlightthickness=0, bd=0)
        bar = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        content = ttk.Frame(canvas, padding=(12, 12, 12, 8))
        content.columnconfigure(0, weight=1)
        item = canvas.create_window(0, 0, window=content, anchor="nw")

        def layout(_event=None):
            width = canvas.winfo_width()
            # Mindestens so hoch wie das Fenster (dann füllt das Ergebnis den Platz), sonst scrollen
            height = max(content.winfo_reqheight(), canvas.winfo_height())
            canvas.itemconfigure(item, width=width, height=height)
            canvas.configure(scrollregion=(0, 0, width, height))

        canvas.bind("<Configure>", layout)
        content.bind("<Configure>", lambda e: self.after_idle(layout))

        def wheel(event):
            # Über Textfeldern scrollt das Textfeld selbst, solange es noch Inhalt zum Scrollen hat
            widget = event.widget
            if isinstance(widget, (tk.Text, tk.Listbox)) and widget.yview() != (0.0, 1.0):
                return
            if isinstance(widget, str) or canvas.yview() == (0.0, 1.0):
                return
            if getattr(event, "num", None) == 4:
                step = -1
            elif getattr(event, "num", None) == 5:
                step = 1
            else:
                step = -1 if event.delta > 0 else 1
            canvas.yview_scroll(step * 3, "units")

        self.bind_all("<MouseWheel>", wheel, add="+")
        self.bind_all("<Button-4>", wheel, add="+")
        self.bind_all("<Button-5>", wheel, add="+")
        self.scroll_canvas = canvas
        return content

    def _build_ui(self) -> None:
        self._setup_theme()
        C = COLORS
        pad = {"padx": 6, "pady": 4}

        header = ttk.Frame(self, style="Header.TFrame", padding=(18, 10))
        header.pack(fill="x", side="top")
        ttk.Label(header, text="♪  Suno-Prompter", style="Header.TLabel").pack(side="left")
        ttk.Label(header, text="   Begleitung zur Klavieraufnahme", style="Sub.TLabel").pack(side="left", pady=(6, 0))

        self.status_var = tk.StringVar(value="Bereit.")
        ttk.Label(self, textvariable=self.status_var, style="Status.TLabel", anchor="w").pack(fill="x", side="bottom")

        root = self._scroll_area()

        # 1. Aufnahme
        c1 = self._card(root, 0, "1", "Klavieraufnahme", "Blue")
        ttk.Label(c1, style="Blue.Plain.TLabel", text="Datei:").grid(row=1, column=0, sticky="w", **pad)
        self.file_var = tk.StringVar()
        ttk.Entry(c1, textvariable=self.file_var).grid(row=1, column=1, sticky="ew", **pad)
        ttk.Button(c1, text="Durchsuchen …", command=self._choose_file).grid(row=1, column=2, **pad)

        # 2. Stil
        c2 = self._card(root, 1, "2", "Stil und Wünsche", "Violet")
        ttk.Label(c2, style="Violet.Plain.TLabel", text="Stil:").grid(row=1, column=0, sticky="w", **pad)
        style_row = ttk.Frame(c2, style="Violet.Card.TFrame")
        style_row.grid(row=1, column=1, columnspan=2, sticky="ew", **pad)
        genre = self.settings.last_genre if self.settings.last_genre in styles.GENRES else "Funk"
        self.genre_var = tk.StringVar(value=genre)
        self.genre_box = ttk.Combobox(style_row, textvariable=self.genre_var, values=list(styles.GENRES),
                                      state="readonly", width=30)
        self.genre_box.pack(side="left")
        self.genre_box.bind("<<ComboboxSelected>>", lambda e: self._on_genre())
        ttk.Label(style_row, style="Violet.Plain.TLabel", text="   Unterstil:").pack(side="left")
        sub = self.settings.last_substyle if self.settings.last_substyle in styles.substyles(genre) else styles.substyles(genre)[0]
        self.substyle_var = tk.StringVar(value=sub)
        self.substyle_box = ttk.Combobox(style_row, textvariable=self.substyle_var, values=styles.substyles(genre),
                                         state="readonly", width=32)
        self.substyle_box.pack(side="left", fill="x", expand=True)

        self.mode_var = tk.StringVar()
        self.mode_label = ttk.Label(c2, textvariable=self.mode_var, style="Info.TLabel", wraplength=600)
        self._auto_wrap(self.mode_label)
        self.mode_label.grid(row=2, column=1, columnspan=2, sticky="ew", **pad)

        ttk.Label(c2, style="Violet.Plain.TLabel", text="Eigener Stil:").grid(row=3, column=0, sticky="w", **pad)
        self.custom_var = tk.StringVar()
        self.custom_entry = ttk.Entry(c2, textvariable=self.custom_var)
        self.custom_entry.grid(row=3, column=1, columnspan=2, sticky="ew", **pad)

        opts = ttk.Frame(c2, style="Violet.Card.TFrame")
        opts.grid(row=4, column=1, columnspan=2, sticky="w", **pad)
        self.instrumental_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, style="Violet.TCheckbutton", text="Instrumental (ohne Gesang)", variable=self.instrumental_var,
                        command=self._toggle_custom).pack(side="left")
        ttk.Label(opts, style="Violet.Plain.TLabel", text="   Sprache:").pack(side="left")
        self.lang_var = tk.StringVar(value=self.settings.lyrics_language)
        self.lang_box = ttk.Combobox(opts, textvariable=self.lang_var, values=LANGUAGES, width=13)
        self.lang_box.pack(side="left")
        ttk.Label(c2, style="Violet.Plain.TLabel", text="Tempo:").grid(row=5, column=0, sticky="w", **pad)
        opts = ttk.Frame(c2, style="Violet.Card.TFrame")
        opts.grid(row=5, column=1, columnspan=2, sticky="w", **pad)
        self.tempo_var = tk.StringVar()
        ttk.Spinbox(opts, textvariable=self.tempo_var, from_=30, to=260, width=5).pack(side="left")
        ttk.Label(opts, style="Violet.Plain.TLabel", text=" BPM (leer = wie Aufnahme)    Gefühl: ").pack(side="left")
        self.feel_var = tk.StringVar(value=styles.TEMPO_FEELS[0])
        self.feel_box = ttk.Combobox(opts, textvariable=self.feel_var, values=styles.TEMPO_FEELS,
                                     state="readonly", width=12)
        self.feel_box.pack(side="left")

        ttk.Label(c2, style="Violet.Plain.TLabel", text="Wünsche:").grid(row=6, column=0, sticky="w", **pad)
        self.extra_var = tk.StringVar()
        ttk.Entry(c2, textvariable=self.extra_var).grid(row=6, column=1, columnspan=2, sticky="ew", **pad)

        self.analyze_btn = ttk.Button(c2, text="▶  Mit Gemini analysieren und Prompt erstellen",
                                      style="Primary.TButton", command=self._analyze)
        self.analyze_btn.grid(row=7, column=1, columnspan=2, sticky="w", padx=6, pady=(10, 2))

        # 3. Ergebnis
        c3 = self._card(root, 2, "3", "Ergebnis für Suno", "Teal")
        root.rowconfigure(2, weight=1)  # bei großem Fenster wächst das Ergebnis mit
        ttk.Label(c3, style="Teal.Plain.TLabel", text="Analyse:").grid(row=1, column=0, sticky="nw", **pad)
        self.analysis_var = tk.StringVar(value="–")
        analysis = ttk.Label(c3, textvariable=self.analysis_var, style="Teal.Analysis.TLabel", wraplength=600,
                             justify="left")
        analysis.grid(row=1, column=1, columnspan=2, sticky="ew", **pad)
        self._auto_wrap(analysis)

        def text_box(row: int, height: int) -> tk.Text:
            box = tk.Text(c3, height=height, wrap="word", font=(FONT, 11), relief="flat", bd=0,
                          background="white", foreground=C["text"], insertbackground=C["text"],
                          highlightthickness=2, highlightbackground=C["border"], highlightcolor=C["focus"],
                          padx=6, pady=4, selectbackground=C["focus"])
            box.grid(row=row, column=1, sticky="nsew", **pad)
            return box

        ttk.Label(c3, style="Teal.Plain.TLabel", text="Titel:").grid(row=2, column=0, sticky="w", **pad)
        self.title_var = tk.StringVar()
        ttk.Entry(c3, textvariable=self.title_var).grid(row=2, column=1, sticky="ew", **pad)
        ttk.Button(c3, text="Kopieren", style="Copy.TButton",
                   command=lambda: self._copy(self.title_var.get())).grid(row=2, column=2, **pad)

        ttk.Label(c3, style="Teal.Plain.TLabel", text="Style:").grid(row=3, column=0, sticky="nw", **pad)
        self.style_text = text_box(3, 3)
        ttk.Button(c3, text="Kopieren", style="Copy.TButton",
                   command=lambda: self._copy(self._text(self.style_text))).grid(row=3, column=2, sticky="n", **pad)

        ttk.Label(c3, style="Teal.Plain.TLabel", text="Lyrics:").grid(row=4, column=0, sticky="nw", **pad)
        self.lyrics_text = text_box(4, 7)
        ttk.Button(c3, text="Kopieren", style="Copy.TButton",
                   command=lambda: self._copy(self._text(self.lyrics_text))).grid(row=4, column=2, sticky="n", **pad)
        c3.rowconfigure(4, weight=1)

        ttk.Label(c3, style="Teal.Plain.TLabel", text="Ausschließen:").grid(row=5, column=0, sticky="w", **pad)
        self.exclude_var = tk.StringVar(value=gemini_analyzer.DEFAULT_EXCLUDE)
        ttk.Entry(c3, textvariable=self.exclude_var).grid(row=5, column=1, sticky="ew", **pad)
        ttk.Button(c3, text="Kopieren", style="Copy.TButton",
                   command=lambda: self._copy(self.exclude_var.get())).grid(row=5, column=2, **pad)

        self.hint_var = tk.StringVar()
        hint = ttk.Label(c3, textvariable=self.hint_var, style="Hint.TLabel", wraplength=600)
        hint.grid(row=6, column=1, columnspan=2, sticky="ew", **pad)
        self._auto_wrap(hint)

        # 4. Suno
        c4 = self._card(root, 3, "4", "An Suno senden", "Orange")
        bar = ttk.Frame(c4, style="Orange.Card.TFrame")
        bar.grid(row=1, column=0, columnspan=3, sticky="w")
        buttons = [
            ("Suno öffnen / anmelden", "TButton", self._open_suno),
            ("1. Audio hochladen", "SunoAlt.TButton", self._upload),
            ("2. Felder ausfüllen", "SunoAlt.TButton", self._fill),
            ("★  Alles an Suno senden", "Suno.TButton", self._send_all),
            ("↻  Neue Variante (Audio bleibt)", "Suno.TButton", self._new_variant),
        ]
        # Zwei Reihen, damit auch bei schmalem Fenster alle Knöpfe sichtbar bleiben
        for i, (label, style, cmd) in enumerate(buttons):
            ttk.Button(bar, text=label, style=style, command=cmd).grid(
                row=i // 3, column=i % 3, sticky="ew", padx=4, pady=3)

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
        genre = self.genre_var.get()
        correction = styles.is_correction(genre)
        self.custom_entry.configure(state="normal" if genre == "Eigener Stil" else "disabled")
        self.lang_box.configure(state="disabled" if self.instrumental_var.get() else "normal")
        self.feel_box.configure(state="disabled" if correction else "readonly")
        if correction:
            self.mode_var.set(CORRECTION_INFO)
            self.mode_label.grid()
        else:
            self.mode_var.set("")
            self.mode_label.grid_remove()
        # Standard-Ausschlüsse passend zum Modus, solange noch kein eigenes Ergebnis drinsteht
        defaults = (gemini_analyzer.DEFAULT_EXCLUDE, gemini_analyzer.CORRECTION_EXCLUDE)
        if self.exclude_var.get() in defaults:
            self.exclude_var.set(defaults[1] if correction else defaults[0])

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
            self._set_audio(path)

    def _set_audio(self, path: str) -> None:
        """Audiodatei übernehmen; liegt eine Songinfo des Beda Stil-Komponisten daneben, Tempo und Stil vorbelegen."""
        self.file_var.set(path)
        self.settings.last_dir = str(Path(path).parent)
        self.settings.save()
        info = songinfo.load(path)
        if not info:
            return
        if info.get("tempo_bpm"):
            self.tempo_var.set(str(info["tempo_bpm"]))
        g = songinfo.suggested_genre(info)
        if g and g[0] in styles.GENRES and g[1] in styles.substyles(g[0]):
            self.genre_var.set(g[0])
            self._on_genre()
            self.substyle_var.set(g[1])
        self._status("Songinfo aus dem Stil-Komponisten übernommen: " + songinfo.summary(info)
                     + ". Tonart, Form und Akkorde gehen exakt an Gemini.")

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
            tempo_bpm=tempo, tempo_feel=self.feel_var.get(), correction=styles.is_correction(genre),
            song_info=songinfo.load(path),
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


def main(argv: list[str] | None = None) -> None:
    """Optional: Pfad einer MP3/WAV als erstes Argument (so startet der Beda Stil-Komponist den SunoPrompter)."""
    import sys
    args = sys.argv[1:] if argv is None else argv
    audio = next((a for a in args if Path(a).suffix.lower() in (".mp3", ".wav") and Path(a).is_file()), None)
    App(audio_path=audio).mainloop()
