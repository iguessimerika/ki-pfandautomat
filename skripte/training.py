"""
training.py – Trainiert das Pfand-Modell (Transfer Learning mit MobileNetV2) in Versuchen.

Vorbereitet von KI-Manuel, damit das Training nicht an einem fehlenden Skript hängt. Die Einstellungen
(Epochen, Augmentation, Fine-Tuning, Lernrate) entscheiden Sita und Katharina.

Voraussetzung:
    - Die Bilder sind mit aufteilung.py verteilt: <Datenordner>/split/train|val|test/<klasse>/
    - TensorFlow ist installiert:  pip install tensorflow
      TensorFlow läuft nur mit Python 3.9 bis 3.12. Wer Python 3.13 oder 3.14 hat, nimmt `py -3.12`
      statt `python`. Beim ersten Start lädt Keras die MobileNetV2-Gewichte (ca. 10 MB) aus dem Internet.

Was das Skript macht:
    1. Lädt train und val, Klassen fest in der Reihenfolge von app/erkennung.py (alphabetisch).
    2. Baut das Modell: Bild 224 × 224, Werte 0–255 -> (Augmentation) -> Normalisierung auf -1…1
       -> MobileNetV2 (ImageNet, eingefroren) -> Pooling -> Dropout -> 6 Ausgaben (Softmax).
       Die Normalisierung steckt im Modell, so wie app/erkennung.py es erwartet.
    3. Trainiert den neuen Kopf, optional danach Fine-Tuning der obersten Schichten mit kleiner Lernrate.
    4. Speichert modell/pfand_modell_<version>.keras, den Verlauf modell/training_verlauf_<version>.csv
       und die Einstellungen modell/training_<version>.json.
    5. Wertet den Versuch direkt mit skripte/modell_auswertung.py auf den val-Bildern aus und trägt ihn in
       modell/versuche.csv ein (Grafik „Genauigkeit je Versuch“ für die Doku).

Aufruf (Pfad wie bei aufnahme.py), ein Versuch pro Aufruf, pro Versuch möglichst nur eine Sache ändern:
    py -3.12 skripte/training.py --datenordner "<Cloud-Ordner>" --schnelltest
        prüft nur, ob alles läuft (1 Epoche, wenige Bilder, nichts wird eingetragen)

    py -3.12 skripte/training.py --datenordner "<Cloud-Ordner>" --version v1 --wer SS
        --aenderung "Basis: MobileNetV2 eingefroren, nur neuer Kopf" --grund "Ausgangspunkt"

    py -3.12 skripte/training.py --datenordner "<Cloud-Ordner>" --version v2 --augmentation --wer KL
        --aenderung "Augmentation (spiegeln, drehen, zoomen, Helligkeit)" --grund "Modell lernt Hintergrund auswendig"

    py -3.12 skripte/training.py --datenordner "<Cloud-Ordner>" --version v3 --augmentation --feintuning 30
        --wer SS --aenderung "Fine-Tuning der obersten 30 Schichten" --grund "Formen genauer unterscheiden"

    Das beste Modell zum Standard machen (das nimmt dann die Oberfläche):
    py -3.12 skripte/training.py --als-standard v3
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.erkennung import KLASSEN, STANDARD_MODELL  # noqa: E402

MODELL_ORDNER = REPO / "modell"
BILDGROESSE = 224
SEED = 42


# --------------------------------------------------------------------------
# Hilfsfunktionen ohne TensorFlow (getestet in test_training.py)
# --------------------------------------------------------------------------

def bilder_zaehlen(ordner: Path) -> dict[str, int]:
    """Anzahl Bilder je Klasse in <ordner>/<klasse>/."""
    endungen = {".jpg", ".jpeg", ".png"}
    return {k: sum(p.suffix.lower() in endungen for p in (ordner / k).glob("*")) if (ordner / k).is_dir() else 0
            for k in KLASSEN}


def klassengewichte(anzahl: dict[str, int]) -> dict[int, float]:
    """Seltenere Klassen zählen beim Lernen etwas mehr (wie sklearn 'balanced')."""
    gesamt = sum(anzahl.values())
    vorhanden = [k for k in KLASSEN if anzahl[k]]
    return {i: round(gesamt / (len(vorhanden) * anzahl[k]), 4) if anzahl[k] else 0.0 for i, k in enumerate(KLASSEN)}


def pruefen(split: Path) -> list[str]:
    """Gibt Fehlermeldungen zurück, wenn train oder val fehlen oder eine Klasse leer ist."""
    fehler = []
    for teil in ("train", "val"):
        if not (split / teil).is_dir():
            fehler.append(f"Ordner fehlt: {split / teil} (erst aufteilung.py ausführen)")
            continue
        leer = [k for k, n in bilder_zaehlen(split / teil).items() if n == 0]
        if leer:
            fehler.append(f"{teil}: keine Bilder für {', '.join(leer)}")
        fremd = sorted(p.name for p in (split / teil).iterdir() if p.is_dir() and p.name not in KLASSEN)
        if fremd:
            fehler.append(f"{teil}: unbekannte Ordner {', '.join(fremd)} (Klassen siehe app/erkennung.py)")
    return fehler


def verlauf_zusammenfuehren(*verlaeufe: dict[str, list[float]]) -> dict[str, list[float]]:
    """Hängt die Verläufe von Kopf-Training und Fine-Tuning aneinander."""
    ergebnis: dict[str, list[float]] = {}
    for verlauf in verlaeufe:
        for schluessel, werte in verlauf.items():
            ergebnis.setdefault(schluessel, []).extend(float(w) for w in werte)
    return ergebnis


def verlauf_speichern(verlauf: dict[str, list[float]], pfad: Path) -> None:
    """Gleiches Format wie Keras CSVLogger, damit modell_auswertung.py es lesen kann."""
    spalten = [s for s in ("accuracy", "loss", "val_accuracy", "val_loss") if s in verlauf]
    with pfad.open("w", encoding="utf-8", newline="") as datei:
        schreiber = csv.writer(datei)
        schreiber.writerow(["epoch", *spalten])
        for i in range(len(verlauf[spalten[0]])):
            schreiber.writerow([i, *(f"{verlauf[s][i]:.6f}" for s in spalten)])


# --------------------------------------------------------------------------
# TensorFlow-Teil
# --------------------------------------------------------------------------

def daten_laden(split: Path, batch: int, nur_wenige: bool):
    import tensorflow as tf

    def laden(teil: str, mischen: bool):
        ds = tf.keras.utils.image_dataset_from_directory(
            str(split / teil), labels="inferred", label_mode="categorical", class_names=KLASSEN,
            image_size=(BILDGROESSE, BILDGROESSE), batch_size=batch, shuffle=mischen, seed=SEED)
        if nur_wenige:
            ds = ds.take(2)
        return ds.cache().prefetch(tf.data.AUTOTUNE)

    return laden("train", True), laden("val", False)


def modell_bauen(augmentation: bool):
    import tensorflow as tf
    from tensorflow.keras import layers

    eingabe = tf.keras.Input(shape=(BILDGROESSE, BILDGROESSE, 3), name="bild_0_255")
    x = eingabe
    if augmentation:
        # Nur auf train aktiv (Keras schaltet sie bei der Vorhersage ab). Laut ENTSCHEIDUNGEN.md:
        # kein Farbton-Wechsel, keine Graustufen, kein vertikales Spiegeln.
        x = layers.RandomFlip("horizontal", seed=SEED)(x)
        x = layers.RandomRotation(0.05, seed=SEED)(x)
        x = layers.RandomZoom(0.15, seed=SEED)(x)
        x = layers.RandomBrightness(0.2, value_range=(0, 255), seed=SEED)(x)
        x = layers.RandomContrast(0.2, seed=SEED)(x)
    x = layers.Rescaling(1 / 127.5, offset=-1, name="normalisierung")(x)   # wie mobilenet_v2.preprocess_input
    basis = tf.keras.applications.MobileNetV2(include_top=False, weights="imagenet",
                                              input_shape=(BILDGROESSE, BILDGROESSE, 3))
    basis.trainable = False
    x = basis(x, training=False)   # BatchNorm bleibt auch beim Fine-Tuning im Vorhersage-Modus
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.2)(x)
    ausgabe = layers.Dense(len(KLASSEN), activation="softmax", name="klassen")(x)
    return tf.keras.Model(eingabe, ausgabe, name="pfand_modell"), basis


def trainieren(modell, train, val, epochen: int, lernrate: float, gewichte):
    import tensorflow as tf

    modell.compile(optimizer=tf.keras.optimizers.Adam(lernrate), loss="categorical_crossentropy",
                   metrics=["accuracy"])
    stopp = tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=5, restore_best_weights=True)
    return modell.fit(train, validation_data=val, epochs=epochen, class_weight=gewichte, callbacks=[stopp],
                      verbose=2).history


def als_standard(version: str) -> None:
    quelle = MODELL_ORDNER / f"pfand_modell_{version}.keras"
    if not quelle.exists():
        raise SystemExit(f"Nicht gefunden: {quelle}")
    shutil.copy2(quelle, STANDARD_MODELL)
    verlauf = MODELL_ORDNER / f"training_verlauf_{version}.csv"
    if verlauf.exists():
        shutil.copy2(verlauf, MODELL_ORDNER / "training_verlauf.csv")
    print(f"{quelle.name} ist jetzt {STANDARD_MODELL.name}. Die Oberfläche nimmt ab jetzt dieses Modell.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Training des Pfand-Modells (MobileNetV2, Transfer Learning)")
    parser.add_argument("--datenordner", type=Path, help="Cloud-Ordner mit split/train und split/val")
    parser.add_argument("--version", help="Name des Versuchs, z. B. v1. Wird Teil des Dateinamens")
    parser.add_argument("--augmentation", action="store_true", help="Bilder beim Training zufällig verändern")
    parser.add_argument("--epochen", type=int, default=15, help="Epochen für den neuen Kopf (Standard 15)")
    parser.add_argument("--lernrate", type=float, default=1e-3, help="Lernrate für den Kopf (Standard 0.001)")
    parser.add_argument("--feintuning", type=int, default=0, metavar="N",
                        help="danach die obersten N Schichten von MobileNetV2 mittrainieren (z. B. 30)")
    parser.add_argument("--feintuning-epochen", type=int, default=10)
    parser.add_argument("--feintuning-lernrate", type=float, default=1e-5)
    parser.add_argument("--ohne-gewichte", action="store_true", help="Klassen nicht nach Bildanzahl gewichten")
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--wer", default="", help="Kürzel, z. B. SS oder KL")
    parser.add_argument("--aenderung", default="", help="was gegenüber dem letzten Versuch geändert wurde")
    parser.add_argument("--grund", default="", help="welches Problem der Versuch lösen soll")
    parser.add_argument("--schnelltest", action="store_true", help="1 Epoche mit wenigen Bildern, nur Probe")
    parser.add_argument("--als-standard", metavar="VERSION", help="Modell dieser Version zur Standard-Datei machen")
    args = parser.parse_args(argv)

    if args.als_standard:
        als_standard(args.als_standard)
        return
    if not args.datenordner:
        parser.error("--datenordner fehlt")
    if not args.schnelltest and not (args.version and args.aenderung):
        parser.error("--version und --aenderung fehlen (für die Versuchsliste in der Doku)")

    split = args.datenordner / "split"
    fehler = pruefen(split)
    if fehler:
        raise SystemExit("\n".join(fehler))

    anzahl = bilder_zaehlen(split / "train")
    gewichte = None if args.ohne_gewichte else klassengewichte(anzahl)
    print("Bilder in train:", ", ".join(f"{k} {n}" for k, n in anzahl.items()))
    print("Bilder in val:  ", ", ".join(f"{k} {n}" for k, n in bilder_zaehlen(split / "val").items()))
    if gewichte:
        print("Klassengewichte:", ", ".join(f"{k} {gewichte[i]}" for i, k in enumerate(KLASSEN)))

    train, val = daten_laden(split, args.batch, args.schnelltest)
    modell, basis = modell_bauen(args.augmentation)
    start = time.time()
    verlauf = trainieren(modell, train, val, 1 if args.schnelltest else args.epochen, args.lernrate, gewichte)

    if args.feintuning and not args.schnelltest:
        basis.trainable = True
        for schicht in basis.layers[:-args.feintuning]:
            schicht.trainable = False
        print(f"\nFine-Tuning: oberste {args.feintuning} von {len(basis.layers)} Schichten, "
              f"Lernrate {args.feintuning_lernrate}")
        verlauf = verlauf_zusammenfuehren(verlauf, trainieren(modell, train, val, args.feintuning_epochen,
                                                              args.feintuning_lernrate, gewichte))
    dauer = round((time.time() - start) / 60, 1)

    if args.schnelltest:
        print(f"\nSchnelltest ok ({dauer} min). Training und Speichern funktionieren, es wurde nichts eingetragen.")
        return

    MODELL_ORDNER.mkdir(exist_ok=True)
    modellpfad = MODELL_ORDNER / f"pfand_modell_{args.version}.keras"
    verlaufpfad = MODELL_ORDNER / f"training_verlauf_{args.version}.csv"
    modell.save(str(modellpfad))
    verlauf_speichern(verlauf, verlaufpfad)
    einstellungen = {k: v for k, v in vars(args).items() if k not in {"datenordner", "schnelltest", "als_standard"}}
    (MODELL_ORDNER / f"training_{args.version}.json").write_text(
        json.dumps(einstellungen | {"dauer_min": dauer, "bilder_train": anzahl, "epochen_gelaufen":
                                    len(verlauf["loss"])}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nGespeichert: {modellpfad.name}, {verlaufpfad.name} ({dauer} min)")

    # Direkt auswerten und in modell/versuche.csv eintragen
    import modell_auswertung
    modell_auswertung.main(["--datenordner", str(args.datenordner), "--teil", "val", "--modell", str(modellpfad),
                            "--verlauf", str(verlaufpfad), "--versuch", args.version, "--wer", args.wer,
                            "--aenderung", args.aenderung, "--grund", args.grund])


if __name__ == "__main__":
    main()
