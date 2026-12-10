# Entscheidungen

Was hier steht, gilt für alle. Grundlage: Lastenheft v1.0 (12.11.2026) und Drehbuch zur Bilderstellung (18.11.2026). Neue Einträge nur nach Bestätigung durch ein Teammitglied, mit Datum und Namen.

## Klassen (Hauptmodell)

| Ordnername | Klasse | Pfand |
| --- | --- | --- |
| `dose` | Dose | 0,25 € |
| `einweg_plastik` | Einweg-Plastikflasche | 0,25 € |
| `bierflasche` | Bierflasche (Glas, braun) | 0,08 € |
| `mehrweg` | Mehrweg-Flasche (Glas) | 0,15 € |
| `kein_pfand` | Kein Pfand | 0,00 € |
| `nichts` | Nichts | – |

Optional Logo-Modell: `dpg_logo`, `mehrweg_logo`, `kein_logo`.

**Logo-Modell (10.12.2026, Manuel Herrmann):** „Pfand ist Pfand“ – ist das Einweg-Pfandlogo im Quadrat in der Bildmitte sicher erkannt (≥ 80 %), bucht der Automat 0,25 €, egal was das Hauptmodell sagt (Dose oder Einweg entscheidet das Hauptmodell, beides 0,25 €). Nur zwei Klassen: `dpg_logo`, `kein_logo` (`mehrweg_logo` entfällt, kaum Flaschen haben es). Anlass: Milbona-Milchgetränk mit Pfandlogo wurde vom Hauptmodell sicher als Kein Pfand erkannt. Training mit `skripte/logo_training.py`, Bilder unter `logo/originale/` im Cloud-Ordner.

Abgrenzungen: Saft und Milch in PET → `einweg_plastik`. Mehrweg-PET wird nicht aufgenommen. Grüne Bierflaschen sind nicht im Datensatz. Bügelflaschen → `mehrweg`.

## Vereinfachte Aufnahme (ab 27.11.2026)

Bestätigt von Manuel Herrmann, Katharina Lutzky und Erika Rohrmeyer (27.11.2026). Begründung siehe `dokumente/Anpassungen_Drehbuch.md`.

- Statt der 8 festen Serien gibt es den **einfachen Modus** (`--serie E`, Standard in `aufnahme.py`). Ziel: **136 Trainingsbilder pro Klasse**, alle Personen und Serien zusammen. Bereits aufgenommene Serien-Bilder (S1–S8) zählen mit.
- **Gegenstand groß im Bild:** ca. 25–40 cm vor der Kamera, etwa so groß wie der grüne Rahmen in der Bildmitte.
- **Haltungen reihum**, das Skript sagt sie an: gerade in der Hand → schräg oder gedreht in der Hand → ohne Hand (stehend oder liegend). Danach nächster Gegenstand.
- **Platz wechseln:** spätestens nach 20 Bildern (bei `nichts` nach 5) Laptop woanders hinstellen oder umdrehen, im Skript `w` drücken. Ziel sind möglichst viele verschiedene Hintergründe, ohne etwas aufzubauen. Nach `w` springt das Skript wieder auf F01, damit dieselben Gegenstände dieselben Nummern behalten. Neue Gegenstände mit `n` auf eine freie Nummer schalten. Ausnahme `nichts`: Jeder Platz ist eine eigene Umgebung, deshalb nimmt das Skript beim Start und nach `w` automatisch die nächste heute noch freie U-Nummer (ab 04.12.2026).
- **Licht:** wird nicht mehr gezielt eingerichtet, Helligkeitsunterschiede kommen über die Augmentation.
- **`nichts`:** viele kurze Aufnahmen in möglichst vielen Räumen: nur Hintergrund, leere Hand, Person ohne Gegenstand.
- **Vielfalt:** ca. 10–15 verschiedene Gegenstände pro Klasse, Marke egal, passend zur Klasse.
- **Testsitzung** (`--serie T`, 24 Bilder pro Klasse) läuft ebenfalls im einfachen Modus, mit Gegenständen, die in keinem Trainingsbild vorkommen. Die Testsitzung macht Sita Stojan.
- Im Protokoll stehen bei `E`/`T` nur noch Platz (Spalte `hintergrund`), Ausrichtung und Haltung, Licht/Perspektive/Abstand sind „-“.

## Bilddaten

