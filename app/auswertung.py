"""Grafische Auswertung einer Pfandsitzung (Lastenheft: „Grafische Zusammenfassung der Sitzung“)."""

from __future__ import annotations

from pathlib import Path

from matplotlib.figure import Figure

from app.erkennung import ANZEIGENAMEN

PFANDGRUPPEN = ["dose", "einweg_plastik", "bierflasche", "mehrweg"]
FARBE = "#1f6f54"  # wie die Oberfläche
GRAU = "#8a9690"


def diagramm(anzahl_je_klasse: dict[str, int], pfandtabelle: dict[str, float]) -> Figure:
    """Balken: Anzahl je Pfandgruppe, darüber der Betrag. Gibt eine Matplotlib-Figure zurück."""
    namen = [ANZEIGENAMEN[k] for k in PFANDGRUPPEN]
    anzahl = [anzahl_je_klasse.get(k, 0) for k in PFANDGRUPPEN]
    betraege = [n * pfandtabelle[k] for n, k in zip(anzahl, PFANDGRUPPEN, strict=True)]
    summe = sum(betraege)

    fig = Figure(figsize=(6.4, 4), dpi=100)
    ax = fig.add_subplot()
    balken = ax.bar(namen, anzahl, color=FARBE, width=0.6)
    for b, n, betrag in zip(balken, anzahl, betraege, strict=True):
        text = f"{n} Stück · {betrag:.2f} €".replace(".", ",") if n else "keine"
        ax.annotate(text, (b.get_x() + b.get_width() / 2, n), ha="center", va="bottom", xytext=(0, 4),
                    textcoords="offset points", fontsize=10, color="#1d2b25" if n else GRAU)
    ax.set_title(f"Abgegebenes Leergut – Summe {summe:.2f} €".replace(".", ","), fontsize=13, loc="left")
    ax.set_ylabel("Anzahl")
    ax.set_ylim(0, max([*anzahl, 1]) * 1.25)
    ax.yaxis.get_major_locator().set_params(integer=True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#c9d3ce")
    ax.tick_params(colors="#4a5a53")
    ax.grid(axis="y", color="#e4ebe8")
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig


def speichern(fig: Figure, pfad: Path) -> Path:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(pfad)
    return pfad
