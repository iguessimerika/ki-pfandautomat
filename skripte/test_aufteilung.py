"""
Tests für aufteilung.py mit erfundenen Protokollen und leeren Dummy-Bildern (keine echten Fotos nötig).

    python -m unittest skripte/test_aufteilung.py -v
"""

from __future__ import annotations

import csv
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import aufteilung as a
from aufnahme import PROTOKOLL_SPALTEN

SKRIPT = Path(__file__).resolve().parent / "aufteilung.py"


def bild(basis: Path, klasse: str, serie: str, objekt: str, person: str, datum: str, nr: int) -> dict:
    """Legt eine leere Bilddatei an und gibt die passende Protokollzeile zurück."""
    name = f"{klasse}_{serie}_{objekt}_{person}_{nr:04d}.jpg"
    ordner = basis / "originale" / klasse
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / name).write_bytes(b"\xff\xd8\xff\xd9")
    return {"dateiname": name, "klasse": klasse, "serie": serie, "objekt": objekt, "hintergrund": "Platz1",
            "licht": "-", "perspektive": "-", "abstand": "-", "ausrichtung": "R1", "haltung": "G1",
            "person": person, "datum": datum, "split": "test" if serie == "T" else "offen"}


def beispiel_datenordner(basis: Path) -> None:
    """Ähnlich wie der echte Stand: mehrere Personen, Tage, alte Serien, Testsitzung, Vortest."""
    rng = random.Random(1)
    protokolle: dict[str, list[dict]] = {"ER": [], "MH": [], "KL": [], "SS": []}
    nr = 0

    def neu(*args) -> None:
        nonlocal nr
        nr += 1
        protokolle[args[3]].append(bild(basis, *args, nr))

    # Erika: mehrweg, 20 alte S1-Bilder (alle O01) + einfacher Modus an zwei Tagen
    for _ in range(20):
        neu("mehrweg", "S1", "O01", "ER", "2026-11-19")
    for datum in ("2026-11-27", "2026-11-28"):
        for f in range(1, 9):
            for _ in range(rng.randint(3, 9)):
                neu("mehrweg", "E", f"F{f:02d}", "ER", datum)
    # Manuel: einweg_plastik S7 am 19.11., S7 + S8 am 25.11. (S8 nur Training), einfacher Modus
    for o in range(1, 7):
        for _ in range(2):
            neu("einweg_plastik", "S7", f"O{o:02d}", "MH", "2026-11-19")
    for o in range(1, 9):
        for _ in range(2):
            neu("einweg_plastik", "S8", f"O{o:02d}", "MH", "2026-11-25")
    for f in range(1, 15):
        for _ in range(rng.randint(4, 8)):
            neu("einweg_plastik", "E", f"F{f:02d}", "MH", "2026-11-26")
    # Katharina: dose, wenige Bilder
    for f in range(1, 4):
        for _ in range(3):
            neu("dose", "E", f"F{f:02d}", "KL", "2026-11-28")
    # Sita: Testsitzung
    for klasse in ("mehrweg", "einweg_plastik"):
        for f in range(1, 9):
            for _ in range(3):
                neu(klasse, "T", f"F{f:02d}", "SS", "2026-12-01")

    for person, zeilen in protokolle.items():
        with (basis / f"aufnahmeprotokoll_{person}.csv").open("w", newline="", encoding="utf-8") as datei:
            schreiber = csv.DictWriter(datei, fieldnames=PROTOKOLL_SPALTEN)
            schreiber.writeheader()
            schreiber.writerows(zeilen)


