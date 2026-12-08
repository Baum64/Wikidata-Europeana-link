# Konzept: weitere öffentliche GLAM-Register in der EU als Quelle für Wikidata

Stand: 07.12.2026 – ICCU umgesetzt (`registry --source iccu`); LIBRIS umgesetzt (`registry --source libris`); Archives Portal Europe programmiert, aber zurückgestellt (API-Schlüssel fehlt); übrige Quellen offen. Neue Items werden nur vorgeschlagen.

## 1. Ausgangslage

glamsync gleicht bisher ab mit:

| Quelle | Land | Wikidata | Verwendung |
|---|---|---|---|
| Europeana (Provider, Organisationen) | EU | P7704 | compare, organisations |
| DDB | DE | P13081 | compare |
| GND | DE/AT/CH | P227 | enrich, labels, gnd-daten, export-mnm |
| ISIL-Verzeichnis (Sigelstelle) | DE | P791 | registry, locations, kontakte, websites |
| Schweizer ISIL-Verzeichnis | CH | P791 | registry |
| Museen in Österreich | AT | P7917 | registry, websites |
| Muséofile | FR | P539 | registry (nur Gegenprobe Ort) |

Die Register-Logik (`glamsync/sources/registry.py`, `glamsync/registry.py`) ordnet Datensätze ohne QID über Name, Ort und Website zu. Auf genau dieses Muster lassen sich weitere Register setzen.

## 2. Weitere Quellen

Bewertung: **A** = Massendownload/API, Lizenz geklärt, Wikidata-Eigenschaft vorhanden → zuerst. **B** = brauchbar, aber Lizenz, Format oder Eigenschaft offen. **C** = nur Gegenprobe oder Hinweis, nicht importieren.
„Nutzung“ = Zahl der Verwendungen der Eigenschaft in Wikidata (P4876, soweit angegeben).

### 2.1 Europaweit

| Quelle | Inhalt | Zugang / Lizenz | Wikidata | Bew. |
|---|---|---|---|---|
| Archives Portal Europe | > 7.000 Archive, Institutionsbeschreibung als EAG (ISDIAH) | API; CC0, je Land freigegeben | P7764 | A |
| ROR | Forschungseinrichtungen, auch Bibliotheken/Museen | Dumps auf Zenodo, CC0 | P6782 | A (nur Teilmenge GLAM) |
| EHRI-Portal | Archive mit Holocaust-Beständen | API, Lizenz prüfen | P14900 | B |
| CERL Thesaurus | besitzende Einrichtungen alter Drucke | API, Lizenz prüfen | P1871 | B |
| RISM-Sigel | Musikbibliotheken/-archive | API, CC BY | P11550 | B |
| Europeana-Provider | schon genutzt | – | P7704 | – |
| WorldCat Registry | Bibliotheken weltweit | geschlossen | P5505 | C |
| OpenStreetMap | Museen, Bibliotheken, Archive mit Koordinaten | ODbL, **nicht CC0-kompatibel** | P11693 (Node) | C – nur Abgleich, keine Werte übernehmen |
| GeoNames | Orte, teils Einrichtungen | CC BY | P1566 | C |

### 2.2 Nach Ländern

