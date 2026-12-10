"""
logo_training.py – Trainiert das Logo-Modell: Ist im gelben Quadrat ein Einweg-Pfandlogo zu sehen?

Warum: Das Hauptmodell entscheidet nach dem Aussehen des Behälters. Pfand erkennt man aber am Logo
(„Pfand ist Pfand“, Manuel, 10.12.2026). Das Logo-Modell schaut nur auf den Ausschnitt in der
Bildmitte. Erkennt es das Logo sicher, bucht der Automat 0,25 €, egal was das Hauptmodell meint.

Klassen (alphabetisch, so wie Keras sie sortiert):
    dpg_logo    Einweg-Pfandlogo (DPG) im Ausschnitt
    kein_logo   kein Pfandlogo im Ausschnitt

Woher die Bilder kommen:
    <Cloud-Ordner>/logo/originale/dpg_logo/    aufgenommen mit aufnahme.py --klasse dpg_logo --serie LG1
    <Cloud-Ordner>/logo/originale/kein_logo/   aufgenommen mit aufnahme.py --klasse kein_logo --serie LG1
    dazu „kein Logo“ aus den alten Fotos: Ausschnitt aus der Bildmitte von bierflasche, mehrweg,
    kein_pfand und nichts (dort ist garantiert kein Pfandlogo). train/val wie in split/aufteilung.

Aufteilung: nach Gegenstand, damit val nur Sachen enthält, die das Modell nie gesehen hat.
    Standard: Gegenstände F03 und F06 jeder Klasse -> val, alle anderen -> train.
    Die Aufteilung wird in einem lokalen Temp-Ordner gebaut (nicht in OneDrive, keine Sperren).

Aufruf:
    py -3.12 skripte/logo_training.py --datenordner "<Cloud-Ordner>"
    py -3.12 skripte/logo_training.py --datenordner "<Cloud-Ordner>" --version v2 --feintuning 20

    Endgültiges Modell mit ALLEN Gegenständen (nachdem die Versuche gezeigt haben, wie gut es ungefähr ist):
    py -3.12 skripte/logo_training.py --datenordner "<Cloud-Ordner>" --version final --val-objekte keine --epochen 12
    Ohne zurückgehaltene Gegenstände gibt es keine ehrliche Genauigkeit mehr, die kommt dann aus dem GUI-Test.

Ergebnis: modell/logo_modell_<version>.keras und modell/logo_modell.keras (das nimmt die Oberfläche),
dazu modell/logo_training_<version>.json mit Einstellungen und Ergebnis.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from app.erkennung import LOGO_AUSSCHNITT, LOGO_KLASSEN, LOGO_MODELL  # noqa: E402

MODELL_ORDNER = REPO / "modell"
BILDGROESSE = 224
SEED = 42
ALTE_KLASSEN = ["bierflasche", "mehrweg", "kein_pfand", "nichts"]  # dort ist garantiert kein Pfandlogo
ALT_JE_KLASSE = {"train": 30, "val": 10}  # so viele alte Fotos je Klasse, damit die neuen nicht untergehen


def objekt_von(dateiname: str) -> str:
    treffer = re.search(r"_(F\d\d)_", dateiname)
    return treffer.group(1) if treffer else "?"


def mitte_ausschneiden(quelle: Path, ziel: Path) -> None:
    import cv2
    import numpy as np

    bild = cv2.imdecode(np.fromfile(str(quelle), dtype=np.uint8), cv2.IMREAD_COLOR)
    h, w = bild.shape[:2]
    k = min(LOGO_AUSSCHNITT, h, w)
    x, y = (w - k) // 2, (h - k) // 2
    ok, daten = cv2.imencode(".jpg", bild[y:y + k, x:x + k])
    daten.tofile(str(ziel))


def aufteilung_bauen(datenordner: Path, ziel: Path, val_objekte: set[str]) -> Counter:
    """Baut ziel/train|val/dpg_logo|kein_logo und gibt die Anzahl je (Teil, Klasse) zurück."""
    anzahl: Counter = Counter()
    for teil in ("train", "val"):
        for klasse in LOGO_KLASSEN:
            (ziel / teil / klasse).mkdir(parents=True, exist_ok=True)

    # 1. Eigene Logo-Aufnahmen (schon als Ausschnitt gespeichert)
    for klasse in LOGO_KLASSEN:
        ordner = datenordner / "logo" / "originale" / klasse
        for bild in sorted(ordner.glob("*.jpg")) if ordner.is_dir() else []:
            teil = "val" if objekt_von(bild.name) in val_objekte else "train"
            shutil.copy2(bild, ziel / teil / klasse / bild.name)
            anzahl[(teil, klasse)] += 1

    # 2. Alte Fotos ohne Pfandlogo, Ausschnitt aus der Mitte, train/val wie beim Hauptmodell
    zufall = random.Random(SEED)
    for teil in ("train", "val"):
        for klasse in ALTE_KLASSEN:
            ordner = datenordner / "split" / teil / klasse
            bilder = sorted(ordner.glob("*.jpg")) if ordner.is_dir() else []
            for bild in zufall.sample(bilder, min(ALT_JE_KLASSE[teil], len(bilder))):
                mitte_ausschneiden(bild, ziel / teil / "kein_logo" / f"alt_{bild.name}")
                anzahl[(teil, "kein_logo_alt")] += 1
    return anzahl


def modell_bauen(augmentation: bool):
    import tensorflow as tf
    from tensorflow.keras import layers

    eingabe = tf.keras.Input(shape=(BILDGROESSE, BILDGROESSE, 3), name="bild_0_255")
    x = eingabe
    if augmentation:
        # Kein Spiegeln: das Logo ist nicht symmetrisch, gespiegelt gibt es es in echt nicht.
        x = layers.RandomRotation(0.08, seed=SEED)(x)
        x = layers.RandomZoom(0.2, seed=SEED)(x)
        x = layers.RandomBrightness(0.25, value_range=(0, 255), seed=SEED)(x)
        x = layers.RandomContrast(0.25, seed=SEED)(x)
    x = layers.Rescaling(1 / 127.5, offset=-1, name="normalisierung")(x)
    basis = tf.keras.applications.MobileNetV2(include_top=False, weights="imagenet",
                                              input_shape=(BILDGROESSE, BILDGROESSE, 3))
    basis.trainable = False
    x = basis(x, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.3)(x)
    ausgabe = layers.Dense(len(LOGO_KLASSEN), activation="softmax", name="logo")(x)
    return tf.keras.Model(eingabe, ausgabe, name="logo_modell"), basis


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Logo-Modell trainieren (Pfandlogo ja/nein)")
    parser.add_argument("--datenordner", type=Path, required=True)
    parser.add_argument("--version", default="v1")
    parser.add_argument("--epochen", type=int, default=20)
    parser.add_argument("--feintuning", type=int, default=0, metavar="N", help="oberste N Schichten nachtrainieren")
    parser.add_argument("--val-objekte", nargs="+", default=["F03", "F06"],
                        help="Gegenstände für val; 'keine' = alles ins Training (ohne Auswertung)")
    parser.add_argument("--ohne-augmentation", action="store_true")
    args = parser.parse_args(argv)

    import numpy as np
    import tensorflow as tf

    tf.keras.utils.set_random_seed(SEED)
    start = time.time()
    with tempfile.TemporaryDirectory(prefix="logo_split_") as tmp:
        split = Path(tmp)
        anzahl = aufteilung_bauen(args.datenordner, split, set(args.val_objekte))
        print("Bilder:")
        for teil in ("train", "val"):
            print(f"  {teil}: Pfandlogo {anzahl[(teil, 'dpg_logo')]}, kein Logo {anzahl[(teil, 'kein_logo')]} "
                  f"+ {anzahl[(teil, 'kein_logo_alt')]} aus alten Fotos")
        ohne_val = args.val_objekte == ["keine"]
        if not anzahl[("train", "dpg_logo")] or (not ohne_val and not anzahl[("val", "dpg_logo")]):
            sys.exit("Zu wenige Logo-Bilder in train oder val. Gibt es Gegenstände " + ", ".join(args.val_objekte) + "?")

        def laden(teil: str, mischen: bool):
            return tf.keras.utils.image_dataset_from_directory(
                str(split / teil), labels="inferred", label_mode="categorical", class_names=LOGO_KLASSEN,
                image_size=(BILDGROESSE, BILDGROESSE), batch_size=16, shuffle=mischen, seed=SEED)

        train = laden("train", True)
        val = None if ohne_val else laden("val", False)
        n_train = [len(list((split / "train" / k).glob("*.jpg"))) for k in LOGO_KLASSEN]
        gewichte = {i: sum(n_train) / (len(n_train) * n) for i, n in enumerate(n_train)}

        modell, basis = modell_bauen(not args.ohne_augmentation)
        stopp = [] if ohne_val else [tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=5,
                                                                       restore_best_weights=True)]
        modell.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss="categorical_crossentropy", metrics=["accuracy"])
        modell.fit(train, validation_data=val, epochs=args.epochen, class_weight=gewichte, callbacks=stopp, verbose=2)
        if args.feintuning:
            basis.trainable = True
            for schicht in basis.layers[:-args.feintuning]:
                schicht.trainable = False
            modell.compile(optimizer=tf.keras.optimizers.Adam(1e-5), loss="categorical_crossentropy",
                           metrics=["accuracy"])
            modell.fit(train, validation_data=val, epochs=10, class_weight=gewichte, callbacks=stopp, verbose=2)

        if not ohne_val:
            val_dateien = [Path(p).name for p in val.file_paths]
            wahr = np.concatenate([np.argmax(y, axis=1) for _, y in val])
            werte = modell.predict(val, verbose=0)

    MODELL_ORDNER.mkdir(exist_ok=True)
    pfad = MODELL_ORDNER / f"logo_modell_{args.version}.keras"
    modell.save(pfad)
    shutil.copy2(pfad, LOGO_MODELL)
    if ohne_val:
        print(f"\nGespeichert: {pfad.name} (auch als {LOGO_MODELL.name}), {(time.time() - start) / 60:.1f} min")
        print("Alle Gegenstände im Training, deshalb keine val-Auswertung. Bitte in der GUI testen.")
        einstellungen = {k: v for k, v in vars(args).items() if k != "datenordner"}
        (MODELL_ORDNER / f"logo_training_{args.version}.json").write_text(json.dumps(
            {"version": args.version, "einstellungen": einstellungen,
             "bilder": {f"{t}_{k}": n for (t, k), n in anzahl.items()}}, indent=2, ensure_ascii=False),
            encoding="utf-8")
        return
    vorhersage = np.argmax(werte, axis=1)

    richtig = int((wahr == vorhersage).sum())
    print(f"\nGespeichert: {pfad.name} (auch als {LOGO_MODELL.name}), {(time.time() - start) / 60:.1f} min")
    print(f"Genauigkeit val: {richtig / len(wahr):.1%} ({richtig}/{len(wahr)})")
    ergebnis = {"version": args.version, "genauigkeit_val": round(richtig / len(wahr), 4), "val_bilder": len(wahr)}
    for i, k in enumerate(LOGO_KLASSEN):
        maske = wahr == i
        if maske.any():
            anteil = float((vorhersage[maske] == i).mean())
            ergebnis[f"recall_{k}"] = round(anteil, 4)
            print(f"  {k}: {anteil:.1%} von {int(maske.sum())} richtig")
    sicher_falsch = [(val_dateien[j], LOGO_KLASSEN[vorhersage[j]], float(werte[j].max()))
                     for j in range(len(wahr)) if vorhersage[j] != wahr[j] and werte[j].max() >= 0.8]
    if sicher_falsch:
        print("Sicher, aber falsch (>= 80 %):")
        for name, als, p in sicher_falsch:
            print(f"  {name} -> {als} ({p:.0%})")
    ergebnis["sicher_falsch"] = len(sicher_falsch)
    ergebnis["einstellungen"] = {k: v for k, v in vars(args).items() if k != "datenordner"}
    ergebnis["bilder"] = {f"{t}_{k}": n for (t, k), n in anzahl.items()}
    (MODELL_ORDNER / f"logo_training_{args.version}.json").write_text(
        json.dumps(ergebnis, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
