"""
modell_auswertung.py – Grafische Auswertung des trainierten Modells (Lastenheft Abschnitt 6, Schritt 5:
„Bewertung mit Testdaten (Genauigkeit, Verwechslungsmatrix). Zielgenauigkeit: ≥ 85–90 %“).

Lässt das Modell alle Testbilder erkennen, genau so wie die Oberfläche (app/erkennung.py), und erstellt:
    konfusionsmatrix.png        welche Klasse mit welcher verwechselt wird
    genauigkeit_je_klasse.png   Anteil richtig erkannter Bilder je Klasse, mit Ziel 85 %
    konfidenz.png               wie sicher das Modell bei richtigen und falschen Antworten ist (Schwelle 80 %)
    lernkurve.png               Genauigkeit und Verlust pro Epoche (nur wenn es einen Trainingsverlauf gibt)
    fehlbilder.png              die falsch erkannten Testbilder mit wahrer und erkannter Klasse
    ergebnis.md                 alle Zahlen als Text, zum Übernehmen in die Doku
    versuche.png, versuche.md   Vergleich aller Trainingsversuche: Genauigkeit am Anfang, was geändert wurde
                                und warum (aus modell/versuche.csv, siehe unten)

Aufruf (Pfad wie bei aufnahme.py, Anführungszeichen wegen der Leerzeichen):
    python skripte/modell_auswertung.py --datenordner "<Cloud-Ordner>"             Testbilder (split/test)
    python skripte/modell_auswertung.py --datenordner "<Cloud-Ordner>" --teil val  Validierungsbilder
                                                         (solange es noch keine Testsitzung gibt)
    python skripte/modell_auswertung.py --probe     ohne Modell und ohne Bilder, mit erfundenen Werten zum Ausprobieren

Trainingsversuche vergleichen (für die Doku: Wie war die Genauigkeit am Anfang, was wurde geändert, warum
wurde es besser?). Jeden Versuch nach dem Training einmal mit Namen auswerten, dann wird er in
modell/versuche.csv eingetragen (gleicher Name = Zeile wird ersetzt):
    python skripte/modell_auswertung.py --datenordner "<Cloud-Ordner>" --teil val --modell modell/pfand_modell_v1.keras
        --versuch V1 --wer SS --aenderung "Basis: MobileNetV2, nur letzte Schicht trainiert"
        --grund "Ausgangspunkt zum Vergleichen"
    python skripte/modell_auswertung.py --nur-versuche      nur die Vergleichsgrafik aus modell/versuche.csv
Wichtig: Versuche immer mit denselben Bildern vergleichen (alle mit --teil val oder alle mit test), sonst
sind die Zahlen nicht vergleichbar. Die Testbilder erst ganz am Ende für das fertige Modell nehmen.

Standardwerte:
    Modell            modell/pfand_modell.keras             (anderes mit --modell)
    Trainingsverlauf  modell/training_verlauf.csv, falls vorhanden (anderer mit --verlauf). Format wie
                      Keras CSVLogger: Spalten epoch, accuracy, loss, val_accuracy, val_loss.
                      Eine JSON-Datei mit history.history geht auch.
    Ergebnis          modell_auswertung/<Datum_Uhrzeit>/ im Repo (wird nicht mit hochgeladen)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from matplotlib.figure import Figure

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from app.ablauf import SCHWELLENWERT  # noqa: E402  (gleiche Schwelle wie in der Oberfläche)
from app.erkennung import ANZEIGENAMEN, KLASSEN, STANDARD_MODELL  # noqa: E402

try:  # gleiche Pfandbeträge wie die Oberfläche
    from app.logik import PFANDTABELLE  # type: ignore[attr-defined]  # noqa: E402
except ImportError:
    from app.logik_platzhalter import PFANDTABELLE  # noqa: E402
PFAND = {k: PFANDTABELLE.get(k, 0.0) for k in KLASSEN}   # nichts = 0 €

# Reihenfolge in Tabellen und Grafiken: Pfandgruppen zuerst, dann Kein Pfand und Nichts
REIHENFOLGE = ["dose", "einweg_plastik", "bierflasche", "mehrweg", "kein_pfand", "nichts"]
assert sorted(REIHENFOLGE) == sorted(KLASSEN)

ZIEL_GENAUIGKEIT = 0.85          # Lastenheft: ≥ 85–90 %
STANDARD_VERLAUF = REPO / "modell" / "training_verlauf.csv"
STANDARD_AUSGABE = REPO / "modell_auswertung"
STANDARD_VERSUCHE = REPO / "modell" / "versuche.csv"
VERSUCH_SPALTEN = ["versuch", "datum", "wer", "aenderung", "grund", "teil", "bilder", "genauigkeit",
                   "unter_schwelle", "sicher_falsch", "val_accuracy_training", "modell", "betrag_richtig"]
BILDENDUNGEN = {".jpg", ".jpeg", ".png"}
MAX_FEHLBILDER = 12

# Farben passend zur Oberfläche, Paar mit validate_palette.js geprüft (Normalsicht ΔE 21, Farbsehschwäche
# zusätzlich über Linienart/Schraffur und Beschriftung unterscheidbar)
GRUEN = "#16835a"
ORANGE = "#c2741c"
TEXT = "#1d2b25"
GRAU = "#6b7a73"
LINIE = "#c9d3ce"
RASTER = "#e4ebe8"
SCHRIFT = ["Segoe UI", "DejaVu Sans"]


# --------------------------------------------------------------------------
# Daten
# --------------------------------------------------------------------------

@dataclass
class Ergebnis:
    datei: Path | None
    wahr: str
    erkannt: str
    konfidenz: float

    @property
    def richtig(self) -> bool:
        return self.wahr == self.erkannt


def testbilder(ordner: Path) -> list[tuple[Path, str]]:
    """Alle Bilder unter <ordner>/<klasse>/. Unbekannte Unterordner werden gemeldet und übersprungen."""
    if not ordner.is_dir():
        raise SystemExit(f"Ordner nicht gefunden: {ordner}\nWurde aufteilung.py schon ausgeführt?")
    bilder = []
    for unterordner in sorted(p for p in ordner.iterdir() if p.is_dir()):
        if unterordner.name not in KLASSEN:
            print(f"Hinweis: Ordner „{unterordner.name}“ ist keine Klasse, wird übersprungen.")
            continue
        bilder += [(p, unterordner.name) for p in sorted(unterordner.iterdir())
                   if p.suffix.lower() in BILDENDUNGEN]
    if not bilder:
        raise SystemExit(f"Keine Bilder in {ordner}/<klasse>/ gefunden.")
    return bilder


def bild_lesen(pfad: Path):
    import cv2  # erst hier, damit --probe auch ohne OpenCV läuft

    # np.fromfile statt cv2.imread, weil OpenCV unter Windows keine Umlaute im Pfad mag
    bild = cv2.imdecode(np.fromfile(pfad, dtype=np.uint8), cv2.IMREAD_COLOR)
    if bild is None:
        raise ValueError(f"Bild nicht lesbar: {pfad}")
    return bild


def erkennen(bilder: list[tuple[Path, str]], modellpfad: Path) -> list[Ergebnis]:
    from app.erkennung import ModellErkenner

    erkenner = ModellErkenner(modellpfad)
    ergebnisse = []
    for nr, (pfad, wahr) in enumerate(bilder, start=1):
        wahrscheinlichkeiten = erkenner.vorhersage(bild_lesen(pfad))
        erkannt = max(wahrscheinlichkeiten, key=wahrscheinlichkeiten.get)
        ergebnisse.append(Ergebnis(pfad, wahr, erkannt, wahrscheinlichkeiten[erkannt]))
        if nr % 20 == 0 or nr == len(bilder):
            print(f"  {nr}/{len(bilder)} Bilder erkannt")
    return ergebnisse


def verlauf_lesen(pfad: Path) -> dict[str, list[float]]:
    """Trainingsverlauf aus Keras CSVLogger (.csv) oder history.history (.json)."""
    if pfad.suffix.lower() == ".json":
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        return {k: [float(x) for x in v] for k, v in daten.items()}
    with pfad.open(encoding="utf-8", newline="") as datei:
        zeilen = list(csv.DictReader(datei))
    return {k: [float(z[k]) for z in zeilen] for k in zeilen[0] if k != "epoch"} if zeilen else {}


# --------------------------------------------------------------------------
# Kennzahlen
# --------------------------------------------------------------------------

def konfusionsmatrix(ergebnisse: list[Ergebnis]) -> np.ndarray:
    """Zeile = wahre Klasse, Spalte = erkannte Klasse, Reihenfolge wie REIHENFOLGE."""
    index = {k: i for i, k in enumerate(REIHENFOLGE)}
    matrix = np.zeros((len(REIHENFOLGE), len(REIHENFOLGE)), dtype=int)
    for e in ergebnisse:
        matrix[index[e.wahr], index[e.erkannt]] += 1
    return matrix


def kennzahlen(ergebnisse: list[Ergebnis], schwelle: float = SCHWELLENWERT) -> dict:
    matrix = konfusionsmatrix(ergebnisse)
    je_klasse = {}
    for i, klasse in enumerate(REIHENFOLGE):
        bilder, erkannt_als = int(matrix[i].sum()), int(matrix[:, i].sum())
        je_klasse[klasse] = {
            "bilder": bilder,
            "richtig": int(matrix[i, i]),
            "genauigkeit": matrix[i, i] / bilder if bilder else None,      # Recall
            "praezision": matrix[i, i] / erkannt_als if erkannt_als else None,
        }
        r, p = je_klasse[klasse]["genauigkeit"], je_klasse[klasse]["praezision"]
        je_klasse[klasse]["f1"] = 2 * p * r / (p + r) if p is not None and r is not None and p + r else (
            0.0 if bilder else None)
    gueltig = [k for k in je_klasse.values() if k["bilder"]]
    gesamt_bilder = sum(k["bilder"] for k in gueltig)
    durchschnitt = {}
    for name in ("praezision", "genauigkeit", "f1"):
        werte_k = [(k[name] or 0.0, k["bilder"]) for k in gueltig]
        durchschnitt[name] = {
            "makro": sum(w for w, _ in werte_k) / len(werte_k) if werte_k else None,
            "gewichtet": sum(w * n for w, n in werte_k) / gesamt_bilder if gesamt_bilder else None,
        }
    sicher = [e for e in ergebnisse if e.konfidenz >= schwelle]
    # Für den Automaten zählt der Betrag: Dose mit Einweg verwechselt ist trotzdem richtig ausgezahlt (0,25 €)
    betrag_richtig = [e for e in ergebnisse if round(PFAND[e.wahr], 2) == round(PFAND[e.erkannt], 2)]
    zu_viel = [e for e in sicher if PFAND[e.erkannt] > PFAND[e.wahr] + 1e-9]
    zu_wenig = [e for e in sicher if PFAND[e.erkannt] < PFAND[e.wahr] - 1e-9]
    verwechslungen = sorted(
        ((int(matrix[i, j]), REIHENFOLGE[i], REIHENFOLGE[j])
         for i in range(len(REIHENFOLGE)) for j in range(len(REIHENFOLGE)) if i != j and matrix[i, j]),
        reverse=True)
    return {
        "bilder": len(ergebnisse),
        "richtig": sum(e.richtig for e in ergebnisse),
        "genauigkeit": sum(e.richtig for e in ergebnisse) / len(ergebnisse),
        "je_klasse": je_klasse,
        "durchschnitt": durchschnitt,   # Makro: jede Klasse zählt gleich; gewichtet: nach Bildern je Klasse
        "schwelle": schwelle,
        "unsicher": len(ergebnisse) - len(sicher),
        "sicher_richtig": sum(e.richtig for e in sicher),
        "sicher_falsch": [e for e in sicher if not e.richtig],   # hier würde der Automat falsch buchen
        "verwechslungen": verwechslungen,
        "betrag_richtig": len(betrag_richtig) / len(ergebnisse),
        "zu_viel": zu_viel,                   # sicher erkannt, aber mehr ausgezahlt als richtig wäre
        "zu_wenig": zu_wenig,                 # sicher erkannt, aber weniger ausgezahlt oder abgelehnt
        "zu_viel_euro": sum(PFAND[e.erkannt] - PFAND[e.wahr] for e in zu_viel),
        "zu_wenig_euro": sum(PFAND[e.wahr] - PFAND[e.erkannt] for e in zu_wenig),
    }


# --------------------------------------------------------------------------
# Grafiken
# --------------------------------------------------------------------------

def _figur(breite: float, hoehe: float) -> Figure:
    fig = Figure(figsize=(breite, hoehe), dpi=120)
    fig.patch.set_facecolor("white")
    return fig


def _achse_gestalten(ax, raster: str = "y") -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(LINIE)
    ax.tick_params(colors=GRAU, labelsize=9)
    if raster:
        ax.grid(axis=raster, color=RASTER, linewidth=0.8)
    ax.set_axisbelow(True)


def _titel(ax, text: str, probe: bool) -> None:
    ax.set_title(text + ("\nPROBE – erfundene Werte" if probe else ""), loc="left", fontsize=12,
                 color=TEXT, pad=12)


def grafik_konfusionsmatrix(matrix: np.ndarray, probe: bool) -> Figure:
    fig = _figur(7.2, 6)
    ax = fig.add_subplot()
    zeilensumme = matrix.sum(axis=1, keepdims=True)
    anteil = np.divide(matrix, zeilensumme, out=np.zeros(matrix.shape), where=zeilensumme > 0)
    ax.imshow(anteil, cmap="Greens", vmin=0, vmax=1)
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            if matrix[i, j]:
                ax.text(j, i, f"{matrix[i, j]}\n{anteil[i, j]:.0%}", ha="center", va="center", fontsize=9,
                        color="white" if anteil[i, j] > 0.55 else TEXT)
    namen = [ANZEIGENAMEN[k].replace(" (Glas)", "").replace("-", "-\n", 1) for k in REIHENFOLGE]
    ax.set_xticks(range(len(namen)), namen, fontsize=8.5, color=TEXT)
    ax.set_yticks(range(len(namen)), [n.replace("\n", "") for n in namen], fontsize=9, color=TEXT)
    ax.set_xlabel("vom Modell erkannt", color=GRAU, labelpad=8)
    ax.set_ylabel("tatsächlich", color=GRAU)
    ax.tick_params(length=0)
    for seite in ax.spines.values():
        seite.set_visible(False)
    ax.set_xticks(np.arange(-0.5, len(namen)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(namen)), minor=True)
    ax.grid(which="minor", color="white", linewidth=2)   # weiße Fugen zwischen den Feldern
    ax.tick_params(which="minor", length=0)
    _titel(ax, "Verwechslungsmatrix (Konfusionsmatrix)", probe)
    fig.text(0.01, 0.01, "Diagonale = richtig erkannt. Prozent je Zeile, also bezogen auf die tatsächliche Klasse.",
             fontsize=8, color=GRAU)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return fig


def grafik_genauigkeit(werte: dict, probe: bool) -> Figure:
    fig = _figur(7.2, 4)
    ax = fig.add_subplot()
    klassen = [k for k in REIHENFOLGE if werte["je_klasse"][k]["genauigkeit"] is not None][::-1]
    anteile = [werte["je_klasse"][k]["genauigkeit"] for k in klassen]
    y = range(len(klassen))
    ax.barh(y, anteile, height=0.6, color=[GRUEN if a >= ZIEL_GENAUIGKEIT else ORANGE for a in anteile])
    for i, k in enumerate(klassen):
        info = werte["je_klasse"][k]
        ax.text(anteile[i] + 0.01, i, f"{info['genauigkeit']:.0%}  ({info['richtig']}/{info['bilder']})",
                va="center", fontsize=9, color=TEXT)
    ax.axvline(ZIEL_GENAUIGKEIT, color=TEXT, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(ZIEL_GENAUIGKEIT, -0.55, f" Ziel {ZIEL_GENAUIGKEIT:.0%}", fontsize=8.5, color=TEXT, va="top")
    ax.set_ylim(-0.95, len(klassen) - 0.5)
    ax.set_yticks(list(y), [ANZEIGENAMEN[k] for k in klassen], color=TEXT)
    ax.set_xlim(0, 1.18)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0 %", "25 %", "50 %", "75 %", "100 %"])
    _achse_gestalten(ax, raster="x")
    _titel(ax, f"Richtig erkannt je Klasse – gesamt {werte['genauigkeit']:.1%}".replace(".", ","), probe)
    fig.text(0.01, 0.01, "Orange: unter dem Ziel aus dem Lastenheft.", fontsize=8, color=GRAU)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    return fig


def grafik_konfidenz(ergebnisse: list[Ergebnis], schwelle: float, probe: bool) -> Figure:
    fig = _figur(7.2, 4)
    ax = fig.add_subplot()
    stufen = np.linspace(0, 1, 21)
    richtig = [e.konfidenz for e in ergebnisse if e.richtig]
    falsch = [e.konfidenz for e in ergebnisse if not e.richtig]
    ax.hist([richtig, falsch], bins=stufen, stacked=True, color=[GRUEN, ORANGE], edgecolor="white",
            linewidth=1.5, hatch=["", "////"], label=[f"richtig ({len(richtig)})", f"falsch ({len(falsch)})"])
    ax.axvline(schwelle, color=TEXT, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(schwelle - 0.01, ax.get_ylim()[1], f"Schwelle {schwelle:.0%}\ndarunter: keine Buchung", fontsize=8.5,
            color=TEXT, va="top", ha="right")
    ax.set_xlim(0, 1)
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1], ["0 %", "20 %", "40 %", "60 %", "80 %", "100 %"])
    ax.set_xlabel("Konfidenz des Modells (höchste Wahrscheinlichkeit)", color=GRAU)
    ax.set_ylabel("Anzahl Bilder", color=GRAU)
    ax.yaxis.get_major_locator().set_params(integer=True)
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    _achse_gestalten(ax)
    _titel(ax, "Wie sicher ist das Modell?", probe)
    fig.tight_layout()
    return fig


def grafik_lernkurve(verlauf: dict[str, list[float]], probe: bool) -> Figure | None:
    paare = [("accuracy", "val_accuracy", "Genauigkeit"), ("loss", "val_loss", "Verlust")]
    paare = [p for p in paare if p[0] in verlauf]
    if not paare:
        return None
    fig = _figur(7.2 * len(paare) / 1.4, 4)
    for nr, (train, val, name) in enumerate(paare, start=1):
        ax = fig.add_subplot(1, len(paare), nr)
        epochen = range(1, len(verlauf[train]) + 1)
        reihen = [(train, "Training", GRUEN, "-"), (val, "Validierung", ORANGE, "--")]
        for schluessel, beschriftung, farbe, art in reihen:
            if schluessel in verlauf:
                werte = verlauf[schluessel]
                ax.plot(epochen, werte, color=farbe, linestyle=art, linewidth=2, label=beschriftung)
                ax.annotate(f"{werte[-1]:.2f}".replace(".", ","), (len(werte), werte[-1]), xytext=(4, 0),
                            textcoords="offset points", va="center", fontsize=8.5, color=TEXT)
        ax.set_xlabel("Epoche", color=GRAU)
        ax.xaxis.get_major_locator().set_params(integer=True)
        ax.legend(frameon=False, fontsize=9)
        _achse_gestalten(ax)
        _titel(ax, name, probe and nr == 1)
    fig.tight_layout()
    return fig


def grafik_fehlbilder(fehler: list[Ergebnis]) -> Figure | None:
    import cv2

    fehler = [e for e in fehler if e.datei][:MAX_FEHLBILDER]
    if not fehler:
        return None
    spalten = min(4, len(fehler))
    zeilen = (len(fehler) + spalten - 1) // spalten
    fig = _figur(2.4 * spalten, 2.3 * zeilen + 0.4)
    for nr, e in enumerate(fehler, start=1):
        ax = fig.add_subplot(zeilen, spalten, nr)
        ax.imshow(cv2.cvtColor(bild_lesen(e.datei), cv2.COLOR_BGR2RGB))
        ax.set_title(f"ist: {ANZEIGENAMEN[e.wahr]}\nerkannt: {ANZEIGENAMEN[e.erkannt]} ({e.konfidenz:.0%})",
                     fontsize=7.5, color=TEXT)
        ax.axis("off")
    fig.suptitle("Falsch erkannte Bilder", x=0.01, ha="left", fontsize=12, color=TEXT)
    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------
# Text für die Doku
# --------------------------------------------------------------------------

def euro(betrag: float) -> str:
    return f"{betrag:.2f} €".replace(".", ",")


def prozent(wert: float | None) -> str:
    return "–" if wert is None else f"{wert * 100:.1f} %".replace(".", ",")


def ergebnis_text(werte: dict, quelle: str, probe: bool) -> str:
    erreicht = werte["genauigkeit"] >= ZIEL_GENAUIGKEIT
    sicher = werte["bilder"] - werte["unsicher"]
    zeilen = [
        "# Auswertung des Modells" + (" (PROBE – erfundene Werte)" if probe else ""),
        "",
        f"Erstellt: {dt.datetime.now():%d.%m.%Y %H:%M}  ·  Daten: {quelle}",
        "",
        "## Ergebnis",
        "",
        f"- **Genauigkeit gesamt: {prozent(werte['genauigkeit'])}** ({werte['richtig']} von {werte['bilder']} "
        f"Bildern richtig). Ziel laut Lastenheft ≥ 85–90 %: **{'erreicht' if erreicht else 'nicht erreicht'}**.",
        f"- Unter der Schwelle von {werte['schwelle']:.0%} (Automat bucht nicht, fragt nach): "
        f"{werte['unsicher']} von {werte['bilder']} Bildern ({prozent(werte['unsicher'] / werte['bilder'])}).",
        f"- Über der Schwelle (Automat würde buchen): {sicher} Bilder, davon richtig "
        f"{werte['sicher_richtig']} ({prozent(werte['sicher_richtig'] / sicher if sicher else None)}).",
        f"- Sicher, aber falsch (hier würde der Automat falsch buchen oder ablehnen): "
        f"{len(werte['sicher_falsch'])}",
        f"- **Betrag richtig: {prozent(werte['betrag_richtig'])}**. Hier zählt eine Verwechslung mit gleichem "
        f"Pfand (z. B. Dose als Einweg-Plastikflasche, beides 0,25 €) nicht als Fehler, denn für den Automaten "
        f"zählt der Betrag.",
        f"- Falsch ausgezahlt bei sicherer Erkennung: {len(werte['zu_viel'])}× zu viel "
        f"(zusammen {euro(werte['zu_viel_euro'])}), {len(werte['zu_wenig'])}× zu wenig oder abgelehnt "
        f"(zusammen {euro(werte['zu_wenig_euro'])}).",
        "",
        "## Je Klasse",
        "",
        "| Klasse | Bilder | richtig | Precision | Recall | F1-Score |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for klasse in REIHENFOLGE:
        k = werte["je_klasse"][klasse]
        zeilen.append(f"| {ANZEIGENAMEN[klasse]} | {k['bilder']} | {k['richtig']} | {prozent(k['praezision'])} "
                      f"| {prozent(k['genauigkeit'])} | {prozent(k['f1'])} |")
    dw = werte["durchschnitt"]
    for art, name in (("makro", "Makro-Durchschnitt"), ("gewichtet", "gewichteter Durchschnitt")):
        zeilen.append(f"| {name} | {werte['bilder']} | {werte['richtig']} | {prozent(dw['praezision'][art])} "
                      f"| {prozent(dw['genauigkeit'][art])} | {prozent(dw['f1'][art])} |")
    zeilen += ["", f"Accuracy (alle Klassen): {prozent(werte['genauigkeit'])}. "
               "Recall: von allen Bildern dieser Klasse richtig erkannt. "
               "Precision: von allem, was als diese Klasse erkannt wurde, wirklich diese Klasse. "
               "F1-Score: harmonisches Mittel aus Precision und Recall. "
               "Makro: jede Klasse zählt gleich; gewichtet: nach Anzahl der Bilder je Klasse.", "",
               "## Häufigste Verwechslungen", ""]
    if werte["verwechslungen"]:
        zeilen += [f"- {n}× {ANZEIGENAMEN[a]} → als {ANZEIGENAMEN[b]} erkannt"
                   for n, a, b in werte["verwechslungen"][:5]]
    else:
        zeilen.append("- keine")
    zeilen += ["", "## Grenze des Modells", "",
               "Das Modell erkennt Pfand am Aussehen (Form, Material, Etikett), nicht am Pfandlogo: Das Logo ist im "
               "224 × 224-Bild nur wenige Pixel groß und oft nicht zur Kamera gedreht. Gleich aussehende Behälter mit "
               "und ohne Pfand (Importdose ohne Logo, Bierflasche mit Bügelverschluss = 0,15 €) kann es deshalb nicht "
               "unterscheiden. Ein echter Automat liest dafür Strichcode und Logo mit einem Scanner."]
    if werte["sicher_falsch"]:
        zeilen += ["", "## Sicher, aber falsch erkannt", ""]
        zeilen += [f"- {e.datei.name if e.datei else '(Probe)'}: {ANZEIGENAMEN[e.wahr]} → {ANZEIGENAMEN[e.erkannt]} "
                   f"({e.konfidenz:.0%})" for e in werte["sicher_falsch"]]
    return "\n".join(zeilen) + "\n"


# --------------------------------------------------------------------------
# Trainingsversuche vergleichen
# --------------------------------------------------------------------------

def versuche_lesen(pfad: Path) -> list[dict]:
    if not pfad.exists():
        return []
    with pfad.open(encoding="utf-8", newline="") as datei:
        return list(csv.DictReader(datei))


def versuch_speichern(pfad: Path, zeile: dict) -> list[dict]:
    """Trägt einen Versuch ein. Gibt es den Namen schon, wird die Zeile ersetzt (Reihenfolge bleibt)."""
    zeilen = versuche_lesen(pfad)
    namen = [z["versuch"] for z in zeilen]
    if zeile["versuch"] in namen:
        zeilen[namen.index(zeile["versuch"])] = zeile
    else:
        zeilen.append(zeile)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with pfad.open("w", encoding="utf-8", newline="") as datei:
        schreiber = csv.DictWriter(datei, fieldnames=VERSUCH_SPALTEN, extrasaction="ignore")
        schreiber.writeheader()
        schreiber.writerows(zeilen)
    return zeilen


def versuch_zeile(name: str, wer: str, aenderung: str, grund: str, teil: str, werte: dict,
                  verlauf: dict | None, modell: str) -> dict:
    val = verlauf.get("val_accuracy") if verlauf else None
    return {"versuch": name, "datum": f"{dt.date.today():%d.%m.%Y}", "wer": wer, "aenderung": aenderung,
            "grund": grund, "teil": teil, "bilder": werte["bilder"], "genauigkeit": f"{werte['genauigkeit']:.4f}",
            "unter_schwelle": werte["unsicher"], "sicher_falsch": len(werte["sicher_falsch"]),
            "val_accuracy_training": f"{val[-1]:.4f}" if val else "", "modell": modell,
            "betrag_richtig": f"{werte['betrag_richtig']:.4f}"}


def _umbrechen(text: str, breite: int) -> str:
    zeilen, aktuell = [], ""
    for wort in text.split():
        if aktuell and len(aktuell) + 1 + len(wort) > breite:
            zeilen.append(aktuell)
            aktuell = wort
        else:
            aktuell = f"{aktuell} {wort}".strip()
    return "\n".join([*zeilen, aktuell][:3])


def grafik_versuche(zeilen: list[dict], probe: bool) -> Figure | None:
    zeilen = [z for z in zeilen if z.get("genauigkeit")]
    if not zeilen:
        return None
    fig = _figur(max(6.0, 1.7 * len(zeilen) + 1.5), 4.6)
    ax = fig.add_subplot()
    werte = [float(z["genauigkeit"]) for z in zeilen]
    x = range(len(zeilen))
    ax.bar(x, werte, width=0.55, color=[GRUEN if w >= ZIEL_GENAUIGKEIT else ORANGE for w in werte])
    for i, w in enumerate(werte):
        text = f"{w * 100:.0f} %"
        if i:
            text += f"\n({(w - werte[i - 1]) * 100:+.0f} Pkt.)"
        ax.text(i, w + 0.015, text, ha="center", va="bottom", fontsize=9, color=TEXT, zorder=4,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
    ax.axhline(ZIEL_GENAUIGKEIT, color=TEXT, linewidth=1, linestyle=(0, (4, 3)), zorder=3)
    ax.text(-0.45, ZIEL_GENAUIGKEIT + 0.012, f"Ziel {ZIEL_GENAUIGKEIT * 100:.0f} %", ha="left", va="bottom",
            fontsize=8.5, color=TEXT, zorder=4, bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
    ax.set_xticks(list(x), [f"{z['versuch']}\n{_umbrechen(z['aenderung'], 18)}" for z in zeilen], fontsize=8.5,
                  color=TEXT)
    ax.set_ylim(0, 1.15)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1], ["0 %", "25 %", "50 %", "75 %", "100 %"])
    _achse_gestalten(ax)
    teile = sorted({z["teil"] for z in zeilen})
    _titel(ax, f"Genauigkeit je Trainingsversuch ({', '.join(teile)}-Bilder)", probe)
    if len(teile) > 1:
        fig.text(0.01, 0.01, "Achtung: Versuche mit verschiedenen Bildern ausgewertet, nicht direkt vergleichbar.",
                 fontsize=8, color=ORANGE)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return fig


def versuche_text(zeilen: list[dict], probe: bool) -> str:
    kopf = ["# Trainingsversuche" + (" (PROBE – erfundene Werte)" if probe else ""), "",
            "| Versuch | Datum | Was wurde geändert | Warum | Genauigkeit | Veränderung | Betrag richtig "
            "| unter 80 % |",
            "| --- | --- | --- | --- | ---: | ---: | ---: | ---: |"]
    vorher = None
    for z in zeilen:
        g = float(z["genauigkeit"]) if z.get("genauigkeit") else None
        diff = "–" if g is None or vorher is None else f"{(g - vorher) * 100:+.1f}".replace(".", ",") + " Pkt."
        b = float(z["betrag_richtig"]) if z.get("betrag_richtig") else None
        kopf.append(f"| {z['versuch']} | {z['datum']} | {z['aenderung']} | {z['grund']} | {prozent(g)} | {diff} "
                    f"| {prozent(b)} | {z['unter_schwelle']} von {z['bilder']} |")
        vorher = g if g is not None else vorher
    return "\n".join(kopf) + "\n"


def probe_versuche() -> list[dict]:
    beispiele = [("V1", "Basis: nur letzte Schicht trainiert", "Ausgangspunkt", 0.71, 31),
                 ("V2", "Augmentation (drehen, spiegeln, Helligkeit)", "Modell lernt Hintergrund auswendig", 0.82, 19),
                 ("V3", "Fine-Tuning der oberen Schichten", "Formen von Flaschen genauer lernen", 0.89, 11),
                 ("V4", "falsch sortierte Bilder korrigiert", "Fehler beim Aufnehmen", 0.92, 8)]
    return [{"versuch": v, "datum": "", "wer": "", "aenderung": a, "grund": g, "teil": "val", "bilder": 144,
             "genauigkeit": f"{w:.4f}", "unter_schwelle": u, "sicher_falsch": "", "val_accuracy_training": "",
             "modell": ""} for v, a, g, w, u in beispiele]


def versuche_ausgeben(zeilen: list[dict], ausgabe: Path, probe: bool) -> None:
    ausgabe.mkdir(parents=True, exist_ok=True)
    fig = grafik_versuche(zeilen, probe)
    if fig is not None:
        fig.savefig(ausgabe / "versuche.png")
    (ausgabe / "versuche.md").write_text(versuche_text(zeilen, probe), encoding="utf-8")


# --------------------------------------------------------------------------
# Probe ohne Modell
# --------------------------------------------------------------------------

# typische Verwechslungen, damit die Probe-Grafiken realistisch aussehen
PROBE_VERWECHSLUNG = {"dose": "kein_pfand", "einweg_plastik": "mehrweg", "bierflasche": "mehrweg",
                      "mehrweg": "einweg_plastik", "kein_pfand": "dose", "nichts": "kein_pfand"}


def probe_ergebnisse(seed: int = 1, je_klasse: int = 24) -> list[Ergebnis]:
    zufall = random.Random(seed)
    ergebnisse = []
    for klasse in REIHENFOLGE:
        for _ in range(je_klasse):
            if zufall.random() < 0.9:
                ergebnisse.append(Ergebnis(None, klasse, klasse, min(0.999, zufall.betavariate(9, 1.2))))
            else:
                erkannt = PROBE_VERWECHSLUNG[klasse] if zufall.random() < 0.7 else zufall.choice(REIHENFOLGE)
                ergebnisse.append(Ergebnis(None, klasse, erkannt, zufall.uniform(0.35, 0.9)))
    return ergebnisse


def probe_verlauf(epochen: int = 15) -> dict[str, list[float]]:
    x = np.arange(1, epochen + 1)
    return {"accuracy": list(0.97 - 0.55 * np.exp(-x / 2.5)), "val_accuracy": list(0.90 - 0.5 * np.exp(-x / 2.2)),
            "loss": list(0.1 + 1.6 * np.exp(-x / 2.5)), "val_loss": list(0.3 + 1.4 * np.exp(-x / 2.4))}


# --------------------------------------------------------------------------
# Ablauf
# --------------------------------------------------------------------------

def kennzahlen_csv(werte: dict, pfad: Path) -> None:
    """Accuracy, Precision, Recall und F1 je Klasse als CSV (für die Dokumentation)."""
    def zahl(x):
        return "" if x is None else f"{x:.4f}"
    zeilen = ["klasse;bilder;richtig;precision;recall;f1"]
    for klasse in REIHENFOLGE:
        k = werte["je_klasse"][klasse]
        zeilen.append(f"{klasse};{k['bilder']};{k['richtig']};{zahl(k['praezision'])};{zahl(k['genauigkeit'])};"
                      f"{zahl(k['f1'])}")
    for art in ("makro", "gewichtet"):
        dw = werte["durchschnitt"]
        zeilen.append(f"{art};{werte['bilder']};{werte['richtig']};{zahl(dw['praezision'][art])};"
                      f"{zahl(dw['genauigkeit'][art])};{zahl(dw['f1'][art])}")
    zeilen.append(f"accuracy;{werte['bilder']};{werte['richtig']};;{zahl(werte['genauigkeit'])};")
    pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")


def auswerten(ergebnisse: list[Ergebnis], verlauf: dict | None, ausgabe: Path, quelle: str,
              probe: bool = False) -> dict:
    ausgabe.mkdir(parents=True, exist_ok=True)
    werte = kennzahlen(ergebnisse)
    grafiken = {
        "konfusionsmatrix.png": grafik_konfusionsmatrix(konfusionsmatrix(ergebnisse), probe),
        "genauigkeit_je_klasse.png": grafik_genauigkeit(werte, probe),
        "konfidenz.png": grafik_konfidenz(ergebnisse, werte["schwelle"], probe),
        "lernkurve.png": grafik_lernkurve(verlauf, probe) if verlauf else None,
        "fehlbilder.png": None if probe else grafik_fehlbilder([e for e in ergebnisse if not e.richtig]),
    }
    for name, fig in grafiken.items():
        if fig is not None:
            fig.savefig(ausgabe / name)
    (ausgabe / "ergebnis.md").write_text(ergebnis_text(werte, quelle, probe), encoding="utf-8")
    kennzahlen_csv(werte, ausgabe / "kennzahlen.csv")
    np.savetxt(ausgabe / "konfusionsmatrix.csv", konfusionsmatrix(ergebnisse), fmt="%d", delimiter=";",
               header=";".join(REIHENFOLGE) + "  (Zeile = wahre Klasse, Spalte = erkannte Klasse)", comments="")
    return werte


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Grafische Auswertung des Pfand-Modells mit den Testbildern.")
    parser.add_argument("--datenordner", type=Path, help="Cloud-Ordner mit split/train|val|test")
    parser.add_argument("--teil", choices=["test", "val"], default="test", help="welche Bilder (Standard: test)")
    parser.add_argument("--modell", type=Path, default=STANDARD_MODELL)
    parser.add_argument("--verlauf", type=Path, help=f"Trainingsverlauf (Standard: {STANDARD_VERLAUF.name})")
    parser.add_argument("--ausgabe", type=Path, help="Ordner für die Ergebnisse")
    parser.add_argument("--probe", action="store_true", help="ohne Modell und Bilder, mit erfundenen Werten")
    versuch = parser.add_argument_group("Trainingsversuche vergleichen")
    versuch.add_argument("--versuch", help="Name des Versuchs, z. B. V1. Trägt das Ergebnis in modell/versuche.csv ein")
    versuch.add_argument("--aenderung", default="", help="was gegenüber dem letzten Versuch geändert wurde")
    versuch.add_argument("--grund", default="", help="warum, also welches Problem damit gelöst werden soll")
    versuch.add_argument("--wer", default="", help="Kürzel, z. B. SS oder KL")
    versuch.add_argument("--nur-versuche", action="store_true", help="nur die Vergleichsgrafik aus versuche.csv")
    args = parser.parse_args(argv)
    if args.versuch and not args.aenderung:
        parser.error("--aenderung fehlt: Was wurde bei diesem Versuch geändert?")

    zeit = f"{dt.datetime.now():%Y%m%d_%H%M}"
    ausgabe = args.ausgabe or STANDARD_AUSGABE / (f"probe_{zeit}" if args.probe else zeit)

    if args.nur_versuche:
        zeilen = versuche_lesen(STANDARD_VERSUCHE)
        if not zeilen:
            raise SystemExit(f"Noch keine Versuche in {STANDARD_VERSUCHE}.")
        versuche_ausgeben(zeilen, ausgabe, probe=False)
        print(f"{len(zeilen)} Versuche verglichen. Ergebnisse in: {ausgabe}")
        return

    if args.probe:
        ergebnisse, verlauf, quelle = probe_ergebnisse(), probe_verlauf(), "erfundene Werte (--probe)"
    else:
        if not args.datenordner:
            parser.error("--datenordner fehlt (oder --probe zum Ausprobieren)")
        if not args.modell.exists():
            raise SystemExit(f"Kein Modell unter {args.modell}. Anderes Modell mit --modell angeben.")
        ordner = args.datenordner / "split" / args.teil
        bilder = testbilder(ordner)
        print(f"{len(bilder)} Bilder aus {ordner} – Modell {args.modell.name} wird geladen …")
        ergebnisse = erkennen(bilder, args.modell)
        verlaufpfad = args.verlauf or (STANDARD_VERLAUF if STANDARD_VERLAUF.exists() else None)
        verlauf = verlauf_lesen(verlaufpfad) if verlaufpfad else None
        if verlauf is None:
            print("Hinweis: Kein Trainingsverlauf gefunden, Lernkurve wird ausgelassen.")
        quelle = f"{args.teil} ({len(bilder)} Bilder), Modell {args.modell.name}"

    werte = auswerten(ergebnisse, verlauf, ausgabe, quelle, probe=args.probe)
    if args.probe:
        versuche_ausgeben(probe_versuche(), ausgabe, probe=True)
    elif args.versuch:
        zeile = versuch_zeile(args.versuch, args.wer, args.aenderung, args.grund, args.teil, werte, verlauf,
                              args.modell.name)
        versuche_ausgeben(versuch_speichern(STANDARD_VERSUCHE, zeile), ausgabe, probe=False)
        print(f"Versuch {args.versuch} in {STANDARD_VERSUCHE} eingetragen.")
    print(f"\nGenauigkeit gesamt: {prozent(werte['genauigkeit'])} ({werte['richtig']}/{werte['bilder']}), "
          f"Ziel {ZIEL_GENAUIGKEIT:.0%}")
    print(f"Betrag richtig: {prozent(werte['betrag_richtig'])} (Dose/Einweg verwechselt zählt nicht als Fehler)")
    print(f"Unter der Schwelle {werte['schwelle']:.0%}: {werte['unsicher']} Bilder, "
          f"sicher aber falsch: {len(werte['sicher_falsch'])}, davon {len(werte['zu_viel'])}× zu viel ausgezahlt")
    print(f"Ergebnisse in: {ausgabe}")


if __name__ == "__main__":
    main()
