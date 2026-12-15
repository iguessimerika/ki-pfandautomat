"""Pfandbon als Bilddatei (PNG oder JPG), damit man ihn nach der Sitzung abspeichern kann.

Zeichnet den Bon mit Pillow so, wie er im Bon-Fenster der Oberfläche aussieht: Kopf, Datum,
eine Zeile je Pfandgruppe und die Summe. Braucht kein Tkinter, lässt sich also auch ohne Fenster testen.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.erkennung import ANZEIGENAMEN

BREITE = 420
RAND = 28
WEISS = "#ffffff"
GRUEN = "#1f6f54"  # wie die Oberfläche
TEXT = "#1d2b25"
GRAU = "#6b7a73"
LINIE = "#d9e1dd"

# Schriften wie im Bon-Fenster (Windows), sonst DejaVu (Linux), sonst die eingebaute Pillow-Schrift
SCHRIFTEN = {
    "normal": ["segoeui.ttf", "DejaVuSans.ttf"],
    "fett": ["segoeuib.ttf", "DejaVuSans-Bold.ttf"],
    "mono": ["consola.ttf", "DejaVuSansMono.ttf"],
}


def _schrift(art: str, groesse: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in SCHRIFTEN[art]:
        try:
            return ImageFont.truetype(name, groesse)
        except OSError:
            continue
    try:
        return ImageFont.load_default(groesse)
    except TypeError:  # Pillow vor 10.1 kennt keine Größe
        return ImageFont.load_default()


def euro(betrag: float) -> str:
    return f"{betrag:.2f} €".replace(".", ",")


def bon_bild(anzahl_je_klasse: dict[str, int], pfandtabelle: dict[str, float], summe: float,
             zeitpunkt: dt.datetime | None = None) -> Image.Image:
    """Gibt den Pfandbon als Bild zurück (weißer Kassenzettel, 420 Pixel breit)."""
    zeitpunkt = zeitpunkt or dt.datetime.now()
    titel, fett, normal = _schrift("fett", 26), _schrift("fett", 22), _schrift("normal", 13)
    mono, gross = _schrift("mono", 15), _schrift("fett", 32)
    zeilen = [(f"{anzahl} × {ANZEIGENAMEN[klasse]}", euro(anzahl * pfandtabelle[klasse]))
              for klasse, anzahl in anzahl_je_klasse.items()]

    hoehe = RAND + 40 + 26 + 24 + len(zeilen) * 26 + 24 + 50 + 34 + RAND
    bild = Image.new("RGB", (BREITE, hoehe), WEISS)
    d = ImageDraw.Draw(bild)
    mitte, rechts = BREITE // 2, BREITE - RAND

    y = RAND
    d.text((mitte, y), "PFANDBON", font=titel, fill=GRUEN, anchor="mt")
    y += 40
    d.text((mitte, y), f"{zeitpunkt:%d.%m.%Y   %H:%M} Uhr", font=mono, fill=GRAU, anchor="mt")
    y += 26
    d.line((RAND, y + 8, rechts, y + 8), fill=LINIE, width=1)
    y += 24
    for links_text, betrag in zeilen:
        d.text((RAND, y), links_text, font=mono, fill=TEXT)
        d.text((rechts, y), betrag, font=mono, fill=TEXT, anchor="ra")
        y += 26
    d.line((RAND, y + 8, rechts, y + 8), fill=LINIE, width=1)
    y += 24
    d.text((RAND, y + 25), "SUMME", font=fett, fill=TEXT, anchor="lm")
    d.text((rechts, y + 25), euro(summe), font=gross, fill=GRUEN, anchor="rm")
    y += 50
    d.text((mitte, y + 10), "Bitte an der Kasse vorzeigen.", font=normal, fill=GRAU, anchor="mt")
    d.rectangle((0, 0, BREITE - 1, hoehe - 1), outline=LINIE)
    return bild


def speichern(bild: Image.Image, pfad: Path) -> Path:
    """Speichert den Bon; das Format ergibt sich aus der Endung (.png, .jpg)."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    bild.save(pfad)
    return pfad
