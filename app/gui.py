"""Oberfläche des Pfandautomaten mit Tkinter (Lastenheft Abschnitt 5: Kamerabild, Guthaben,
Liste der Gegenstände, Buttons Stornieren, Bon drucken, Neue Sitzung).

Start aus dem Repo-Ordner:  python pfandautomat.py
"""

from __future__ import annotations

import os
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import cv2
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from PIL import Image, ImageTk

from app import auswertung
from app.ablauf import Ablauf, Anzeige
from app.erkennung import ANZEIGENAMEN, Erkenner, SimulationsErkenner

try:  # Erikas Anwendungslogik, sobald es sie gibt
    from app import logik  # type: ignore[attr-defined]
    LOGIK_HINWEIS = ""
except ImportError:
    from app import logik_platzhalter as logik
    LOGIK_HINWEIS = "Hinweis: Platzhalter-Logik (Bon als Textdatei), bis app/logik.py fertig ist."

BON_ORDNER = Path(__file__).resolve().parent.parent / "pfandbons"
BILD_BREITE, BILD_HOEHE = 640, 480
TAKT_MS = 40  # ca. 25 Bilder pro Sekunde

FARBEN = {  # Hintergrund der Meldungszeile je Art
    "info": "#e8eef5", "erkennen": "#fff4cc", "unsicher": "#ffe0b3", "gebucht": "#c8f0d4",
    "abgelehnt": "#f8c9c9", "entfernen": "#e8eef5",
}


def euro(betrag: float) -> str:
    return f"{betrag:.2f} €".replace(".", ",")


