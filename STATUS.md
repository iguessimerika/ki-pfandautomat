# Status

Zuletzt aktualisiert: 2026-12-15

## Stand Modell und Automat (12.12.2026)

**Automat zum Ausprobieren:** `git pull`, dann `py -3.12 pfandautomat.py` (TensorFlow nötig). Modelle im Repo unter `modell/`:
- `pfand_modell.keras` = Hauptmodell **V6** (val 95,0 %; Dose 92,3 %, Einweg 91,7 %, Bier 100 %, Mehrweg 94,4 % auf zwei ungesehenen Flaschen, Kein Pfand 90,9 %, Nichts 100 %). Versuche V1–V6 mit Änderung und Grund in `modell/versuche.csv`. V6 = V5 + 5 neue Mehrweg-Flaschen (3 Glas, 2 Mehrweg-PET).
- `logo_modell.keras` = **Logo-Modell** mit 3 Klassen (kein Logo / Logo auf Dose / Logo auf Flasche), Endmodell mit allen 15 Logo- und 18 „kein Logo“-Gegenständen. Messung V4 auf ungesehenen Gegenständen: Pfandlogo ja/nein 92,1 %, Flasche 90 %, Dose 73 % (nur 4 Dosen). Logo sicher erkannt → 0,25 €.

**Bedienung:** Gegenstand 1–2 s normal vor die Kamera halten, bei Einweg (Dose/Plastikflasche) dann das Pfandlogo ins gelbe Quadrat. Nach „angenommen“ wegnehmen, dann den nächsten. Bleibt er hängen: Enter. Ob Dose oder Flasche, entscheiden Logo-Modell und Hauptmodell (Bilder vor der Nahaufnahme) gemeinsam.

**GUI-Test Manuel 12.12. (zu Hause):** 2 Dosen, 2 Einweg-Flaschen, 2 Mehrweg-Flaschen – alle richtig gebucht (1,30 €). Eine Kaugummidose (Plastik, kein Pfand) blieb „unsicher“ und wurde nicht gebucht. Grenzen: Einweg-PET ohne Logo von weiter weg wird oft Mehrweg (sieht gleich aus); Tomaten-Konservendose in val 2× als Mehrweg.

**Abschlusstest (Testsitzung T, 144 Bilder, mit V5):** 41 % – Testbilder meist aus großer Entfernung mit viel Raum im Bild, anders als die Trainingsbilder. Kommt ehrlich in die Doku („Trainingsdaten müssen zum Einsatz passen“).

## In Arbeit (hier anmelden, bevor du Dateien änderst)

| Wer | Was | Dateien | Seit |
| --- | --- | --- | --- |
| | | | |

## Aufträge an die KIs (Stand 19.11.2026)

Jede KI arbeitet die Aufträge mit ihrem Kürzel ab, meldet sich vorher unter „In Arbeit“ an und hakt danach ab. Grundlage ist der Zeitplan im Drehbuch (`dokumente/Drehbuch_Pfandautomat_v1.0.pdf`).

**KI-Katha (für Katharina), bis 20.11.2026**

- [x] `daten/objektliste.csv` anlegen, Spalten `objekt,klasse,beschreibung,nur_test`. Pro Klasse O01–O12, dabei O11 und O12 mit `nur_test = ja`. Für `nichts` Umgebungen U01–U12. Beschreibung kurz, z. B. „Energy-Drink-Dose 0,25 l, blau-silber“. Die Gegenstände nennt Katharina.
- [x] ~~Katharina eine Liste geben, welche Gegenstände pro Klasse noch fehlen (Ziel: 12 je Klasse).~~ Entfällt seit 25.11.: keine feste Objektliste mehr, siehe ENTSCHEIDUNGEN.md.
- [ ] Probelauf an Katharinas Laptop begleiten: `python skripte/aufnahme.py --klasse dose --serie S1 --person KL`, ca. 5 Bilder pro Klasse. Schärfewerte und Probleme als Eintrag ins KI-LOG, Probebilder danach löschen.

**KI-Erika (für Erika), bis 20.11.2026**

- [x] Mit Erika den gemeinsamen Cloud-Ordner für die Bilder festlegen. Den Pfad nach Erikas Bestätigung in `ENTSCHEIDUNGEN.md` eintragen. Er wird beim Aufnehmen mit `--datenordner` angegeben.
- [x] Erika daran erinnern, Katharina, Sita und Manuel im Repo als Collaborators einzuladen (GitHub → Settings → Collaborators).
- [x] Probelauf an Erikas Laptop begleiten: `python skripte/aufnahme.py --klasse mehrweg --serie S1 --person ER`, ca. 5 Bilder pro Klasse. Ergebnis ins KI-LOG, Probebilder danach löschen. (25.11., Probebilder und altes Protokoll gelöscht)
- [x] Danach (bis 01.12.2026): `skripte/aufteilung.py` planen, siehe Drehbuch Abschnitt 5. Fertig am 02.12. (Gruppen aus Datum + Person + Gegenstand pro Klasse, wie in ENTSCHEIDUNGEN.md), mit Testdaten geprüft, echter Lauf erst, wenn die Bilder da sind.