- Aufnahme mit `aufnahme.py` (OpenCV) über die Laptop-Webcams, 640 × 480 Pixel, JPG.
- 160 Originale pro Klasse: 136 Trainings-/Validierungsbilder (einfacher Modus `E`, ältere Bilder aus S1–S8) + Testsitzung T (24 Bilder).
- Gegenstände pro Aufnahmetag (ab 25.11.2026, Abweichung vom Drehbuch): Keine feste Liste mehr, weil in der Schule immer andere Flaschen und Dosen da sind. Wer aufnimmt, nummeriert die Gegenstände, die er an diesem Tag vor sich hat: F01, F02 … (bei `nichts` Umgebungen U01, U02 …), egal welche Marke. Eindeutig ist ein Gegenstand über Datum + Person + Nummer (stehen im Protokoll). Innerhalb eines Tages bleibt F01 derselbe Gegenstand. Pro Serie möglichst viele verschiedene Gegenstände.
- Validierung: `aufteilung.py` gruppiert nach Datum + Person + Gegenstand und nimmt pro Serie die Bilder ganzer Gegenstände in die Validierung, nie einzelne Bilder.
- Ausnahme `mehrweg` und `bierflasche` (ab 09.12.2026): Hier haben alle dieselben Flaschen mit fester Nummer fotografiert (siehe STATUS.md). `aufteilung.py` gruppiert diese beiden Klassen deshalb **nach Flasche** (Klasse + Nummer), nicht nach Person, damit eine Flasche immer ganz in train oder ganz in val liegt. Folge: Bei 3 Mehrwegflaschen ist val genau eine Flasche, der Wert für `mehrweg` schwankt also stärker. (Vorschlag von KI-Erika, bestätigt von Manuel Herrmann, 09.12.2026.)
- Die Keiler-Flasche (`bierflasche` F02, Bügelverschluss) bleibt in `bierflasche`, obwohl Bügelflaschen eigentlich 0,15 € Pfand haben. Grund: zu wenig Zeit für Verschieben und Nachfotografieren. In der Doku wird das als Grenze genannt: Das Modell ordnet Bügelflaschen eher als Bier (0,08 €) ein. (Entscheidung Manuel Herrmann, 10.12.2026.)
- Testsitzung: Sita nimmt Gegenstände, die in keinem Trainingsbild vorkommen. Da die Flaschen sowieso wechseln, reicht es, keine bereits fotografierte Flasche zu verwenden.
- Ältere Bilder mit O-Nummern (Manuel, `einweg_plastik` S7 am 19.11. und S8 am 25.11.) bleiben gültig, die O-Nummer gilt dort als Gegenstand dieses Tages. Bei S8 vom 25.11. stimmen die Nummern nicht sicher mit den Flaschen überein, diese 16 Bilder deshalb nur ins Training.
- `daten/objektliste.csv` wird zum Fotografieren nicht mehr gebraucht und bleibt nur als Ideensammlung, welche Gegenstände in eine Klasse passen.
(Bestätigt von Manuel Herrmann, 25.11.2026, auf Wunsch des Teams.)
- Aufteilung 70 / 15 / 15 = 112 / 24 / 24 pro Klasse, **vor** der Augmentation.
- Augmentation nur auf `train/`: Hauptmodell ×3, Logo-Modell ×2. Kein Farbton-Wechsel, keine Graustufen, kein vertikales Spiegeln.
- Dateiname: `<klasse>_<serie>_<objekt>_<kürzel>_<nr>.jpg`, z. B. `dose_S03_F05_ER_0012.jpg`. Varianten: `..._aug2.jpg`.
- Personenkürzel: ER, KL, SS, MH.
- Protokoll: ein eigenes Protokoll pro Person im Datenordner (also im Cloud-Ordner neben `originale/`): `aufnahmeprotokoll_ER.csv`, `aufnahmeprotokoll_KL.csv`, `aufnahmeprotokoll_MH.csv`, `aufnahmeprotokoll_SS.csv`. Jede Datei schreibt nur ein Laptop, dadurch gibt es keine OneDrive-Konflikte. `aufnahme.py` wählt die Datei über `--person` und zählt für die Anzeige alle Protokolle zusammen. `aufteilung.py` führt sie später zusammen. Logo-Modell genauso unter `logo/`. Spalten: `dateiname,klasse,serie,objekt,hintergrund,licht,perspektive,abstand,ausrichtung,haltung,person,datum,split`. (Bestätigt von Manuel Herrmann, 25.11.2026, Antwort auf die FRAGE von KI-Erika vom 19.11.)

## Speicherort der Bilder (bestätigt von Erika Rohrmeyer, 19.11.2026)

- Gemeinsamer Cloud-Ordner: OneDrive-Ordner `ki-pfandautomat-bilder`. Besitzerin ist Erika Rohrmeyer, freigegeben für Katharina Lutzky, Sita Stojan und Manuel Herrmann.
- Jede Person synchronisiert den Ordner lokal und gibt ihn bei der Aufnahme mit `--datenordner` an. Der lokale Pfad ist an jedem Laptop anders. Beim Schulkonto heißt der OneDrive-Ordner „OneDrive - Rudolf-Diesel-Fachschule - Nürnberg“, z. B. bei Erika:
  `python skripte/aufnahme.py --klasse mehrweg --serie S1 --person ER --datenordner "C:\Users\erika\OneDrive - Rudolf-Diesel-Fachschule - Nürnberg\ki-pfandautomat-bilder"`
  Eigenen Pfad finden: im Explorer Rechtsklick auf den Ordner → „Als Pfad kopieren“. Anführungszeichen nicht vergessen (Leerzeichen im Pfad).
  Wer den Ordner über „Verknüpfung zu ‚Meine Dateien‘ hinzufügen“ einbindet, bekommt ihn mit vorangestelltem Besitzernamen, z. B. bei Manuel: `C:\Users\mh450\OneDrive - Rudolf-Diesel-Fachschule - Nürnberg\Rohrmeyer Erika's files - ki-pfandautomat-bilder`.

## Technik (aus dem Lastenheft)

Python 3, TensorFlow (Transfer Learning), OpenCV, NumPy, Pillow, Matplotlib, Tkinter, VSCode, GitHub. Schwellenwert für sichere Erkennung: 80 %.
