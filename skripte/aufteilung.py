"""
aufteilung.py – Teilt die Originalbilder in train / val / test auf (siehe ENTSCHEIDUNGEN.md).

Liest alle Personen-Protokolle (aufnahmeprotokoll_ER.csv, _KL, _MH, _SS) im Datenordner und kopiert
die Bilder nach <Datenordner>/split/train|val|test/<klasse>/. Die Originale bleiben unverändert,
die Protokolle werden nicht verändert.

Regeln:
    - Testsitzung (Serie T, beim Logo-Modell LT) -> test
    - Logo-Vortest (Serie V) -> wird nicht verwendet
    - alle anderen Bilder (einfacher Modus E und alte Serien S1–S8) -> train oder val
    - Ein Gegenstand ist eine Gruppe aus Datum + Person + Nummer (z. B. 2026-11-27 + ER + F03).
      Ausnahme mehrweg und bierflasche (ENTSCHEIDUNGEN.md, 09.12.): Dort haben mehrere Personen dieselben
      Flaschen mit fester Nummer fotografiert, deshalb ist die Gruppe nur Klasse + Nummer (eine Flasche).
      In die Validierung kommen immer ganze Gruppen, nie einzelne Bilder. Sonst lägen fast gleiche
      Bilder derselben Flasche in train und val, und die Validierung wäre zu gut.
    - Pro Klasse werden Gruppen gezogen, bis ca. 24 von 136 Bildern in val liegen
      (70 / 15 / 15 = 112 / 24 / 24 von 160). Hat eine Klasse mehr oder weniger Bilder, gilt derselbe Anteil.
    - Bilder, die nur ins Training dürfen (NUR_TRAINING), nehmen ihre ganze Gruppe mit ins Training.
    - Die Auswahl ist zufällig, aber wiederholbar: Gleicher --seed und gleiche Bilder = gleiche Aufteilung.

Aufruf (Pfad wie bei aufnahme.py, Anführungszeichen wegen der Leerzeichen):
    python skripte/aufteilung.py --datenordner "<Cloud-Ordner>" --trocken     nur anzeigen, nichts kopieren
    python skripte/aufteilung.py --datenordner "<Cloud-Ordner>"               aufteilen und kopieren
    python skripte/aufteilung.py --datenordner "<Cloud-Ordner>" --neu         alte Aufteilung ersetzen
    python skripte/aufteilung.py --datenordner "<Cloud-Ordner>" --logo       Logo-Modell (Ordner logo/)

Ergebnis:
    <Datenordner>/split/train/<klasse>/…, val/…, test/…
    <Datenordner>/split/aufteilung.csv   welche Datei in welchem Teil liegt (für Doku und Augmentation)
"""

from __future__ import annotations

import argparse
import csv
import random
import shutil
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

# Klassen, Personen und Ordner kommen aus aufnahme.py, damit beide Skripte dasselbe verwenden
from aufnahme import KLASSEN_HAUPT, KLASSEN_LOGO, PERSONEN, alle_protokolle, basis_fuer

# --------------------------------------------------------------------------
# Festlegungen aus ENTSCHEIDUNGEN.md
# --------------------------------------------------------------------------

ZIEL_TRAIN, ZIEL_VAL, ZIEL_TEST = 112, 24, 24
VAL_ANTEIL = ZIEL_VAL / (ZIEL_TRAIN + ZIEL_VAL)   # Anteil von train + val, ca. 17,6 % (= 15 % von 160)

SERIEN_TEST = {"T", "LT"}
SERIEN_WEGLASSEN = {"V"}

# Bilder, die nie in die Validierung dürfen (Datum, Person, Klasse, Serie).
# Manuels einweg_plastik S8 vom 25.11.: Die Nummern passen nicht sicher zu den Flaschen.
# Klassen, bei denen nach Flasche gruppiert wird (Klasse + Nummer, ohne Datum und Person)
NACH_FLASCHE = {"mehrweg", "bierflasche"}

NUR_TRAINING = [
    {"datum": "2026-11-25", "person": "MH", "klasse": "einweg_plastik", "serie": "S8"},
]

SPLITS = ("train", "val", "test")
CSV_SPALTEN = ["dateiname", "klasse", "split", "gruppe", "serie", "person", "datum", "objekt"]


