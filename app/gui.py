"""Oberfläche des Pfandautomaten mit Tkinter (Lastenheft Abschnitt 5: Kamerabild, Guthaben,
Liste der Gegenstände, Buttons Stornieren, Bon drucken, Neue Sitzung).

Start aus dem Repo-Ordner:  python pfandautomat.py
"""

from __future__ import annotations

import datetime as dt
import os
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import cv2
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from PIL import Image, ImageTk

from app import auswertung, bon_bild
from app.ablauf import HALTEZEIT, SCHWELLENWERT, Ablauf, Anzeige, mit_logo
from app.erkennung import ANZEIGENAMEN, Erkenner, LogoErkenner, ModellLader, SimulationsErkenner, logo_ausschnitt

try:  # Erikas Anwendungslogik, sobald es sie gibt
    from app import logik  # type: ignore[attr-defined]
    LOGIK_HINWEIS = ""
except ImportError:
    from app import logik_platzhalter as logik
    LOGIK_HINWEIS = "Platzhalter-Logik aktiv (Bon als Textdatei), bis app/logik.py fertig ist."

BON_ORDNER = Path(__file__).resolve().parent.parent / "pfandbons"
BILD_BREITE, BILD_HOEHE = 640, 480
TAKT_MS = 40  # ca. 25 Bilder pro Sekunde
MELDUNG_HOEHE = 64



class HintergrundErkennung:
    """Lässt das Modell in einem eigenen Thread rechnen, damit das Kamerabild flüssig bleibt.

    Die Oberfläche gibt jedes Kamerabild ab und holt sich fertige Ergebnisse ab. Das Modell nimmt
    sich immer nur das neueste Bild; was es in der Zwischenzeit verpasst, wird übersprungen.
    """

    def __init__(self, erkenner: Erkenner | None, logo: LogoErkenner | None = None) -> None:
        self.erkenner = erkenner  # None, solange das Modell noch lädt
        self.logo = logo
        self._sperre = threading.Lock()
        self._neues_bild = threading.Event()
        self._bild = None
        self._ergebnis: tuple[dict[str, float], bool] | None = None
        self._laeuft = True
        # Hauptmodell in den letzten Bildern ohne Logo-Nahaufnahme: hilft bei „Dose oder Flasche?“
        self._verlauf: deque[dict[str, float]] = deque(maxlen=10)
        # Logo-Modell und Hauptmodell rechnen gleichzeitig (TensorFlow gibt dabei Python frei)
        self._logo_thread = ThreadPoolExecutor(max_workers=1)
        self._zeiten: deque[float] = deque(maxlen=20)
        threading.Thread(target=self._schleife, daemon=True).start()

    def erkennungen_pro_sekunde(self) -> float:
        """Wie viele Bilder das Modell zuletzt pro Sekunde geschafft hat (0, solange keine da sind)."""
        zeiten = list(self._zeiten)
        if len(zeiten) < 2 or zeiten[-1] == zeiten[0]:
            return 0.0
        return (len(zeiten) - 1) / (zeiten[-1] - zeiten[0])

    def bild_abgeben(self, bild) -> None:
        with self._sperre:
            self._bild = bild
        self._neues_bild.set()

    def ergebnis_abholen(self) -> tuple[dict[str, float], bool] | None:
        """Neues Ergebnis (Wahrscheinlichkeiten, Pfandlogo erkannt?) seit dem letzten Abholen, sonst None."""
        with self._sperre:
            ergebnis, self._ergebnis = self._ergebnis, None
        return ergebnis

    def stoppen(self) -> None:
        self._laeuft = False
        self._neues_bild.set()
        self._logo_thread.shutdown(wait=False)

    def _schleife(self) -> None:
        while self._laeuft:
            self._neues_bild.wait()
            self._neues_bild.clear()
            with self._sperre:
                bild, self._bild = self._bild, None
            if bild is None or not self._laeuft or self.erkenner is None:
                continue
            logo_auftrag = self._logo_thread.submit(self.logo.pfandlogo, bild) if self.logo else None
            werte = self.erkenner.vorhersage(bild)
            pfandlogo = logo_auftrag.result() if logo_auftrag else None
            self._zeiten.append(time.monotonic())
            if pfandlogo is None or pfandlogo[0] < 0.5:  # keine Logo-Nahaufnahme: Bild zählt für Dose/Flasche
                self._verlauf.append(werte)
            ergebnis = mit_logo(werte, pfandlogo, list(self._verlauf))
            with self._sperre:
                self._ergebnis = ergebnis


