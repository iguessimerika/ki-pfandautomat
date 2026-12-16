"""
abgabe_zip.py – Packt die Abgabe <Teamname>_Projekt.zip (Quellcode + trainierte Modelle, keine Bilder).

Aufruf im Projektordner:
    py -3.12 skripte/abgabe_zip.py --team Teamname

Drin ist:
    pfandautomat.py, app/, skripte/  (Quellcode: Aufnahme, Aufteilung, Training, Evaluation, Anwendung)
    modell/  (pfand_modell.keras, logo_modell.keras, klassen.json, Trainingsverläufe, versuche.csv)
    daten/objektliste.csv, requirements.txt, ABGABE_LIESMICH.md
Nicht drin: Bilder, Pfandbons, Auswertungsordner, Team-Dateien fürs Uni Brain (KI-LOG usw.), __pycache__.
"""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ORDNER = ["app", "skripte", "modell"]
DATEIEN = ["pfandautomat.py", "requirements.txt", "ABGABE_LIESMICH.md", "daten/objektliste.csv"]
NICHT = {"__pycache__", ".pyc", ".jpg", ".jpeg", ".png", ".zip"}
# im Ordner modell/ nur das Endergebnis, keine Zwischenstände einzelner Versuche als .keras
MODELLE = {"pfand_modell.keras", "logo_modell.keras"}


def dateien() -> list[Path]:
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
    parser.add_argument("--team", required=True, help="Teamname für den Dateinamen")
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