@dataclass
class Gruppe:
    """Alle Bilder eines Gegenstands: gleiche Klasse, gleiches Datum, gleiche Person, gleiche Nummer."""
    schluessel: str
    person: str
    zeilen: list[dict] = field(default_factory=list)
    nur_training: bool = False

    def __len__(self) -> int:
        return len(self.zeilen)


# --------------------------------------------------------------------------
# Protokolle einlesen und prüfen
# --------------------------------------------------------------------------

def protokolle_lesen(basis: Path, klassen: list[str]) -> tuple[list[dict], list[str]]:
    """Liest alle Personen-Protokolle. Gibt (Zeilen mit vorhandenem Bild, Warnungen) zurück."""
    zeilen, warnungen, gesehen = [], [], set()
    if (basis / "aufnahmeprotokoll.csv").exists():
        warnungen.append("Altes aufnahmeprotokoll.csv ohne Kürzel gefunden. Es wird nicht verwendet. "
                         "Bitte in aufnahmeprotokoll_<Kürzel>.csv umbenennen.")
    for protokoll in alle_protokolle(basis):
        with protokoll.open(newline="", encoding="utf-8") as f:
            for z in csv.DictReader(f):
                if z["klasse"] not in klassen:
                    continue
                if z["dateiname"] in gesehen:
                    warnungen.append(f"{z['dateiname']} steht doppelt in den Protokollen, nur einmal verwendet.")
                    continue
                gesehen.add(z["dateiname"])
                if not (basis / "originale" / z["klasse"] / z["dateiname"]).exists():
                    warnungen.append(f"{z['dateiname']} steht in {protokoll.name}, die Datei fehlt aber.")
                    continue
                zeilen.append(z)
    for klasse in klassen:
        ordner = basis / "originale" / klasse
        if ordner.exists():
            ohne = [p.name for p in ordner.glob("*.jpg") if p.name not in gesehen]
            if ohne:
                warnungen.append(f"{klasse}: {len(ohne)} Bild(er) ohne Protokollzeile, nicht verwendet "
                                 f"(z. B. {ohne[0]}).")
    return zeilen, warnungen


def ist_nur_training(zeile: dict) -> bool:
    return any(all(zeile.get(k) == v for k, v in regel.items()) for regel in NUR_TRAINING)


def gruppen_schluessel(z: dict) -> str:
    if z["klasse"] in NACH_FLASCHE:
        # Testsitzung: eigene Nummern für neue Flaschen, deshalb mit Serie, damit F01 im Test nicht F01 im Training ist
        if z["serie"] in SERIEN_TEST:
            return f"{z['klasse']}_{z['serie']}_{z['objekt']}"
        return f"{z['klasse']}_{z['objekt']}"
    return f"{z['datum']}_{z['person']}_{z['objekt']}"


def gruppen_bilden(zeilen: list[dict]) -> list[Gruppe]:
    """Fasst die Bilder einer Klasse (ohne Test und Vortest) nach Datum + Person + Gegenstand zusammen,
    bei NACH_FLASCHE nach Flasche."""
    gruppen: dict[str, Gruppe] = {}
    for z in zeilen:
        schluessel = gruppen_schluessel(z)
        person = "alle" if z["klasse"] in NACH_FLASCHE else z["person"]
        gruppe = gruppen.setdefault(schluessel, Gruppe(schluessel, person))
        gruppe.zeilen.append(z)
        gruppe.nur_training |= ist_nur_training(z)
    return sorted(gruppen.values(), key=lambda g: g.schluessel)


# --------------------------------------------------------------------------
# Aufteilung
# --------------------------------------------------------------------------

def reihum_nach_person(gruppen: list[Gruppe]) -> list[Gruppe]:
    """Abwechselnd eine Gruppe von jeder Person, damit val nicht nur aus einer Person besteht."""
    je_person: dict[str, list[Gruppe]] = defaultdict(list)
    for g in gruppen:
        je_person[g.person].append(g)
    reihenfolge = []
    while any(je_person.values()):
        for person in sorted(je_person):
            if je_person[person]:
                reihenfolge.append(je_person[person].pop(0))
    return reihenfolge