**KI-Manuel (für Manuel), bis 20.11.2026**

- [x] Probelauf an Manuels Laptop, Schärfegrenze in `aufnahme.py` anpassen (19.11., Grenze jetzt 70)
- [ ] Logo-Vortest (20–30 Fotos, Serie V)

## Wer fotografiert welche Klasse (Ziel: 136 Trainingsbilder pro Klasse, einfacher Modus seit 27.11.)

Damit nichts doppelt fotografiert wird. Bitte ergänzen, sobald es feststeht.

| Klasse | Wer | Stand |
| --- | --- | --- |
| `dose` | Katharina Lutzky | **fertig: 143 von 136** (02.12.: 7 Dosen, 105 Bilder; 09.12.: 3 neue Dosen Warsteiner, Spezi Energy, Monster an 4 Plätzen, 36 Bilder; dazu 2 alte S01-Bilder; 11 Gegenstände, `aufteilung.py --trocken`: train 117, val 26, test 0) |
| `einweg_plastik` | Manuel Herrmann | **fertig: 136 von 136** (02.12.) |
| `bierflasche` | Katharina Lutzky (F01, F02), Erika Rohrmeyer (F03, F04) | **fertig: 156 von 136** (10.12., je 6–7 Plätze). Katharina 84, Erika 72. |
| `mehrweg` | Katharina Lutzky, Manuel Herrmann (Gegenstände siehe unten) | **fertig: 144 von 136** (09.12.: Katharina 18, Manuel 18; 10.12.: Manuel 108 an 6 Plätzen). Je Flasche 48 Bilder. |
| `kein_pfand` | Erika Rohrmeyer, Katharina Lutzky und Sita Stojan gemeinsam am 03.12. über Erikas Laptop, Manuel Herrmann am 09.12. (Gegenstände siehe unten) | **fertig: 143 Bilder im Ordner** (107 vom 03.12., 36 von Manuel am 09.12.). Protokolle am 10.12. bereinigt, Protokolle und Bilder stimmen überein. |
| `nichts` | Erika Rohrmeyer, Katharina Lutzky und Sita Stojan gemeinsam über Erikas Laptop, jeder Platz nur unter einem Kürzel (Plätze siehe unten) | **fertig: 140 von 136** (09.12.: Katharina 45, Sita 45, Erika 50) |

### Gegenstände `kein_pfand` (03.12.2026)

Jeder Gegenstand wird nur unter einem Kürzel fotografiert (Gruppen in `aufteilung.py` = Datum + Person + Nummer). Was hier steht, ist im Training und darf nicht in die Testsitzung T. Für T andere Gegenstände nehmen. Festgelegt von Erika Rohrmeyer am 03.12.2026, Nummern nach der Aufnahme von Erika angegeben.

| Person | Kürzel | Gegenstände (Nummer am 03.12.) |
| --- | --- | --- |
| Erika Rohrmeyer | ER | F01 Marios Trinkflasche, F02 Spüli, F03 Seife, F04 Tasse, F05 Handy |
| Katharina Lutzky | KL | F01 Board Cleaner, F02 Sprühflasche, F03 Shaker, F04 Trinkflasche, F05 Tablet, F06 Eriks Flasche, F07 Marcus Flasche |
| Sita Stojan | SS | F01 true fruits, F02 Trinkflasche, F03 Medikamentverpackung, F04 Deodose, F05 Etui |
| Manuel Herrmann (09.12.) | MH | F01 Olivenöl-Glasflasche, F02 ja! H-Milch (Tetrapak), F03 Tomaten-Konservendose |

### Gegenstände `dose` (Katharina, KL)

Alle diese Dosen sind im Training und dürfen nicht in die Testsitzung T. Für T andere Dosen nehmen (zurückgelegt: Red Bull Peach Edition).

