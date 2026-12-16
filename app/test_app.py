"""Tests für Ablauf, Platzhalter-Logik, Auswertung und Simulation (ohne Kamera und ohne Fenster).

    python -m unittest app.test_app -v
"""

import tempfile
import unittest
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

from app import auswertung, logik_platzhalter as logik  # noqa: E402
from app.ablauf import STABILE_BILDER, UNSICHER_PAUSE, WEG_BILDER, Ablauf, mit_logo  # noqa: E402
from app.erkennung import KLASSEN, ModellLader, SimulationsErkenner, lade_erkenner  # noqa: E402


def w(klasse, konfidenz=0.95):
    rest = (1 - konfidenz) / (len(KLASSEN) - 1)
    return {k: (konfidenz if k == klasse else rest) for k in KLASSEN}


class AblaufTest(unittest.TestCase):
    def test_bucht_erst_nach_stabilen_bildern_und_nur_einmal(self):
        a = Ablauf()
        aktionen = [a.schritt(w("dose")).aktion for _ in range(STABILE_BILDER * 3)]
        self.assertEqual(aktionen.count("buchen"), 1)
        self.assertEqual(aktionen.index("buchen"), STABILE_BILDER - 1)

    def test_nach_nichts_wieder_buchbar(self):
        a = Ablauf()
        for _ in range(STABILE_BILDER):
            a.schritt(w("dose"))
        self.assertEqual(a.schritt(w("nichts")).art, "info")
        aktionen = [a.schritt(w("dose")).aktion for _ in range(STABILE_BILDER)]
        self.assertEqual(aktionen.count("buchen"), 1)

    def test_kein_pfand_wird_abgelehnt(self):
        a = Ablauf()
        letzte = [a.schritt(w("kein_pfand")) for _ in range(STABILE_BILDER)][-1]
        self.assertEqual(letzte.aktion, "ablehnen")

    def test_unsicher_ohne_kandidat_bucht_nicht(self):
        a = Ablauf()
        self.assertEqual(a.schritt(w("dose", 0.6)).art, "unsicher")
        self.assertIsNone(a.schritt(w("dose")).aktion)

    def test_haltezeit(self):
        jetzt = [0.0]
        a = Ablauf(haltezeit=1.0, uhr=lambda: jetzt[0])
        for _ in range(STABILE_BILDER * 3):  # viele Bilder sofort hintereinander: noch zu kurz gehalten
            self.assertIsNone(a.schritt(w("dose")).aktion)
        jetzt[0] = 0.5
        self.assertIsNone(a.schritt(w("dose")).aktion)
        jetzt[0] = 1.0
        self.assertEqual(a.schritt(w("dose")).aktion, "buchen")

    def test_haltezeit_beginnt_bei_klassenwechsel_neu(self):
        jetzt = [0.0]
        a = Ablauf(haltezeit=1.0, uhr=lambda: jetzt[0])
        a.schritt(w("dose"))
        jetzt[0] = 0.8
        a.schritt(w("mehrweg"))
        jetzt[0] = 1.2
        self.assertIsNone(a.schritt(w("mehrweg")).aktion)
        jetzt[0] = 1.8
        self.assertEqual(a.schritt(w("mehrweg")).aktion, "buchen")

    def test_kurz_unsicher_wird_uebersprungen(self):
        a = Ablauf()
        for _ in range(STABILE_BILDER - 1):
            a.schritt(w("dose"))
        for _ in range(UNSICHER_PAUSE):
            anzeige = a.schritt(w("dose", 0.6))
            self.assertEqual(anzeige.art, "erkennen")
            self.assertIsNone(anzeige.aktion)
        self.assertEqual(a.schritt(w("dose")).aktion, "buchen")  # bisherige Erkennungen zählen weiter

    def test_lange_unsicher_setzt_zurueck(self):
        a = Ablauf()
        for _ in range(STABILE_BILDER - 1):
            a.schritt(w("dose"))
        for _ in range(UNSICHER_PAUSE):
            a.schritt(w("dose", 0.6))
        self.assertEqual(a.schritt(w("dose", 0.6)).art, "unsicher")
        self.assertIsNone(a.schritt(w("dose")).aktion)  # Zähler beginnt neu

    def test_wechsel_der_klasse_setzt_zaehler_zurueck(self):
        a = Ablauf()
        for _ in range(STABILE_BILDER - 1):
            a.schritt(w("dose"))
        self.assertIsNone(a.schritt(w("mehrweg")).aktion)


class WegnehmenTest(unittest.TestCase):
    def test_unsicheres_nichts_gibt_nach_einer_weile_frei(self):
        a = Ablauf()
        [a.schritt(w("dose")) for _ in range(STABILE_BILDER)]          # Dose gebucht
        for _ in range(WEG_BILDER):                                    # zu Hause: "nichts" nur unsicher
            a.schritt(w("kein_pfand", 0.74))
        aktionen = [a.schritt(w("mehrweg")).aktion for _ in range(STABILE_BILDER)]
        self.assertEqual(aktionen[-1], "buchen")

    def test_gleicher_gegenstand_wird_nicht_doppelt_gebucht(self):
        a = Ablauf()
        [a.schritt(w("dose")) for _ in range(STABILE_BILDER)]
        # Dose bleibt im Bild, kurz wackelt die Erkennung, dann wieder Dose
        folge = [w("dose")] * 3 + [w("einweg_plastik", 0.6)] * (WEG_BILDER - 1) + [w("dose")] * 10
        self.assertNotIn("buchen", [a.schritt(x).aktion for x in folge])