| Land | Quelle | Inhalt | Zugang / Lizenz | Wikidata | Bew. |
|---|---|---|---|---|---|
| IT | Anagrafe delle biblioteche italiane (ICCU) | ca. 19.000 Bibliotheken mit ISIL-Code, Adresse, ISTAT-Code, Koordinaten, Kontakt | Open-Data-Download (XML/CSV), CC0 (seit Abkommen mit Wikimedia Italia; MiC-Liste nennt teils CC BY → prüfen) | P791 | **A** |
| IT | MiC „Luoghi della cultura“ (dati.cultura.gov.it) | Museen, Ausgrabungsstätten, Denkmäler | LOD/SPARQL, CC BY | P11601 (Zuordnung prüfen) | B |
| IT | SAN / SIUSA, soggetti conservatori | Archive | SPARQL (SAN) | P8038 | B |
| IT | Anagrafe Istituti Culturali Ecclesiastici (CEI) | kirchliche Museen, Bibliotheken, Archive | Web, Lizenz prüfen | P8199 | B |
| FR | Bibliothèques des collectivités territoriales | ca. 15.000 öffentl. Bibliotheken, Adressen, Kennzahlen | data.gouv.fr, Licence Ouverte (Längengrad-Fehler gemeldet → Koordinaten nicht übernehmen) | keine eigene ID; ISIL/RCR P4645 | A– |
| FR | Annuaire des services d'archives (FranceArchives) | Archive | Web/Export prüfen | keine Institutions-ID | B |
| ES | Directorio de Museos y Colecciones de España | Museen | Web, Download unklar | P5763 (1.640) | B |
| ES | Censo-Guía de Archivos | Archive | Web/OAI prüfen | P3998 | B |
| NL | „Musea in Nederland“ (RCE) | alle Museen nach RCE/CBS-Kriterien, Besucheradressen | data.overheid.nl, Public Domain | keine eigene ID; ISIL NL | A– |
| BE | Archiefpunt (Flandern) | Archive | Web/API | P12154 | B |
| BE | Brussels Inventory of Movable Heritage | Sammlungen | – | P9930 | C |
| PL | Państwowy Rejestr Muzeów / Wykaz muzeów | registrierte Museen, Sitz, Träger, Eintragsdatum | XLS auf gov.pl (Stand 09.01.2026) | keine ID | A– |
| CZ | Centrální evidence sbírek (CES) | Sammlungen von Museen | Web | P9742 (446) | B |
| CZ | Evidence knihoven (MK ČR) | ca. 6.000 Bibliotheken | Webliste, kein CSV gefunden | keine | B |
| RO | cIMeC – Ghidul muzeelor | Museen | Web | P9711 (1.050) | B |
| FI | Kirjastohakemisto (api.kirjastot.fi) | Bibliotheken mit Kontakt, Öffnungszeiten, Koordinaten | REST-API, CC BY 4.0 | keine | B |
| FI | Finna (Organisationen) | Archive, Bibliotheken, Museen | API, CC0 | keine Institutions-ID | B |
| SE | LIBRIS Biblioteksdatabasen (Sigel) | ca. 4.300 aktive Bibliotheken (3.700 SE, dazu NO/DK/FI): Typ, Kommunkod, Koordinaten, Adressen, Website | JSON-API `biblioteksdatabasen.libris.kb.se/api?dump=true`; LIBRIS-Daten CC0 (für die Bibliotheksdatenbank nicht eigens ausgewiesen) | P13421 (2.377) | A |
| SE | K-samsök / Kulturarvsdata | Institutionen der Museen | API | P1260 | B |
| IE | Irish Museums Association | Museen | Web | P5764 (478) | B |
| AT | Landesregister NÖ, OÖ, Stmk, Sbg | Museen | Web | P7296, P7858, P9593, P7856 | B (Ergänzung zu MuRe) |
| DE | Archivportal NRW / Archive in Bayern | Archive | Web | P13121, P13357 | B |
| DE | Deutsche Bibliotheksstatistik | Bibliotheken | Web | P4007 | B |
| DE | FragDenStaat (Behörden, auch GLAM) | öffentl. Stellen | API, Lizenz prüfen | P6744 (40.419) | C (Gegenprobe) |
| alle | Wikipedia-Listen („Liste der Museen in …“) | Museen je Region | CC BY-SA, Fakten frei | – | C (Kandidaten finden) |

**Lizenzregel:** Übernommen werden nur Fakten (Name, Ort, Adresse, Kennung, Website) aus CC0-, Public-Domain- und Licence-Ouverte-Quellen. CC BY nur mit Quellenangabe in der Referenz und nach Prüfung im Einzelfall. ODbL (OSM) nie übernehmen. Das EU-Datenbankherstellerrecht schützt Massenentnahmen, deshalb wird vor jeder Quelle die Lizenzseite geprüft und in der Quellentabelle (Abschnitt 4) vermerkt.

## 3. Was sich daraus für Wikidata erzeugen lässt

Nach Risiko gestuft, wie bisher nur als QuickStatements-Entwürfe und Prüfdateien.

### Stufe 1 – Kennungen verknüpfen (geringes Risiko, größter Nutzen)
- Fehlende Register-ID an bestehende Items: P791, P7764, P5763, P3998, P13421, P9711 …
- Zuordnung in dieser Reihenfolge:
  1. vorhandene ID in Wikidata (nur Prüfung, ob noch gültig),
  2. gemeinsamer Schlüssel: ISIL (ICCU und APE führen ISIL; LIBRIS nur das Sigel), GND, VIAF,
  3. Website-Domain (wie `registry`),
  4. Name + Ort: normierter Name und Item in P131 bzw. Koordinaten-Abstand (Ortsprobe 25 km wie bei `locations`).
- Ergebnis: `sicher` (1–3 eindeutig) → QS-Datei; `prüfen` (nur 4 oder mehrdeutig) → Prüfdatei mit `## `-Hinweis.

