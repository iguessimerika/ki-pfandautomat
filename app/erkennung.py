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


class ModellErkenner:
    """Echtes Modell. Braucht TensorFlow und die Modelldatei."""

    def __init__(self, pfad: Path) -> None:
        import tensorflow as tf  # erst hier, damit die Oberfläche auch ohne TensorFlow startet

        self.modell = tf.keras.models.load_model(pfad)
        _, self.hoehe, self.breite, _ = self.modell.input_shape
        self.name = f"Modell: {pfad.name}"
        if self.modell.output_shape[-1] != len(KLASSEN):
            raise ValueError(f"Modell hat {self.modell.output_shape[-1]} Ausgaben, erwartet {len(KLASSEN)}")
        # Als Graph kompiliert ist ein Aufruf deutlich schneller als im Eager-Modus.
        # Der erste Aufruf baut den Graphen (dauert ein paar Sekunden), deshalb gleich hier beim Laden.
        self._rechnen = tf.function(
            lambda x: self.modell(x, training=False),
            input_signature=[tf.TensorSpec([1, self.hoehe, self.breite, 3], tf.float32)],
        )
        self._rechnen(tf.zeros([1, self.hoehe, self.breite, 3]))

    def _vorbereiten(self, bild_bgr: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(bild_bgr, cv2.COLOR_BGR2RGB)
        klein = cv2.resize(rgb, (self.breite, self.hoehe), interpolation=cv2.INTER_AREA)
        return klein.astype("float32")[np.newaxis]

    def vorhersage(self, bild_bgr: np.ndarray) -> dict[str, float]:
        werte = self._rechnen(self._vorbereiten(bild_bgr)).numpy()[0]
        return dict(zip(KLASSEN, map(float, werte), strict=True))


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