# ---------- Gestaltung ----------
SCHRIFT = "Segoe UI" if os.name == "nt" else "DejaVu Sans"

FARBE = {
    "hintergrund": "#eef2f0",
    "karte": "#ffffff",
    "rand": "#d9e1dd",
    "text": "#1d2b25",
    "grau": "#6b7a73",
    "kopf": "#1f6f54",
    "kopf_text": "#ffffff",
    "kopf_grau": "#cfe5dc",
    "primaer": "#1f6f54",
    "primaer_hover": "#185a44",
    "sekundaer": "#e4ebe8",
    "sekundaer_hover": "#d4ddd9",
    "gefahr": "#b3261e",
}

MELDUNG = {  # Art -> (Symbol, Hintergrund, Textfarbe)
    "info": ("ℹ", "#e6eef7", "#1f3b5c"),
    "erkennen": ("⏳", "#fff4cf", "#6b5100"),
    "unsicher": ("⚠", "#ffe6cc", "#7a3e00"),
    "gebucht": ("✔", "#d8f3e3", "#145a38"),
    "abgelehnt": ("✖", "#fbe0de", "#8a1c16"),
    "entfernen": ("↑", "#e6eef7", "#1f3b5c"),
}

SIM_TASTEN = "1 Dose   2 Einweg   3 Bier   4 Mehrweg   5 Kein Pfand   0 nichts   u unsicher"


def euro(betrag: float) -> str:
    return f"{betrag:.2f} €".replace(".", ",")


def stile_einrichten(fenster: tk.Tk) -> None:
    stil = ttk.Style(fenster)
    stil.theme_use("clam")  # Standard-Theme, bei dem sich Farben zuverlässig setzen lassen
    f = FARBE
    stil.configure(".", background=f["hintergrund"], foreground=f["text"], font=(SCHRIFT, 10))
    stil.configure("Karte.TFrame", background=f["karte"])
    stil.configure("Karte.TLabel", background=f["karte"], foreground=f["text"], font=(SCHRIFT, 10))
    stil.configure("Klein.TLabel", background=f["karte"], foreground=f["grau"], font=(SCHRIFT, 9))
    stil.configure("Titel.TLabel", background=f["karte"], foreground=f["grau"], font=(SCHRIFT, 9, "bold"))
    stil.configure("Guthaben.TLabel", background=f["karte"], foreground=f["primaer"], font=(SCHRIFT, 34, "bold"))
    stil.configure("Fuss.TLabel", background=f["hintergrund"], foreground=f["grau"], font=(SCHRIFT, 9))

    for name, grund, hover, text in (("Primaer", f["primaer"], f["primaer_hover"], "#ffffff"),
                                     ("Sekundaer", f["sekundaer"], f["sekundaer_hover"], f["text"]),
                                     ("Gefahr", f["sekundaer"], f["sekundaer_hover"], f["gefahr"])):
        stil.configure(f"{name}.TButton", background=grund, foreground=text, borderwidth=0, focusthickness=0,
                       padding=(14, 10), font=(SCHRIFT, 10, "bold"))
        stil.map(f"{name}.TButton", background=[("pressed", hover), ("active", hover)],
                 foreground=[("active", text)])

    stil.configure("Treeview", background=f["karte"], fieldbackground=f["karte"], foreground=f["text"],
                   rowheight=28, borderwidth=0, font=(SCHRIFT, 10))
    stil.configure("Treeview.Heading", background=f["sekundaer"], foreground=f["grau"], relief="flat",
                   font=(SCHRIFT, 9, "bold"))
    stil.map("Treeview", background=[("selected", "#cfe5dc")], foreground=[("selected", f["text"])])
    stil.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])  # ohne eigenen Rahmen

    for name, farbe in (("Sicher", f["primaer"]), ("Unsicher", "#e08a00")):
        stil.configure(f"{name}.Horizontal.TProgressbar", background=farbe, troughcolor=f["sekundaer"],
                       bordercolor=f["sekundaer"], lightcolor=farbe, darkcolor=farbe, thickness=8)


