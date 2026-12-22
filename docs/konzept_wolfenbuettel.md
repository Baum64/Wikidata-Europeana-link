# Konzept: Bauwerke und GLAM-Einrichtungen in Wolfenbüttel – Lückenanalyse und QuickStatements

Stand: 20.12.2026 – umgesetzt als `python -m glamsync denkmale` (Beschreibung und Ergebnis im README,
Abschnitt „Baudenkmale und GLAM einer Gemeinde in Niedersachsen“); erster Lauf für Wolfenbüttel, nichts eingespielt.

Abweichungen von diesem Konzept bei der Umsetzung:
- IDs nur aus den Wikipedia-Listen, ergänzt um Gruppen-Verweise der Datensätze und (`--osm`) OSM-IDs; der
  OAI-Vollabzug (`--ids-from oai`) ist nicht gebaut.
- Gruppen-IDs der zehn Innenstadt-Ensembles stehen nicht auf den Ensembleseiten; die Gruppe ergibt sich aus der
  Mehrheit der Zeilen einer Seite (`groups/linkDda` der Einzeldatensätze).
- P84 (Architekt) nicht gebaut: die Wolfenbütteler Datensätze enthalten keine Personen. P571 fast nie möglich
  (1.348 von 1.390 ohne Datierung, sonst meist Spannen).
- OSM-Kennungen (P11693/P10689/P402) werden eingetragen (Nutzer 20.12.); sonst dient OSM nur zur Verknüpfung.
- Wohnhäuser und Gastronomie werden bei der Neuanlage zurückgestellt (Nutzer 20.12.), eigene Datei.
- Zusätzliche Prüfregeln nach dem ersten Lauf: Artikel-Link mit anderem Namen > 50 m (Pächterhaus → Schloss
  Salzdahlum), Freiflächen mit Gebäude-Item in der Fläche (Park Gut Linden), Ortsnamen zählen nicht beim
  Namensvergleich, gleiche Hausnummer bei abweichender Schreibung der Straße (Reichstraße/Reichsstraße).

Stadt: Wolfenbüttel (Q4122), Landkreis Wolfenbüttel, Niedersachsen.

## 1. Lückenanalyse (Stand 20.12.2026)

### 1.1 Wikidata heute

Items mit P131 = Q4122: **166** (Kirchengebäude 16, Ortsteile 10, Museen 7, Schulen 4 …).

| Eigenschaft | Items | Anteil |
|---|---:|---:|
| P625 Koordinate | 149 | 90 % |
| P18 Bild | 91 | 55 % |
| P373 Commons-Kategorie | 87 | 52 % |
| P2671 Google-KG | 58 | 35 % |
| P856 Website | 43 | 26 % |
| P6375 Adresse | 41 | 25 % |
| P227 GND | 35 | 21 % |
| **P1435 Schutzstatus** | **21** | 13 % |
| P10689 / P11693 / P402 OSM | 15 / 11 / 5 | |
| P791 ISIL | 12 | |
| **P7900 ADABweb-ID** | **10** | 6 % |
| P84 Architekt | 9 | |
| P149 Baustil | 8 | |

### 1.2 Baudenkmale: Denkmalatlas ↔ Wikidata

Grundlage: die 11 Wikipedia-Listen „Liste der Baudenkmale in Wolfenbüttel(-Ortsteil)“ und die 10 Seiten „Baudenkmalensemble …“ (Stand der Listen April 2026, Quelle laut Listen: Denkmalatlas Niedersachsen).

| | Zahl |
|---|---:|
| Tabellenzeilen | 1.342 |
| verschiedene Objekt-IDs (= ADABweb-ID, P7900) | 1.287 |
| Gruppen-IDs („Gruppe baulicher Anlagen“, `* ID …`) | 69 |
| **davon in Wikidata mit P7900** | **7 Objekte, 0 Gruppen (0,5 %)** |
| Zeilen mit `Wikidata=` | 16 (15 Items) – **12 davon ohne P7900** |
| Zeilen mit Bild (Commons) | 577 |
| Zeilen mit Commons-Kategorie | 83 |

Koordinatenprobe: 74 Wikidata-Items ohne P7900 liegen ≤ 40 m von einem Denkmalpunkt. Nach Sichtung sind etwa 25 echte Treffer (Kirchen, Lessinghaus, Zeughaus, Kleines Schloss, Bankhaus Seeliger, Jüdischer Friedhof, Große Kirchstraße 15, Reichsstraße 3 …). Der Rest sind **Fehltreffer, die das Konzept ausdrücklich abfangen muss**:

