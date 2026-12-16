"""Erkennung: Kamerabild -> Wahrscheinlichkeit je Klasse.

Zwei Erkenner mit derselben Schnittstelle:
    ModellErkenner      lädt das trainierte Keras-Modell (Aufgabe von Sita und Katharina)
    SimulationsErkenner tut so, als ob, gesteuert über die Tasten 0–6. Damit lässt sich die
                        Oberfläche schon testen und vorführen, bevor das Modell fertig ist.

Wichtig für das Training (Sita, Katharina):
    - KLASSEN muss genau die Reihenfolge der Modell-Ausgabe haben. Keras sortiert die Ordner bei
      image_dataset_from_directory alphabetisch, das ist die Reihenfolge unten.
    - Das Modell bekommt ein RGB-Bild in seiner Eingabegröße mit Werten 0–255 (float32).
      Die Normalisierung (z. B. mobilenet_v2.preprocess_input) gehört ins Modell selbst.
      Wenn ihr es anders trainiert, bitte nur ModellErkenner._vorbereiten anpassen.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

KLASSEN = ["bierflasche", "dose", "einweg_plastik", "kein_pfand", "mehrweg", "nichts"]

ANZEIGENAMEN = {
    "bierflasche": "Bierflasche (Glas)",
    "dose": "Dose",
    "einweg_plastik": "Einweg-Plastikflasche",
    "kein_pfand": "Kein Pfand",
    "mehrweg": "Mehrweg-Flasche",
    "nichts": "Nichts",
}

STANDARD_MODELL = Path(__file__).resolve().parent.parent / "modell" / "pfand_modell.keras"

# Logo-Modell: schaut nur auf das Quadrat in der Bildmitte (gleich groß wie in aufnahme.py)
# Seit 12.12.: drei Klassen, damit das Logo-Modell auch sagt, ob das Logo auf einer Dose oder Flasche ist
LOGO_KLASSEN = ["kein_logo", "logo_dose", "logo_flasche"]
LOGO_KLASSEN_ALT = ["dpg_logo", "kein_logo"]  # erstes Logo-Modell (10.12.), wird weiter unterstützt
LOGO_AUSSCHNITT = 320
LOGO_MODELL = STANDARD_MODELL.with_name("logo_modell.keras")


def logo_ausschnitt(bild_bgr: np.ndarray) -> tuple[int, int, int]:
    """(x, y, Kantenlänge) des Quadrats in der Bildmitte."""
    h, w = bild_bgr.shape[:2]
    k = min(LOGO_AUSSCHNITT, h, w)
    return (w - k) // 2, (h - k) // 2, k


class Erkenner(Protocol):
    name: str

    def vorhersage(self, bild_bgr: np.ndarray) -> dict[str, float]:
        """Gibt für jede Klasse aus KLASSEN eine Wahrscheinlichkeit zurück (Summe 1)."""
        ...


class SimulationsErkenner:
    """Simuliert das Modell: Taste 1–5 = Gegenstand vor der Kamera, 0 = nichts, u = unsicher."""

    name = "Simulation (Tasten 1–5, 0 = nichts, u = unsicher)"
    TASTEN = {"1": "dose", "2": "einweg_plastik", "3": "bierflasche", "4": "mehrweg", "5": "kein_pfand",
              "0": "nichts"}

    def __init__(self) -> None:
        self.gehalten = "nichts"
        self.unsicher = False

    def taste(self, zeichen: str) -> bool:
        """Verarbeitet einen Tastendruck. Gibt True zurück, wenn er zur Simulation gehörte."""
        if zeichen in self.TASTEN:
            self.gehalten, self.unsicher = self.TASTEN[zeichen], False
            return True
        if zeichen.lower() == "u":
            self.unsicher = True
            return True
        return False

    def vorhersage(self, bild_bgr: np.ndarray) -> dict[str, float]:
        if self.unsicher:
            werte = dict.fromkeys(KLASSEN, 0.1)  # nach dem Normieren hat die gehaltene Klasse nur ca. 50 %
            werte[self.gehalten] = 0.5
        else:
            werte = dict.fromkeys(KLASSEN, 0.01)
            werte[self.gehalten] = 0.95
        summe = sum(werte.values())
        return {k: v / summe for k, v in werte.items()}


def schnelle_funktion(tf, modell, hoehe: int, breite: int):
    """Modellaufruf als kompilierter Graph, wenn möglich mit XLA (auf der CPU oft deutlich schneller).

    Der erste Aufruf baut den Graphen und dauert ein paar Sekunden, deshalb gleich hier beim Laden.
    Klappt XLA auf dem Rechner nicht, wird der normale Graph genommen.
    """
    form = tf.TensorSpec([1, hoehe, breite, 3], tf.float32)
    for xla in (True, False):
        try:
            funktion = tf.function(lambda x: modell(x, training=False), input_signature=[form], jit_compile=xla)
            funktion(tf.zeros([1, hoehe, breite, 3]))
            return funktion
        except Exception:
            if not xla:
                raise
    raise RuntimeError("unerreichbar")


class ModellErkenner:
    """Echtes Modell. Braucht TensorFlow und die Modelldatei."""

    def __init__(self, pfad: Path) -> None:
        import tensorflow as tf  # erst hier, damit die Oberfläche auch ohne TensorFlow startet

        # compile=False: im Automaten wird nicht trainiert, Optimierer und Verlustfunktion braucht es nicht
        self.modell = tf.keras.models.load_model(pfad, compile=False)
        _, self.hoehe, self.breite, _ = self.modell.input_shape
        self.name = f"Modell: {pfad.name}"
        if self.modell.output_shape[-1] != len(KLASSEN):
            raise ValueError(f"Modell hat {self.modell.output_shape[-1]} Ausgaben, erwartet {len(KLASSEN)}")
        # Als Graph kompiliert ist ein Aufruf deutlich schneller als im Eager-Modus.
        self._rechnen = schnelle_funktion(tf, self.modell, self.hoehe, self.breite)

    def _vorbereiten(self, bild_bgr: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(bild_bgr, cv2.COLOR_BGR2RGB)
        klein = cv2.resize(rgb, (self.breite, self.hoehe), interpolation=cv2.INTER_AREA)
        return klein.astype("float32")[np.newaxis]

    def vorhersage(self, bild_bgr: np.ndarray) -> dict[str, float]:
        werte = self._rechnen(self._vorbereiten(bild_bgr)).numpy()[0]
        return dict(zip(KLASSEN, map(float, werte), strict=True))


class LogoErkenner(ModellErkenner):
    """Logo-Modell: Wahrscheinlichkeit, dass im Quadrat in der Bildmitte ein Pfandlogo ist."""

    def __init__(self, pfad: Path) -> None:
        import tensorflow as tf

        self.modell = tf.keras.models.load_model(pfad, compile=False)
        _, self.hoehe, self.breite, _ = self.modell.input_shape
        self.name = f"Logo-Modell: {pfad.name}"
        ausgaben = self.modell.output_shape[-1]
        self.klassen = {3: LOGO_KLASSEN, 2: LOGO_KLASSEN_ALT}.get(ausgaben)
        if self.klassen is None:
            raise ValueError(f"Logo-Modell hat {ausgaben} Ausgaben, erwartet 2 oder 3")
        self._rechnen = schnelle_funktion(tf, self.modell, self.hoehe, self.breite)

    def pfandlogo(self, bild_bgr: np.ndarray) -> tuple[float, float | None]:
        """(Wahrscheinlichkeit Pfandlogo, Anteil „Logo auf Dose“ oder None, wenn das Modell das nicht weiß)."""
        x, y, k = logo_ausschnitt(bild_bgr)
        werte = dict(zip(self.klassen, self._rechnen(self._vorbereiten(bild_bgr[y:y + k, x:x + k])).numpy()[0]))
        if "dpg_logo" in werte:  # altes Modell ohne Dose/Flasche
            return float(werte["dpg_logo"]), None
        dose, flasche = float(werte["logo_dose"]), float(werte["logo_flasche"])
        return dose + flasche, dose / (dose + flasche or 1.0)


def lade_logo_erkenner(pfad: Path | None = None) -> tuple[LogoErkenner | None, str]:
    """Lädt das Logo-Modell, falls vorhanden. Ohne Logo-Modell läuft der Automat wie bisher."""
    pfad = pfad or LOGO_MODELL
    if not pfad.exists():
        return None, "Kein Logo-Modell, Pfand nur nach Aussehen."
    try:
        return LogoErkenner(pfad), f"Logo-Modell geladen: {pfad.name}"
    except Exception as fehler:  # ohne Logo-Modell weiterlaufen statt abstürzen
        return None, f"Logo-Modell konnte nicht geladen werden ({fehler})."


def lade_erkenner(modellpfad: Path | None = None, simulation: bool = False) -> tuple[Erkenner, str]:
    """Lädt das Modell, sonst die Simulation. Gibt (Erkenner, Hinweistext) zurück."""
    if simulation:
        return SimulationsErkenner(), "Simulation gewählt."
    pfad = modellpfad or STANDARD_MODELL
    if not pfad.exists():
        return SimulationsErkenner(), f"Kein Modell unter {pfad} gefunden, starte Simulation."
    try:
        return ModellErkenner(pfad), f"Modell geladen: {pfad.name}"
    except ImportError:
        return SimulationsErkenner(), "TensorFlow ist nicht installiert, starte Simulation."
    except Exception as fehler:  # Modell kaputt oder falsche Form: lieber simulieren als abstürzen
        return SimulationsErkenner(), f"Modell konnte nicht geladen werden ({fehler}), starte Simulation."


class ModellLader:
    """Lädt Hauptmodell und Logo-Modell in einem eigenen Thread.

    So ist das Fenster mit dem Kamerabild sofort da, und TensorFlow lädt im Hintergrund.
    Sobald `fertig` gesetzt ist, stehen `erkenner`, `logo` und `hinweis` bereit.
    """

    def __init__(self, modellpfad: Path | None = None, logopfad: Path | None = None) -> None:
        self.erkenner: Erkenner | None = None
        self.logo: LogoErkenner | None = None
        self.hinweis = ""
        self.fertig = threading.Event()
        threading.Thread(target=self._laden, args=(modellpfad, logopfad), daemon=True).start()

    def _laden(self, modellpfad: Path | None, logopfad: Path | None) -> None:
        try:
            erkenner, hinweis = lade_erkenner(modellpfad)
            logo, logo_hinweis = (None, "") if isinstance(erkenner, SimulationsErkenner) \
                else lade_logo_erkenner(logopfad)
            self.erkenner, self.logo = erkenner, logo
            self.hinweis = " ".join(t for t in (hinweis, logo_hinweis) if t)
        except Exception as fehler:  # nie ohne Erkenner hängen bleiben
            self.erkenner = SimulationsErkenner()
            self.hinweis = f"Laden fehlgeschlagen ({fehler}), starte Simulation."
        finally:
            self.fertig.set()