class PfandautomatApp:
    def __init__(self, fenster: tk.Tk, erkenner: Erkenner | None, hinweis: str, kamera_index: int = 0,
                 logo: LogoErkenner | None = None, lader: ModellLader | None = None) -> None:
        self.fenster = fenster
        self.erkenner = erkenner  # None, solange der Lader noch arbeitet
        self.lader = lader
        self.ablauf = Ablauf(haltezeit=HALTEZEIT)
        self.logo = logo
        self._logo_erkannt = False
        self.hintergrund = HintergrundErkennung(erkenner, logo)
        self.sitzung = logik.Sitzung()
        self.kamera = self._kamera_oeffnen(kamera_index)
        self._bild_tk: ImageTk.PhotoImage | None = None
        self._meldung_art = ""

        fenster.title("Pfandautomat")
        fenster.configure(bg=FARBE["hintergrund"])
        fenster.resizable(False, False)
        fenster.protocol("WM_DELETE_WINDOW", self.beenden)
        stile_einrichten(fenster)
        self._oberflaeche_bauen(hinweis)
        fenster.bind("<Key>", self._taste)
        if self.erkenner is None:
            self._meldung("KI-Modell wird geladen … einen Moment", "info")
        else:
            self._meldung("Bitte Gegenstand vor die Kamera halten", "info")
        self._aktualisieren()

    # ---------- Aufbau ----------
    def _oberflaeche_bauen(self, hinweis: str) -> None:
        f = FARBE
        # Kopfzeile
        kopf = tk.Frame(self.fenster, bg=f["kopf"], padx=20, pady=12)
        kopf.pack(fill="x")
        tk.Label(kopf, text="♻  Pfandautomat", bg=f["kopf"], fg=f["kopf_text"],
                 font=(SCHRIFT, 18, "bold")).pack(side="left")
        self.modus = tk.Label(kopf, text=self._modus_text(), bg=f["kopf"], fg=f["kopf_grau"],
                              font=(SCHRIFT, 10))
        self.modus.pack(side="right")

        inhalt = tk.Frame(self.fenster, bg=f["hintergrund"], padx=16, pady=16)
        inhalt.pack(fill="both", expand=True)

        # Linke Karte: Kamera, Meldung, Erkennung
        links = self._karte(inhalt)
        links.grid(row=0, column=0, sticky="nsew")
        self.video = tk.Label(links, bg="#000000", bd=0)
        self.video.pack()

        # feste Höhe, damit das Fenster bei zweizeiligen Meldungen nicht springt
        self.meldung_rahmen = tk.Frame(links, padx=14, height=MELDUNG_HOEHE)
        self.meldung_rahmen.pack(fill="x", pady=(12, 0))
        self.meldung_rahmen.pack_propagate(False)
        self.meldung_symbol = tk.Label(self.meldung_rahmen, font=(SCHRIFT, 18, "bold"), width=2)
        self.meldung_symbol.pack(side="left")
        self.meldung_text = tk.Label(self.meldung_rahmen, font=(SCHRIFT, 14, "bold"), anchor="w",
                                     justify="left", wraplength=540)
        self.meldung_text.pack(side="left", fill="x", expand=True)

        erkennung = ttk.Frame(links, style="Karte.TFrame")
        erkennung.pack(fill="x", pady=(10, 0))
        self.erkannt = ttk.Label(erkennung, text="", style="Karte.TLabel")
        self.erkannt.pack(side="left")
        ttk.Label(erkennung, text=f"Schwelle {SCHWELLENWERT:.0%}", style="Klein.TLabel").pack(side="right")
        self.konfidenz = ttk.Progressbar(links, maximum=1.0, style="Sicher.Horizontal.TProgressbar")
        self.konfidenz.pack(fill="x", pady=(4, 0))

        # Rechte Karte: Guthaben, Liste, Buttons
        rechts = self._karte(inhalt)
        rechts.grid(row=0, column=1, sticky="nsew", padx=(16, 0))
        ttk.Label(rechts, text="GUTHABEN", style="Titel.TLabel").pack(anchor="w")
        self.guthaben = ttk.Label(rechts, text=euro(0), style="Guthaben.TLabel")
        self.guthaben.pack(anchor="w")
        self.anzahl = ttk.Label(rechts, text="0 Gegenstände", style="Klein.TLabel")
        self.anzahl.pack(anchor="w", pady=(0, 14))

        ttk.Label(rechts, text="ANGENOMMEN", style="Titel.TLabel").pack(anchor="w", pady=(0, 6))
        tabelle_rahmen = tk.Frame(rechts, bg=f["rand"], padx=1, pady=1)
        tabelle_rahmen.pack(fill="both", expand=True)
        self.liste = ttk.Treeview(tabelle_rahmen, columns=("nr", "gegenstand", "pfand"), show="headings",
                                  height=9, selectmode="browse")
        for spalte, titel, breite, ausrichtung in (("nr", "#", 40, "center"), ("gegenstand", "Gegenstand", 200, "w"),
                                                  ("pfand", "Pfand", 80, "e")):
            self.liste.heading(spalte, text=titel, anchor=ausrichtung)
            self.liste.column(spalte, width=breite, anchor=ausrichtung, stretch=spalte == "gegenstand")
        self.liste.tag_configure("ungerade", background="#f6f9f7")
        self.liste.pack(fill="both", expand=True)

        knoepfe = ttk.Frame(rechts, style="Karte.TFrame")
        knoepfe.pack(fill="x", pady=(14, 0))
        ttk.Button(knoepfe, text="Pfandbon drucken", style="Primaer.TButton",
                   command=self.bon_drucken).pack(fill="x")
        reihe = ttk.Frame(knoepfe, style="Karte.TFrame")
        reihe.pack(fill="x", pady=(8, 0))
        ttk.Button(reihe, text="Auswertung", style="Sekundaer.TButton",
                   command=self.auswertung_zeigen).pack(side="left", fill="x", expand=True)
        ttk.Button(reihe, text="Neue Sitzung", style="Sekundaer.TButton",
                   command=self.neue_sitzung).pack(side="left", fill="x", expand=True, padx=(8, 0))
        ttk.Button(knoepfe, text="↩  Letzten Eintrag stornieren", style="Gefahr.TButton",
                   command=self.stornieren).pack(fill="x", pady=(8, 0))

        # Fußzeile
        self.fuss = ttk.Label(self.fenster, text=self._fuss_text(hinweis), style="Fuss.TLabel",
                              padding=(16, 0, 16, 12), justify="left")
        self.fuss.pack(anchor="w")

    def _modus_text(self) -> str:
        if self.erkenner is None:
            modus = "KI-Modell lädt …"
        else:
            modus = "Simulation" if isinstance(self.erkenner, SimulationsErkenner) else "KI-Modell"
        return f"{modus}  ·  {dt.date.today():%d.%m.%Y}"

    def _fuss_text(self, hinweis: str) -> str:
        fuss = [text for text in (hinweis, LOGIK_HINWEIS) if text]
        if isinstance(self.erkenner, SimulationsErkenner):
            fuss.insert(0, f"Tasten:  {SIM_TASTEN}")
        return "\n".join(fuss)

    def _modell_uebernehmen(self) -> None:
        """Wenn der Lader fertig ist: Modelle an die Erkennung geben und die Anzeige umstellen."""
        lader, self.lader = self.lader, None
        self.erkenner, self.logo = lader.erkenner, lader.logo
        self.hintergrund.logo = lader.logo
        self.hintergrund.erkenner = lader.erkenner
        self.modus.configure(text=self._modus_text())
        self.fuss.configure(text=self._fuss_text(lader.hinweis))
        print(lader.hinweis)
        self._meldung("Bitte Gegenstand vor die Kamera halten", "info")

    @staticmethod
    def _karte(eltern: tk.Widget) -> tk.Frame:
        return tk.Frame(eltern, bg=FARBE["karte"], padx=16, pady=16, highlightthickness=1,
                        highlightbackground=FARBE["rand"])

    @staticmethod
    def _kamera_oeffnen(index: int) -> cv2.VideoCapture:
        kamera = cv2.VideoCapture(index, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(index)
        kamera.set(cv2.CAP_PROP_FRAME_WIDTH, BILD_BREITE)
        kamera.set(cv2.CAP_PROP_FRAME_HEIGHT, BILD_HOEHE)
        return kamera

    # ---------- Hauptschleife ----------
    def _aktualisieren(self) -> None:
        if self.lader is not None and self.lader.fertig.is_set():
            self._modell_uebernehmen()
        ok, bild = self.kamera.read()
        if ok:
            if bild.shape[1] != BILD_BREITE or bild.shape[0] != BILD_HOEHE:
                bild = cv2.resize(bild, (BILD_BREITE, BILD_HOEHE))
            self.hintergrund.bild_abgeben(bild)
            ergebnis = self.hintergrund.ergebnis_abholen()
            if ergebnis is not None:  # das Modell ist langsamer als die Kamera, nicht jedes Bild hat ein Ergebnis
                werte, self._logo_erkannt = ergebnis
                self._verarbeiten(self.ablauf.schritt(werte))
            self._bild_zeigen(bild)
        else:
            self._meldung("Kein Kamerabild – Webcam prüfen (anderer Index mit --kamera)", "abgelehnt")
        self.fenster.after(TAKT_MS, self._aktualisieren)

    def _verarbeiten(self, anzeige: Anzeige) -> None:
        if anzeige.aktion == "buchen":
            buchung = self.sitzung.buchen(anzeige.klasse)
            self.fenster.bell()
            self._meldung(f"{anzeige.meldung}  +{euro(buchung.betrag)}", anzeige.art)
            self._liste_aktualisieren()
        elif anzeige.aktion == "ablehnen":
            self._meldung(anzeige.meldung, anzeige.art)
        elif anzeige.art == "entfernen" and self._meldung_art in ("gebucht", "abgelehnt"):
            pass  # Bestätigung bzw. Ablehnung stehen lassen, bis der Gegenstand weggenommen wurde
        else:
            self._meldung(anzeige.meldung, anzeige.art)

        sicher = anzeige.konfidenz >= SCHWELLENWERT
        name = ANZEIGENAMEN[anzeige.klasse]
        logo = "  ·  Pfandlogo erkannt" if self._logo_erkannt else ""
        tempo = self.hintergrund.erkennungen_pro_sekunde()
        tempo = f"  ·  {tempo:.1f} Bilder/s" if tempo else ""
        self.erkannt.configure(text=f"Erkannt: {name}  ·  {anzeige.konfidenz:.0%}{logo}{tempo}" if sicher
                               else f"Unsicher  ·  am ehesten {name}  ·  {anzeige.konfidenz:.0%}{tempo}")
        self.konfidenz.configure(value=anzeige.konfidenz,
                                 style=("Sicher" if sicher else "Unsicher") + ".Horizontal.TProgressbar")

    def _bild_zeigen(self, bild) -> None:
        if self.logo:  # Quadrat, in das man das Pfandlogo hält (grün, sobald es erkannt ist)
            bild = bild.copy()
            x, y, k = logo_ausschnitt(bild)
            farbe = (90, 160, 30) if self._logo_erkannt else (0, 200, 255)
            cv2.rectangle(bild, (x, y), (x + k, y + k), farbe, 2)
            cv2.putText(bild, "Pfandlogo hier", (x + 6, y + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, farbe, 2)
        rgb = cv2.cvtColor(bild, cv2.COLOR_BGR2RGB)
        self._bild_tk = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.video.configure(image=self._bild_tk)

    def _meldung(self, text: str, art: str) -> None:
        if art == self._meldung_art and text == self.meldung_text.cget("text"):
            return  # nichts geändert, Flackern vermeiden
        symbol, grund, farbe = MELDUNG.get(art, MELDUNG["info"])
        self._meldung_art = art
        self.meldung_rahmen.configure(bg=grund)
        self.meldung_symbol.configure(text=symbol, bg=grund, fg=farbe)
        self.meldung_text.configure(text=text, bg=grund, fg=farbe)

    def _liste_aktualisieren(self) -> None:
        self.liste.delete(*self.liste.get_children())
        for nr, b in enumerate(self.sitzung.eintraege, start=1):
            self.liste.insert("", "end", values=(nr, ANZEIGENAMEN[b.klasse], euro(b.betrag)),
                              tags=("ungerade",) if nr % 2 else ())
        kinder = self.liste.get_children()
        if kinder:
            self.liste.see(kinder[-1])
        anzahl = len(self.sitzung.eintraege)
        self.guthaben.configure(text=euro(self.sitzung.summe))
        self.anzahl.configure(text="1 Gegenstand" if anzahl == 1 else f"{anzahl} Gegenstände")

    # ---------- Buttons ----------
    def stornieren(self) -> None:
        buchung = self.sitzung.stornieren()
        if buchung:
            self._meldung(f"Storniert: {ANZEIGENAMEN[buchung.klasse]}  −{euro(buchung.betrag)}", "info")
            self._liste_aktualisieren()

    def bon_drucken(self) -> None:
        if not self.sitzung.eintraege:
            messagebox.showinfo("Pfandbon", "Es wurde noch nichts abgegeben.")
            return
        pfad = logik.bon_erstellen(self.sitzung, BON_ORDNER)
        diagramm_pfad = auswertung.speichern(
            auswertung.diagramm(self.sitzung.anzahl_je_klasse(), logik.PFANDTABELLE),
            pfad.with_name(pfad.stem + "_auswertung.png"))
        self._bon_fenster(pfad, diagramm_pfad)

    def _bon_fenster(self, pfad: Path, diagramm_pfad: Path) -> None:
        """Zeigt den Bon wie einen Kassenzettel, daneben die Auswertung."""
        f = FARBE
        fenster = tk.Toplevel(self.fenster, bg=f["hintergrund"], padx=16, pady=16)
        fenster.title("Pfandbon")
        fenster.resizable(False, False)
        fenster.transient(self.fenster)

        inhalt = tk.Frame(fenster, bg=f["hintergrund"])
        inhalt.pack()

        # Kassenzettel
        zettel = tk.Frame(inhalt, bg="#ffffff", padx=22, pady=18, highlightthickness=1,
                          highlightbackground=f["rand"])
        zettel.grid(row=0, column=0, sticky="n")
        mono = ("Consolas", 11) if os.name == "nt" else ("DejaVu Sans Mono", 10)
        jetzt = dt.datetime.now()
        tk.Label(zettel, text="♻ PFANDBON", bg="#ffffff", fg=f["primaer"], font=(SCHRIFT, 16, "bold")).pack()
        tk.Label(zettel, text=f"{jetzt:%d.%m.%Y   %H:%M} Uhr", bg="#ffffff", fg=f["grau"], font=mono).pack()
        tk.Label(zettel, text="-" * 36, bg="#ffffff", fg=f["rand"], font=mono).pack()
        zeilen = []
        for klasse, anzahl in self.sitzung.anzahl_je_klasse().items():
            betrag = euro(anzahl * logik.PFANDTABELLE[klasse])
            zeilen.append(f"{anzahl:>2} × {ANZEIGENAMEN[klasse]:<22}{betrag:>9}")
        tk.Label(zettel, text="\n".join(zeilen), bg="#ffffff", fg=f["text"], font=mono, justify="left").pack()
        tk.Label(zettel, text="-" * 36, bg="#ffffff", fg=f["rand"], font=mono).pack()
        summe = tk.Frame(zettel, bg="#ffffff")
        summe.pack(fill="x")
        tk.Label(summe, text="SUMME", bg="#ffffff", fg=f["text"], font=(SCHRIFT, 14, "bold")).pack(side="left")
        tk.Label(summe, text=euro(self.sitzung.summe), bg="#ffffff", fg=f["primaer"],
                 font=(SCHRIFT, 20, "bold")).pack(side="right")
        tk.Label(zettel, text="Bitte an der Kasse vorzeigen.", bg="#ffffff", fg=f["grau"],
                 font=(SCHRIFT, 9)).pack(pady=(10, 0))

        # Auswertung daneben
        karte = self._karte(inhalt)
        karte.grid(row=0, column=1, sticky="n", padx=(16, 0))
        fig = auswertung.diagramm(self.sitzung.anzahl_je_klasse(), logik.PFANDTABELLE)
        FigureCanvasTkAgg(fig, master=karte).get_tk_widget().pack()

        # Fußzeile mit Speicherort und Buttons
        unten = tk.Frame(fenster, bg=f["hintergrund"])
        unten.pack(fill="x", pady=(14, 0))
        tk.Label(unten, text=f"Gespeichert in „{pfad.parent.name}“:  {pfad.name}  ·  {diagramm_pfad.name}",
                 bg=f["hintergrund"], fg=f["grau"], font=(SCHRIFT, 9)).pack(side="left")

        def neu() -> None:
            fenster.destroy()
            self.neue_sitzung(nachfragen=False)

        ttk.Button(unten, text="Neue Sitzung starten", style="Primaer.TButton", command=neu).pack(side="right")
        ttk.Button(unten, text="Schließen", style="Sekundaer.TButton",
                   command=fenster.destroy).pack(side="right", padx=(0, 8))
        if os.name == "nt":
            ttk.Button(unten, text="Ordner öffnen", style="Sekundaer.TButton",
                       command=lambda: os.startfile(pfad.parent)).pack(side="right", padx=(0, 8))
        ttk.Button(unten, text="Als Bild speichern", style="Sekundaer.TButton",
                   command=lambda: self._bon_als_bild(fenster, pfad, jetzt)).pack(side="right", padx=(0, 8))

    def _bon_als_bild(self, fenster: tk.Toplevel, pfad: Path, jetzt: dt.datetime) -> None:
        """Speichert den Bon als PNG oder JPG an einem Ort, den der Nutzer wählt (KI-Katha, 15.12.2026)."""
        ziel = filedialog.asksaveasfilename(
            parent=fenster, title="Pfandbon als Bild speichern", initialdir=pfad.parent,
            initialfile=f"{pfad.stem}.png", defaultextension=".png",
            filetypes=[("PNG-Bild", "*.png"), ("JPG-Bild", "*.jpg *.jpeg")])
        if not ziel:  # abgebrochen
            return
        bild = bon_bild.bon_bild(self.sitzung.anzahl_je_klasse(), logik.PFANDTABELLE, self.sitzung.summe, jetzt)
        try:
            bon_bild.speichern(bild, Path(ziel))
        except (OSError, ValueError) as fehler:  # z. B. kein Schreibrecht oder unbekannte Endung
            messagebox.showerror("Pfandbon", f"Das Bild konnte nicht gespeichert werden:\n{fehler}", parent=fenster)
            return
        messagebox.showinfo("Pfandbon", f"Pfandbon gespeichert:\n{ziel}", parent=fenster)

    def auswertung_zeigen(self) -> None:
        fenster = tk.Toplevel(self.fenster, bg=FARBE["karte"], padx=16, pady=16)
        fenster.title("Auswertung der Sitzung")
        fenster.resizable(False, False)
        fenster.transient(self.fenster)
        fig = auswertung.diagramm(self.sitzung.anzahl_je_klasse(), logik.PFANDTABELLE)
        FigureCanvasTkAgg(fig, master=fenster).get_tk_widget().pack(fill="both", expand=True)

    def neue_sitzung(self, nachfragen: bool = True) -> None:
        if nachfragen and self.sitzung.eintraege and not messagebox.askyesno(
                "Neue Sitzung", "Die aktuelle Sitzung wird verworfen. Wurde der Bon schon gedruckt?"):
            return
        self.sitzung = logik.Sitzung()
        self.ablauf.zuruecksetzen()
        self._liste_aktualisieren()
        self._meldung("Neue Sitzung gestartet – bitte Gegenstand vor die Kamera halten", "info")

    def _taste(self, ereignis: tk.Event) -> None:
        if isinstance(self.erkenner, SimulationsErkenner) and ereignis.char:
            self.erkenner.taste(ereignis.char)
        elif ereignis.keysym == "Return":  # Notfall: für den nächsten Gegenstand freigeben
            self.ablauf.zuruecksetzen()
            self._meldung("Bitte Gegenstand vor die Kamera halten", "info")

    def beenden(self) -> None:
        self.hintergrund.stoppen()
        self.kamera.release()
        self.fenster.destroy()


def starten(erkenner: Erkenner | None, hinweis: str, kamera_index: int = 0, logo: LogoErkenner | None = None,
            lader: ModellLader | None = None) -> None:
    """Mit `lader` (und erkenner=None) öffnet sich das Fenster sofort, das Modell lädt im Hintergrund."""
    fenster = tk.Tk()
    PfandautomatApp(fenster, erkenner, hinweis, kamera_index, logo, lader)
    fenster.mainloop()