class LogoTest(unittest.TestCase):
    def test_sicheres_logo_macht_kein_pfand_zu_einweg(self):
        werte, logo = mit_logo(w("kein_pfand", 0.98), (0.95, 0.1))
        self.assertTrue(logo)
        self.assertEqual(max(werte, key=werte.get), "einweg_plastik")
        self.assertAlmostEqual(sum(werte.values()), 1.0)

    def test_logo_modell_sagt_flasche_auch_wenn_hauptmodell_dose_meint(self):
        werte, _ = mit_logo(w("dose", 0.9), (0.95, 0.1))
        self.assertEqual(max(werte, key=werte.get), "einweg_plastik")

    def test_unsicheres_logo_modell_plus_verlauf_erkennt_dose(self):
        # Logo-Modell schwankt (55 % Flasche), vorher hat das Hauptmodell klar eine Dose gesehen
        verlauf = [w("dose", 0.9)] * 4
        werte, _ = mit_logo(w("dose", 0.9), (0.95, 0.45), verlauf)
        self.assertEqual(max(werte, key=werte.get), "dose")

    def test_verlauf_flasche_schlaegt_nahaufnahme_dose(self):
        werte, _ = mit_logo(w("dose", 0.9), (0.95, None), [w("einweg_plastik", 0.8)] * 5)
        self.assertEqual(max(werte, key=werte.get), "einweg_plastik")

    def test_altes_logo_modell_flasche_aus_hauptmodell(self):
        werte, _ = mit_logo(w("mehrweg", 0.7), (0.95, None))
        self.assertEqual(max(werte, key=werte.get), "einweg_plastik")
        werte, _ = mit_logo(w("dose", 0.7), (0.95, None))
        self.assertEqual(max(werte, key=werte.get), "dose")

    def test_unsicheres_oder_fehlendes_logo_aendert_nichts(self):
        for p in ((0.5, 0.9), None):
            werte, logo = mit_logo(w("mehrweg"), p)
            self.assertFalse(logo)
            self.assertEqual(werte, w("mehrweg"))


class LogikTest(unittest.TestCase):
    def test_buchen_stornieren_summe(self):
        s = logik.Sitzung()
        s.buchen("dose"); s.buchen("bierflasche"); s.buchen("mehrweg")
        self.assertAlmostEqual(s.summe, 0.48)
        self.assertEqual(s.stornieren().klasse, "mehrweg")
        self.assertAlmostEqual(s.summe, 0.33)
        self.assertEqual(s.anzahl_je_klasse(), {"dose": 1, "bierflasche": 1})
        with self.assertRaises(ValueError):
            s.buchen("kein_pfand")

    def test_bon(self):
        s = logik.Sitzung(); s.buchen("einweg_plastik"); s.buchen("einweg_plastik")
        with tempfile.TemporaryDirectory() as d:
            text = logik.bon_erstellen(s, Path(d)).read_text(encoding="utf-8")
        self.assertIn("0,50 €", text)


class AuswertungTest(unittest.TestCase):
    def test_diagramm_speichern(self):
        fig = auswertung.diagramm({"dose": 3, "mehrweg": 1}, logik.PFANDTABELLE)
        with tempfile.TemporaryDirectory() as d:
            pfad = auswertung.speichern(fig, Path(d) / "a.png")
            self.assertGreater(pfad.stat().st_size, 1000)


class BonBildTest(unittest.TestCase):  # KI-Katha, 15.12.2026
    def test_bon_als_png_und_jpg(self):
        from PIL import Image

        from app import bon_bild

        s = logik.Sitzung(); s.buchen("dose"); s.buchen("dose"); s.buchen("mehrweg")
        bild = bon_bild.bon_bild(s.anzahl_je_klasse(), logik.PFANDTABELLE, s.summe)
        mit_einer_zeile = bon_bild.bon_bild({"dose": 1}, logik.PFANDTABELLE, 0.25)
        self.assertGreater(bild.height, mit_einer_zeile.height)  # eine Zeile je Pfandgruppe
        with tempfile.TemporaryDirectory() as d:
            for name, format_ in (("bon.png", "PNG"), ("unterordner/bon.jpg", "JPEG")):
                pfad = bon_bild.speichern(bild, Path(d) / name)
                with Image.open(pfad) as gelesen:
                    self.assertEqual(gelesen.format, format_)
                    self.assertEqual(gelesen.size, bild.size)


class SimulationTest(unittest.TestCase):
    def test_tasten(self):
        sim = SimulationsErkenner()
        self.assertEqual(max(sim.vorhersage(None).items(), key=lambda x: x[1])[0], "nichts")
        sim.taste("3")
        werte = sim.vorhersage(None)
        self.assertEqual(max(werte, key=werte.get), "bierflasche")
        self.assertAlmostEqual(sum(werte.values()), 1)
        sim.taste("u")
        self.assertLess(max(sim.vorhersage(None).values()), 0.8)

    def test_ohne_modell_simulation(self):
        erkenner, hinweis = lade_erkenner(Path("gibt/es/nicht.keras"))
        self.assertIsInstance(erkenner, SimulationsErkenner)
        self.assertIn("Simulation", hinweis)

    def test_lader_im_hintergrund(self):
        lader = ModellLader(Path("gibt/es/nicht.keras"))
        self.assertTrue(lader.fertig.wait(5))
        self.assertIsInstance(lader.erkenner, SimulationsErkenner)
        self.assertIsNone(lader.logo)
        self.assertIn("Simulation", lader.hinweis)


if __name__ == "__main__":
    unittest.main()