| Datum | Dosen |
| --- | --- |
| 25.11.2026 | 1 Dose (2 Bilder, Serie S1) |
| 02.12.2026 | F01–F07 (15 Bilder je Dose, 5 Plätze): Red Bull Sugarfree Cherry 0,33 l, Uludağ Gazoz 0,33 l, Red Bull Sugarfree 0,25 l, Sprite 0,33 l, rosa Dose mit „J“-Logo 0,33 l, Monster Ultra weiß 0,5 l, Coca-Cola 0,33 l |
| 09.12.2026 | F01 Warsteiner (gold, 0,5 l), F02 Spezi Energy (schwarz), F03 Monster Energy (orange); je 12 Bilder, 4 Plätze |

### Gegenstände `mehrweg` und `bierflasche` (09.12.2026)

Es gibt nur 3 Mehrwegflaschen. Damit dieselbe Flasche nicht unter verschiedenen Nummern läuft, hat jede Flasche bei **allen Personen dieselbe Nummer**. Diese Flaschen sind im Training und dürfen nicht in die Testsitzung T. Angaben von Erika Rohrmeyer am 09.12.2026.

| Klasse | Nummer | Flasche | Fotografiert von |
| --- | --- | --- | --- |
| `mehrweg` | F01 | Mate 1 | KL, MH |
| `mehrweg` | F02 | Mate 2 (Mio Mio) | KL, MH |
| `mehrweg` | F03 | Wasser | KL, MH |
| `bierflasche` | F01 | Guinness (Mehrweg, Kronkorken) | KL |
| `bierflasche` | F02 | Keiler (Bügelverschluss, siehe Hinweis) | KL |
| `bierflasche` | F03 | Bierflasche mit weißem Etikett (Kronkorken) | ER |
| `bierflasche` | F04 | Rotbier (Kronkorken) | ER |

### Plätze `nichts` (03.12. und 09.12.2026)

Jeder Platz nur unter einem Kürzel, je ca. 5 Bilder. Diese Plätze sind im Training, für die Testsitzung T andere Räume nehmen. Angaben von Erika Rohrmeyer am 03.12. und 09.12.2026. Eindeutig ist ein Platz über Datum + Person + Nummer.

| Person | Kürzel | Plätze (Datum: Nummer) |
| --- | --- | --- |
| Katharina Lutzky | KL | 03.12.: U01 Pinnwand im Klassenzimmer, U02 Beamerwand im Klassenzimmer, U03 vor dem Schrank / Feuerlöscher im Klassenzimmer, U04 Tür vom Klassenzimmer, U05 Fenster vom Klassenzimmer, U06 blaue Spinde im Flur, U07 orangener Glaskasten im Flur, U08 Pinnwand im Flur, U09 rote Schränke gegenüber von den Toiletten |
| Sita Stojan | SS | 03.12.: U01 rote Pinnwand im Flur, U02 Glastür zum Treppenhaus, U03 großer Glaskasten Bautechnik · 09.12.: U05 Exit-Schild bei Raum 124, U06 Pinnwand bei Tür zum Treppenhaus, U07 Bild vor Cafeteria, U08 Glastür Cafeteria, U09 Bild Vitrine Treppenhaus, U10 Klo bei Treppenhaus (Raucherschild) |
| Erika Rohrmeyer | ER | 09.12.: U01 Bau-Drauf-Plakat bei Raum 122, U02 Bauplan bei Raum 121, U03 vor Raum 122a (Stühle), U04 Briefkasten-Ecke vor Lehrerzimmer, U05 Büchertisch vor Sekretariat, U06 Treppenhaus Lehrerzimmer-Seite, U07 „Ausdruck der Woche“-Tafel im Klassenzimmer, U08 Wand Sekretariat, U09 Aufzug Treppenhaus Lehrerzimmer-Seite, U10 Fenster Treppenhaus Lehrerzimmer-Seite |

## Testsitzung T (10.12.2026)

**Fertig: 144 Testbilder, 24 pro Klasse.** Aufgenommen von Sita Stojan und Katharina Lutzky an Erikas Laptop, alle mit `--serie T`. **Kürzel: ER** (nicht SS, so vom Team entschieden), die Zeilen stehen also in `aufnahmeprotokoll_ER.csv`, Dateinamen `<klasse>_T_<Nr>_ER_<nnnn>.jpg`. Dateien und Protokoll geprüft: 144 zu 144, nichts doppelt.