- Ensembles (Q18410589 „Baudenkmalensemble Alte Heinrichstadt“ usw.) liegen auf demselben Punkt wie ein Einzelobjekt → gehören zur **Gruppen-ID**, nicht zum Einzelobjekt.
- Einrichtungen teilen den Punkt mit ihrem Gebäude: HAB (Q663820), Landesarchiv (Q2324767), Gymnasium im Schloss, Bundesakademie → P7900 gehört an das **Gebäude-Item**, nicht an die Organisation.
- Ausstattung (Orgeln, Kanzel, Taufbecken, Epitaph in der Marienkirche), Ortsteil-Items, Denkmäler/Plastiken neben Gebäuden.

### 1.3 GLAM-Einrichtungen: ISIL-Verzeichnis ↔ Wikidata

ISIL-Verzeichnis, Ort Wolfenbüttel: 19 Einträge, davon 16 Einrichtungen (3 sind ZDB-Lizenzpakete). 11 sind in Wikidata mit P791 verknüpft.

| Lücke | Befund | Vorschlag |
|---|---|---|
| Bürger Museum Wolfenbüttel (DE-MUS-140123) | kein Item | Neuanlage vorschlagen |
| Stadtbücherei Wolfenbüttel (DE-2787) | kein Item | Neuanlage vorschlagen |
| Gärtnermuseum Q138673960 | kein de-Label, kein P791 (DE-MUS-065225), steht auf Denkmal 33887059 (Neuer Weg 33) | Lde, Dde, P791; Gebäude über P276 |
| Museum Wolfenbüttel Q142291818 | nur P31 + P227; Dachmarke für Schloss Museum + Bürger Museum | P17, P131, P527 (prüfen) |
| Stadtarchiv Q134613969, Kreisarchiv Q134613965 | nur P276 Q4122, kein P131 | keiner: P31 ist Depositum (Q1191724), also Bestände im Landesarchiv, keine Einrichtungen (beim Umsetzen festgestellt) |
| HAB-Museum (DE-MUS-162514) | Museums-ISIL der HAB nicht in Wikidata | zweite P791 an Q663820 oder eigenes Item – Entscheidung offen |
| NLA Dienstbibliothek (DE-Wo1) | Teil von Q2324767 | nur Bericht |
| Heimathaus Alte Mühle Schladen Q76636534 | **P131 falsch** (Q4122 statt Schladen Q630264 / Schladen-Werla Q1462109) | Korrekturpaar in Prüfdatei |
| Lessinghaus Q1820936 | keine P856 | über `websites` |
| Europeana P7704 | nur HAB verknüpft | über `organisations` / `compare` |

Nur in OSM (ohne Wikidata-Tag): KuBa Kulturhalle, WOW! Wissensort, Prinzenpalais, KKK Klein Kunst Kabarett, Heimatstube Ahlum, Art Galerie – erst prüfen, ob ein Item fehlt.

### 1.4 OpenStreetMap

Im Stadtgebiet (Overpass, Fläche `wikidata=Q4122`): 321 Objekte mit `heritage=4` + `heritage:operator=nld`, aber nur **20 mit `heritage:ref`** (alle in den Wikipedia-Listen) und 8 mit `ref:nld`; 15 Denkmal-Objekte tragen `wikidata=*`. OSM liefert also vor allem Umrisse und Hausnummern, kaum IDs.

## 2. Datenquellen

| Quelle | Inhalt | Zugang | Lizenz | Verwendung |
|---|---|---|---|---|
| **Denkmalatlas Niedersachsen (NLD)** | ADABweb-ID, Name, Adresse, Gemeinde/Ortsteil, Bautyp, Rechtsstatus (Einzeldenkmal / Gruppe), Bedeutungen, Gruppe (gId), Datierung, Personen mit Rolle, Punkt + Fläche (EPSG:25832), Bilder | `/viewer/metadata/{ADABweb-ID}/` → 301 auf UUID; DenkXweb `/viewer/metsresolver?id={uuid}`; Vollabzug über OAI-PMH (`oai_dc`, ~123.000 Sätze, ohne Sets) | Metadaten **CC0**; Texte (Beschreibung, Begründung) und Bilder **CC BY-SA 4.0** | **Hauptquelle** für P7900, P1435, P625, P6375, P571, P2868 |
| Wikipedia-Listen | ID, Name, Adresse, NS/EW, Bild, Commonscat, `Wikidata=` | `action=raw`, Vorlage `Denkmalliste Niedersachsen Tabellenzeile` | CC BY-SA (Fakten aus Denkmalatlas) | **Startliste der IDs**, vorhandene QID-Verknüpfungen, Commons-Bild und -Kategorie |
| OpenStreetMap | Umrisse, Hausnummern, `heritage:ref`, `wikidata` | Overpass | ODbL – **keine Werte übernehmen** (wie im EU-Konzept) | nur Abgleich (Adresse/Fläche), optional OSM-ID (P10689/P11693) |
| ISIL-Verzeichnis | Einrichtungen, Standort, ISIL | schon in `glamsync/sources/registry.py` | CC0 | GLAM-Lücken (1.3) |
| Wikimedia Commons | Kategorien, `{{Baudenkmal Niedersachsen}}` | API | – | P18, P373 |
| GND, Europeana | schon im Projekt | | | P227, P7704 |