def val_gruppen_waehlen(gruppen: list[Gruppe], ziel: int, rng: random.Random) -> list[Gruppe]:
    """Wählt ganze Gruppen für die Validierung, bis ungefähr `ziel` Bilder erreicht sind."""
    kandidaten = [g for g in gruppen if not g.nur_training]
    if len(kandidaten) < 2:
        return []  # mindestens ein Gegenstand muss im Training bleiben
    rng.shuffle(kandidaten)
    kandidaten = reihum_nach_person(kandidaten)
    # Erst kleine Gruppen (höchstens halbes Ziel), damit val aus mehreren Gegenständen besteht,
    # z. B. nicht nur aus 20 alten S1-Bildern derselben Flasche. Große Gruppen nur, wenn es nicht anders geht.
    klein = [g for g in kandidaten if len(g) <= ziel / 2]
    gross = [g for g in kandidaten if len(g) > ziel / 2]
    gewaehlt, anzahl = [], 0
    for g in klein + gross:
        if len(gewaehlt) == len(kandidaten) - 1:
            break
        if anzahl + len(g) <= ziel:
            gewaehlt.append(g)
            anzahl += len(g)
    # Falls noch deutlich zu wenig: die Gruppe dazunehmen, die am nächsten ans Ziel bringt
    rest = [g for g in kandidaten if g not in gewaehlt]
    if rest and len(gewaehlt) < len(kandidaten) - 1:
        beste = min(rest, key=lambda g: abs(anzahl + len(g) - ziel))
        if abs(anzahl + len(beste) - ziel) < abs(anzahl - ziel):
            gewaehlt.append(beste)
    return gewaehlt


def aufteilen(zeilen: list[dict], klassen: list[str], seed: int) -> tuple[list[dict], list[str]]:
    """Gibt jede verwendete Zeile mit den Spalten split und gruppe zurück, dazu Warnungen."""
    ergebnis, warnungen = [], []
    for klasse in klassen:
        eigene = [z for z in zeilen if z["klasse"] == klasse and z["serie"] not in SERIEN_WEGLASSEN]
        test = [z for z in eigene if z["serie"] in SERIEN_TEST]
        gruppen = gruppen_bilden([z for z in eigene if z["serie"] not in SERIEN_TEST])
        anzahl = sum(len(g) for g in gruppen)
        rng = random.Random(f"{seed}-{klasse}")
        val = val_gruppen_waehlen(gruppen, round(anzahl * VAL_ANTEIL), rng)
        if anzahl and not val:
            warnungen.append(f"{klasse}: zu wenige Gegenstände für eine Validierung, alles im Training.")
        val_schluessel = {g.schluessel for g in val}
        for g in gruppen:
            split = "val" if g.schluessel in val_schluessel else "train"
            ergebnis += [z | {"split": split, "gruppe": g.schluessel} for z in g.zeilen]
        ergebnis += [z | {"split": "test", "gruppe": gruppen_schluessel(z)} for z in test]
        test_gruppen = {gruppen_schluessel(z) for z in test}
        doppelt = test_gruppen & {g.schluessel for g in gruppen}
        if doppelt:
            warnungen.append(f"{klasse}: Gegenstand {min(doppelt)} kommt in Test und Training vor. "
                             "Testbilder sollen nur neue Gegenstände zeigen.")
    return ergebnis, warnungen


# --------------------------------------------------------------------------
# Ausgabe
# --------------------------------------------------------------------------

def uebersicht(ergebnis: list[dict], klassen: list[str]) -> str:
    zeilen = [f"{'Klasse':<16}{'Gegenst.':>9}{'train':>8}{'val':>6}{'test':>6}   Hinweis",
              "-" * 70]
    for klasse in klassen:
        eigene = [z for z in ergebnis if z["klasse"] == klasse]
        n = {s: sum(z["split"] == s for z in eigene) for s in SPLITS}
        gegenstaende = len({z["gruppe"] for z in eigene if z["split"] != "test"})
        fehlt = []
        if n["train"] + n["val"] < ZIEL_TRAIN + ZIEL_VAL:
            fehlt.append(f"{ZIEL_TRAIN + ZIEL_VAL - n['train'] - n['val']} Bilder für train/val fehlen")
        if n["test"] < ZIEL_TEST:
            fehlt.append(f"{ZIEL_TEST - n['test']} Testbilder fehlen")
        zeilen.append(f"{klasse:<16}{gegenstaende:>9}{n['train']:>8}{n['val']:>6}{n['test']:>6}   "
                      + (", ".join(fehlt) or "vollständig"))
    zeilen.append(f"Ziel pro Klasse: {ZIEL_TRAIN} / {ZIEL_VAL} / {ZIEL_TEST}")
    return "\n".join(zeilen)


