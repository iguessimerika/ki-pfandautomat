"""
Tests für die Teile von training.py, die ohne TensorFlow laufen.

    python -m unittest skripte/test_training.py -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import modell_auswertung
import training as t


def ordner_anlegen(basis: Path, anzahl: dict[str, int]) -> None:
    for klasse, n in anzahl.items():
        (basis / klasse).mkdir(parents=True, exist_ok=True)
        for i in range(n):
            (basis / klasse / f"{klasse}_{i}.jpg").write_bytes(b"")


class TestTraining(unittest.TestCase):
    def test_klassenreihenfolge_wie_keras(self) -> None:
        self.assertEqual(t.KLASSEN, sorted(t.KLASSEN))

    def test_klassengewichte(self) -> None:
        anzahl = dict.fromkeys(t.KLASSEN, 100) | {"mehrweg": 50}
        gewichte = t.klassengewichte(anzahl)
        i = t.KLASSEN.index("mehrweg")
        self.assertAlmostEqual(gewichte[i], 2 * gewichte[0], places=3)
        self.assertGreater(gewichte[i], 1)

    def test_pruefen_meldet_fehlende_und_fremde_ordner(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            split = Path(tmp)
            ordner_anlegen(split / "train", dict.fromkeys(t.KLASSEN, 2) | {"flaschen": 1})
            ordner_anlegen(split / "val", dict.fromkeys(t.KLASSEN, 1) | {"dose": 0})
            fehler = "\n".join(t.pruefen(split))
            self.assertIn("unbekannte Ordner flaschen", fehler)
            self.assertIn("val: keine Bilder für dose", fehler)
            self.assertEqual(t.bilder_zaehlen(split / "train")["nichts"], 2)

    def test_verlauf_fuer_auswertung_lesbar(self) -> None:
        kopf = {"accuracy": [0.5, 0.7], "loss": [1.2, 0.8], "val_accuracy": [0.4, 0.6], "val_loss": [1.4, 1.0]}
        fein = {"accuracy": [0.9], "loss": [0.3], "val_accuracy": [0.8], "val_loss": [0.6]}
        verlauf = t.verlauf_zusammenfuehren(kopf, fein)
        self.assertEqual(verlauf["val_accuracy"], [0.4, 0.6, 0.8])
        with tempfile.TemporaryDirectory() as tmp:
            pfad = Path(tmp) / "verlauf.csv"
            t.verlauf_speichern(verlauf, pfad)
            gelesen = modell_auswertung.verlauf_lesen(pfad)
            self.assertEqual(gelesen["loss"], [1.2, 0.8, 0.3])
            self.assertIsNotNone(modell_auswertung.grafik_lernkurve(gelesen, probe=False))

    def test_ohne_version_wird_abgebrochen(self) -> None:
        with self.assertRaises(SystemExit):
            t.main(["--datenordner", "x"])


if __name__ == "__main__":
    unittest.main()