**Lizenzregel:** Aus dem Denkmalatlas nur die CC0-Metadaten übernehmen, nie Beschreibungs- oder Begründungstext. Die DenkXweb-Angabe `<licence>CC BY-SA 4.0</licence>` gilt nach den Nutzungsbedingungen für Texte und Bilder. Vor einem Lauf über Wolfenbüttel hinaus beim NLD bestätigen lassen (siehe Notiz vom 25.11.).

## 3. Datenmodell (an vorhandene Praxis angelehnt)

Muster: Schloss Wolfenbüttel (Q2244232); dieselbe Form tragen 1.932 P1435-Aussagen mit Quelle Denkmalatlas.

```
Q…  P7900  "33869530"
Q…  P1435  Q126050321                       # Baudenkmal in Niedersachsen
       P2868  <Bautyp-QID>                   # aus buildingType, z. B. Q751876 Schloss
       P1013  Q126052742                     # geschichtliche Bedeutung (Denkmalschutz)
       P1013  Q126052766                     # städtebauliche Bedeutung
       P1013  Q126055546                     # künstlerische Bedeutung
       P1013  Q126086163                     # wissenschaftliche Bedeutung
       P1810  "Schloss"                      # Name im Denkmalatlas
       S248   Q82981060                      # Denkmalatlas Niedersachsen
       S7900  "33869530"
       S813   +2026-12-20T00:00:00Z/11
```

- Rechtsstatus „Gruppe baulicher Anlagen (§ 3 Abs. 3 NDSchG)“: Gruppen-Item (P31 Q1497375 Bauensemble) bekommt die Gruppen-ID; Einzelobjekte bekommen P361 → Gruppen-Item. Ein Bestandteil einer Gruppe ist kein Einzeldenkmal: P1435 trotzdem Q126050321, aber mit Qualifikator P2868 entsprechend `legalState` (Zuordnung in der Mapping-Tabelle festlegen).
- Einrichtungen bekommen **kein** P7900. Stattdessen P276 (oder P466 am Gebäude) zum Gebäude-Item; fehlt es, wird es vorgeschlagen.
- Alte Werte nie überschreiben: P1435 = Q811165 (Baudenkmal, allgemein) nur im Bericht nennen.

## 4. Codekonzept

Neues Kommando im bestehenden Paket, gleiche Bausteine wie `registry`, `locations` und `neuanlage`:

```
python -m glamsync denkmale --gemeinde Q4122 [--ids-from wikipedia|oai] [--osm] [--neuanlage]
python -m glamsync registry --source isil --gemeinde Q4122   # GLAM-Teil, vorhandene Logik eingeschränkt
```

`--gemeinde` hält das Kommando allgemein: Wolfenbüttel ist der erste Lauf, andere niedersächsische Gemeinden folgen ohne Codeänderung.

### 4.1 Module

| Datei | Aufgabe |
|---|---|
| `glamsync/sources/denkmalatlas.py` | `resolve_uuid(adabweb_id)` über den 301-Redirect; `fetch_denkxweb(uuid)` → `Monument`; `harvest_oai(gemeinde)` für den Vollabzug (Token 3 Tage gültig, Zwischenstand unter `data/denkmalatlas/`). Alles über `CachedClient`, Drosselung 1 Anfrage/s. |
| `glamsync/sources/wplisten.py` | Parser für `Denkmalliste Niedersachsen Tabellenzeile` und `* ID …` (Gruppen); Seitenliste aus `Vorlage:Navigationsleiste Baudenkmale der Stadt <Ort>` |
| `glamsync/sources/osm.py` | Overpass-Abfrage `nwr(area)[heritage]`, Rückoff bei 502/„at capacity“ (öffentlicher Server war am 20.12. ausgelastet) |
| `glamsync/geo.py` | UTM 32N (EPSG:25832) → WGS84 ohne neue Abhängigkeit (Umkehrformel nach Krüger), Punkt-in-Polygon für die Denkmalfläche, Haversine |
| `glamsync/denkmale.py` | Abgleich, Vorschläge, Status je Paar |
| `config/denkmal_typen.json` | `buildingType` → QID (P31 und P2868), z. B. Wohnhaus → Q11755880, Kirche → Q16970, Friedhof → Q39614; unbekannte Typen → Bericht |
| `tests/test_denkmalatlas.py`, `tests/test_wplisten.py`, `tests/test_denkmale.py` | Fixtures: DenkXweb Jüdischer Friedhof (33874102), eine Listenseite, Overpass-Ausschnitt |