def alte_aufteilung_entfernen(ausgabe: Path) -> None:
    """Löscht nur, was dieses Skript selbst anlegt (train/, val/, test/, aufteilung.csv)."""
    for split in SPLITS:
        if (ausgabe / split).is_dir():
            shutil.rmtree(ausgabe / split)
    (ausgabe / "aufteilung.csv").unlink(missing_ok=True)


def kopieren(ergebnis: list[dict], basis: Path, ausgabe: Path) -> None:
    for z in ergebnis:
        ziel = ausgabe / z["split"] / z["klasse"]
        ziel.mkdir(parents=True, exist_ok=True)
        shutil.copy2(basis / "originale" / z["klasse"] / z["dateiname"], ziel / z["dateiname"])
    with (ausgabe / "aufteilung.csv").open("w", newline="", encoding="utf-8") as f:
        schreiber = csv.DictWriter(f, fieldnames=CSV_SPALTEN, extrasaction="ignore")
        schreiber.writeheader()
        schreiber.writerows(sorted(ergebnis, key=lambda z: (z["klasse"], z["split"], z["dateiname"])))


def main() -> None:
    parser = argparse.ArgumentParser(description="Aufteilung der Bilder in train / val / test")
    parser.add_argument("--datenordner", type=Path, default=Path(__file__).resolve().parent.parent / "daten",
                        help="derselbe Ordner wie bei aufnahme.py (Cloud-Ordner)")
    parser.add_argument("--logo", action="store_true", help="Logo-Modell statt Hauptmodell aufteilen")
    parser.add_argument("--klassen", nargs="+", help="nur diese Klassen (Standard: alle)")
    parser.add_argument("--seed", type=int, default=42, help="Zufallszahl für die Auswahl (Standard 42)")
    parser.add_argument("--trocken", action="store_true", help="nur Übersicht anzeigen, nichts kopieren")
    parser.add_argument("--neu", action="store_true", help="vorhandene Aufteilung löschen und neu anlegen")
    args = parser.parse_args()

    alle_klassen = KLASSEN_LOGO if args.logo else KLASSEN_HAUPT
    klassen = args.klassen or alle_klassen
    unbekannt = [k for k in klassen if k not in alle_klassen]
    if unbekannt:
        parser.error(f"Unbekannte Klasse(n): {', '.join(unbekannt)}. Erlaubt: {', '.join(alle_klassen)}")
    basis = basis_fuer(args.datenordner, alle_klassen[0])
    if not basis.is_dir():
        sys.exit(f"Datenordner {basis} gibt es nicht. Pfad prüfen (Anführungszeichen!).")
    if not alle_protokolle(basis):
        sys.exit(f"In {basis} liegt kein Protokoll aufnahmeprotokoll_<Kürzel>.csv "
                 f"(Kürzel: {', '.join(PERSONEN)}).")

    zeilen, warnungen = protokolle_lesen(basis, klassen)
    ergebnis, w = aufteilen(zeilen, klassen, args.seed)
    warnungen += w
    print(uebersicht(ergebnis, klassen))
    if warnungen:
        print(f"\nHinweise ({len(warnungen)}):")
        for text in warnungen[:30]:
            print(f"  - {text}")
        if len(warnungen) > 30:
            print(f"  … und {len(warnungen) - 30} weitere")
    if args.trocken:
        print("\nTrockenlauf: nichts kopiert.")
        return

    ausgabe = basis / "split"
    vorhanden = any((ausgabe / s).exists() for s in SPLITS) or (ausgabe / "aufteilung.csv").exists()
    if vorhanden and not args.neu:
        sys.exit(f"\n{ausgabe} enthält schon eine Aufteilung. Mit --neu ersetzen.")
    if vorhanden:
        alte_aufteilung_entfernen(ausgabe)
    kopieren(ergebnis, basis, ausgabe)
    print(f"\n{len(ergebnis)} Bilder nach {ausgabe} kopiert, Liste in aufteilung.csv.")


if __name__ == "__main__":
    main()