class PfandautomatApp:
    def __init__(self, fenster: tk.Tk, erkenner: Erkenner, hinweis: str, kamera_index: int = 0) -> None:
        self.fenster = fenster
        self.erkenner = erkenner
        self.ablauf = Ablauf()
        self.sitzung = logik.Sitzung()
        self.kamera = self._kamera_oeffnen(kamera_index)
        self._bild_tk: ImageTk.PhotoImage | None = None

        fenster.title("Pfandautomat")
        fenster.configure(padx=12, pady=12)
        fenster.protocol("WM_DELETE_WINDOW", self.beenden)
        self._oberflaeche_bauen(hinweis)
        fenster.bind("<Key>", self._taste)
        self._aktualisieren()

    # ---------- Aufbau ----------
    def _oberflaeche_bauen(self, hinweis: str) -> None:
        stil = ttk.Style()
        stil.configure("Gross.TLabel", font=("Segoe UI", 26, "bold"))
        stil.configure("Titel.TLabel", font=("Segoe UI", 12, "bold"))
        stil.configure("Klein.TLabel", font=("Segoe UI", 9), foreground="#555555")

        links = ttk.Frame(self.fenster)
        links.grid(row=0, column=0, sticky="n")
        self.video = ttk.Label(links)
        self.video.pack()
        self.meldung = tk.Label(links, text="", font=("Segoe UI", 15, "bold"), anchor="w",
                                padx=10, pady=8, bg=FARBEN["info"])
        self.meldung.pack(fill="x", pady=(8, 0))
        self.erkannt = ttk.Label(links, text="", style="Klein.TLabel")
        self.erkannt.pack(anchor="w", pady=(4, 0))
        hinweise = [text for text in (hinweis, LOGIK_HINWEIS) if text]
        ttk.Label(links, text="\n".join(hinweise), style="Klein.TLabel").pack(anchor="w", pady=(4, 0))

        rechts = ttk.Frame(self.fenster, padding=(16, 0, 0, 0))
        rechts.grid(row=0, column=1, sticky="ns")
        ttk.Label(rechts, text="Guthaben", style="Titel.TLabel").pack(anchor="w")
        self.guthaben = ttk.Label(rechts, text=euro(0), style="Gross.TLabel")
        self.guthaben.pack(anchor="w", pady=(0, 12))
        ttk.Label(rechts, text="Angenommene Gegenstände", style="Titel.TLabel").pack(anchor="w")
        self.liste = tk.Listbox(rechts, width=36, height=16, font=("Consolas", 10), activestyle="none")
        self.liste.pack(fill="both", expand=True, pady=(4, 12))
        for text, befehl in (("Letzten Eintrag stornieren", self.stornieren),
                             ("Pfandbon drucken", self.bon_drucken),
                             ("Auswertung anzeigen", self.auswertung_zeigen),
                             ("Neue Sitzung", self.neue_sitzung)):
            ttk.Button(rechts, text=text, command=befehl).pack(fill="x", pady=2)

    @staticmethod
    def _kamera_oeffnen(index: int) -> cv2.VideoCapture:
        kamera = cv2.VideoCapture(index, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(index)
        kamera.set(cv2.CAP_PROP_FRAME_WIDTH, BILD_BREITE)
        kamera.set(cv2.CAP_PROP_FRAME_HEIGHT, BILD_HOEHE)
        return kamera

    # ---------- Hauptschleife ----------
    def _aktualisieren(self) -> None:
        ok, bild = self.kamera.read()
        if ok:
            if bild.shape[1] != BILD_BREITE or bild.shape[0] != BILD_HOEHE:
                bild = cv2.resize(bild, (BILD_BREITE, BILD_HOEHE))
            anzeige = self.ablauf.schritt(self.erkenner.vorhersage(bild))
            self._verarbeiten(anzeige)
            self._bild_zeigen(bild)
        else:
            self._meldung("Kein Kamerabild – Webcam prüfen (anderer Index mit --kamera)", "abgelehnt")
        self.fenster.after(TAKT_MS, self._aktualisieren)

    def _verarbeiten(self, anzeige: Anzeige) -> None:
        if anzeige.aktion == "buchen":
            buchung = self.sitzung.buchen(anzeige.klasse)
            self.fenster.bell()
            self._meldung(f"{anzeige.meldung}: +{euro(buchung.betrag)}", anzeige.art)
            self._liste_aktualisieren()
        elif anzeige.aktion == "ablehnen":
            self._meldung(anzeige.meldung, anzeige.art)
        elif anzeige.art == "entfernen" and self.meldung.cget("bg") in (FARBEN["gebucht"], FARBEN["abgelehnt"]):
            pass  # Bestätigung bzw. Ablehnung stehen lassen, bis der Gegenstand weggenommen wurde
        else:
            self._meldung(anzeige.meldung, anzeige.art)
        self.erkannt.configure(text=f"Erkannt: {ANZEIGENAMEN[anzeige.klasse]} ({anzeige.konfidenz:.0%})")

    def _bild_zeigen(self, bild) -> None:
        rgb = cv2.cvtColor(bild, cv2.COLOR_BGR2RGB)
        self._bild_tk = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.video.configure(image=self._bild_tk)

    def _meldung(self, text: str, art: str) -> None:
        self.meldung.configure(text=text, bg=FARBEN.get(art, FARBEN["info"]))

    def _liste_aktualisieren(self) -> None:
        self.liste.delete(0, "end")
        for nr, b in enumerate(self.sitzung.eintraege, start=1):
            self.liste.insert("end", f"{nr:>3}. {ANZEIGENAMEN[b.klasse]:<24}{euro(b.betrag):>8}")
        self.liste.see("end")
        self.guthaben.configure(text=euro(self.sitzung.summe))

    # ---------- Buttons ----------
    def stornieren(self) -> None:
        buchung = self.sitzung.stornieren()
        if buchung:
            self._meldung(f"Storniert: {ANZEIGENAMEN[buchung.klasse]} (−{euro(buchung.betrag)})", "info")
            self._liste_aktualisieren()

    def bon_drucken(self) -> None:
        if not self.sitzung.eintraege:
            messagebox.showinfo("Pfandbon", "Es wurde noch nichts abgegeben.")
            return
        pfad = logik.bon_erstellen(self.sitzung, BON_ORDNER)
        diagramm_pfad = auswertung.speichern(
            auswertung.diagramm(self.sitzung.anzahl_je_klasse(), logik.PFANDTABELLE),
            pfad.with_name(pfad.stem + "_auswertung.png"))
        messagebox.showinfo("Pfandbon", f"Pfandbon gespeichert:\n{pfad}\n\nAuswertung:\n{diagramm_pfad}")
        self.auswertung_zeigen()

    def auswertung_zeigen(self) -> None:
        fenster = tk.Toplevel(self.fenster)
        fenster.title("Auswertung der Sitzung")
        fig = auswertung.diagramm(self.sitzung.anzahl_je_klasse(), logik.PFANDTABELLE)
        FigureCanvasTkAgg(fig, master=fenster).get_tk_widget().pack(fill="both", expand=True)

    def neue_sitzung(self) -> None:
        if self.sitzung.eintraege and not messagebox.askyesno(
                "Neue Sitzung", "Die aktuelle Sitzung wird verworfen. Wurde der Bon schon gedruckt?"):
            return
        self.sitzung = logik.Sitzung()
        self.ablauf.zuruecksetzen()
        self._liste_aktualisieren()
        self._meldung("Neue Sitzung gestartet", "info")

    def _taste(self, ereignis: tk.Event) -> None:
        if isinstance(self.erkenner, SimulationsErkenner) and ereignis.char:
            self.erkenner.taste(ereignis.char)

    def beenden(self) -> None:
        self.kamera.release()
        self.fenster.destroy()


def starten(erkenner: Erkenner, hinweis: str, kamera_index: int = 0) -> None:
    fenster = tk.Tk()
    PfandautomatApp(fenster, erkenner, hinweis, kamera_index)
    fenster.mainloop()