def starten(aufruf: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(aufruf, capture_output=True, text=True, encoding="utf-8", check=False)


class TestAufteilung(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.basis = Path(self.tmp.name) / "ki-pfandautomat-bilder (Nürnberg)"
        self.basis.mkdir()
        beispiel_datenordner(self.basis)
        self.zeilen, self.warnungen = a.protokolle_lesen(self.basis, a.KLASSEN_HAUPT)
        self.ergebnis, _ = a.aufteilen(self.zeilen, a.KLASSEN_HAUPT, seed=42)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_mehrweg_nach_flasche_gruppiert(self) -> None:
        zeilen = [{"klasse": "mehrweg", "serie": "E", "objekt": "F01", "person": p, "datum": d}
                  for p, d in (("KL", "2026-12-09"), ("MH", "2026-12-09"), ("MH", "2026-12-10"))]
        zeilen.append({"klasse": "dose", "serie": "E", "objekt": "F01", "person": "KL", "datum": "2026-12-09"})
        zeilen.append({"klasse": "dose", "serie": "E", "objekt": "F01", "person": "KL", "datum": "2026-12-02"})
        gruppen = {g.schluessel: len(g) for g in a.gruppen_bilden(zeilen)}
        self.assertEqual(gruppen["mehrweg_F01"], 3)
        self.assertEqual(len([k for k in gruppen if k.endswith("KL_F01")]), 2)
        test = {"klasse": "mehrweg", "serie": "T", "objekt": "F01", "person": "SS", "datum": "2026-12-11"}
        self.assertNotEqual(a.gruppen_schluessel(test), "mehrweg_F01")

    def test_gruppen_nie_geteilt(self) -> None:
        splits_je_gruppe: dict[tuple, set] = {}
        for z in self.ergebnis:
            splits_je_gruppe.setdefault((z["klasse"], z["gruppe"]), set()).add(z["split"])
        self.assertTrue(all(len(s) == 1 for s in splits_je_gruppe.values()))

    def test_val_anteil_ungefaehr_richtig(self) -> None:
        for klasse in ("mehrweg", "einweg_plastik"):
            eigene = [z for z in self.ergebnis if z["klasse"] == klasse and z["split"] != "test"]
            val = sum(z["split"] == "val" for z in eigene)
            ziel = round(len(eigene) * a.VAL_ANTEIL)
            self.assertLessEqual(abs(val - ziel), 4, f"{klasse}: val {val}, Ziel {ziel}")

    def test_val_aus_mehreren_gegenstaenden(self) -> None:
        val = {z["gruppe"] for z in self.ergebnis if z["klasse"] == "mehrweg" and z["split"] == "val"}
        self.assertGreaterEqual(len(val), 3)

    def test_grosse_gruppe_nicht_bevorzugt(self) -> None:
        val = [z for z in self.ergebnis if z["klasse"] == "mehrweg" and z["split"] == "val"]
        self.assertFalse(any(z["serie"] == "S1" for z in val))

    def test_manuel_s8_nur_training(self) -> None:
        s8 = [z for z in self.ergebnis if z["serie"] == "S8"]
        self.assertEqual(len(s8), 16)
        self.assertTrue(all(z["split"] == "train" for z in s8))

    def test_testsitzung_ist_test(self) -> None:
        for z in self.ergebnis:
            self.assertEqual(z["split"] == "test", z["serie"] == "T")

    def test_vortest_wird_weggelassen(self) -> None:
        zeilen = self.zeilen + [{**self.zeilen[0], "dateiname": "x.jpg", "serie": "V"}]
        ergebnis, _ = a.aufteilen(zeilen, a.KLASSEN_HAUPT, seed=42)
        self.assertNotIn("x.jpg", {z["dateiname"] for z in ergebnis})

    def test_wiederholbar(self) -> None:
        nochmal, _ = a.aufteilen(self.zeilen, a.KLASSEN_HAUPT, seed=42)
        self.assertEqual({(z["dateiname"], z["split"]) for z in self.ergebnis},
                         {(z["dateiname"], z["split"]) for z in nochmal})

    def test_wenige_gegenstaende(self) -> None:
        dose = [z for z in self.ergebnis if z["klasse"] == "dose"]
        self.assertEqual(len(dose), 9)
        self.assertTrue(any(z["split"] == "train" for z in dose))

    def test_fehlende_datei_und_bild_ohne_protokoll(self) -> None:
        erste = min((self.basis / "originale" / "mehrweg").glob("*.jpg"))
        erste.unlink()
        (self.basis / "originale" / "mehrweg" / "mehrweg_E_F99_ER_9999.jpg").write_bytes(b"")
        zeilen, warnungen = a.protokolle_lesen(self.basis, a.KLASSEN_HAUPT)
        self.assertEqual(len(zeilen), len(self.zeilen) - 1)
        self.assertTrue(any("fehlt" in w for w in warnungen))
        self.assertTrue(any("ohne Protokollzeile" in w for w in warnungen))

    def test_konfliktkopie_wird_ignoriert(self) -> None:
        kopie = self.basis / "aufnahmeprotokoll_ER-Laptop.csv"
        kopie.write_text((self.basis / "aufnahmeprotokoll_ER.csv").read_text(encoding="utf-8"), encoding="utf-8")
        zeilen, warnungen = a.protokolle_lesen(self.basis, a.KLASSEN_HAUPT)
        self.assertEqual(len(zeilen), len(self.zeilen))
        self.assertFalse(any("doppelt" in w for w in warnungen))

    def test_kopieren_ueber_kommandozeile(self) -> None:
        aufruf = [sys.executable, str(SKRIPT), "--datenordner", str(self.basis)]
        trocken = starten(aufruf + ["--trocken"])
        self.assertEqual(trocken.returncode, 0, trocken.stderr)
        self.assertFalse((self.basis / "split").exists())

        lauf = starten(aufruf)
        self.assertEqual(lauf.returncode, 0, lauf.stderr)
        kopiert = list((self.basis / "split").rglob("*.jpg"))
        self.assertEqual(len(kopiert), len(self.ergebnis))
        with (self.basis / "split" / "aufteilung.csv").open(encoding="utf-8") as f:
            self.assertEqual(len(list(csv.DictReader(f))), len(self.ergebnis))
        originale = len(list((self.basis / "originale").rglob("*.jpg")))
        self.assertEqual(originale, len(self.zeilen))  # Originale unverändert

        ohne_neu = starten(aufruf)
        self.assertNotEqual(ohne_neu.returncode, 0)
        mit_neu = starten(aufruf + ["--neu"])
        self.assertEqual(mit_neu.returncode, 0, mit_neu.stderr)
        self.assertEqual(len(list((self.basis / "split").rglob("*.jpg"))), len(self.ergebnis))


if __name__ == "__main__":
    unittest.main()
