"""Startet den virtuellen Pfandautomaten.

    python pfandautomat.py                    Modell aus modell/pfand_modell.keras, sonst Simulation
    python pfandautomat.py --simulation       ohne Modell, Erkennung über Tasten simulieren
    python pfandautomat.py --modell <Pfad>    anderes Modell
    python pfandautomat.py --kamera 1         andere Webcam

Liegt modell/logo_modell.keras vor (skripte/logo_training.py), schaut zusätzlich das Logo-Modell in das
Quadrat in der Bildmitte. Erkennt es das Pfandlogo sicher, wird 0,25 € gebucht (Pfand ist Pfand).

Simulation (solange es noch kein Modell gibt):
    1 = Dose, 2 = Einweg-Plastikflasche, 3 = Bierflasche, 4 = Mehrweg-Flasche, 5 = Kein Pfand,
    0 = nichts vor der Kamera, u = unsichere Erkennung.
    Taste drücken = Gegenstand wird „hingehalten“, 0 = wieder weggenommen.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from app.erkennung import ModellLader, SimulationsErkenner


def main() -> None:
    parser = argparse.ArgumentParser(description="Virtueller Pfandautomat")
    parser.add_argument("--modell", type=Path, default=None)
    parser.add_argument("--simulation", action="store_true")
    parser.add_argument("--kamera", type=int, default=0)
    args = parser.parse_args()

    if args.simulation:
        from app.gui import starten  # erst hier, damit --help auch ohne Tkinter-Fenster geht

        starten(SimulationsErkenner(), "Simulation gewählt.", args.kamera)
        return
    # TensorFlow und die Modelle laden im Hintergrund, das Fenster mit dem Kamerabild ist sofort da
    lader = ModellLader(args.modell)
    from app.gui import starten

    starten(None, "", args.kamera, lader=lader)


if __name__ == "__main__":
    main()
