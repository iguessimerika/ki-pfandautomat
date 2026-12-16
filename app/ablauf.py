"""Ablauf des Pfandautomaten (Lastenheft Abschnitt 4 und 7, Schritte 5, 7 und 8).

Bekommt pro Kamerabild die Wahrscheinlichkeiten und entscheidet:
    - Nichts                       -> warten, keine Buchung
    - unsicher (unter 80 %)        -> keine Buchung, Hinweis „anders halten“
                                      (ein bis zwei unsichere Bilder mitten im Erkennen werden übersprungen,
                                      statt wieder bei 0 anzufangen; z. B. wenn der Gegenstand kurz wackelt)
    - Pfandgruppe, mehrere Bilder lang stabil  -> buchen
    - Kein Pfand, mehrere Bilder lang stabil   -> ablehnen
    - danach erst wieder buchen, wenn der Gegenstand weg ist (Schutz vor Doppelzählung): entweder sicher
      „Nichts“ erkannt oder mehrere Erkennungen hintereinander etwas anderes als der gebuchte Gegenstand.
      Das Zweite ist nötig, weil „Nichts“ an fremden Plätzen (z. B. zu Hause) oft nicht sicher erkannt wird.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from app.erkennung import ANZEIGENAMEN

SCHWELLENWERT = 0.80     # Lastenheft: unsicher unter 80 %
STABILE_BILDER = 3       # so viele Erkennungen hintereinander dieselbe Klasse, bevor gebucht wird
WEG_BILDER = 4           # so oft hintereinander etwas anderes erkannt -> Gegenstand gilt als weggenommen
UNSICHER_PAUSE = 2       # so viele unsichere Bilder hintereinander darf es beim Erkennen geben, ohne Neustart
HALTEZEIT = 2.0          # Sekunden, die ein Gegenstand mindestens sicher erkannt sein muss (Oberfläche)
                         # kleiner = schneller gebucht, größer = man muss länger hinhalten

WARTEN, ERKENNEN, ENTFERNEN = "warten", "erkennen", "entfernen"


@dataclass
class Anzeige:
    meldung: str
    art: str                  # "info", "erkennen", "unsicher", "gebucht", "abgelehnt", "entfernen"
    klasse: str
    konfidenz: float
    aktion: str | None = None  # "buchen" oder "ablehnen", sonst None


class Ablauf:
    def __init__(self, schwellenwert: float = SCHWELLENWERT, stabile_bilder: int = STABILE_BILDER,
                 weg_bilder: int = WEG_BILDER, unsicher_pause: int = UNSICHER_PAUSE,
                 haltezeit: float = 0.0, uhr: Callable[[], float] = time.monotonic) -> None:
        """haltezeit: zusätzlich zu den stabilen Bildern eine Mindestzeit in Sekunden (0 = nur Bilder zählen).
        So hängt die Wartezeit nicht davon ab, wie schnell der Rechner ist."""
        self.schwellenwert = schwellenwert
        self.haltezeit = haltezeit
        self.uhr = uhr
        self.stabile_bilder = stabile_bilder
        self.weg_bilder = weg_bilder
        self.unsicher_pause = unsicher_pause
        self.zuruecksetzen()

    def zuruecksetzen(self) -> None:
        self.zustand = WARTEN
        self.kandidat: str | None = None
        self.zaehler = 0
        self.weg_zaehler = 0
        self.unsicher_zaehler = 0
        self.seit = 0.0  # Zeitpunkt, ab dem der aktuelle Kandidat sicher erkannt wird

    def schritt(self, wahrscheinlichkeiten: dict[str, float]) -> Anzeige:
        klasse = max(wahrscheinlichkeiten, key=wahrscheinlichkeiten.get)
        konfidenz = wahrscheinlichkeiten[klasse]
        sicher = konfidenz >= self.schwellenwert

        if klasse == "nichts" and sicher:
            self.zustand, self.kandidat, self.zaehler = WARTEN, None, 0
            return Anzeige("Bitte Gegenstand vor die Kamera halten", "info", klasse, konfidenz)

        if self.zustand == ENTFERNEN:
            # weg ist der Gegenstand erst, wenn mehrmals hintereinander etwas anderes erkannt wird
            self.weg_zaehler = self.weg_zaehler + 1 if klasse != self.kandidat else 0
            if self.weg_zaehler >= self.weg_bilder:
                self.zuruecksetzen()
                return Anzeige("Bitte Gegenstand vor die Kamera halten", "info", klasse, konfidenz)
            return Anzeige("Bitte Gegenstand wegnehmen", "entfernen", klasse, konfidenz)

        if not sicher:
            if self.zustand == ERKENNEN and self.unsicher_zaehler < self.unsicher_pause:
                # kurz unsicher (Wackeln, Spiegelung): Bild überspringen, bisherige Erkennungen behalten
                self.unsicher_zaehler += 1
                return Anzeige(f"Erkenne {ANZEIGENAMEN[self.kandidat]} … {self._fortschritt():.0%}", "erkennen",
                               self.kandidat, konfidenz)
            self.zustand, self.kandidat, self.zaehler, self.unsicher_zaehler = WARTEN, None, 0, 0
            return Anzeige("Unsicher – bitte Gegenstand anders halten", "unsicher", klasse, konfidenz)

        self.unsicher_zaehler = 0
        if klasse == self.kandidat:
            self.zaehler += 1
        else:
            self.kandidat, self.zaehler, self.seit = klasse, 1, self.uhr()
        self.zustand = ERKENNEN

        if self._fortschritt() < 1:
            return Anzeige(f"Erkenne {ANZEIGENAMEN[klasse]} … {self._fortschritt():.0%}", "erkennen",
                           klasse, konfidenz)

        self.zustand = ENTFERNEN
        if klasse == "kein_pfand":
            return Anzeige("Kein Pfand – bitte Gegenstand zurücknehmen",
                           "abgelehnt", klasse, konfidenz, aktion="ablehnen")
        return Anzeige(f"{ANZEIGENAMEN[klasse]} angenommen", "gebucht", klasse, konfidenz, aktion="buchen")

    def _fortschritt(self) -> float:
        """0 bis 1: wie weit die stabilen Bilder und die Haltezeit schon erfüllt sind (das Langsamere zählt)."""
        bilder = self.zaehler / self.stabile_bilder
        if self.haltezeit <= 0:
            return min(bilder, 1.0)
        return min(bilder, (self.uhr() - self.seit) / self.haltezeit, 1.0)


LOGO_SCHWELLE = 0.90  # strenger als 80 %: ein falsch gesehenes Logo zahlt 0,25 € zu viel aus


FLASCHEN = ("einweg_plastik", "mehrweg", "bierflasche")


def mit_logo(wahrscheinlichkeiten: dict[str, float], pfandlogo: tuple[float, float | None] | None,
             verlauf: list[dict[str, float]] | None = None,
             schwellenwert: float = LOGO_SCHWELLE) -> tuple[dict[str, float], bool]:
    """Pfand ist Pfand: Ist das Pfandlogo sicher erkannt, zählt es als Einweg-Pfand (0,25 €).

    pfandlogo = (Wahrscheinlichkeit Pfandlogo, Anteil „Logo auf Dose“ oder None beim alten Logo-Modell).
    Ob Dose oder Einweg-Plastikflasche gebucht wird, entscheiden zwei Hinweise gemeinsam:
      1. das Logo-Modell (Logo auf Metall oder auf Etikett),
      2. das Hauptmodell in den Bildern kurz davor, als der Gegenstand noch nicht ganz nah dran war
         (verlauf). In der Nahaufnahme selbst sagt das Hauptmodell fast immer „Dose“, die zählt nicht.
    Gibt die (eventuell geänderten) Wahrscheinlichkeiten zurück und ob das Logo den Ausschlag gab.
    """
    if pfandlogo is None or pfandlogo[0] < schwellenwert:
        return wahrscheinlichkeiten, False
    p, logo_dose = pfandlogo
    anteile = [logo_dose] if logo_dose is not None else []
    if verlauf:
        dose = sum(v.get("dose", 0) for v in verlauf)
        flasche = sum(v.get(k, 0) for v in verlauf for k in FLASCHEN)
        if dose + flasche >= 1.0:  # mindestens ungefähr ein Bild, auf dem wirklich etwas zu sehen war
            anteile.append(dose / (dose + flasche))
    if not anteile:  # nichts anderes da: aktuelles Bild des Hauptmodells
        flasche = sum(wahrscheinlichkeiten.get(k, 0) for k in FLASCHEN)
        anteile.append(1.0 if wahrscheinlichkeiten.get("dose", 0) >= flasche else 0.0)
    klasse = "dose" if sum(anteile) / len(anteile) >= 0.5 else "einweg_plastik"
    rest = sum(v for k, v in wahrscheinlichkeiten.items() if k != klasse) or 1.0
    neu = {k: (1 - p) * v / rest for k, v in wahrscheinlichkeiten.items() if k != klasse}
    neu[klasse] = p
    return neu, True
