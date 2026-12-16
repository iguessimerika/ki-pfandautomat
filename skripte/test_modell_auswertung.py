"""
Tests für modell_auswertung.py ohne Modell und ohne echte Fotos.

    python -m unittest skripte/test_modell_auswertung.py -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

sys.path.insert(0, str(Path(__file__).resolve().parent))

import modell_auswertung as m


def e(wahr: str, erkannt: str, konfidenz: float = 0.95) -> m.Ergebnis:
    return m.Ergebnis(None, wahr, erkannt, konfidenz)


class TestKennzahlen(unittest.TestCase):
    def setUp(self) -> None:
        self.ergebnisse = [
            e("dose", "dose"), e("dose", "dose"), e("dose", "kein_pfand", 0.85),
            e("mehrweg", "einweg_plastik", 0.6), e("mehrweg", "mehrweg"),
            e("nichts", "nichts", 0.7),
        ]

    def test_konfusionsmatrix(self) -> None:
        matrix = m.konfusionsmatrix(self.ergebnisse)
        i = m.REIHENFOLGE.index
        self.assertEqual(matrix.sum(), 6)
        self.assertEqual(matrix[i("dose"), i("dose")], 2)
        self.assertEqual(matrix[i("dose"), i("kein_pfand")], 1)
        self.assertEqual(matrix[i("mehrweg"), i("einweg_plastik")], 1)

    def test_kennzahlen(self) -> None:
        w = m.kennzahlen(self.ergebnisse, schwelle=0.8)
        self.assertEqual(w["richtig"], 4)
        self.assertAlmostEqual(w["genauigkeit"], 4 / 6)
        self.assertAlmostEqual(w["je_klasse"]["dose"]["genauigkeit"], 2 / 3)
        self.assertEqual(w["je_klasse"]["einweg_plastik"]["praezision"], 0)   # einmal erkannt, war Mehrweg
        self.assertIsNone(w["je_klasse"]["bierflasche"]["genauigkeit"])        # keine Testbilder
        self.assertEqual(w["unsicher"], 2)                                      # 0,6 und 0,7
        self.assertEqual(len(w["sicher_falsch"]), 1)                            # Dose als Kein Pfand mit 85 %
        self.assertEqual(w["verwechslungen"][0][0], 1)
        # Dose: Recall 2/3, Precision 2/2 -> F1 = 0,8
        self.assertAlmostEqual(w["je_klasse"]["dose"]["f1"], 0.8)
        self.assertIsNone(w["je_klasse"]["bierflasche"]["f1"])
        self.assertIn("makro", w["durchschnitt"]["f1"])

    def test_f1_gegen_beispiel_mit_bekannter_matrix(self) -> None:
        # Konfusionsmatrix von V6 (Validierung) nachgebaut: Dose 24/26, Precision 100 % -> F1 96,0 %
        paare = ([("dose", "dose")] * 24 + [("dose", "mehrweg"), ("dose", "kein_pfand")]
                 + [("einweg_plastik", "einweg_plastik")] * 22 + [("einweg_plastik", "mehrweg")] * 2
                 + [("bierflasche", "bierflasche")] * 36
                 + [("mehrweg", "mehrweg")] * 34 + [("mehrweg", "kein_pfand"), ("mehrweg", "einweg_plastik")]
                 + [("kein_pfand", "kein_pfand")] * 30 + [("kein_pfand", "mehrweg")] * 2
                 + [("kein_pfand", "einweg_plastik")] + [("nichts", "nichts")] * 25)
        w = m.kennzahlen([e(a, b) for a, b in paare])
        self.assertAlmostEqual(w["genauigkeit"], 171 / 180)
        self.assertAlmostEqual(w["je_klasse"]["dose"]["f1"], 2 * 1 * (24 / 26) / (1 + 24 / 26))
        self.assertAlmostEqual(w["je_klasse"]["mehrweg"]["praezision"], 34 / 39)

    def test_betrag(self) -> None:
        ergebnisse = [e("dose", "einweg_plastik"),          # gleicher Betrag: zählt als richtig
                      e("kein_pfand", "dose", 0.9),          # sicher, 0,25 € zu viel
                      e("mehrweg", "bierflasche", 0.9),      # sicher, 0,07 € zu wenig
                      e("dose", "nichts", 0.5),              # unsicher: zählt nicht als Auszahlung
                      e("nichts", "nichts")]
        w = m.kennzahlen(ergebnisse, schwelle=0.8)
        self.assertAlmostEqual(w["betrag_richtig"], 2 / 5)
        self.assertEqual(len(w["zu_viel"]), 1)
        self.assertAlmostEqual(w["zu_viel_euro"], 0.25)
        self.assertEqual(len(w["zu_wenig"]), 1)
        self.assertAlmostEqual(w["zu_wenig_euro"], 0.07)
        self.assertIn("Betrag richtig", m.ergebnis_text(w, "Test", probe=False))

    def test_ergebnis_text(self) -> None:
        text = m.ergebnis_text(m.kennzahlen(self.ergebnisse), "Test", probe=False)
        self.assertIn("66,7 %", text)
        self.assertIn("nicht erreicht", text)
        self.assertIn("| Bierflasche (Glas) | 0 | 0 | – | – |", text)


class TestDateien(unittest.TestCase):
    def test_verlauf_csv_und_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_pfad = Path(tmp) / "verlauf.csv"
            csv_pfad.write_text("epoch,accuracy,loss,val_accuracy,val_loss\n0,0.5,1.2,0.4,1.4\n1,0.8,0.6,0.7,0.9\n")
            verlauf = m.verlauf_lesen(csv_pfad)
            self.assertEqual(verlauf["val_accuracy"], [0.4, 0.7])
            self.assertNotIn("epoch", verlauf)

            json_pfad = Path(tmp) / "verlauf.json"
            json_pfad.write_text(json.dumps({"accuracy": [0.5, 0.9], "loss": [1, 0.3]}))
            self.assertEqual(m.verlauf_lesen(json_pfad)["loss"], [1.0, 0.3])

    def test_testbilder_ordner(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for klasse, anzahl in (("dose", 2), ("nichts", 1), ("fremd", 1)):
                (Path(tmp) / klasse).mkdir()
                for nr in range(anzahl):
                    (Path(tmp) / klasse / f"{klasse}_{nr}.jpg").write_bytes(b"")
            (Path(tmp) / "dose" / "notiz.txt").write_text("x")
            bilder = m.testbilder(Path(tmp))
            self.assertEqual(sorted(k for _, k in bilder), ["dose", "dose", "nichts"])

    def test_probe_erzeugt_alle_dateien(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            m.main(["--probe", "--ausgabe", tmp])
            namen = {p.name for p in Path(tmp).iterdir()}
            self.assertEqual(namen, {"konfusionsmatrix.png", "genauigkeit_je_klasse.png", "konfidenz.png",
                                     "lernkurve.png", "ergebnis.md", "versuche.png", "versuche.md",
                                     "kennzahlen.csv", "konfusionsmatrix.csv"})
            self.assertIn("PROBE", (Path(tmp) / "ergebnis.md").read_text(encoding="utf-8"))



class TestVersuche(unittest.TestCase):
    def werte(self, genauigkeit: float) -> dict:
        richtig = round(genauigkeit * 10)
        return m.kennzahlen([e("dose", "dose")] * richtig + [e("dose", "nichts", 0.5)] * (10 - richtig))

    def test_speichern_und_ersetzen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pfad = Path(tmp) / "versuche.csv"
            m.versuch_speichern(pfad, m.versuch_zeile("V1", "SS", "Basis", "Start", "val", self.werte(0.7), None, "a"))
            m.versuch_speichern(pfad, m.versuch_zeile("V2", "KL", "Augmentation", "Hintergrund", "val",
                                                      self.werte(0.8), {"val_accuracy": [0.5, 0.78]}, "b"))
            zeilen = m.versuch_speichern(pfad, m.versuch_zeile("V1", "SS", "Basis neu", "Start", "val",
                                                               self.werte(0.6), None, "a"))
            self.assertEqual([z["versuch"] for z in zeilen], ["V1", "V2"])
            self.assertEqual(m.versuche_lesen(pfad)[0]["aenderung"], "Basis neu")
            self.assertEqual(m.versuche_lesen(pfad)[1]["val_accuracy_training"], "0.7800")

    def test_text_mit_veraenderung(self) -> None:
        zeilen = [m.versuch_zeile("V1", "", "Basis", "", "val", self.werte(0.7), None, ""),
                  m.versuch_zeile("V2", "", "Augmentation", "", "val", self.werte(0.9), None, "")]
        text = m.versuche_text(zeilen, probe=False)
        self.assertIn("| 90,0 % | +20,0 Pkt. |", text)
        self.assertIsNotNone(m.grafik_versuche(zeilen, probe=False))

    def test_versuch_braucht_aenderung(self) -> None:
        with self.assertRaises(SystemExit):
            m.main(["--probe", "--versuch", "V1"])


if __name__ == "__main__":
    unittest.main()
