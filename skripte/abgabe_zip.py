"""
abgabe_zip.py – Packt die Abgabe <Teamname>_Projekt.zip: das ganze Repo (Quellcode, trainierte Modelle,
Projektdokumente), ohne Git-Verlauf und ohne Bilder.

Aufruf im Projektordner:
    py -3.12 skripte/abgabe_zip.py                 -> PfandtasticFour_Projekt.zip
    py -3.12 skripte/abgabe_zip.py --team Anders   -> Anders_Projekt.zip

Drin ist alles, was in Git eingecheckt ist (git ls-files), unter anderem:
    pfandautomat.py, app/, skripte/  (Quellcode: Aufnahme, Aufteilung, Training, Evaluation, Anwendung)
    modell/  (pfand_modell.keras, logo_modell.keras, klassen.json, Trainingsverläufe, versuche.csv)
    dokumente/ (Lastenheft, Drehbuch), STATUS.md, ENTSCHEIDUNGEN.md, KI-LOG.md, README.md, ABGABE_LIESMICH.md
Nicht drin: .git (Verlauf), Bilder, Pfandbons, Auswertungsordner, lokale Zwischenmodelle, __pycache__.
"""

from __future__ import annotations

import argparse
import subprocess
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ORDNER = ["app", "skripte", "modell"]
DATEIEN = ["pfandautomat.py", "requirements.txt", "ABGABE_LIESMICH.md", "daten/objektliste.csv"]
NICHT = {"__pycache__", ".pyc", ".jpg", ".jpeg", ".png", ".zip"}
# im Ordner modell/ nur das Endergebnis, keine Zwischenstände einzelner Versuche als .keras
MODELLE = {"pfand_modell.keras", "logo_modell.keras"}


def dateien() -> list[Path]:
    """Alle Dateien aus Git; ohne Git (z. B. ausgepackte ZIP) die Ordner von Hand."""
    try:
        ausgabe = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True).stdout
        liste = [REPO / n for n in ausgabe.decode("utf-8").split("\0") if n]
        return [p for p in liste if p.is_file() and not any(n in p.parts or p.name.endswith(n) for n in NICHT)]
    except (OSError, subprocess.CalledProcessError):
        pass
    liste = [REPO / d for d in DATEIEN if (REPO / d).exists()]
    for ordner in ORDNER:
        for p in sorted((REPO / ordner).rglob("*")):
            if not p.is_file() or any(n in p.parts or p.name.endswith(n) for n in NICHT):
                continue
            if p.suffix == ".keras" and p.name not in MODELLE:
                continue
            liste.append(p)
    return liste


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Abgabe-ZIP bauen")
    parser.add_argument("--team", default="PfandtasticFour", help="Teamname für den Dateinamen")
    parser.add_argument("--ziel", type=Path, default=REPO.parent)
    args = parser.parse_args(argv)
    for modell in MODELLE:
        if not (REPO / "modell" / modell).exists():
            raise SystemExit(f"modell/{modell} fehlt – erst git pull oder Training laufen lassen.")
    ziel = args.ziel / f"{args.team}_Projekt.zip"
    wurzel = f"{args.team}_Projekt"
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        for p in dateien():
            z.write(p, f"{wurzel}/{p.relative_to(REPO).as_posix()}")
    groesse = ziel.stat().st_size / 1e6
    print(f"{ziel} ({groesse:.1f} MB, {len(dateien())} Dateien)")


if __name__ == "__main__":
    main()