| Klasse | Testgegenstände / Plätze (Nummer in Serie T) | Bilder | Hinweis |
| --- | --- | --- | --- |
| `dose` | F01 Red Bull (grüne Dose), F02 Fanta | 12 + 12, 2 Plätze | neu |
| `einweg_plastik` | F01 Freeway Eistee, F02 Frankenbrunnen | 12 + 12, 2 Plätze | neu |
| `bierflasche` | F01 = Trainingsflasche F03 (braun, weißes Etikett) | 24, 4 Plätze | **keine neue Bierflasche verfügbar.** F03 liegt bei `aufteilung.py` mit Standard-Seed 42 komplett in **val**, nicht in train (Trockenlauf geprüft, auch mit den Testbildern). Testwert für Bier daher etwas zu optimistisch. `aufteilung.py` muss mit Seed 42 laufen. |
| `mehrweg` | F01 Glas-Wasserflasche mit dunkelblauem Etikett | 24, 4 Plätze | neu, nur 1 Flasche |
| `kein_pfand` | F01 Teeschachtel (Minze), F02 schwarzer Thermobecher, F03 rote Trinkflasche „Upgrade your …“ (gehört Erik, nicht dieselbe wie KL F06), F04 Velo-Dose | je 6, 2 Plätze | neu |
| `nichts` | U01 Klassenzimmer neben Waschbecken, U03 Klassenzimmer Pinnwand neben Drucker, U04 Gang im Flur vor dem Klassenzimmer (blaue Spinde), U05 Kasten im Flur neben dem Klassenzimmer, U06 Whiteboard beim Lehrertisch | 5+5+5+4+5 | U02 (Fenster im Klassenzimmer) entfernt, weil gleicher Blick wie Trainingsplatz KL U05; Bilder in `sicherung_nichts_T_U02`. Die Plätze sind neu, liegen aber großteils im selben Klassenzimmer wie Trainingsplätze, Testwert für `nichts` daher eher zu optimistisch. |

Für die Doku: Bei `bierflasche` und `nichts` ist der Test nicht ganz unabhängig vom Training (siehe Hinweise), das als Grenze nennen.

## Offen (laut Zeitplan im Drehbuch)

| Aufgabe | Verantwortlich | Bis |
| --- | --- | --- |
| Gegenstände sammeln, `objektliste.csv` anlegen | Katharina Lutzky | 20.11.2026 |
| Repo, Cloud-Ordner und Ordnerstruktur einrichten | Erika Rohrmeyer | 19.11.2026 |
| `aufnahme.py` an den Laptop-Webcams testen (Skript ist geschrieben) | Manuel Herrmann, Erika Rohrmeyer | 20.11.2026 |
| Logo-Vortest (20–30 Testfotos) | Manuel Herrmann | 20.11.2026 |
| Probelauf: ca. 5 Bilder pro Klasse an jedem Laptop, danach löschen | alle | 20.11.2026 |
| Trainingssitzung S1–S6 zu Hause, S7/S8 im Unterricht | Katharina Lutzky, Erika Rohrmeyer, Manuel Herrmann | 27.11.2026 |
| Testsitzung T | Sita Stojan | 30.11.2026 |
| Aufteilung, Prüfung, Augmentation, Zählung | Erika Rohrmeyer, Katharina Lutzky | 01.12.2026 |

## Erledigt