### Stufe 2 – bestehende Items ergänzen
Nur wenn das Item über Stufe 1 sicher zugeordnet ist:
- P625 Koordinaten, P131 Verwaltungseinheit (über ISTAT/INSEE/AGS → Wikidata), P6375 Adresse, P281 PLZ,
- P856 Website (mit Linkprüfung aus `websites`), P1329/P968 (wie `kontakte`),
- P31 präzisieren (Register-Kategorie → Klasse, Tabelle je Quelle),
- P137 Träger (Rejestr Muzeów, ICCU „ente“), P571 nur, wenn das Register ein Gründungsjahr führt,
- Labels/Beschreibungen nach dem bestehenden Schema (Lmul-Regeln, kein Lmul bei de+fr).

Jede Aussage bekommt eine Referenz: P248 (Register-Item), Register-ID als Eigenschaft, P813 Abrufdatum.
Abweichungen (z. B. anderer Ort) werden nicht überschrieben, sondern als Bericht ausgegeben.

### Stufe 3 – neue Items (höchstes Risiko)
Register-Einträge ohne Treffer in Wikidata:
1. **Zuerst Mix'n'match:** je Register einen Katalog (wie `export-mnm`). Die Community ordnet zu oder legt an; Dubletten werden dort sichtbar.
2. **Optional QS-CREATE** nur für Einrichtungen, die
   - in mindestens zwei unabhängigen Quellen vorkommen (z. B. ICCU + ISIL + Europeana) oder in einem amtlichen Register stehen (Rejestr Muzeów, Museumregister),
   - einen eindeutigen Ort haben,
   - nicht im Dubletten-Verdacht stehen (`dubletten`, Namensähnlichkeit im selben Ort).
   Mindestumfang: Label (Landessprache + Lmul), Dde/Den, P31, P17, P131, P625, Register-ID, P856 – alles mit Referenz.
   Nur als Prüfdatei; Einspielen in kleinen Teilen (500 Zeilen).

## 4. Umsetzung im Skript (für später)

**Quellentabelle** (`glamsync/sources/eu_registers.py` oder YAML):

```
key, land, art (museum|bibliothek|archiv), eigenschaft, url, format, lizenz,
id_feld, isil_feld, name_feld, ort_feld, ort_code (ISTAT|INSEE|TERYT|…), stand
```

**Adapter je Quelle:** liefert `RegistryRecord` (vorhanden). Ergänzen um `category` (Register-Kategorie für P31), `region_code` (amtlicher Ortsschlüssel), `operator` (Träger), `licence`.

**Kommandos:**

| Kommando | Zweck |
|---|---|
| `register-inventar` | je Quelle: Datensätze, davon mit ID in Wikidata, über ISIL/Website/Name zuordenbar, ohne Treffer → Bericht, keine QS |
| `registry --quelle <key>` | Stufe 1, vorhandenes Kommando um Quellen erweitern |
| `register-ergaenzen --quelle <key>` | Stufe 2 |
| `export-mnm --quelle <key>` | Stufe 3, Mix'n'match-Katalog |
| `register-neu --quelle <key>` | Stufe 3, CREATE-Entwürfe (nur Prüfdatei) |

Ausgabe wie bisher unter `out/<datum>/` über `export.qs_stem`/`out_path`, Prüfdateien mit `## `-Kommentaren.

**Tests:** je Adapter ein kleiner Ausschnitt der Quelldatei als Fixture; Zuordnungstests für ISIL-, Website- und Namenstreffer und für Ablehnung bei Ortsabweichung.

## 5. Vorgeschlagene Reihenfolge

1. **IT – ICCU Anagrafe** (CC0, ISIL im Datensatz, ~19.000 Bibliotheken; Stufen 1 + 2 fast vollständig maschinell möglich)
2. **Archives Portal Europe** (EU-weit, CC0, P7764, ISIL in EAG)
3. **SE – LIBRIS** (P13421, Sigel; keine ISIL im Datensatz)
4. **PL – Rejestr Muzeów**, **NL – Musea in Nederland**, **FR – Bibliothèques** (amtlich, frei; keine eigene ID → Stufe 2 und Kandidaten für Stufe 3)
5. B-Quellen nach Lizenzprüfung, jeweils zuerst `register-inventar`.

## 6. Offene Punkte

- ~~Lizenz ICCU~~ – geklärt: CC0 laut Open-Data-Seite der Anagrafe.
- Für PL, NL, FR-Bibliotheken: neue Wikidata-Eigenschaft vorschlagen oder ohne ID nur über ISIL/Referenz-URL arbeiten?
- APE: welche Länder CC0 freigegeben haben (API liefert nur diese).
- LIBRIS: Lizenz der Biblioteksdatabasen selbst nicht ausgewiesen (LIBRIS-Daten allgemein CC0); übernommen werden nur Fakten (Name, Ort, Adresse, Website). Schwedische ISIL (`SE-` + Sigel?) nicht belegt → kein P791.
- ~~CREATE~~ – entschieden: neue Items nur als Vorschlag (Mix'n'match, auskommentierte Prüfdatei).
