"""PLATZHALTER für die Anwendungslogik (Buchung, Pfandberechnung, Pfandbon).

Laut Lastenheft ist das Erikas Teil. Diese Datei gibt es nur, damit die Oberfläche schon läuft.
Sobald es app/logik.py gibt, nimmt die Oberfläche automatisch diese Datei statt des Platzhalters.

Schnittstelle, die die Oberfläche erwartet (Vorschlag, siehe KI-LOG 02.12.):
    PFANDTABELLE: dict[str, float]              Klasse -> Pfandbetrag in Euro
    class Sitzung:
        eintraege: list[Buchung]                  angenommene Gegenstände, ältester zuerst
        buchen(klasse) -> Buchung
        stornieren() -> Buchung | None            letzten Eintrag entfernen
        summe -> float                            (Property) Guthaben in Euro
        anzahl_je_klasse() -> dict[str, int]
    class Buchung: klasse, betrag, zeit (datetime)
    bon_erstellen(sitzung, ordner: Path) -> Path  erzeugt den Pfandbon (Lastenheft: PDF) und gibt den Pfad zurück
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

from app.erkennung import ANZEIGENAMEN

PFANDTABELLE = {"dose": 0.25, "einweg_plastik": 0.25, "bierflasche": 0.08, "mehrweg": 0.15, "kein_pfand": 0.0}


@dataclass
class Buchung:
    klasse: str
    betrag: float
    zeit: dt.datetime


@dataclass
class Sitzung:
    eintraege: list[Buchung] = field(default_factory=list)
    beginn: dt.datetime = field(default_factory=dt.datetime.now)

    def buchen(self, klasse: str) -> Buchung:
        if klasse not in PFANDTABELLE or PFANDTABELLE[klasse] == 0:
            raise ValueError(f"{klasse} ist keine Pfandgruppe")
        buchung = Buchung(klasse, PFANDTABELLE[klasse], dt.datetime.now())
        self.eintraege.append(buchung)
        return buchung

    def stornieren(self) -> Buchung | None:
        return self.eintraege.pop() if self.eintraege else None

    @property
    def summe(self) -> float:
        return round(sum(b.betrag for b in self.eintraege), 2)

    def anzahl_je_klasse(self) -> dict[str, int]:
        anzahl: dict[str, int] = {}
        for b in self.eintraege:
            anzahl[b.klasse] = anzahl.get(b.klasse, 0) + 1
        return anzahl


def euro(betrag: float) -> str:
    return f"{betrag:.2f} €".replace(".", ",")


def bon_erstellen(sitzung: Sitzung, ordner: Path) -> Path:
    """Platzhalter: schreibt den Bon als Textdatei. Erikas Version erzeugt ein PDF."""
    ordner.mkdir(parents=True, exist_ok=True)
    jetzt = dt.datetime.now()
    pfad = ordner / f"pfandbon_{jetzt:%Y%m%d_%H%M%S}.txt"
    zeilen = ["PFANDBON (Platzhalter)", f"{jetzt:%d.%m.%Y %H:%M}", ""]
    for klasse, anzahl in sitzung.anzahl_je_klasse().items():
        zeilen.append(f"{anzahl:>3} × {ANZEIGENAMEN[klasse]:<24} {euro(anzahl * PFANDTABELLE[klasse]):>8}")
    zeilen += ["", f"{'Summe':<30} {euro(sitzung.summe):>8}"]
    pfad.write_text("\n".join(zeilen), encoding="utf-8")
    return pfad