`Monument` (dataclass): `adabweb_id, uuid, name, addresses, municipality, joint_community, area, building_type, legal_state, relevance, group_ids, dating_from, persons[(name, role)], point_utm, surface_utm, preferred_image`.

### 4.2 Ablauf

1. **IDs sammeln.** Standard: Wikipedia-Listen (schnell, liefert vorhandene QIDs mit). Mit `--ids-from oai`: OAI-Vollabzug, gefiltert auf `jointCommunity = "Wolfenbüttel, Stadt"`; Abweichung beider Mengen in den Bericht (fehlende/zusätzliche IDs).
2. **DenkXweb je ID** laden (1.287 + 69 Abrufe, Cache).
3. **Wikidata laden:** alle Items mit P7900 (ein Abruf, ~11.000), dazu alle Items mit P625 im Umkreis 8 km und alle mit P131 = Q4122 oder einem Ortsteil, mit P31, Labels, P6375, P1435, P361, P276.
4. **Zuordnen**, in dieser Reihenfolge; ein Item wird höchstens einer ID zugeordnet:

   | Stufe | Regel | Status |
   |---|---|---|
   | a | P7900 vorhanden | `vorhanden` |
   | b | `Wikidata=` in der Liste, oder Artikel-Sitelink | `sicher` |
   | c | OSM `heritage:ref` = ID und OSM `wikidata` = Item | `sicher` |
   | d | Item-Punkt in der Denkmalfläche **und** Name ≥ 0,6 ähnlich oder Adresse gleich | `sicher` |
   | e | Abstand ≤ 30 m und (Name ähnlich **oder** Adresse gleich **oder** Typ verträglich) | `pruefen` |
   | – | Item ist Organisation (P31 unter Q43229), Ensemble ohne Gruppen-ID, Ausstattung (P31 unter Q2424752 Produkt/Q860861 Skulptur u. ä.), Ortsteil | `ausgeschlossen`, Grund im Bericht |

   Ensembles: Item mit P31 Q1497375/Q1516079 und Name „Baudenkmalensemble X“ ↔ Gruppen-ID mit gleichem Namen.
5. **Ergänzungen für zugeordnete Items** (nur, wo die Eigenschaft fehlt; vorhandene Werte → Bericht):
   - P7900; P1435 mit Qualifikatoren und Fundstelle (Abschnitt 3)
   - P625 aus dem Denkmalpunkt (umgerechnet); Abweichung > 50 m zum vorhandenen Wert → Bericht
   - P6375 „Straße Nr., Wolfenbüttel“ nach `locations.norm_address`; Postleitzahl nur, wenn sie aus einer CC0-Quelle kommt (offen, siehe 6)
   - P131 = Q4122; P361 → Gruppen-Item
   - P571 aus `datingFrom`, nur Jahrgenauigkeit, nur wenn eindeutig (keine Spannen „um 1700“ → Bericht)
   - P84 aus Personen mit Rolle Architekt/Baumeister, nur bei eindeutiger QID (über GND) → immer `pruefen`
   - P18 und P373 aus der Wikipedia-Liste (Commons-Dateien), nur wenn Datei existiert
6. **Neuanlage** (nur mit `--neuanlage`, nur Vorschlag, auskommentiert wie `neuanlage.py`):
   ```
   ## 33874102 Friedhof, Am Jahnstein – Einzeldenkmal, Bild vorhanden
   #CREATE
   #LAST|Lde|"Am Jahnstein, Wolfenbüttel"
   #LAST|Dde|"Friedhof in Wolfenbüttel, Deutschland"
   #LAST|P31|Q39614
   #LAST|P17|Q183
   #LAST|P131|Q4122
   #LAST|P625|@52.165386/10.551343
   #LAST|P7900|"33874102"
   #LAST|P1435|Q126050321|S248|Q82981060|S7900|"33874102"|S813|+2026-12-20T00:00:00Z/11
   ```
   Labelform „Straße Nr., Ort“ wie die vorhandenen niedersächsischen Denkmal-Items; Beschreibung nach dem Projektschema „<Art> in <Ort>, Deutschland“. Reihenfolge der Vorschläge: Einzeldenkmal mit Bild → Kirchen/öffentliche Bauten → übrige Einzeldenkmale → Gruppenbestandteile.
