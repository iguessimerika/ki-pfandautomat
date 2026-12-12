"""Ablauf des Pfandautomaten (Lastenheft Abschnitt 4 und 7, Schritte 5, 7 und 8).

Bekommt pro Kamerabild die Wahrscheinlichkeiten und entscheidet:
    - Nichts                       -> warten, keine Buchung
    - unsicher (unter 80 %)        -> keine Buchung, Hinweis „anders halten“
    - Pfandgruppe, mehrere Bilder lang stabil  -> buchen
    - Kein Pfand, mehrere Bilder lang stabil   -> ablehnen
    - danach erst wieder buchen, wenn der Gegenstand weg ist (Schutz vor Doppelzählung): entweder sicher
      „Nichts“ erkannt oder mehrere Erkennungen hintereinander etwas anderes als der gebuchte Gegenstand.
      Das Zweite ist nötig, weil „Nichts“ an fremden Plätzen (z. B. zu Hause) oft nicht sicher erkannt wird.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.erkennung import ANZEIGENAMEN

SCHWELLENWERT = 0.80     # Lastenheft: unsicher unter 80 %
STABILE_BILDER = 3       # so viele Erkennungen hintereinander dieselbe Klasse, bevor gebucht wird
WEG_BILDER = 4           # so oft hintereinander etwas anderes erkannt -> Gegenstand gilt als weggenommen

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
                 weg_bilder: int = WEG_BILDER) -> None:
        self.schwellenwert = schwellenwert
        self.stabile_bilder = stabile_bilder
        self.weg_bilder = weg_bilder
        self.zuruecksetzen()

    def zuruecksetzen(self) -> None:
        self.zustand = WARTEN
        self.kandidat: str | None = None
        self.zaehler = 0
        self.weg_zaehler = 0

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
            self.zustand, self.kandidat, self.zaehler = WARTEN, None, 0
            return Anzeige("Unsicher – bitte Gegenstand anders halten", "unsicher", klasse, konfidenz)

        if klasse == self.kandidat:
            self.zaehler += 1
        else:
            self.kandidat, self.zaehler = klasse, 1
        self.zustand = ERKENNEN

        if self.zaehler < self.stabile_bilder:
            fortschritt = f"{self.zaehler}/{self.stabile_bilder}"
            return Anzeige(f"Erkenne {ANZEIGENAMEN[klasse]} … ({fortschritt})", "erkennen", klasse, konfidenz)

        self.zustand = ENTFERNEN
        if klasse == "kein_pfand":
            return Anzeige("Kein Pfand – bitte Gegenstand zurücknehmen",
                           "abgelehnt", klasse, konfidenz, aktion="ablehnen")
        return Anzeige(f"{ANZEIGENAMEN[klasse]} angenommen", "gebucht", klasse, konfidenz, aktion="buchen")


LOGO_SCHWELLE = 0.90  # strenger als 80 %: ein falsch gesehenes Logo zahlt 0,25 € zu viel aus


def mit_logo(wahrscheinlichkeiten: dict[str, float], pfandlogo: tuple[float, str | None] | None,
             schwellenwert: float = LOGO_SCHWELLE) -> tuple[dict[str, float], bool]:
    """Pfand ist Pfand: Ist das Pfandlogo sicher erkannt, zählt es als Einweg-Pfand (0,25 €).

    Ob es als Dose oder Einweg-Plastikflasche gebucht wird (beides 0,25 €), sagt das Logo-Modell selbst
    (Logo auf Dose / auf Flasche). Nur beim alten Logo-Modell ohne diese Angabe entscheidet das Hauptmodell.
    Gibt die (eventuell geänderten) Wahrscheinlichkeiten zurück und ob das Logo den Ausschlag gab.
    """
    if pfandlogo is None or pfandlogo[0] < schwellenwert:
        return wahrscheinlichkeiten, False
    p, klasse = pfandlogo
    if klasse is None:  # Dose oder Flasche? Flaschen-Klassen zusammen gegen Dose
        flasche = sum(wahrscheinlichkeiten.get(k, 0) for k in ("einweg_plastik", "mehrweg", "bierflasche"))
        klasse = "dose" if wahrscheinlichkeiten.get("dose", 0) >= flasche else "einweg_plastik"
    rest = sum(v for k, v in wahrscheinlichkeiten.items() if k != klasse) or 1.0
    neu = {k: (1 - p) * v / rest for k, v in wahrscheinlichkeiten.items() if k != klasse}
    neu[klasse] = p
    return neu, True