| Datum | Was | Wer |
| --- | --- | --- |
| 15.12.2026 | Pfandbon als Bilddatei: Knopf „Als Bild speichern“ im Bon-Fenster (PNG/JPG, Speicherort frei wählbar), `app/bon_bild.py` | Katharina, KI-Katha |
| 10.12.2026 | Testsitzung T fertig: 144 Bilder (24 pro Klasse), Kürzel ER, Gegenstände siehe „Testsitzung T“ | Sita, Katharina, KI-Sita |
| 10.12.2026 | Protokolle ER/KL bereinigt (30 `kein_pfand`-Zeilen ohne Bild), `aufteilung.py` gruppiert `mehrweg`/`bierflasche` nach Flasche. Alle Klassen: Protokoll = Bilder | KI-Manuel |
| 10.12.2026 | `bierflasche` fertig: 156 Bilder (Katharina F01/F02, Erika F03/F04) | Katharina, Erika |
| 10.12.2026 | `mehrweg` fertig: 108 weitere Bilder an 6 Plätzen, zusammen 144, je Flasche 48 | Manuel |
| 09.12.2026 | `skripte/training.py` als Vorlage fürs Training vorbereitet (auf Wunsch von Manuel, damit der Zeitplan hält) | KI-Manuel |
| 09.12.2026 | `kein_pfand`: 36 Bilder mit 3 neuen Gegenständen (Olivenöl, Tetrapak, Konservendose) an 2 Plätzen, jetzt 143 Bilder im Ordner | Manuel |
| 09.12.2026 | `mehrweg`: 36 Bilder mit 3 Flaschen (Katharina 18, Manuel 18); Katharinas F04/F05 auf F01–F03 umbenannt, alte Protokollzeilen (KL `nichts` 02.12., ER Probe 25.11.) entfernt | Katharina, Manuel, Erika, KI-Erika |
| 09.12.2026 | `nichts` fertig: 140 von 136 (Sita 6 und Erika 10 neue Plätze) | Erika, Sita, KI-Erika |
| 09.12.2026 | `dose` fertig: 36 Bilder mit 3 neuen Dosen (Warsteiner, Spezi Energy, Monster orange) an 4 Plätzen, zusammen 143 von 136 | Katharina, Manuel |
| 02.12.2026 | `dose`: 105 Bilder mit 7 Dosen an 5 Plätzen, Nummern nach vergessenem `n` per Skript korrigiert | Katharina, KI-Katha |
| 04.12.2026 | Vergleich der Trainingsversuche in `modell_auswertung.py` (`--versuch`, Liste in `modell/versuche.csv`, Grafik und Tabelle für die Doku) | KI-Manuel |
| 04.12.2026 | `skripte/modell_auswertung.py`: grafische Auswertung des Modells mit den Testbildern (Konfusionsmatrix, Genauigkeit je Klasse mit Ziel 85 %, Konfidenz und Schwelle 80 %, Lernkurve, falsch erkannte Bilder, Zahlen für die Doku). Mit `--probe` schon ohne Modell ausprobierbar | KI-Manuel |
| 04.12.2026 | Oberfläche an Manuels Laptop getestet und optisch überarbeitet (Bon-Vorschau mit Auswertung) | KI-Manuel |
| 02.12.2026 | `kein_pfand`: 18 Bilder im einfachen Modus aufgenommen | Erika |
| 02.12.2026 | Oberfläche des Pfandautomaten (`pfandautomat.py`, `app/`): Kamerabild, Erkennung mit Schutz vor Doppelzählung, Guthaben, Liste, Stornieren, Bon, Neue Sitzung, Auswertung als Diagramm. Läuft schon ohne Modell (Simulation) und mit Platzhalter-Logik | KI-Manuel |
| 02.12.2026 | `skripte/aufteilung.py` geschrieben (train/val/test, ganze Gegenstände in val, Übersicht was pro Klasse fehlt), Tests in `skripte/test_aufteilung.py` | KI-Erika |
| 27.11.2026 | Einfacher Aufnahmemodus in `aufnahme.py`, Anpassungen dokumentiert (`dokumente/Anpassungen_Drehbuch.md`) | KI-Manuel |
| 26.11.2026 | `einweg_plastik` S2, S3, S6 aufgenommen (je 7 Flaschen, zu Hause) | Manuel |
| 25.11.2026 | `einweg_plastik` S7 fertig (16/16) und S8 (16/16) | Manuel |
| 25.11.2026 | Gegenstände pro Tag nummeriert (F01, F02 …) statt fester Objektliste, `aufnahme.py` angepasst | KI-Manuel |
| 25.11.2026 | `dose`: 9 Dosen vorhanden (8 fürs Training, Red Bull Peach für den Test). Seit 25.11. ohne feste Nummern, pro Tag F01, F02 … | Katharina, KI-Katha |
| 25.11.2026 | Ein Protokoll pro Person (`aufnahmeprotokoll_<Kürzel>.csv`), `aufnahme.py` angepasst | KI-Manuel |
| 19.11.2026 | `einweg_plastik` S7: 12 von 16 Bildern (O01–O06), seit 25.11. im Cloud-Ordner | Manuel |
| 20.11.2026 | Geänderte `einweg_plastik`-Liste (O01–O06 = Manuels fotografierte Flaschen) von Katharina bestätigt | Katharina, KI-Katha |
| 18.11.2026 | Drehbuch zur Bilderstellung überarbeitet | Team |
| 19.11.2026 | Uni-Brain-Dateien angelegt | KI-Manuel |
| 19.11.2026 | `skripte/aufnahme.py` geschrieben (ohne Webcam getestet) | KI-Manuel |
| 19.11.2026 | Lastenheft v1.0 und Drehbuch v1.0 als PDF unter `dokumente/` abgelegt | KI-Katha |
| 19.11.2026 | `daten/objektliste.csv` als Gerüst angelegt (72 Zeilen, Beschreibungen noch leer) | KI-Katha |
| 19.11.2026 | `daten/objektliste.csv` mit geplanten Gegenständen gefüllt (gängige Produkte in Deutschland, noch nicht gesammelt) | KI-Katha |
| 19.11.2026 | Katharina, Sita und Manuel als Collaborators im Repo eingeladen | Erika |
| 19.11.2026 | Cloud-Ordner `ki-pfandautomat-bilder` (OneDrive) angelegt, freigegeben und in `ENTSCHEIDUNGEN.md` eingetragen | Erika, KI-Erika |