7. **GLAM-Teil:** vorhandenes `registry --source isil` auf die Gemeinde begrenzen; zusätzlich:
   - P131-Prüfung gegen die ISIL-Standortgemeinde (findet den Schladen-Fall)
   - Einrichtung ↔ Gebäude: liegt eine Einrichtung in einer Denkmalfläche, P276 zum Gebäude-Item vorschlagen (`pruefen`)
   - fehlende Items (Bürger Museum, Stadtbücherei) als Mix'n'match-CSV + auskommentierte CREATE-Blöcke

### 4.3 Ausgaben

Über `export.qs_stem()` / `export.out_path()` in `out/<datum>/`, Gemeinde als Kürzel (`Q4122`):

| Datei | Inhalt |
|---|---|
| `<datum>_P7900_Q4122_sicher_partNN.txt` | Stufen b–d |
| `<datum>_P7900_Q4122_pruefen_partNN.txt` | Stufe e, auskommentiert, `## `-Beschreibung mit Abstand, Name, Adresse |
| `<datum>_P1435_Q4122_neu_partNN.txt` | Schutzstatus mit Qualifikatoren |
| `<datum>_P625_…`, `_P6375_…`, `_P571_…`, `_P361_…`, `_P18_…` | Ergänzungen je Eigenschaft |
| `<datum>_CREATE_Q4122_denkmale_partNN.txt` | Neuanlage-Vorschläge (auskommentiert) |
| `<datum>_denkmale_bericht_Q4122.csv` | eine Zeile je ID: Status, QID, Abstand, Gründe, vorhandene abweichende Werte |
| `<datum>_denkmale_summary_Q4122.md` | Kennzahlen wie in Abschnitt 1, vorher/nachher |

Wie bisher: Korrekturpaare bleiben zusammen, 500 Zeilen je Datei, `export.qs_safe` gegen typografische Anführungszeichen (Straßennamen mit „…“ in Denkmalnamen).

### 4.4 Tests

- Parser: Listenzeile mit leeren Feldern, uneinheitliche Einrückung (`| ID = …` und `| ID           = …`), Gruppen-ID-Zeilen.
- UTM-Umrechnung gegen die NS/EW-Werte der Listen (Toleranz 2 m).
- Zuordnung: Ensemble auf demselben Punkt wie Einzelobjekt; HAB-Institution vs. Gebäude; Orgel in der Marienkirche; zwei Häuser mit gleicher Koordinate, verschiedener Hausnummer.
- QS-Ausgabe: Qualifikator-Reihenfolge, Fundstelle, keine Zeile ohne S248.

## 5. Erwartete Wirkung (Schätzung für Wolfenbüttel)

| | heute | nach `sicher` | nach Prüfdatei | mit Neuanlage |
|---|---:|---:|---:|---:|
| Items mit P7900 | 10 | ~25 | ~45 | bis ~1.350 |
| Gruppen-IDs verknüpft | 0 | 10 (Ensembles) | | 69 |
| P1435 mit Quelle Denkmalatlas | 6 | ~25 | ~45 | |

Der große Schritt ist die Neuanlage; sie ist bewusst nur Vorschlag und sollte in Tranchen (erst Bilder + öffentliche Bauten, ~150) geprüft werden.

## 6. Entscheidungen

Nutzer 20.12.2026: Neuanlage nur mit Bild/Artikel; P131 = Ortsteil-Item; P6375 ohne PLZ.


1. ~~**Neuanlage:**~~ entschieden: nur mit Bild/Artikel. Sollen die ~1.280 fehlenden Denkmale überhaupt als Items vorgeschlagen werden, oder nur die mit Bild/Artikel?
2. ~~**P131 bei Ortsteilen:**~~ entschieden: Ortsteil-Item. Q4122 oder das Ortsteil-Item (z. B. Halchter Q1570676)? Vorhandene Wolfenbütteler Items mischen beides.
3. ~~**Postleitzahl in P6375:**~~ entschieden: ohne PLZ. ohne PLZ schreiben oder PLZ aus einer CC0-Quelle (nicht OSM) ergänzen?
4. ~~**OSM-IDs (P10689/P11693):**~~ entschieden: eintragen, wenn möglich.
5. ~~**HAB-Museum (DE-MUS-162514):**~~ entschieden: zweite P791 am HAB-Item.
6. **Lizenz:** vor Ausweitung auf andere Gemeinden NLD wegen der CC0-Geltung der Metadaten anschreiben.
