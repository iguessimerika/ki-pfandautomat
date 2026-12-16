# Pfandautomat mit Bilderkennung – Abgabe

Team: Erika Rohrmeyer, Katharina Lutzky, Sita Stojan, Manuel Herrmann (WIV2)
Repository: https://github.com/iguessimerika/ki-pfandautomat (die ZIP enthält alle Dateien daraus, ohne Git-Verlauf)

Ein virtueller Pfandautomat: Man hält eine Dose oder Flasche vor die Webcam, ein selbst trainiertes Modell
erkennt die Pfandgruppe, das Programm bucht den Pfand und gibt am Ende einen Pfandbon mit Diagramm aus.

## Installation

Python 3.12 (TensorFlow läuft nur bis Python 3.12), dann im Projektordner:

    py -3.12 -m pip install -r requirements.txt tensorflow

## Starten

    py -3.12 pfandautomat.py               Automat mit Webcam und den trainierten Modellen
    py -3.12 pfandautomat.py --simulation  ohne Kamera und ohne Modell (Tasten 1–5, 0, u)

Bedienung: Gegenstand nah vor die Kamera halten, bei Einweg (Dose, Plastikflasche) das Pfandlogo in das gelbe
Quadrat. Nach „angenommen“ den Gegenstand wegnehmen, dann den nächsten. Am Ende „Pfandbon drucken“.

## Inhalt

| Ordner / Datei | Inhalt |
| --- | --- |
| `skripte/aufnahme.py` | Erstellung der Bilddaten: Webcam-Aufnahme mit Protokoll (Klasse, Gegenstand, Platz, Person) |
| `skripte/aufteilung.py` | Aufbereitung: Aufteilung in Training/Validierung/Test nach ganzen Gegenständen |
| `skripte/training.py` | Training des Hauptmodells (MobileNetV2, Transfer Learning, Augmentation, Fine-Tuning) |
| `skripte/logo_training.py` | Training des Logo-Modells (Pfandlogo auf Dose / Flasche / kein Logo) |
| `skripte/modell_auswertung.py` | Evaluation: Accuracy, Precision, Recall, F1, Konfusionsmatrix, Lernkurven, Fehlbilder |
| `skripte/test_*.py`, `app/test_app.py` | automatische Tests (`py -3.12 -m unittest app.test_app` und `py -3.12 -m unittest discover -s skripte`) |
| `pfandautomat.py`, `app/` | Anwendungsprogramm (Tkinter-Oberfläche, Ablauf, Auswertung, Pfandbon) |
| `modell/pfand_modell.keras` | trainiertes Hauptmodell (Version V6) |
| `modell/logo_modell.keras` | trainiertes Logo-Modell |
| `modell/klassen.json` | Zuordnung Modellausgabe → Bildklasse, Pfandbeträge, Schwellen |
| `modell/training_*.json`, `modell/training_verlauf_*.csv` | Einstellungen und Verlauf (Accuracy/Loss je Epoche) aller Versuche |
| `modell/versuche.csv` | alle Trainingsversuche mit Änderung, Grund und Ergebnis |
| `daten/objektliste.csv` | Liste der Gegenstände aus der Planung |
| `dokumente/` | Lastenheft, Drehbuch und Anpassungen am Drehbuch |
| `STATUS.md`, `ENTSCHEIDUNGEN.md`, `KI-LOG.md` | Projektstand, Entscheidungen im Team und Arbeitsprotokoll |
| `KI-REGELN.md`, `CLAUDE.md`, `AGENTS.md` | Regeln für die KI-Assistenten, mit denen wir im Repo gearbeitet haben |

Die Bilddaten sind laut Aufgabenstellung nicht enthalten. Die Skripte erwarten sie im gemeinsamen Ordner
(`--datenordner`), Aufbau: `originale/<klasse>/`, `split/train|val|test/<klasse>/`, `logo/originale/<klasse>/`.

## Evaluation wiederholen

    py -3.12 skripte/modell_auswertung.py --datenordner "<Bilderordner>" --teil val
    py -3.12 skripte/modell_auswertung.py --datenordner "<Bilderordner>" --teil test
