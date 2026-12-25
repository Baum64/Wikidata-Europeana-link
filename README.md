# glamsync – Abgleich von Kulturerbe-Einrichtungen zwischen Europeana, DDB und Wikidata

Repository: <https://github.com/Baum64/Wikidata-Europeana-link>

Das Tool ruft Organisationen (Museen, Bibliotheken, Archive) aus der **Europeana Entity API** und
der **API der Deutschen Digitalen Bibliothek (DDB)** ab und gleicht sie mit **Wikidata** ab.
Für fehlende oder fehlerhafte Identifikatoren erzeugt es **QuickStatements zur manuellen Prüfung**.
Das Tool schreibt **niemals selbst** in Wikidata.

| Property | Name | Format in Wikidata |
|---|---|---|
| P7704 | Europeana entity | `organisation/<n>` (britische Schreibweise), `agent/<n>`, `place/<n>`, `concept/<n>`. Neue Werte ohne `base` (seit 20.11.2026), vorhandene `…/base/<n>` bleiben gültig |
| P791 | ISIL | z. B. `DE-MUS-123456`, `DE-1` (Hauptschlüssel) |
| P227 | GND | z. B. `2022341-9` (Zweitschlüssel) |
| P214 | VIAF | nur übernommen, wenn die Quelle genau einen Wert hat |
| P213 | ISNI | 16 Zeichen **ohne Leerzeichen**, z. B. `0000000123531945` |
| P13081 | DDB institution ID | 32 Zeichen `A–Z`/`0–9`, z. B. `2232YVSIZTZYDAZIBI25LW3TZUY6DZVH` (nur DDB-Institutionen, seit 28.11.2026) |
| P7917 | Museums in Austria Code | `M` + 5 Ziffern, z. B. `M10072` (nur Registerabgleich) |

> Status (15.11.2026): Erkundung, Abgleich und Export implementiert; Trockenlauf für Deutschland durchgeführt.

## Einrichtung

```bash
git clone https://github.com/Baum64/Wikidata-Europeana-link.git
cd Wikidata-Europeana-link
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt     # alternativ: pip install -e ".[dev]"
cp .env.example .env                # EUROPEANA_API_KEY eintragen
pytest                              # Tests für Normalisierung und Abgleich
```

Voraussetzung: Python ≥ 3.11.

| Variable (`.env`) | Zweck |
|---|---|
| `EUROPEANA_API_KEY` | Pflicht für die Europeana Entity API (`wskey`), erhältlich unter <https://pro.europeana.eu/page/get-api> |
| `DDB_API_KEY` | Für die hier genutzten DDB-Endpunkte **nicht nötig** |
| `GLAMSYNC_CONTACT` | Kontaktangabe im User-Agent, die die Wikimedia-User-Agent-Policy verlangt; Standard ist die Repository-URL |
| `GLAMSYNC_WIKIDATA_CACHE_HOURS` | Lebensdauer des Wikidata-Caches in Stunden (Standard 12) |
| `GND_DUMP_PATH` | lokaler GND-Dump Körperschaften (siehe „GND-Dump Körperschaften“) |
| `GND_REDIRECTS_PATH` | GND-Umlenkungs-/Löschdatei (leer: neueste `authorities-gnd_umlenk_loesch_*.jsonld.gz` neben dem Dump) |

API-Schlüssel werden nur aus Umgebungsvariablen bzw. `.env` gelesen, nie geloggt und nicht in den
Cache geschrieben. `.env` ist über `.gitignore` von Git ausgeschlossen.

Alle HTTP-Antworten werden in `cache/` zwischengespeichert (eine JSON-Datei pro Anfrage).
**Wikidata-Antworten und die Grundmengen unter `data/wikidata_*.json` verfallen nach 12 Stunden**
(`GLAMSYNC_WIKIDATA_CACHE_HOURS`), damit bereits eingespielte QuickStatements nicht erneut
vorgeschlagen werden. Europeana-, DDB- und Registerdaten bleiben unbegrenzt im Cache. Direkt nach
dem Einspielen von QuickStatements einen frischen Stand erzwingen:

```bash
rm -rf cache/query.wikidata.org data/wikidata_*
```

Alternativ `--no-cache` (lädt alles neu).

## Benutzung

```bash
# Trockenlauf: max. 25 Einrichtungen je Quelle, ohne Wikidata-Grundmenge
python -m glamsync compare --country Q183 --limit 25

# Vollständiger Lauf: lädt die Grundmenge je Typ; beim ersten Mal ~5.000 DDB-Einzelabrufe (ca. 20 min)
python -m glamsync compare --country Q183

# QuickStatements aus dem letzten Abgleich schreiben (alle oder gezielt)
python -m glamsync export-qs                     # Land Q183; sonst --country Q40 usw.
python -m glamsync export-qs --property P7704 --action new

# Rohdaten einzeln abrufen und unter data/ ablegen
python -m glamsync fetch --source europeana --country Q183
```

Die Wikidata-Grundmenge umfasst **standardmäßig auch Unterklassen** (P31/P279*, z. B.
Kunstmuseum, Universitätsbibliothek); `--no-subclasses` beschränkt auf direkte P31.
Weitere Optionen: `--types museum,library,archive`, `--sources europeana,ddb`, `--no-cache`, `-v`.

### Ausgabe (`out/`)

**Ordner** (seit 04.12.2026): Alle Ausgaben eines Tages liegen in `out/<datum>/`. Die Tabellen und
Beispiele nennen oft nur den Dateinamen. Gelesen werden auch ältere, lose in `out/` liegende Dateien.

**Dateinamen** beginnen mit dem Datum, danach folgt die Property. So stehen die Dateien eines Laufs
und einer Property im Ordner beieinander (seit 28.11.2026; vorher `qs_<P>_…_<datum>_partNN.txt` bzw.
`<name>_<datum>.<ext>`):

- QuickStatements: `<datum>_<P>_<…>_partNN.txt`, z. B. `2026-11-28_P856_Q183_neu_part01.txt`
  (für Labels steht statt der Property die Art: `Lde`, `Dde`, `Ade`, `Lmul`, `Len`);
- Berichte zu genau einer Property: `<datum>_<P>_<name>.<ext>`, z. B. `2026-11-28_P856_webseiten_Q183.csv`;
- Berichte zu mehreren Properties: `<datum>_<name>.<ext>`, z. B. `2026-11-24_anreicherung_gnd_Q183.csv`.

Zwischenstände unter `data/` (z. B. `gnd_results_<land>_<datum>.json`) behalten ihre Namen.

| Datei | Inhalt |
|---|---|
| `<datum>_summary_<land>.md` | Zählungen: Grundmenge vorher → nachher-Potenzial, Zuordnung, Klassifikation, QS-Umfang |
| `<datum>_report_<land>.csv` | eine Zeile je Quell-Einrichtung (Klassifikation je Property, Trefferquelle) plus Zeilen `nur_wikidata` für reine Formatbefunde; Trennzeichen `;` |
| `<datum>_kandidaten_namen_<land>.csv` | nicht zugeordnete Einrichtungen mit ähnlich benannten Items, **nur zur Handprüfung** |
| `<datum>_<P>_<land>_{neu,korrektur,loeschen}_partNN.txt` | max. 500 Zeilen je Datei; Korrekturpaare (Löschen + Neu) werden nicht getrennt; `loeschen` = ungültige Werte |
| `<datum>_results_<land>.json` | vollständige Ergebnisse, Grundlage für `export-qs --country <land>` |

Das Land steht seit 28.11.2026 im Namen, damit Läufe für mehrere Länder am selben Tag nebeneinander
bestehen; ältere Läufe heißen `<datum>_summary.md` usw. (`export-qs` findet sie weiterhin).

**Trennzeichen** (seit 20.12.2026): Die Spalten einer QuickStatements-Zeile trennt ein Tabulator, nie „|“
(`export.write_qs_lines`). Ältere Dateien enthalten noch „|“; QuickStatements versteht beides.
Beispiel für eine neue Aussage mit Quellenangabe (Leerraum = Tabulator):

```
Q170109	P7704	"organisation/4349"	S248	Q234110	S813	+2026-11-15T00:00:00Z/11
```

### Kontrolle nach dem Einspielen (`eingespielt`)

```bash
python -m glamsync eingespielt                                   # alle Dateien von heute
python -m glamsync eingespielt --datum 2026-12-21,2026-12-22 --muster libris
python -m glamsync eingespielt --muster P281,iccu --mit-pruefen  # auch von Hand freigegebene Prüfzeilen
python -m glamsync eingespielt --datum alle                      # alle Ordner unter out/ (170 000 Items, ~2 h)
python -m glamsync eingespielt --datum alle --cache-minuten 120  # nach Abbruch fortsetzen
```

Prüft jede nicht auskommentierte Befehlszeile live gegen Wikidata (Cache für diesen Lauf aus) und schreibt nur
einen Bericht: `<datum>_eingespielt[_<muster>].md` (je Datei) und `.csv` (je Zeile). Versteht Aussagen mit
Qualifikatoren und Fundstelle, Labels, Beschreibungen und Aliasse, Entfernen (`-Q…`), `CREATE`-Blöcke (über die
erste Kennung im Block) und `MERGE`, mit Tab oder „|“. Status: `angekommen` (Wert, Qualifikatoren und Fundstelle
ohne S813), `teilweise`, `fehlt`, `weiterleitung` (QuickStatements verwirft Zeilen an Weiterleitungen; der
Hinweis nennt das Ziel), `geloescht`, `ungeprueft` (Sitelinks). Eine Datei ohne angekommene Zeile steht unter
„vermutlich nicht eingespielt“. `--mit-pruefen` zählt die auskommentierten Befehle der Prüfdateien getrennt.
Unterordner werden mitgelesen (z. B. `eingespielt/`, `bibliotheken/`), Ordner `ersetzt*/` nicht; in der Spalte
`datei` steht dann der Unterordner davor. Die Items werden in Blöcken zu 2.000 geholt und gleich geprüft, damit auch
der Gesamtlauf wenig Speicher braucht. `--cache-minuten N` nimmt Wikidata-Antworten aus dem Cache, die jünger als N
Minuten sind, sodass ein abgebrochener Lauf die schon geholten Items nicht erneut abruft.

## Abgleichslogik

Zuordnung einer Einrichtung zu einem Wikidata-Item, in dieser Reihenfolge:

1. Europeana `sameAs` → Wikidata-QID (Weiterleitungen werden aufgelöst)
2. DDB-Institutions-ID (P13081), exakt: DDB-Einrichtungen, die Wikidata schon verlinkt
3. ISIL (P791), exakt, ohne Beachtung der Groß-/Kleinschreibung
4. GND (P227), exakt
5. Kein automatischer Namensabgleich, ähnliche Namen nur in `<datum>_kandidaten_namen.csv`

**DDB-Institutions-ID (P13081, seit 28.11.2026).** Jede DDB-Einrichtung bringt ihre eigene ID mit.
Ist sie in Wikidata schon eingetragen, gilt sie als Schlüssel; so werden auch DDB-Einrichtungen ohne
ISIL und GND zugeordnet (nur 1.816 der 4.414 DDB-Archive, -Bibliotheken und -Museen haben eine
davon). Fehlt sie an einem Item, das über ISIL oder GND zugeordnet ist, entsteht ein Vorschlag mit
Fundstelle DDB (S248 Q621630). Wie bei `organisations` zählt dabei der Name: Gleicht der DDB-Name
einem Label oder Alias des Items (alle Sprachen; ohne Groß-/Kleinschreibung, Diakritika, Satzzeichen),
steht der Vorschlag in `<datum>_P13081_<land>_neu_partNN.txt`. Sonst (Status `name_pruefen`) steht er
**auskommentiert** in `<datum>_P13081_<land>_pruefen_partNN.txt`, mit einer Kommentarzeile darüber
(beide Namen, Zuordnungsweg, Ähnlichkeit), höchste Ähnlichkeit zuerst. Grund: Über eine gemeinsame
ISIL oder GND landet die DDB-ID sonst leicht an der Haupt- statt an der Teileinrichtung (z. B.
„Archiv der FernUniversität in Hagen“ ↔ „Universitätsbibliothek der Fernuniversität Hagen“).
Geprüfte Zeilen entkommentieren, den Rest vor dem Einspielen mit `grep -v '^#'` entfernen.
P13081 ist einwertig: Führen
zwei DDB-Einrichtungen auf dasselbe Item (z. B. Haupt- und Teileinrichtung mit derselben GND), oder
hat das Item schon eine andere DDB-ID, wird nur berichtet. Stand 28.11.2026 haben 3.301 deutsche
Items eine P13081.

Ein Wert, den die Rückwärtssuche schon am selben Item findet, wird nie als neu vorgeschlagen, auch
wenn die Itemdaten aus einem älteren Cache stammen (Status `identisch`, Hinweis „Itemdaten veraltet“).

Klassifikation je Property:

| Status | Bedeutung | QuickStatement |
|---|---|---|
| `fehlt_in_wikidata` | Quelle hat einen Wert, das Item nicht, und der Wert hängt an keinem anderen Item | neu, mit S248 + S813 |
| `identisch` | stimmt überein | – |
| `formatfehler` | gleicher Wert in falscher Form (URL, Portal-Pfad, ISNI mit Leerzeichen …) | Löschen + Neu, **nur wenn** die alte Aussage keine Quellen/Qualifier hat |
| `konflikt` | Wikidata hat einen anderen Wert | – (nur Bericht) |
| `mehrdeutig` | Wert passt auf mehrere Items, Quelle hat mehrere Werte, oder Wert hängt schon an anderem Item | – (nur Bericht) |

Fundstellen (S248): **Europeana = Q234110**, **Deutsche Digitale Bibliothek = Q621630**
(per SPARQL geprüft). Werte mit dem Rang „deprecated“ werden beim Vergleich ignoriert.

Unabhängig von den Quellen prüft das Tool alle P7704-Werte außer `agent/…` sowie alle
Identifikatoren der beteiligten Items auf Formatfehler. Korrekturen bei
`organisation/…` werden nur vorgeschlagen, wenn es die ID in der Europeana-Organisationsliste
gibt; dann wird Europeana als Fundstelle gesetzt.

**Ungültige Werte** (nicht reparierbares Format, z. B. Europeana-Objekt-IDs `item/…` in P7704,
Werte ohne Präfix, `DE-MUS` ohne Nummer) werden **zur Löschung vorgeschlagen**
(`<datum>_<P>_loeschen_partNN.txt`, Aktion `delete`), sofern die Aussage weder
Quellen noch Qualifier hat; sonst nur Bericht. Für Europeana-Objekt-IDs gibt es keine Property:
P727 „Europeana ID“ wurde am 29.03.2020 gelöscht („Not a persistent identifier“). Stand 28.11.2026
stehen nur noch zwei solche Werte in P7704.
Dubletten (ein P7704-Wert an mehreren Items) erscheinen nur im Bericht; für sie gibt es auch
keine Formatkorrektur.

## Register ohne Wikidata-Verknüpfung (ISIL-Verzeichnis, Museen in Österreich)

```bash
python -m glamsync registry --source isil --country Q183   # Deutsche ISIL-Agentur → P791 (DE-*)
python -m glamsync registry --source isil --country Q40    # … AT-* (109 Einträge)
python -m glamsync registry --source mure --country Q40    # Museen in Österreich → P7917
```

| Quelle | Schnittstelle | Inhalt | Fundstelle in QS |
|---|---|---|---|
| Deutsche ISIL-Agentur | `https://isil.staatsbibliothek-berlin.de/api/org.jsonld?q=isil=DE-*` (JSON, max. 100 je Seite, CC0) | 17.119 aktive `DE-`-ISIL: Name, Kurzformen, Ort, Website, Koordinaten | S248 = Q28657655 („ISIL Datei und Sigelverzeichnis“) |
| Museen in Österreich | `https://museen-in-oesterreich.at/wp-json/wp/v2/museum` (WordPress-API) | 813 Museen: M-Nummer, Name, Ort, Website, Koordinaten | S854 = URL des Registereintrags (es gibt kein Wikidata-Item für das Register) |

Beide Register enthalten **weder Wikidata-QID noch GND**. Werte, die schon in Wikidata stehen,
werden über den exakten Schlüssel erkannt. Für fehlende Werte gibt es nur Kandidaten:

| Status | Regel | Ausgabe |
|---|---|---|
| `vorhanden` | Wert steht an genau einem Item | – |
| `vorhanden_pruefen` | Wert vorhanden, Name passt kaum (Ähnlichkeit < 0,5) | Bericht |
| `kandidat_stark` | Item **ohne** diesen Wert mit **gleichem Namen UND gleicher Website** | `<datum>_<P>_kandidaten_<land>_partNN.txt` – **nur nach Handprüfung einspielen** |
| `kandidat_schwach` | nur Name gleich, oder Website gleich + Name ähnlich, oder Name ähnlich + < 1 km | nur CSV |
| `konflikt` | starker Kandidat hat schon einen anderen Wert | Bericht |
| `mehrdeutig` | Wert an mehreren Items, oder ein Item ist starker Kandidat für mehrere Einträge | Bericht |

„Gleicher Name“ heißt: nach Normalisierung (Kleinschreibung, ß→ss, &→und, ohne Satzzeichen)
identisch, verglichen werden Name und Kurzformen des Registers mit Labels und Aliassen (de/en)
in Wikidata. Der Hinweis im Bericht zeigt, ob der Hauptname oder eine Kurzform/ein Alias
übereinstimmt. „Gleiche Website“ heißt: ohne Schema, `www.`, Index-Datei und Schluss-Slash
identisch; die Query bleibt (ohne Tracking-Parameter) erhalten.

Kandidaten-Pool sind die Wikidata-Items des Landes mit P31/P279* = Museum/Bibliothek/Archiv
(`--types`, `--no-subclasses`). Einrichtungen außerhalb davon landen als `kein_treffer`.

**Bereinigung vorhandener Wikidata-Werte** (nur Aussagen ohne Quellen/Qualifier, sonst Bericht):

| Fall | QuickStatement |
|---|---|
| Wert hat ungültiges Format | `<datum>_<P>_loeschen_<land>_partNN.txt` |
| Wert fehlt im Register | `<datum>_<P>_loeschen_pruefen_<land>_partNN.txt` – **vor dem Löschen prüfen**: kann eine aufgelöste Einrichtung (historisch korrekter Wert) oder ein Tippfehler sein |

Ausgabe in `out/<datum>/`: `<datum>_<P>_register_<quelle>_<land>.md` (Zusammenfassung), `….csv` (alle
Register-Einträge), `…_bereinigung.csv` (ungültige bzw. im Register fehlende Wikidata-Werte).

Ergebnis 16.11.2026 (Kandidaten-Pool mit Unterklassen):

| | ISIL DE (P791) | Museen in Österreich (P7917) |
|---|---|---|
| Register-Einträge | 17.119 | 813 |
| Kandidaten-Pool (Wikidata) | 17.135 | 1.777 |
| vorhanden / prüfen | 10.869 / 427 | 637 / 23 |
| starke Kandidaten (QS) | 13 | 9 |
| schwache Kandidaten (CSV) | 676 | 54 |
| konflikt / mehrdeutig | 24 / 88 | 1 / 4 |
| ungültige Werte → Löschvorschlag | 1 | 0 |
| nicht im Register → Löschvorschlag (prüfen) / nur Bericht | 9 / 1 | 11 / 84 |

### Italien (ICCU) und Archives Portal Europe

```bash
python -m glamsync registry --source iccu   # Anagrafe delle biblioteche italiane → P791 (IT-*), Land Q38
python -m glamsync registry --source ape    # Archives Portal Europe → P7764, europaweit (APE_API_KEY nötig)
```

| Quelle | Schnittstelle | Inhalt | Fundstelle in QS |
|---|---|---|---|
| Anagrafe delle biblioteche italiane (ICCU) | `https://opendata.anagrafe.iccu.sbn.it/biblioteche.zip` (JSON, täglich, CC0); liegt als `data/iccu_biblioteche.zip`, höchstens täglich neu | ~19.600 Bibliotheken: ISIL, Name, frühere/andere Namen, Adresse, ISTAT-Code, Koordinaten, Kontakte, Typ, Träger, Status; Nebenkennungen ACNP, RISM, CEI | S248 = Q19753501 |
| Archives Portal Europe | `POST https://api.archivesportaleurope.net/ApeApi/services/institute/getInstitutes` (50 je Seite, Kopfzeile `APIkey`) | nur Archive, deren Land die Daten als CC0 freigegeben hat: Name, Land, `repositoryCode` (= P7764, meist eine ISIL) | S248 = Q15427386 |

Den APE-Schlüssel gibt es nach Registrierung unter <https://www.archivesportaleurope.net/get-api-key>;
er gehört als `APE_API_KEY=…` in die `.env`.

Ablauf wie oben, dazu:

- **Nebenschlüssel**: Einträge ohne sicheren Treffer, deren ACNP- (P10667), RISM- (P11550) oder
  CEI-Kennung (P8199, nur Bibliotheken `CEI…B…`) bzw. – beim APE – deren ISIL (P791) an genau
  einem Item steht → `kandidat_sicher` (QS neu); hat das Item schon einen anderen Wert → `konflikt`.
- **Name außerhalb des Pools**: Einträge ohne Treffer, deren Name exakt als Label/Alias eines
  anderen Items vorkommt (ICCU: Sprachen it/mul/en, Item am selben Ort oder ohne Ortsangabe; APE:
  Landessprachen + mul/en, Item im selben Land) → `kandidat_schwach`, **kein** neues Item.
- Der ICCU-Pool umfasst Bibliotheken, Archive und Museen in Italien; Labels und Aliasse werden
  zusätzlich auf Italienisch und `mul` geladen.
- Der APE hat keinen Pool (kein Ort im Datensatz) und keine Löschvorschläge (die API liefert nur
  einen Teil der Archive).

**Neue Items werden nur vorgeschlagen, nichts wird angelegt:**

| Datei | Inhalt |
|---|---|
| `<datum>_P791_iccu_Q38_neue_items_pruefen_partNN.txt` | auskommentierte CREATE-Blöcke für bestehende Bibliotheken ohne Treffer: `## ISIL · Name · Ort (Provinz) · Typ · Träger · URL`, darunter `#CREATE`, `#LAST|Lit`, `Dit`/`Dde`/`Den` („biblioteca specializzata ad Agrigento“), P31 (nach Typ der Anagrafe), P17, P131 (ISTAT-Code → Comune), P625, P6375, P281, P791, ACNP/RISM/CEI, P856 (nur bei genau einer Website) – alles mit Quelle. Ausgelassen: Status „non più esistente“, „confluita“, „non censita“ u. Ä., Namensgleiche im selben Comune |
| `<datum>_P7764_ape_europa_kandidaten_pruefen_partNN.txt` | auskommentierte P7764-Befehle für gleichnamige Archive im selben Land |
| `<datum>_<P>_mnm_<quelle>_<land>.csv` | Mix'n'match-Katalog aller Einträge ohne Treffer (ICCU ohne „Altri istituti collegati“ und reine Büchermagazine) |

Ergebnis ICCU 07.12.2026 (19.631 Einträge, Pool 35.242 Items; Laufzeit ~3 h wegen Drosselung durch
query.wikidata.org, Pool liegt danach in `data/`):

| Status | Anzahl |
|---|---|
| vorhanden / prüfen | 14.505 / 175 |
| sicher (QS neu), davon über ACNP/RISM/CEI | 91 / 15 |
| stark (Kandidaten-QS) | 2 |
| schwach (CSV), davon Name außerhalb des Pools | 1.175 / 5 |
| konflikt / mehrdeutig | 9 / 30 |
| kein Treffer | 3.644 – davon 3.185 laut Anagrafe nicht aktiv (geschlossen, zusammengelegt, nicht erfasst) |
| neue Items vorgeschlagen (Prüfdatei) | 459 (6 ohne P131) |
| Mix'n'match | 3.449 |
| nicht im Register → Löschvorschlag (prüfen) / nur Bericht | 10 / 16 |

Stichprobe: 10 von 10 zufälligen Neuanlage-Vorschlägen ergaben in der Wikidata-Volltextsuche keinen Treffer.

### Italien: vorhandene Items ergänzen (`register-ergaenzen`)

```bash
python -m glamsync register-ergaenzen --source iccu   # P856, P281, P625, P6375, P131 aus der Anagrafe
```

Zuordnung nur über die ISIL (P791) am Item; ergänzt wird nur, was ganz fehlt. Telefon und E-Mail werden nicht
übernommen. Fundstelle: S248 Q19753501, bei Ortsangaben dazu S791; S813 ist das Datum des lokalen Abzugs. Ist der
ICCU-Server nicht erreichbar, wird der vorhandene Abzug verwendet. Regeln: `glamsync/register_fill.py`.

- Geschlossene oder zusammengelegte Bibliotheken und mehrdeutige ISIL werden übersprungen.
- Platzhalter-PLZ, die nicht zur Provinz passen („00017 Palermo“), werden mitsamt der Adresse verworfen.
- Nur auskommentiert: Sammel-PLZ, Widerspruch zu vorhandenen Ortsangaben, unpassender Name, auffälliger Punkt.
- Websites laufen durch die Linkprüfung von `websites`. Seiten von Schule, Gemeinde oder Träger ohne
  Bibliotheksbezug, Einträge in Verzeichnissen (BeWeB, Sardegna Biblioteche, OPAC) und Meldungen gehen in die Prüfdatei.

Ergebnis 21.12.2026 (Abzug vom 07.12., 14.853 Items mit ISIL), nichts eingespielt:

| Eigenschaft | neu | pruefen |
|---|---:|---:|
| P281 | 643 | 18 |
| P856 | 262 | 687 |
| P625 | 121 | 9 |
| P6375 | 119 | 3 |
| P131 | 1 | 0 |

### Schweden: vorhandene Items ergänzen (`register-ergaenzen --source libris`)

```bash
python -m glamsync register-ergaenzen --source libris   # P856, P281, P625, P6375, P131 aus LIBRIS
```

Wie bei der ICCU, Zuordnung über das Sigel (P13421, ohne Groß-/Kleinschreibung), nur Sätze aus Schweden.
Fundstelle S248 Q55502519, bei Ortsangaben dazu S13421; S813 ist das Abrufdatum des Gesamtabzugs.

- PLZ in der Form „123 45“; der Anfang muss zur Kommun passen. P131 über den Kommunkod (P525).
- Ortsprobe bis 50 km vom Kommun-Punkt (Kommuner sind groß).
- Postfächer („Box 5306“), Liefer- und Rechnungsangaben, „… kommun“ und Gebäude- oder Ortsnamen statt Straße:
  weder Adresse noch PLZ. Straße ohne Hausnummer („Skolgatan“): Adresse nur zur Prüfung, PLZ direkt.

Ergebnis 22.12.2026 (2.466 Items mit Sigel, 2.312 bearbeitet), nichts eingespielt:

| Eigenschaft | neu | pruefen |
|---|---:|---:|
| P281 | 1.917 | 26 |
| P6375 | 1.804 | 80 |
| P856 | 135 | 131 |
| P625 | 26 | 1 |
| P131 | 17 | 0 |

### Schweden (LIBRIS Biblioteksdatabasen)

```bash
python -m glamsync registry --source libris   # LIBRIS-Sigel → P13421, Land Q34
```

| Quelle | Schnittstelle | Inhalt | Fundstelle in QS |
|---|---|---|---|
| LIBRIS Biblioteksdatabasen (Kungliga biblioteket) | `https://biblioteksdatabasen.libris.kb.se/api?dump=true&start=N` (JSON, 200 je Seite, nur aktive Sätze); einzelne Sigel mit `?sigel=…` (auch geschlossene) | ~4.300 Bibliotheken (3.700 in Schweden, dazu NO/DK/FI): Sigel, Name, Typ, Kommunkod, Koordinaten, Adressen, Website, Träger | S248 = Q55502519 |

Ablauf wie bei der ICCU, mit diesen Unterschieden:

- Abgeglichen werden nur die schwedischen Einträge. Sigel aus Norwegen, Dänemark und Finnland
  zählen aber als bekannt und erscheinen nicht in der Bereinigung.
- Der Datensatz enthält keine ISIL, deshalb gibt es weder P791 noch einen Nebenschlüssel.
  Der Vergleich der Sigel ignoriert Groß-/Kleinschreibung.
- Wikidata-Sigel, die im Abzug fehlen, werden einzeln nachgefragt. Geschlossene Bibliotheken
  (`alive: false`) behalten ihr Sigel, nur wirklich unbekannte Sigel landen in der Bereinigung.
- Pool: Bibliotheken, Archive und Museen in Schweden; Labels und Aliasse zusätzlich auf Schwedisch
  und `mul`. Die Namenssuche außerhalb des Pools läuft in sv/mul/en, nur für Items am selben Ort.
- Neue Items (`<datum>_P13421_libris_Q34_neue_items_pruefen_partNN.txt`): `Lsv`, `Dsv`/`Dde`/`Den`
  („folkbibliotek i Båstad“), P31 nach Bibliothekstyp (Bokbuss → mobile library), P17, P131
  (Kommunkod → P525), P625, P6375, P281, P13421, P856.
  - Nur in Mix'n'match, kein CREATE: Firmen-, Museums- und KB-interne Bibliotheken sowie Einträge
    ohne Typ.
  - Gar nicht berücksichtigt: Bibliografien, Verlage und Testsigel.

Ergebnis LIBRIS 07.12.2026 (3.697 schwedische Einträge, Pool 5.752 Items):

| Status | Anzahl |
|---|---|
| vorhanden / prüfen | 2.228 / 32 |
| sicher (QS neu) | 69 |
| stark (Kandidaten-QS) | 22 |
| schwach (CSV), davon Name außerhalb des Pools | 370 / 222 |
| konflikt / mehrdeutig | 0 / 6 (u. a. fünf KB-Sigel → Q953058) |
| kein Treffer | 970 |
| neue Items vorgeschlagen (Prüfdatei) | 640 (72 ohne P131, weil LIBRIS keinen Kommunkod führt) |
| Mix'n'match | 842 |
| Wikidata-Sigel nicht im Abzug: geschlossen / unbekannt (Löschvorschlag prüfen) | 113 / 1 |

Stichprobe: 10 von 12 zufälligen Neuanlage-Vorschlägen wurden in der Wikidata-Volltextsuche geprüft, 2 Abfragen
scheiterten an der Drosselung. Ein Fall ist eine Dublette: „Riksdagens utredningstjänst“ (Q10655171) hat kein P31,
deshalb findet die Namenssuche das Item nicht.

## GND-Dump: Körperschaften ↔ Wikidata (P227)

```bash
python -m glamsync fetch --source gnd                          # Tabelle aus dem Dump erzeugen (~3 min, nur bei neuem Dump)
python -m glamsync registry --source gnd --country Q183 --limit 50   # Trockenlauf
python -m glamsync registry --source gnd --country Q183        # Deutschland (inkl. DDR und Deutsches Reich)
python -m glamsync registry --source gnd --country Q183 --include-historical  # auch aufgelöste/frühere Namen
python -m glamsync export-mnm --country Q183                   # Mix'n'match-Dateien (CSV) erneut schreiben
python -m glamsync export-mnm --country Q183 --include-historical
python -m glamsync labels --source gnd --country Q183          # deutsche Labels/Beschreibungen/Aliase (QS)
```

Voraussetzung sind die drei Dumps und `GND_DUMP_PATH` (siehe „GND-Dump Körperschaften“ unter
„Erkundung der Quellen“). `registry --source gnd` erzeugt die Tabelle bei Bedarf selbst.
Für die Prüfung auf Umlenkungen und Löschungen kommt die monatliche Datei dazu:

```bash
curl -o data/gnd/authorities-gnd_umlenk_loesch_20261113.jsonld.gz \
  https://data.dnb.de/opendata/authorities-gnd_umlenk_loesch_20261113.jsonld.gz   # 8,5 MB
```

`GND_REDIRECTS_PATH` zeigt darauf. Ohne Angabe nimmt das Tool die neueste solche Datei neben dem
Dump. Fehlt sie ganz, läuft der Abgleich ohne diese Prüfung, mit Warnung und Hinweis in der
Zusammenfassung.

**Ziel und Umfang.** Gesucht werden Museen, Bibliotheken und Archive aus der GND, deren GND in
Wikidata fehlt. Für P227 entstehen **keine QuickStatements**, denn die Erkundung hat gezeigt:

- Die Wikidata-Links der GND sind Rückverweise auf vorhandene P227-Aussagen. Von 2.506
  deutschen Einrichtungen mit Link fehlte P227 bei keinem einzigen Item, das nicht schon an
  einem anderen Item hing.
- Die GND enthält keine ISIL.

Ergebnis sind daher eine **Kandidatenliste nach Name und Ort** zur Handprüfung und
**Mix'n'match-Dateien**. Für Items, die die GND schon tragen, erzeugt `labels` außerdem deutsche
Labels, Beschreibungen und Aliase (siehe unten).

**Tabelle** (`data/gnd_einrichtungen.sqlite`, Tabelle `body`, eine Zeile je Einrichtung). Der
Dump wird streamend gelesen und auf zwei Bedingungen gefiltert:

- **Typfilter Körperschaft:** mindestens ein `@type` aus `CorporateBody`, `OrganOfCorporateBody`,
  `Company`, `MusicalCorporateBody`, `ReligiousCorporateBody`, `ReligiousAdministrativeUnit`,
  `ProjectOrProgram`, aber kein ausgeschlossener Typ (`FictiveCorporateBody`, Gebietskörperschaft,
  Kongress, Bauwerk, Person, Werk …);
- **Museum/Bibliothek/Archiv:** ein Oberbegriff, der in der Sachbegriff-Hierarchie unter
  Museum, Bibliothek oder Archiv liegt (streng, siehe Erkundung).

Gespeichert werden GND-ID, Name, Varianten und Kurzformen, Typ(en), Oberbegriffe, Land,
Orte (Name, QID, Koordinaten), Homepage, Wikidata/VIAF/ISNI aus `owl:sameAs`,
Gründungs- und Auflösungsdatum, übergeordnete Körperschaft (mit Namen) und umgelenkte alte GND-IDs.
Zum Zeitraum kommen hinzu:

| Spalte | Inhalt |
|---|---|
| `start_year`, `end_year` | genaues Jahr, nur bei genau einem Wert wie `1606`, `15.09.1883` oder `XX.05.1952`; sonst leer |
| `period_raw` | alle Rohwerte, z. B. `1606–1749`, `1619 / 1962–1810`, `ca. 1972-2002` (kombiniertes Feld) |
| `closed` | Ende vorhanden oder Bereich mit Ende im kombinierten Feld |
| `predecessors` | `gndo:precedingCorporateBody` |
| `successors` | Sätze (aller Körperschaften), die diesen als Vorgänger nennen |
| `historical` | abgeschlossen **und** ohne Nachfolger |

Daraus folgt der Zeitraum-Status: `historisch` (aufgelöst) oder `vorgaenger` (frühere Namensform
mit Nachfolgesatz). Ein fehlendes Ende gilt nicht als Beleg, dass die Einrichtung besteht. Bei
geänderten Spalten baut das Tool die Tabelle beim nächsten Lauf neu (`SCHEMA_VERSION`). In
derselben SQLite-Datei steht die Tabelle `redirect` (`old_id`, `new_id`, `kind` = `umgelenkt` |
`geloescht`).
Die DNB liefert Umlaute zerlegt (Unicode NFD, „a“ + Trema). `GndBody` bringt alle Texte in die
übliche Form NFC; das wirkt auch auf eine schon gebaute Tabelle und gespeicherte Ergebnisse.
Defekte Knoten und Sätze werden übersprungen, gezählt und geloggt. Sätze mit falscher Prüfziffer
werden ebenfalls gezählt.

**Land.** Grundlage ist `geographicAreaCode`. Laut GND-Vokabular bedeuten `XA-DE` Deutschland,
`XA-DDDE` „Deutschland (DDR)“ (22.479 Körperschaften) und `XA-DXDE` „Deutschland, Deutsches Reich“
(109.990, bis 1945). `--country Q183` umfasst alle drei, und jedes bekommt eigene
Mix'n'match-Dateien (`DE`, `DDR`, `DR`). Einrichtungen des Deutschen Reichs können heute
außerhalb Deutschlands liegen, z. B. in Königsberg. Bei mehreren Codes gilt die Reihenfolge
DE, DDR, DR. `Q40` umfasst `XA-AT*`, `Q39` umfasst `XA-CH*`. Der Wikidata-Pool für Q183 enthält
auch Items mit P17 = DDR (Q16957); Items mit P17 = Deutsches Reich sind nicht im Pool.

**Normalisierung** (`normalize.py`). GND-IDs werden normalisiert (`…/gnd/5036103-x` → `5036103-X`).
`gnd_checksum_ok` prüft die Prüfziffer nach Modulo 11 mit den Gewichten 2, 3, … von rechts:

- neue IDs: (11 − Summe mod 11) mod 11;
- alte IDs mit Bindestrich: Summe mod 11;
- in beiden Fällen steht 10 für X.

Das Verfahren ist an allen 2,1 Mio. IDs der drei Dumps belegt. Eine falsche Prüfziffer an einer
Wikidata-P227 erscheint nur im Bericht. `normalize_gnd` prüft weiterhin nur das Format, damit
andere Abläufe solche Werte nicht zur Löschung vorschlagen.

**Abgleich** (`glamsync/gnd.py`, ohne Netz, getestet):

| Status | Regel | Ausgabe |
|---|---|---|
| `vorhanden` | GND steht an genau einem Item (P227, ganz Wikidata) | – |
| `vorhanden_alt` | eine umgelenkte alte GND der Einrichtung steht an einem Item | Bericht |
| `kandidat_sicher` | aus stark/schwach: genau ein Item ohne P227, Ort gleich, ein GND-Name ist einem **Label** (nicht Alias) sehr ähnlich (kompakt ≥ 0,95, Ortsname darf fehlen); kein anderer sicherer Kandidat für dasselbe Item | `<datum>_P227_gnd_<land>_neu_partNN.txt`, nicht in Mix'n'match |
| `kandidat_stark` | genau ein Pool-Item mit **gleichem Namen UND gleichem Ort**, ohne P227 | CSV, Handprüfung |
| `konflikt` | der starke Kandidat hat schon eine andere P227 (Vorgänger, Untereinheit, GND-Dublette?) | Bericht |
| `mehrdeutig` | GND an mehreren Items, mehrere starke Kandidaten, oder ein Item ist starker Kandidat für mehrere GND | Bericht |
| `kandidat_schwach` | Name gleich bei anderem/unbekanntem Ort; Name ähnlich (≥ 0,85) bei gleichem Ort; Website gleich bei ähnlichem Name (≥ 0,6) | CSV |
| `kein_treffer` | – | – |
| `historisch` | abgeschlossen, ohne Nachfolger: keine Kandidatensuche | Bericht |
| `vorgaenger` | abgeschlossen, mit Nachfolgesatz: keine Kandidatensuche | Bericht |
| `gnd_umgelenkt` / `gnd_geloescht` | die GND ist nach dem Dump-Stand umgelenkt bzw. gelöscht (Umlenkungsdatei) | Bericht |

`historisch` und `vorgaenger` greifen nur, wenn die GND nicht schon in Wikidata steht. Mit
`--include-historical` werden diese Einrichtungen normal gesucht und exportiert; die
Mix'n'match-Beschreibung nennt dann Zeitraum und „aufgelöst“ bzw. „früherer Name“. Umgelenkte und
gelöschte GND erscheinen nie als Kandidat und nie in Mix'n'match.

- **Gleicher Name:** wie beim Registerabgleich nach Normalisierung identisch. Verglichen
  werden Haupt-, Varianten- und Kurzform der GND, jeweils auch mit angehängtem Ort, mit Labels
  und Aliassen (de/en). Der Name ohne Orts-Klammer (`Stadtarchiv (Oberursel (Taunus))` →
  `Stadtarchiv`) zählt nur zusammen mit gleichem Ort.
- **Gleicher Ort:** Es reicht eine der folgenden Bedingungen:
  1. Die Wikidata-QID des GND-Orts kommt beim Item vor, als P131 (eine oder zwei Stufen),
     P276, P276/P131 oder P159.
  2. Der Ortsname stimmt mit dem Label eines dieser Orte überein.
  3. Die Koordinaten liegen höchstens 10 km vom GND-Ort entfernt.
- **Mutter-Einrichtung:** Hat ein Item als P227 die GND der übergeordneten Körperschaft, ist
  es kein Kandidat. So wird etwa die „Staatsbibliothek zu Berlin. Ostasienabteilung“ nicht der
  Staatsbibliothek (Q170109) zugeordnet.
- **Pool:** Wikidata-Items des Landes mit P31/P279* = Museum, Bibliothek oder Archiv.
- **Formatbefunde:** P227-Werte im Pool mit falschem Format oder falscher Prüfziffer stehen
  nur im Bericht.

**Zeitraum bei vorhandenen GND-IDs.** Für jede Einrichtung mit Status `vorhanden` liest das Tool
P571 und P576 des Items live und füllt im Bericht die Spalten `gnd_zeitraum`, `gnd_historisch`,
`wd_p571`, `wd_p576` und `anmerkung`. Die Anmerkungen stehen nur im Bericht:

| Anmerkung | Regel |
|---|---|
| `historisch_in_wikidata` | GND: aufgelöst (ohne Nachfolger); Item ohne P576 |
| `zeitraum_abweichend` | genaues GND-Gründungsjahr ≠ P571 (nur bei Sätzen ohne Vorgänger) oder genaues Auflösungsjahr ≠ P576 (nur bei aufgelösten) |
| `vorgaenger_gnd` | Item trägt die GND einer früheren Namensform |
| `p576_nur_in_wikidata` | GND ohne Ende, Item mit P576 |

Vorschläge für Gründung (P571), Auflösung (P576) und den Zeitraum an P227 macht seit 05.12.2026 das
Kommando `gnd-daten` (siehe „Gründung, Auflösung und Zeitraum aus der GND“). Die frühere Option
`--propose-dates` ist entfallen: Sie deutete jedes GND-Ende ohne Nachfolger als Auflösung und
prüfte Fusionen nicht.

**Umgelenkte und gelöschte P227 in Wikidata.** Geprüft werden alle P227-Werte des Pools und alle
alten IDs, deren Endziel eine Einrichtung des Laufs ist. Ketten werden bis zum Endziel aufgelöst.
Bereits als `deprecated` markierte Aussagen bleiben unberührt.

| Befund | Ausgabe |
|---|---|
| `p227_umgelenkt`, alte Aussage ohne Quellen und Qualifikatoren, Ziel an keinem anderen Item | Korrektur-QuickStatements: alte Aussage entfernen, Ziel mit Quelle ergänzen (falls es fehlt) |
| `p227_umgelenkt`, mit Quellen/Qualifikatoren oder Ziel an anderem Item | nur Bericht (von Hand deprecaten) |
| `p227_geloescht` | nur Bericht |

Aufspaltungen (mehrere Ziele) werden nie automatisch bearbeitet; die Datei enthält derzeit keine.

**Mix'n'match** (`out/<datum>/<datum>_P227_mnm_gnd_<typ>_<land>.csv`, je Typ und Land). Aufgenommen werden
alle Einrichtungen, deren GND weder aktuell noch als alte ID in Wikidata steht, also auch
Kandidaten, Konflikte und Fälle ohne Treffer. Ohne `--include-historical` fehlen historische
Einrichtungen und frühere Namensformen. Die Datei hat eine Kopfzeile und folgende Spalten:

| Spalte | Inhalt |
|---|---|
| `id` | GND-ID |
| `name` | Hauptname aus der GND |
| `description` | Ort; Oberbegriff (z. B. Kunstmuseum); Zeitraum (`1907–1990`, `gegr. 1907`, `bis 1990`); `DDR` bzw. `Deutsches Reich`; `Teil von:` übergeordnete Körperschaft. Höchstens 255 Zeichen, **ohne ISIL** (nicht in der GND) |
| `url` | `https://d-nb.info/gnd/<id>` (so stimmt der Link auch ohne Verknüpfung des Katalogs mit P227) |
| `type` | Q33506 Museum, Q7075 Bibliothek oder Q166118 Archiv |

Das Format folgt der Mix'n'match-Testdatei: CSV mit Komma, UTF-8, genau eine Kopfzeile.
Felder mit Komma oder Anführungszeichen werden in `"…"` gesetzt. Einrichtungen mit mehreren Typen
stehen in jeder passenden Datei.

**Katalog anlegen** auf <https://mix-n-match.toolforge.org/#/import>:

1. Neuen Katalog angeben. Die Property **P227** eintragen, dann übernimmt die Seite die Angaben
   der Property. Dazu Name, Beschreibung, Sprache `de` und als Standardtyp den Wert aus der
   Spalte `type` (z. B. Q33506). Für einen gemeinsamen Katalog aus mehreren Typen Q43229
   (Organisation) als Standardtyp wählen; jede Zeile behält ihren eigenen `type`.
2. Als Quelle die CSV-Datei hochladen und **Komma** als Trennzeichen wählen.
3. Mit **„Test“** die ersten bis zu 1.000 Zeilen ohne Änderung prüfen. Erst danach
   „Looks good, queue import/update“ wählen.

Weitere optionale Spalten der Importseite: `autoq` (Kandidat als automatische Zuordnung),
`P17`/`P131` und `coord` werden bewusst nicht geschrieben. Die Kandidaten sollen zuerst von Hand
geprüft werden, und die Koordinaten der GND bezeichnen nur den Ortsmittelpunkt.

**Ausgabe:**

- `out/<datum>/<datum>_P227_register_gnd_<land>.md` – Zusammenfassung mit GND-Zahlen (Dump, Einrichtungen je
  Typ/Land und Anteil mit Wikidata-Link, Status, Mix'n'match-Dateien)
- `out/<datum>/<datum>_P227_register_gnd_<land>.csv` – Kandidatenliste/Bericht, eine Zeile je Einrichtung
- `out/<datum>/<datum>_P227_register_gnd_<land>_formatfehler.csv` – P227-Formatbefunde im Pool
- `out/<datum>/<datum>_P227_register_gnd_<land>_umlenkungen.csv` – P227 auf umgelenkte/gelöschte GND
- `out/<datum>/<datum>_P227_gnd_<land>_korrektur_partNN.txt` – Korrekturen (je 500 Zeilen)
- `out/<datum>/<datum>_P227_mnm_gnd_<typ>_<land>.csv` – Mix'n'match
- `data/gnd_results_<land>_<datum>.json` – Grundlage für `export-mnm`

**Ergebnis 21.11.2026 (Q183, Kandidaten-Pool 17.146 Items).** 10.257 Einrichtungen: 9.788 DE,
61 DDR, 487 Deutsches Reich. Manche haben mehrere Typen.

| Status | Anzahl |
|---|---:|
| vorhanden | 2.830 |
| vorhanden_alt | 2 |
| kandidat_stark | 1.075 (Ort über QID 882, über Entfernung 189, über Namen 4; 27 davon aufgelöst) |
| kandidat_schwach | 1.187 |
| konflikt | 395 (meist Vorgänger oder GND-Dubletten, z. B. UB Bonn bis 1993 ↔ ULB Bonn) |
| mehrdeutig | 139 |
| kein_treffer | 4.629 |

- Eine Zufallsstichprobe von 30 starken Kandidaten war vollständig plausibel. Die Liste ist
  trotzdem nur zur Handprüfung gedacht.
- Im Pool gibt es keine P227-Formatfehler.
- Mix'n'match: 7.466 Zeilen in 9 CSV-Dateien. Größte Dateien: Museum DE 2.996, Bibliothek DE 2.997,
  Archiv DE 957, Bibliothek DR 398.

**Ergebnis 22.11.2026 mit Zeitraum und Umlenkungen** (damals mit `--propose-dates`, heute `gnd-daten`;
Umlenkungsdatei vom 13.11.2026):

| Status | DE (Q183) | AT (Q40) | CH (Q39) |
|---|---:|---:|---:|
| vorhanden | 3.538 | 253 | 285 |
| vorhanden_alt | 2 | 0 | 0 |
| kandidat_stark | 638 | 168 | 169 |
| kandidat_schwach | 876 | 119 | 120 |
| konflikt | 179 | 26 | 17 |
| mehrdeutig | 56 | 15 | 11 |
| kein_treffer | 3.668 | 496 | 255 |
| historisch | 383 | 43 | 22 |
| vorgaenger | 915 | 99 | 84 |
| gnd_umgelenkt | 2 | 0 | 0 |
| **Anmerkungen** (Items mit P227) | | | |
| historisch_in_wikidata | 46 | 4 | 4 |
| zeitraum_abweichend | 133 | 5 | 18 |
| vorgaenger_gnd | 243 | 25 | 20 |
| p576_nur_in_wikidata | 28 | 1 | 6 |
| **Vorschläge** | | | |
| P571 | 426 | 27 | 37 |
| P576 | 23 | 2 | 3 |
| P227-Korrekturen | 0 | 0 | 0 |

- Seit dem 21.11. ist `vorhanden` gestiegen (2.830 → 3.538), vor allem durch die Zuordnungen in
  Mix'n'match. Starke Kandidaten sinken von 1.075 auf 638, weil historische Einrichtungen und
  frühere Namensformen nicht mehr gesucht werden.
- **P227 auf umgelenkte GND (DE):** 6 Aussagen. Drei haben eine Quelle, bei dreien steht das Ziel
  an einem anderen Item. Alle sechs stehen daher nur im Bericht.
- Mix'n'match ohne historische Einrichtungen: DE Museum 2.122, Bibliothek 2.188, Archiv 773;
  AT 482/184/163; CH 369/132/72.
- Die Stichprobe von P571 war plausibel. Bei P576 führten Wiedereröffnungen zu Fehlern, z. B.
  Schlossmuseum Darmstadt; die Regel schließt sie jetzt aus.

### Deutsche Labels, Beschreibungen und Aliase aus der GND

`labels --source gnd` liest live alle Items, deren P227 (nicht deprecated) auf eine Einrichtung
der Tabelle zeigt, mit ihrem deutschen und „mul“-Label, der deutschen Beschreibung und den
Aliassen (de/mul). Daraus entstehen QuickStatements, die nur **ergänzen**:

| Art | Bedingung | Wert |
|---|---|---|
| `Lde` | kein de- und kein mul-Label | GND-Name; eine Orts-Klammer wird angehängt: „Stadtarchiv (Kelsterbach)“ → „Stadtarchiv Kelsterbach“ |
| `Dde` | keine de-Beschreibung, GND mit Ort | „Oberbegriff in Ort“, z. B. „Heimatmuseum in Weißenhorn“, „wissenschaftliche Bibliothek in München“; sind alle GND-Sätze des Items aufgelöst: „ehemaliges …“/„ehemalige …“ |
| `Ade` | Name ist weder Label noch schon Alias | Hauptname und Varianten der GND in Label-Form; seit 09.12.2026 streng ausgewählt wie bei `forschung` (`research.trim_aliases`: ein Name + höchstens ein Kürzel je Item) |

- **Nur passende Items:** Die GND muss an genau einem Item stehen, und das Item muss in Wikidata
  ein Museum, eine Bibliothek oder ein Archiv sein (P31/P279*). Für Menschen (Q5), andere Items und
  GND an mehreren Items gibt es nur einen Hinweis im Bericht, weil die P227 dort zu prüfen ist.
- **Oberbegriff:** der erste GND-Oberbegriff, der eine Einrichtung benennt (…museum, …bibliothek,
  …archiv, …bücherei, …sammlung, …galerie, …thek), sonst Museum/Bibliothek/Archiv. Ein führendes
  Adjektiv wird kleingeschrieben.
- **Aliase ohne:** übrige Klammerformen (Zeiträume, Übersetzungen, GND-Zusätze),
  Hierarchieformen „Träger. Einrichtung“, erkennbar fremdsprachige Formen und Kürzel mit bis zu
  3 Zeichen (z. B. „ULB“, „MAK“; nicht eindeutig) sowie Einwortformen ohne Leerzeichen und
  Bindestrich (z. B. „Bistumsarchiv“, „HStAS“; Bindestrich-Namen wie „Städel-Museum“ bleiben).
- **Sprachprüfung der Aliase** (`glamsync/lang.py`, Hunspell): Ein Alias entfällt, wenn er kein
  rein deutsches Wort enthält, aber ein fremdsprachiges („German Historical Museum“, „Muzeum
  Narodowe“, „Galleria di Stato“), oder in nichtlateinischer Schrift steht. Wörter in beiden
  Sprachen („Museum“, „Berlin“), Eigennamen („Folkwang“, „Selma“) und Abkürzungen entscheiden nichts.
  Benötigt `hunspell` mit `de_DE` (und `en_US`/`en_GB`); weitere Sprachen über eine Wortliste und
  Buchstaben außerhalb des deutschen Alphabets.
- **Bereits eingespielte fremdsprachige Aliase entfernen:** `<datum>_Ade_gnd_Q183_loeschen_partNN.txt`
  mit `-Q…<TAB>Ade<TAB>"Alias"` (QuickStatements entfernt genau diesen einen Alias über
  `wbsetaliases remove`); Prüfliste `<datum>_Ade_aliase_fremdsprachig_gnd_Q183.csv`.
- **Eindeutigkeit:** Wikidata verlangt Label + Beschreibung je Sprache eindeutig. Ergäbe sich
  dasselbe Paar für mehrere Items im Lauf, entfällt die Beschreibung. Kollisionen mit Items
  außerhalb des Laufs meldet erst QuickStatements.
- Für Werte gibt es keine Fundstellen. Werte mit Anführungszeichen werden ausgelassen.
- Direkt nach dem Einspielen erneut ausführen: `GLAMSYNC_WIKIDATA_CACHE_HOURS=0` setzen.

Ausgabe: `out/<datum>/<datum>_{Lde,Dde,Ade}_gnd_<land>_neu_partNN.txt` (je 500 Zeilen) und
`out/<datum>/<datum>_bezeichnungen_gnd_<land>.csv` (Vorschläge und Hinweise je Item).

**Ergebnis 21.11.2026 (Q183):** 3.279 Items tragen eine GND aus der Tabelle. Vorschläge:
8 Labels, 253 Beschreibungen, 4.934 Aliase an 1.893 Items. 195 Hinweise: 178 × „P31 ist kein
Museum/Bibliothek/Archiv“, 17 × GND an mehreren Items.

## Städte: Europeana-Orte ↔ Wikidata (P7704)

Europeana führt auch Orte (`http://data.europeana.eu/place/<n>`), deren `sameAs` auf
Wikidata zeigt. Zunächst werden nur **Großstädte** abgeglichen, standardmäßig in ganz Europa:

```bash
python -m glamsync cities                               # alle europäischen Staaten (Standard)
python -m glamsync cities --country Q183                # nur Deutschland
python -m glamsync cities --country Q183,Q40,Q39 --min-population 50000
python -m glamsync cities --min-population 150000 --only-population   # Grenze auch für „Großstadt“
python -m glamsync cities --from-europeana                          # alle Städte/Gemeinden mit Objekten
```

- **Länder (`europa`):** Alle souveränen Staaten (Q3624078) mit Kontinent Europa (P30 Q46),
  ohne aufgelöste Staaten, zusammen 49. Dazu kommen Niederlande (Q55) und Dänemark (Q35),
  weil deren Städte P17 = Landesteil tragen und nicht das Königreich. Transkontinentale
  Staaten (Russland, Türkei, Kasachstan, Georgien) gehen vollständig ein. Die Länder werden
  einzeln abgefragt; ein Land mit SPARQL-Fehler steht in der Zusammenfassung.
- **Grundmenge:** P31/P279* Großstadt (Q1549591) **oder** Stadt (Q515) mit P1082 ≥ 100.000,
  jeweils ohne aufgelöste Städte (P576, z. B. Altona). Die Klasse allein reicht nicht, Berlin
  hat z. B. kein P31 Großstadt.
- **Zuordnung** nur über sameAs: Jede Stadt wird einzeln über
  `GET /entity/resolve?uri=http://www.wikidata.org/entity/<QID>` aufgelöst. Es gibt keinen
  Namensabgleich.
- **Wertform:** `place/<n>` (seit 20.11.2026). Das ist die aktuelle Europeana-ID
  (`http://data.europeana.eu/place/<n>`, Webseite `…/collections/place/<n>`). `place/base/<n>`
  leitet Europeana nur noch per 301 um, und in die Webseiten-URL kopiert führt es zu einem 404.
  Vorhandene `place/base/<n>`-Werte in Wikidata gelten weiter als gültig (`identisch`, keine
  Korrektur). Der Format-Constraint von P7704 verlangt noch `/base/`, Diskussionsentwurf:
  [docs/P7704_place_ohne_base.md](docs/P7704_place_ohne_base.md). Schalter:
  `normalize.WITH_BASE` (gilt für alle Typen außer Organisationen, auch für Personen).
- **Europeana-Dubletten:** Viele Städte gibt es in Europeana zwei- oder dreimal mit
  identischen Daten. Weil P7704 einwertig ist, gilt:
  1. Führt Wikidata bereits einen der Orte, zählt dieser.
  2. Sonst wird der Ort mit eindeutig den meisten verknüpften Objekten vorgeschlagen.
  3. Bei Gleichstand ist der Fall `mehrdeutig` und steht nur im Bericht.
- **Objektzahl:** Treffer der Europeana-Suche `edm_place:"http://data.europeana.eu/place/<n>"`.
  `isAggregatedBy.recordCount` der Entity API weicht davon ab (z. B. Prag 47.934 statt 97.951,
  02.12.2026).
- **Orte ohne Objekte:** Findet die Suche unter dem vorgeschlagenen Ort nichts, bekommt er wie bei den Personen den Status
  `fehlt_ohne_objekte` und landet in einer eigenen QS-Datei (zunächst nicht einspielen).
- **Ausgabe:**
  - `out/<datum>/<datum>_P7704_staedte_<land|europa>.csv` (Bericht mit Länderspalte) und
    `out/<datum>/<datum>_P7704_staedte_<land|europa>.md` (Zusammenfassung mit Tabelle je Land und Dublettenliste);
  - `out/<datum>/<datum>_P7704_staedte_<land>_{neu,korrektur,loeschen}_partNN.txt`,
    Fundstelle S248 Europeana (Q234110) + S813;
  - `out/<datum>/<datum>_P7704_staedte_<land>_ohne_objekte_partNN.txt` – Orte ohne Objekte.

**Ergebnis 16.11.2026 (Europa, 51 Länder, 802 Städte):**

| Status | Anzahl |
|---|---:|
| fehlt_in_wikidata → QS (12 Dateien) | 554 |
| kein_treffer | 198 |
| mehrdeutig (Europeana-Dubletten) | 49 |
| identisch (Paris) | 1 |
| konflikt (Graz) | 1 |

- 38 Dubletten wurden nach Objektzahl aufgelöst, z. B. Dresden mit 7.572 zu 0 Objekten.
- `kein_treffer` betrifft fast nur die Türkei (122), Kasachstan (21), Georgien, Kosovo und
  Zypern. Europeana führt diese Orte gar nicht, auch Istanbul und Ankara nicht.
- **Graz (Q13298)** hat in Wikidata `place/base/80869`. Das ist der Europeana-Ort „Innere
  Stadt“ (sameAs Q250880). Graz selbst ist `place/base/80868`.
- München heißt in Europeana fälschlich „Monaco“; sameAs, GND und Koordinaten passen aber.

## Personen: Europeana-Agents ↔ Wikidata (P7704, P227)

```bash
python -m glamsync persons        # alle ~170.000 Europeana-Agents, nur P7704
python -m glamsync persons --gnd  # zusätzlich P227: Items ohne GND suchen, über lobid prüfen (langsam)
```

### Konzept

**Ziel.** Europeana führt rund 170.000 Agents (überwiegend Personen) unter
`http://data.europeana.eu/agent/<n>`. Für Personen in Wikidata werden zwei Werte ergänzt:

- **P7704** `agent/<n>` (aktuelle Europeana-Form, Webseite `…/collections/person/<n>`; vorhandene
  `agent/base/<n>` gelten weiter als gültig), die Verknüpfung zu Europeana;
- **P227 GND**, wenn sie in Wikidata fehlt und Europeana sie nennt.

**Datenlage (geprüft 18.11.2026).**

- Alle Agents der Stichprobe (700) haben im sameAs eine Wikidata-QID, gut die Hälfte (388)
  zusätzlich eine GND.
- Wikidata führt bereits 158.437 `agent/base/…`-Werte. Die Lücke ist also klein im
  Verhältnis, aber in absoluten Zahlen relevant.
- DDB-Personenseiten haben keine eigene Wikidata-Property, sie sind über die GND adressiert.
  Deshalb ist die DDB hier keine eigene Quelle.

**Schlüssel und Reihenfolge.**

1. **sameAs → QID.** Weiterleitungen werden aufgelöst, gelöschte Items werden zu `kein_treffer`.
2. **GND** dient als Gegenprobe: Zeigt die GND des Agents in Wikidata auf ein *anderes* Item,
   ist der Fall `mehrdeutig` und wird nur berichtet. Agents ganz ohne QID werden nur bei
   eindeutigem GND-Treffer (P227) zugeordnet.
3. Es gibt keinen Namensabgleich.

**Klassifikation P7704** (je Wikidata-Item, P7704 ist einwertig).

| Status | Bedeutung | Aktion |
|---|---|---|
| `identisch` | Wikidata führt einen der Agents dieses Items | – |
| `fehlt_in_wikidata` | Mensch (P31 Q5) ohne agent-Wert, Agent frei, GND widerspricht nicht | QS neu |
| `konflikt` | Wikidata führt einen anderen Agent | Bericht |
| `mehrdeutig` | Dublette ohne Favorit, Agent schon an anderem Item, GND zeigt auf anderes Item, sameAs mit mehreren QIDs | Bericht |
| `kein_mensch` | Item ist kein Mensch (Organisation, Gruppe, fiktive Figur …) | Bericht |
| `kein_treffer` | QID existiert nicht | Bericht |
| `fehlt_ohne_objekte` | wie `fehlt_in_wikidata`, aber der Agent hat in Europeana 0 Objekte (`isAggregatedBy.recordCount`) | eigene QS-Datei, zunächst nicht einspielen |
| `abgelehnt_in_wikidata` | derselbe Agent steht am Item schon mit Rang „veraltet“ (z. B. Vermischung, zurückgezogener Identifikator) | Bericht |

Europeana-Dubletten (mehrere Agents → dieselbe QID) werden wie bei den Städten nach den
meisten verknüpften Objekten (`isAggregatedBy.recordCount`) entschieden, bei Gleichstand
nur berichtet.

**P227 GND.** Ein Vorschlag entsteht nur, wenn alle Bedingungen erfüllt sind:

- das Item ist sicher zugeordnet (`identisch` oder `fehlt_in_wikidata`) und ein Mensch;
- in Wikidata fehlt P227;
- Europeana nennt genau eine GND, und diese hängt an keinem anderen Item;
- **lobid-gnd** bestätigt eine aktuelle Personen-GND (`DifferentiatedPerson`), die nicht
  umgelenkt wurde. Ist die GND nicht prüfbar, keine Person oder umgelenkt, erhält der Fall
  den Status `gnd_problem` und steht nur im Bericht.

**Bereinigung (Rückrichtung).** Wikidata-Werte `agent/<n>` bzw. `agent/base/<n>`, deren Nummer in der
Europeana-Liste fehlt, werden einzeln abgefragt:

- **404** → `loeschen_pruefen` (Agent existiert nicht mehr);
- **Weiterleitung auf eine andere Nummer** → Korrektur auf den neuen Wert (Europeana hat
  zusammengeführt).

In beiden Fällen gilt: nur ohne Quellen/Qualifier, sonst nur Bericht.

**Ausgabe.**

- `out/<datum>/<datum>_P7704_personen_neu_partNN.txt` – nur Agents mit mindestens einem Objekt in Europeana
- `out/<datum>/<datum>_P7704_personen_ohne_objekte_partNN.txt` – Agents ohne Objekte (`fehlt_ohne_objekte`);
  formal korrekt, die Europeana-Seite zeigt aber keine Treffer – **zunächst nicht einspielen**
- `out/<datum>/<datum>_P227_personen_neu_partNN.txt`
- `out/<datum>/<datum>_P7704_personen_korrektur_partNN.txt` und `…_personen_loeschen_pruefen_…`
- `out/<datum>/<datum>_personen.csv` (nur Abweichungen) und `out/<datum>/<datum>_personen.md` (Zusammenfassung)

Alle Vorschläge haben die Fundstelle S248 Europeana (Q234110) + S813.

**Aufwand.**

- Europeana: rund 1.700 Seiten à 100, **fest sortiert** (`sort=id asc`). Ohne Sortierung
  liefert das Deep Paging Dubletten und lässt Agents aus (im ersten Lauf nur 131.165
  verschiedene von 170.053). Gecacht wird nur die kompakte Form (id, Label, QIDs, GND).
- Wikidata: Der Bestand wird in Teilabfragen (Form mit/ohne `base`, je nach erster Ziffer der
  Nummer) geladen; Detaildaten werden nur für die Lücke (und mit `--gnd` für die
  P227-Kandidaten) abgerufen. Die P227-Suche ist seit 22.11.2026 standardmäßig aus: Sie ist
  teuer und hat zuletzt keinen Vorschlag ergeben.
- Wartezeit: Je Anfrage wird insgesamt höchstens 40 s auf einen Server gewartet
  (`http.MAX_WAIT`, gilt für 429/5xx/Netzwerkfehler und Retry-After). Danach wird die Anfrage
  übersprungen. Wo eine fehlende Antwort zu falschen Vorschlägen führen würde (Bestand aus
  Wikidata), bricht der Lauf stattdessen ab; bei lobid und je Land im Städteabgleich wird nur
  der eine Eintrag ausgelassen.
- lobid: nur für die GND, die als P227 vorgeschlagen würden.

### Ergebnis (Lauf 19.11.2026)

170.053 Europeana-Agents, 169.915 verschiedene Wikidata-Items, 158.387 vorhandene agent-Werte.

| Status P7704 | Anzahl |
|---|---:|
| identisch | 156.986 |
| fehlt_in_wikidata → QS `…_personen_neu_…` | 7.414 |
| fehlt_ohne_objekte → QS `…_personen_ohne_objekte_…` (zunächst nicht einspielen) | 4.653 |
| kein_mensch | 463 |
| konflikt | 366 |
| mehrdeutig | 105 (85 sameAs mit mehreren QIDs, 18 Agent schon an anderem Item, 2 Dubletten) |
| kein_treffer | 13 |

- **P227: keine Vorschläge.** Jedes Item, für das Europeana eine GND nennt, hat sie in
  Wikidata bereits eine P227 – Europeana hat seine GND-Verweise offenbar aus Wikidata übernommen.
- **Bereinigung:** 1.218 Wikidata-Werte zeigen auf Agents, die Europeana nicht mehr kennt
  (404). 1.215 davon haben Quellen/Qualifier (nur Bericht), 3 stehen in
  `…_personen_loeschen_pruefen_…`. Zusammenführungen (Weiterleitungen) gab es keine.
- **Link-Hinweis:** Der bevorzugte Formatter von P7704 (`https://data.europeana.eu/$1`) funktioniert.
  Die zusätzlichen Formatter `…/en/$1` und `…/fr/$1` liefern für jede ID 404 (Stand 19.11.2026).
- In 194 Vorschlägen hat das Wikidata-Item kein deutsches/englisches Label; die Zuordnung
  beruht wie alle anderen auf sameAs.

## Organisationen europaweit: Europeana ↔ Wikidata (P7704)

```bash
python -m glamsync organisations                  # Stufe 1 (sameAs) + Stufe 2 (Website/Kennung)
python -m glamsync organisations --no-candidates  # nur Stufe 1
```

`compare` arbeitet je Land (englisches Länderlabel, Grundmenge Museum/Bibliothek/Archiv, DDB).
Dabei fehlen Organisationen ohne Land (156), und „Netherlands“/„Kingdom of the Netherlands“ bzw.
„Czechia“/„Czech Republic“ sind getrennte Länder. `organisations` gleicht deshalb **alle**
Europeana-Organisationen ab, unabhängig vom Land und vom Typ, und nur mit Europeana als Quelle.

**Stufe 1 – sameAs → QID** (Weiterleitungen aufgelöst), Befund je Item (P7704 ist einwertig):

| Status | Regel | Ausgabe |
|---|---|---|
| `identisch` | Item führt einen der Werte (auch als `organization/…`) | – |
| `konflikt` | Item führt einen anderen P7704-Wert, auch `agent/…` | Bericht |
| `kein_treffer` | QID existiert nicht | Bericht |
| `kein_organisation` | P31 liegt nicht unter Organisation (Q43229), z. B. Palast, Kirchengebäude, Zeitschrift; oder das Item hat eine Einwohnerzahl (P1082), ist also das Gebiet (Gemeinde, Region) und nicht die Verwaltung | Bericht |
| `mehrdeutig` | Europeana-Dublette ohne Favorit (nach Objekten), Wert an anderem Item, mehrere QIDs | Bericht |
| `abgelehnt_in_wikidata` | derselbe Wert steht am Item mit Rang „veraltet“ | Bericht |
| `fehlt_in_wikidata` | Organisation, **ein Name gleich**, Objekte > 0 | `<datum>_P7704_organisationen_neu_…` |
| `fehlt_ohne_objekte` | ebenso, aber 0 Objekte in Europeana | `…_ohne_objekte_…` (zunächst nicht einspielen) |
| `name_pruefen` | sonst passend, aber **kein Name gleich** | `…_pruefen_…`, **auskommentiert** |

„Name gleich“ heißt: nach Normalisierung (Kleinschreibung, ohne diakritische Zeichen und
Satzzeichen, ß→ss, &→and) identisch. Verglichen werden alle Europeana-Namen (prefLabel aller
Sprachen, altLabel, Akronyme) mit allen Labels und Aliassen des Items in allen Sprachen. Namen
unter 4 Zeichen zählen nicht. Typische Fälle für `name_pruefen`: Europeana verknüpft eine
Untereinheit mit der Mutter („SKD. Gemäldegalerie Alte Meister“ → SKD), ein Museum mit seinem
Gebäude oder ganz falsch („American School of Classical Studies at Athens“ → Sardinien).

**Stufe 2 – Organisationen ohne sameAs** (und ohne Wert in Wikidata). Gesucht wird über:

- die **Website**: Europeana-`homepage` gegen P856, in allen Formen mit http/https, mit/ohne
  `www.` und Schluss-Slash; außerdem nur die Domain (schwächer, oft die Mutter-Organisation);
- die Kennungen **GND, VIAF, ISNI** aus dem sameAs.

Kandidaten sind nur Organisationen (wie in Stufe 1, also auch ohne Einwohnerzahl), die nicht
schon sameAs-Ziel einer anderen Europeana-Organisation sind.

| Status | Regel | Ausgabe |
|---|---|---|
| `kandidat_stark` | genau ein Item mit gleicher Website bzw. Kennung **und** gleichem Namen | `…_kandidaten_…` |
| `kandidat_schwach` | genau ein Item: Website/Kennung + ähnlicher Name (≥ 0,85) oder Domain + gleicher Name | `…_kandidaten_…`, **auskommentiert** |
| `konflikt` | Kandidat führt schon einen anderen P7704-Wert (Europeana-Dublette?) | Bericht |
| `mehrdeutig` | mehrere Kandidaten, oder ein Item ist Kandidat für mehrere Organisationen | Bericht |
| `identisch` | Wikidata führt den Wert, Europeana hat keinen sameAs (Rückmeldung an Europeana) | Bericht |

Kandidaten von Organisationen ohne Objekte stehen in `…_kandidaten_ohne_objekte_…`.

**Auskommentierte Zeilen.** In `…_pruefen_…` und für schwache Kandidaten steht je Vorschlag eine
Hinweiszeile und darunter der Befehl, beide mit `#`:

```
## organisation/5120 „Moldova Iași National Museum Complex - Art Museum“ ↔ Q18540862 „Muzeul de Artă Iași“ – kein Name gleich (Ähnlichkeit 0.39)
#Q18540862|P7704|"organisation/5120"|S248|Q234110|S813|+2026-11-27T00:00:00Z/11
```

Geprüfte Befehle entkommentieren, dann die übrigen `#`-Zeilen entfernen und erst danach
einspielen, z. B. `grep -v '^#' datei.txt > datei_geprueft.txt`. QuickStatements dokumentiert
`#`-Zeilen im V1-Format nicht als Kommentar.

**Formatprüfung.** Vorhandene Werte `organization/<n>` werden auf `organisation/<n>` korrigiert
(`…_korrektur_…`, Löschen + Neu, siehe „Befunde zu Wikidata“), sofern die Aussage weder Quellen
noch Qualifikatoren hat und die ID in der Europeana-Liste steht. Ungültige Werte ohne Quellen und
Qualifikatoren kommen nach `…_loeschen_…`. Dubletten (ein Wert an mehreren Items) erscheinen nur im
Bericht, auch ihre Korrektur (z. B. `organization/4648` an zwei Items „Bernhard-Heiliger-Stiftung“).

**Klassenprüfung.** Ob eine Klasse unter Q43229 liegt, wird mit `P279*` in kleinen Paketen
abgefragt, mit `hint:gearing "forward"` (rund 0,2 s je Klasse). Das Ergebnis speichert das Tool dauerhaft in
`data/klassen_organisation.json`. Zum Erneuern die Datei löschen.

**Drosselung.** Der Lauf stellt einige hundert SPARQL-Abfragen. Verlangt der Query-Service eine
längere Pause (HTTP 429 mit Retry-After), wartet `organisations` sie ab (höchstens 300 s,
zwei Wiederholungen). Eine fehlende Antwort könnte sonst einen Kandidaten fälschlich eindeutig
machen. Die anderen Kommandos brechen weiterhin nach 40 s ab.

**Ausgabe:** `out/<datum>/<datum>_P7704_organisationen.csv` (eine Zeile je Befund, Spalte `datei` nennt die
QS-Datei, `(#)` = auskommentiert), `out/<datum>/<datum>_P7704_organisationen.md` (Zusammenfassung mit
Tabelle nach Land), `out/<datum>/<datum>_P7704_organisationen_{neu,ohne_objekte,pruefen,pruefen_ohne_objekte,kandidaten,kandidaten_ohne_objekte,korrektur,loeschen}_partNN.txt`.
Fundstelle aller Vorschläge: S248 Europeana (Q234110) + S813.

**Ergebnis 27.11.2026** (Europeana-Stand 21.11.2026: 5.587 Organisationen, 1.042 mit sameAs;
296 `organisation/…`-Werte in Wikidata):

| Stufe 1 (sameAs) | Anzahl | | Stufe 2 (ohne sameAs, 4.425 durchsucht) | Anzahl |
|---|---:|---|---|---:|
| fehlt_in_wikidata → `neu` | 504 | | kandidat_stark → `kandidaten` | 718 |
| fehlt_ohne_objekte → `ohne_objekte` | 178 | | kandidat_stark → `kandidaten_ohne_objekte` | 186 |
| name_pruefen → `pruefen` (#) | 138 | | kandidat_schwach (#), mit / ohne Objekte | 279 / 79 |
| identisch | 165 | | identisch (Wert in Wikidata, Europeana ohne sameAs) | 119 |
| kein_organisation | 43 | | mehrdeutig | 36 |
| mehrdeutig / kein_treffer / konflikt | 8 / 4 / 1 | | kein_treffer | 3.128 |

- **Formatprüfung:** 101 Korrekturen `organization/` → `organisation/` (`korrektur`), 10 Formatfehler
  nur im Bericht, 1 Dublette (`organisation/4648`, 2 Items).
- Deutschland und die Schweiz haben in Stufe 1 keine Lücke mehr (früherer `compare`-Lauf). In
  Stufe 2 kommen für DE aber 81 starke Kandidaten hinzu. Die meisten Stufe-1-Vorschläge betreffen
  Rumänien (59 + 56 zu prüfen), die USA, Schweden und die Niederlande.
- Die übrigen Normdaten im Europeana-sameAs (LoC, BnF, IdRef, ULAN, BIBSYS, GeoNames, Freebase)
  stehen bei allen zugeordneten Items schon in Wikidata; Europeana hat sie offenbar von dort
  übernommen. VIAF und ISNI fehlen nur vereinzelt (14 bzw. 3) und werden nicht vorgeschlagen.
- Stichproben: Die Stufe-1-Vorschläge und die starken Kandidaten waren plausibel. Unter den
  schwachen Kandidaten sind viele Untereinheiten, die auf die Mutter zeigen (z. B. „Biological
  Museum, Lund University“ → Universität Lund). Sie sind deshalb auskommentiert.
- Gebiete statt Verwaltungen (Venetien, Nordholland, Gemeinde Ommen …) fielen erst über die
  Einwohnerzahl auf, denn Gemeinden liegen in Wikidata oft auch unter Organisation.

## mul- und englische Labels: Museen, Bibliotheken, Archive in Europa

```bash
python -m glamsync labels --source wikidata                    # alle souveränen Staaten Europas
python -m glamsync labels --source wikidata --country Q183,Q40 # einzelne Staaten
python -m glamsync labels --source wikidata --types museum     # nur Museen
```

Viele Einrichtungen haben nur ein Label in der Landessprache und erscheinen in der englischen
Ansicht (und in allen anderen Sprachen ohne Label) nur als QID. Gesucht werden je Staat und Typ
alle Items mit P31/P279* Museum/Bibliothek/Archiv und P17 = Staat, die **weder ein mul- noch ein
en-Label** haben. Ihre Labels und Aliase werden danach live über die API gelesen. Die
QuickStatements ergänzen nur:

| Art | Wert |
|---|---|
| `Lmul` | das **vorhandene** Label in einer Landessprache: Amtssprachen des Staates (P37 → P424, `no` → `nb`/`nn`), dazu Regionalsprachen (`REGIONAL` in `glamsync/labels.py`: z. B. ca/eu/gl in Spanien, de/fr/fur in Italien, hsb/dsb/fy/nds in Deutschland, se in Skandinavien). Nicht, wenn das Item schon ein deutsches **und** ein französisches Label hat (seit 05.12.2026) oder Labels in mindestens **drei europäischen Sprachen** (`skip_lmul`, seit 21.12.2026; Türkisch zählt nicht); Len bleibt dann möglich. Gilt für alle Lmul-Erzeuger. |
| `Len` | der offizielle englische Name (P1448, Sprache en). Sonst der englische Name der verknüpften Europeana-Organisation, wenn Europeana auch einen Namen in der Landessprache führt oder der Name schon englischer Alias ist. Verknüpft heißt: P7704 in Wikidata, sonst die einzige sameAs-QID; ein Europeana-Name muss einem Label oder Alias gleichen. |

Es entstehen keine eigenen Übersetzungen. Nur in den Bericht
(`out/<datum>/<datum>_bezeichnungen_<land>.csv`) kommen:
- mehrere verschiedene Namen in Landessprachen (z. B. nl/fr in Belgien);
- Labels nur in einer fremden Sprache (meist Übersetzungen, nicht der eigentliche Name);
- Namen nur in nichtlateinischer Schrift: Als mul nützen sie lateinisch Lesenden wenig. Gibt es
  eine lateinische Variante (z. B. `sr-el`), wird diese genommen;
- englische Namen, die nur eine Schreibvariante sind (Ähnlichkeit ≥ 0,95) oder den Landesnamen
  mit Zusatz enthalten (halbe Übersetzung), und englische Europeana-Namen ohne Namen in der
  Landessprache (dort ist unklar, ob „en“ eine Übersetzung oder nur falsch ausgezeichnet ist);
- Werte mit Anführungszeichen oder über 250 Zeichen.

Vorhandene Labels mit offensichtlichen Fehlern werden nicht als mul kopiert, sondern mit
„Label fehlerhaft … – erst korrigieren“ im Bericht genannt: unsichtbare Zeichen (LRM, Soft Hyphen
…), HTML-Entities (`&#8232;`), doppelte Leerzeichen oder Leerzeichen am Rand, unpaarige oder eckige
Klammern („Riksarkivet (Sverige) [no]“), Satzzeichen am Ende. Geschützte Leerzeichen (polnisch
„w\u00a0Elblągu“) werden zu normalen. Die Kleinschreibung von fr/it/cs-Labels („musée Picasso“)
bleibt erhalten (Entscheidung 27.11.2026).

**Klammern** (seit 04.12.2026): Vorhandene Labels werden nie umbenannt, aber ein neues mul-Label
bekommt keine bloße Orts-Klammer. Eine deutsche Orts-Klammer am Ende wird aufgelöst
(„Feuerwehrmuseum (Bamberg)“ → „Feuerwehrmuseum Bamberg“; Ort = Name eines Orts aus P131/P159/P276).
Gehört die Klammer zum Ortsnamen („… Falkenberg (Elster)“), bleibt der Name. Alle anderen Namen mit
Klammern stehen auskommentiert in `<datum>_Lmul_<land>_pruefen_partNN.txt`.

**Denkmal-Einträge** (seit 04.12.2026): Items aus Denkmallisten (Österreich P2951, Frankreich
Mérimée P380) tragen oft eine Beschreibung des Bauwerks als Label. Ihr Name wird nur dann als mul
vorgeschlagen, wenn er wie ein Einrichtungsname aussieht. Sonst kommt er in dieselbe Prüfdatei:
kein Wort wie Museum, Bibliothek, Archiv, Galerie, Sammlung („Bürgerhaus“); Angabe zur Nutzung
(„Ehem. Wohnhaus“, „sog.“, „heute“, „Ancien …“); Aufzählung oder Gebäudeteil („Heimatmuseum, Altes
Rathaus“, „Backofen im Freilichtmuseum“); nur die Art („Heimatmuseum“).

**Lauf 27.11.2026** (51 Staaten einschließlich Königreich Dänemark/Niederlande): 29.091 Items ohne
mul- und en-Label → **26.504 `Lmul`**, davon DE 7.972, IT 3.858, SE 3.855, CZ 1.817, LV 1.536,
AT 1.426, FR 1.230. **0 `Len`**: Items mit englischem P1448 haben schon ein en-Label, und die mit
Europeana verknüpften Items wurden zuvor aus einem ersten (nur Europeana-)Lauf versorgt. Hinweise
(2.601): 1.516 nur nichtlateinische Schrift (vor allem RU, UA, BG, GR, RS), 451 mehrere Namen in
Landessprachen, 377 Anführungszeichen, 215 Label nur in fremder Sprache, 24 fehlerhafte Labels,
15 unbestätigte Europeana-Verknüpfungen. Länge 2–170 Zeichen (Median 29). Stichproben unauffällig.
Bei rund 4.700 Items mit mehreren Labels ist das zweite fast immer eine maschinelle Übersetzung
(meist id: „Perpustakaan …“, auch hy); sie wird nicht übernommen.

## Deutsche Beschreibungen: „<Art> in <Ort>, <Land>“

```bash
python -m glamsync descriptions --country Q183     # Deutschland
python -m glamsync descriptions --country Q40      # Österreich
python -m glamsync descriptions --country Q39      # Schweiz
python -m glamsync descriptions --country Q142     # Frankreich
python -m glamsync descriptions --country Q38      # Italien
python -m glamsync descriptions --country Q31      # Belgien
python -m glamsync descriptions --country Q55      # Niederlande
python -m glamsync descriptions --country Q29      # Spanien
python -m glamsync descriptions --country Q36      # Polen
python -m glamsync descriptions --country Q35      # Dänemark
# übrige EU-Staaten und Ukraine: Q45 Q27 Q32 Q34 Q33 Q191 Q211 Q37 Q213 Q214
# Q28 Q215 Q224 Q218 Q219 Q41 Q229 Q233 Q212
```

Grundmenge sind alle Museen, Bibliotheken und Archive (P31/P279*) mit P17 = gewähltes Land. Items,
Orte und Klassen werden live gelesen. Labels werden dabei nicht verändert: Laut
[Help:Label](https://www.wikidata.org/wiki/Help:Label) gehört die Unterscheidung nach dem Ort in
die Beschreibung (Entscheidung 04.12.2026).

| Datei | Inhalt |
|---|---|
| `<datum>_Dde_<Land>_neu_partNN.txt` | Items ohne deutsche Beschreibung |
| `<datum>_Dde_<Land>_schaerfen_partNN.txt` | vorhandene Beschreibung ist nur die Art, höchstens mit dem Staat („Museum in Österreich“, „Bibliothek“) – **überschreibt** sie; die Art bleibt (ein großes Adjektiv wird klein: „öffentliche Bibliothek“), der Ort kommt dazu |
| `<datum>_Dde_<Land>_bundesland_partNN.txt` | vorhandene Beschreibung ist die Art mit einem Flächenland („Archiv in Bayern“, „Bibliothek in der Steiermark“; DE und AT) – **überschreibt** sie; die Gemeinde ersetzt das Land, wenn dessen Nummer zum Gemeindeschlüssel passt |
| `<datum>_Dde_<Land>_genauer_partNN.txt` | vorhandene Beschreibung nennt mit Ort nur die Gattung oder eine Oberart („Museum in Graz, Österreich“) und es gibt einen Spezialfall – **überschreibt** sie; nur das Artwort wird ersetzt |
| `<datum>_Dde_<Land>_klein_partNN.txt` | vorhandene Beschreibung beginnt mit großem Adjektiv („Öffentliche Bibliothek in …“) – **überschreibt** sie mit kleinem Anfang, sonst unverändert |
| `<datum>_Dde_<Land>_pruefen_partNN.txt` | Zweifelsfälle, auskommentiert (`## ` Beschreibung, `#Q…` Befehl) |
| `<datum>_Dde_beschreibungen_<Land>.csv` / `.md` | Bericht je Item; Zusammenfassung mit Stichproben |

Bibliotheken einer Einrichtung („Landesarbeitsgericht …, Bibliothek“, „Bibliothek des Fraunhofer-Instituts …“) bekommen die Art aus dem Träger (`typenames.carrier_type`: Gerichts-, Parlaments-, Behörden-, Krankenhaus-, Museums-, Archiv-, Kloster-, Instituts-, Hochschulbibliothek); Vereine, Stiftungen, Zentren und Akademien bleiben offen. Unter `genauer` darf der Ort auch ein Bundesland oder Kanton nennen („in Dresden (Sachsen)“). Lauf nur Bibliotheken 10.12.2026 (`--types library`): DE bundesland 1.348, genauer 644, klein 43; AT genauer 53, klein 124; CH genauer 15, klein 20.

Alle anderen vorhandenen Beschreibungen bleiben. „Bibliothek in Hamburg“ oder „Museum in Zürich (Schweiz)“ gelten schon als verortet; dort wird höchstens unter `genauer` das Artwort verengt.

- **Spezialfall vor Oberbegriff:** Nennt die vorhandene Beschreibung nur „Museum“, „Archiv“ oder
  „Bibliothek“, ersetzt ihn beim Schärfen, beim Land und unter `genauer` die genauere Art aus P31,
  sonst aus dem Namen. Aus dem Namen (`glamsync/typenames.py`) gelten nur feste Wortlisten:
  deutsche Komposita („Landesarchiv“, „Heimatmuseum“, „Universitäts- und Landesbibliothek“) und
  Wendungen auf Französisch, Italienisch, Niederländisch („archivio parrocchiale“ → Pfarrarchiv,
  „Comune di …“ → Kommunalarchiv, „Stadsarchief“ → Stadtarchiv). Eigennamen („Goethemuseum“)
  sind keine Art; nennt ein Museumsname zwei Arten, bleibt „Museum“. Spalte `art_aus` im Bericht
  (P31 | Name). Auch „Staatsarchiv“ → „Landesarchiv“ und „öffentliche Bibliothek“ →
  „Gemeindebücherei“, wenn der Name das sagt.
- **Art:** aus P31 über eine feste Wortliste (`TYPE_WORDS` in `glamsync/descriptions.py`); seltene
  Unterklassen mit sprechendem deutschen Namen („Brauereimuseum“) gelten direkt. „Stadtarchiv“,
  „Gemeindebücherei“ usw. werden verwendet, wenn der Name sie nennt. Kommen Arten verschiedener
  Gattungen in Frage, entscheidet der Name. Klassen aus nationalen Verzeichnissen, die nur Träger,
  Funktion oder Bauform angeben (`VAGUE`, z. B. „archivio di deposito“, „museo di un ente
  pubblico“), zählen wie die bloße Gattung. Bei mehreren Museumsarten helfen französische,
  italienische und niederländische Wörter im Namen („museo archeologico“).
- **Ort:** die Gemeinde (Item mit aktuellem Gemeindeschlüssel: DE P439; AT P964 und P31 Gemeinde; CH P771
  und P31 politische Gemeinde; FR P374 und P31 Gemeinde, auch Paris; IT P635; BE P1567; NL P382, jeweils mit P31
  Gemeinde) über die P131-Kette, ersatzweise
  P159 oder P276. Stadt- und Ortsteile werden so auf die Gemeinde angehoben (Friedrichshain-Kreuzberg
  → Berlin, Friedensau → Möckern); aufgelöste Gemeinden folgen P1366. Nur Landkreis oder Land →
  kein Vorschlag. In Frankreich, Italien, Belgien und den Niederlanden gilt der Ortsname der Landessprache,
  außer der deutsche ist ein eigener Name („Straßburg“, „Mailand“, „Löwen“, „Brüssel“).
- **Gegenprobe ISIL:** Für Items mit ISIL wird die Gemeinde mit dem Standort im ISIL-Verzeichnis
  verglichen (DE: AGS, sonst eindeutiger Ortsname im Bundesland; AT und CH: nur eindeutiger
  Gemeindename im Land – CH nach der Liste der Nationalbibliothek). Es zählen nur ISIL, die kein
  anderes Item trägt; bei mehreren genügt eine passende. Eingemeindete Orte im Verzeichnis gelten
  als passend. Eine Abweichung geht in die Prüfdatei – falsch sein kann P131 ebenso wie das
  Verzeichnis. Spalte `register_abgleich` im Bericht. Items ohne ISIL bleiben ungeprüft; in Österreich
  haben das die wenigsten.
- **Gegenprobe Muséofile (Frankreich):** Die ISIL-Datenbank führt keine französischen Einträge. Statt
  dessen wird für Items mit Muséofile-Nummer (P539) die Gemeinde mit Ort und Postleitzahl im
  Register „Musées de France“ des Kulturministeriums verglichen
  ([data.gouv.fr](https://www.data.gouv.fr/datasets/musees-de-france-base-museofile), Licence
  Ouverte 2.0). Gleiche Regeln wie beim ISIL-Abgleich. Das Register führt nur anerkannte Museen:
  Bibliotheken und Archive bleiben ungeprüft.
- **Spanien, Polen, Dänemark:** Gemeinde ES P772 (Gemeindeklassen aller Regionen, nicht die
  Ortsteile); DK P1168. In Polen ist der Ort die Stadt oder das Dorf (P4046/P1653), nicht die Gmina;
  Stadtbezirke werden auf die Stadt angehoben. Dänische Kommunen stehen ohne „Kommune“ („Museum in
  Aarhus, Dänemark“), Inseln, Landschaften und Kunstnamen mit („Museum in der Kommune Lolland,
  Dänemark“). Kein Register angebunden.
- **Übrige EU-Staaten und Ukraine:** ohne Gemeindeschlüssel; Gemeinde ist ein Ort mit einer der
  Klassen aus `MUNICIPALITY_CLASSES` und P17 = Staat. Verwaltungszusätze fallen weg („Gemeinde
  Stockholm“ → „in Stockholm“), Gebiete und Inseln behalten die passende Form („in der Gemeinde
  Botkyrka“, „auf Gotland“, „im County Cork“). Gibt es keinen deutschen Ortsnamen, wird der englische
  übernommen und der Fall geprüft (Irland und Malta ohne Prüfung). Kein Register angebunden; die
  Wortlisten für die Art aus dem Namen (`typenames.py`) decken diese Sprachen kaum ab.
- **Italien, Belgien, Niederlande:** kein Register angebunden. Bleibt die Namensprüfung (nächster
  Punkt), z. B. „Biblioteca comunale di Monza“ oder „Stadsarchief Gent“ mit anderem P131.
- **Prüfdatei:** mehrere Gemeinden; ISIL-Verzeichnis bzw. Muséofile nennt einen anderen Ort; Name nennt einen
  anderen Ort („Marktbücherei Tittling“ → P131 Witzmannsberg, „Archives municipales de Lyon“); Arten verschiedener Gattungen; Bundesland passt nicht zur Gemeinde; Item zugleich Bauwerk (nur neu); aufgelöste
  Einrichtung (P576/P3999) mit Beschreibung ohne „ehemalig“; Label + Beschreibung nicht eindeutig.
- **Ohne Vorschlag:** digitale Angebote, Verbünde und Portale; keine Art; keine Gemeinde; Ort laut
  P17 außerhalb des Staats (polnisches Archiv in Rom).

`Dde` in QuickStatements überschreibt immer. Deshalb auch die `neu`-Datei zeitnah einspielen oder
neu erzeugen.

## Denkmale: Beschreibungen und mul-Labels

```bash
python -m glamsync descriptions --types denkmal --country Q40               # Dde
python -m glamsync labels --source wikidata --types denkmal --country Q40   # Lmul
```

Pool: Items mit Kulturdenkmal-Status (P1435, je Staat in `denkmal_texte.DESIGNATIONS`, bisher
Österreich, Italien, Polen, Tschechien, Niederlande, Belgien, Dänemark und Spanien), ohne Naturdenkmale und ohne Items, die zugleich Museum, Bibliothek oder Archiv sind.

- **Dde** im Muster der Einrichtungen. Die Art ist das deutsche Label der genauesten P31-Klasse:
  `neu`, `schaerfen` (kein Ort), `bundesland` (nur das Bundesland), `genauer` (nur das Artwort
  wird ersetzt, z. B. „Denkmalgeschütztes Objekt in Baden (53258)“ → „Kapelle in Baden (53258)“;
  nur durch eine Unterklasse des bisherigen Worts). Kollidieren Label und Beschreibung, wird die
  Denkmalnummer (P2951) angehängt. In die Prüfdatei kommen mehrere Arten und Namen mit „ehem.“
  (P31 meint dann oft die frühere Nutzung).
- **Lmul** nur für Eigennamen: `frei`, wenn das Label dem Titel des Wikipedia-Artikels gleicht
  oder die Form „<Art> <Ort aus der P131-Kette>“ hat; `pruefen` bei sonstigen Namen aus mehreren
  Wörtern, aufgeteilt nach Muster in eigene Dateien (`…_pruefen_<gruppe>`): `eigenname` (Gebäudetyp +
  Eigenname: „Villa Ghedini“, „Gasthof Krippe“), `patrozinium` („chiesa di San Michele“), `sakral`,
  `archaeologie`, `denkmal`, `ohne_eigenname` („palazzo comunale“, „Cascina Nuova“), `sonstige`.
  `eigenname` ist freigegeben (`FREE_GROUPS`) und kommt als `…_eigenname_frei` ohne Kommentarzeichen;
  Adressen („Casa Piazza Garibaldi“), zwei Arten („Palazzo Castello“) und Himmelsrichtungen zählen nicht dazu.
  Listenbeschreibungen wie „Wohnhaus, ehem. Pfarrhof“ oder „Bürgerhaus“ werden nur gezählt.

Pilot Österreich am 23.12.2026 (40.135 Items): Dde genauer 8.763, schaerfen 581, neu 355,
bundesland 265, pruefen 1.375; Lmul frei 531, pruefen 1.670 (beschreibend 8.673, einzelwort 7.808).
Italien am 23.12.2026 (71.412 Items; Q26971668, Südtirol Q18946666, Q3323404; ohne Denkmalnummer,
Doppel daher in die Prüfdatei): Dde neu 29.396, schaerfen 16.407, genauer 1.028, bundesland 476,
pruefen 4.901 (kein_typ 6.563, meist nur P31 „Immobilie“); Lmul frei 288, pruefen 19.058. Widerspricht
die bisherige Art P31 („Castello …“ als „Kirchengebäude in Italien“), kommt der Vorschlag in die Prüfdatei.
Polen am 23.12.2026 (93.989 Items; zabytek nieruchomy Q29940414 und weitere Register, ohne Nummer; Woiwodschaften
als `bundesland`): Dde neu 40.370, schaerfen 32.976, genauer 394, bundesland 327, pruefen 7.118 (kein_typ 7.857,
meist nur P31 „Baudenkmal“); Lmul frei 77, eigenname 350, pruefen u. a. `titel_mit_ort` 1.595 (Wikipedia-Titel
„Pałac w Oleśnicy“: Ort im Lokativ, als mul fraglich). Listenartikel zählen nicht als Titel.
Tschechien am 23.12.2026 (48.273 Items; Q385405, Teile Q30118385/Q30118401, Q649434; ohne Denkmalzonen):
Dde neu 20.587, schaerfen 18.604, genauer 142, pruefen 6.740; Lmul frei 393, eigenname 156. Seitdem gilt ein
Wikipedia-Titel nur, wenn das Label nichts Beschreibendes hat („Dům čp. 291“), und ein Titel mit Klammerzusatz
nur für die Gruppe `eigenname` („Burg Hardegg (Niederösterreich)“, nicht „Boží muka (…)“).
Niederlande am 24.12.2026 (69.804 Items; Rijksmonument Q916333, Ensembles, Gemeinde- und Provinzdenkmale; bei Doppel
die Rijksmonument-Nummer P359): Dde neu 37.774, schaerfen 20.896, genauer 885, bundesland 9, pruefen 2.232;
Lmul frei 444, eigenname 213. Niederländische Labels mit Straßennamen („Gemaal Haarlemmerweg“) kommen in die
Prüfdatei, „watertoren Nijmegen“ (Art + Ort) zählt nicht als Eigenname. „in Utrecht“/„in Groningen“ gelten als Stadt.
Vorschläge, die der bisherigen Beschreibung gleichen, werden weggelassen.
Belgien am 24.12.2026 (7.244 Items; Register Flanderns, Walloniens, Brüssels und der DG, ohne bewegliche „topstukken“
und Landschaften; ohne Nummer): Dde neu 2.808, schaerfen 2.611, genauer 137, bundesland 10, pruefen 664; Lmul frei 159,
eigenname 51 (473 Items mit verschiedenen nl/fr-Labels bekommen kein Lmul). Zweisprachige Brüsseler Gemeinden stehen
mit dem französischen Namen („Uccle“ statt „Uccle/Ukkel“), ein Staatsname in Landessprache („…, Belgique“) wird bei
`genauer` mit ersetzt.
Dänemark am 24.12.2026 (32.062 Items; fredet fortidsminde Q12312385, fast nur Hügelgräber, und fredet bygning
Q21436546; bei Doppel die Fredningsnummer P3596): Dde schaerfen 20.785 (meist „Hügelgrab in Dänemark“ → „Hügelgrab in
Thisted, Dänemark“), neu 8.571, genauer 13, pruefen 281 (kein_ort 1.431: nur Koordinaten, kein P131). Weil viele
Fortidsminder den Flurnamen tragen, bekommen 19.381 Vorschläge die Nummer. „archäologisches Erbe“ (Q3395377) heißt
„archäologische Stätte“. Lmul frei 40; Flurnamen („Oustrup Skov“, „Vallø Grd.“) als eigene Prüfgruppe `flurname` (3.837).
Österreich am 24.12.2026 neu erzeugt (nach dem Einspielen von neu/schaerfen): Dde genauer 7.263, bundesland 252,
pruefen 1.388; Lmul frei 817 (alt 850: 38 entfallen nach der strengeren Titelregel, z. B. „St. Martin“, „Graf-Wilhelm-Straße 9“).
Spanien am 24.12.2026 (93.177 Items; BIC und 20 Register der Autonomen Gemeinschaften, je Status eine Abfrage; bei Doppel
der BIC-Code P808): Dde neu 34.227, schaerfen 29.397, genauer 2.148, bundesland 36, pruefen 7.628 (kein_typ 16.267, meist
P31 „Baukonstruktion“ im Inventar Valencias). Feste mit BIC-Status (`NON_MONUMENT`) werden übergangen. Lmul frei 324,
eigenname 1.338; 12.825 Items mit verschiedenen es/ca/eu/gl-Labels bekommen kein Lmul.

## Ort (P625, P131, P6375, P281): Items mit deutscher ISIL

```bash
python -m glamsync locations --country Q183     # zunächst nur Deutschland
```

Quelle ist die **Standortadresse** des deutschen ISIL-Verzeichnisses (Feld 032P mit `$2 = S`; daneben
gibt es Post-, Fernleih- und weitere Anschriften, die nicht verwendet werden), CC0. Rund 87 % der
Einträge haben Straße, PLZ, Ort und Koordinaten, rund 40 % den amtlichen Gemeindeschlüssel (AGS).
Zugeordnet wird nur über die ISIL am Item (exakt). Vorhandene Werte werden geprüft (nur Bericht),
fehlende ergänzt; Fundstelle S248 Q28657655 + S791 (die ISIL) + S813.

| Property | ergänzt, wenn sie fehlt | Prüfung vorhandener Werte (nur Bericht) |
|---|---|---|
| P625 Koordinaten | Registerkoordinaten `@lat/lon` | Abstand < 1 km `vorhanden`, 1–10 km `abweichend`, > 10 km `weit`; Spalten mit dem Abstand der DDB-Koordinaten zu Wikidata und Register als Gegenprobe |
| P131 Verwaltungseinheit | Gemeinde über AGS → P439 (nur bestehende Gemeinden); ohne AGS über den Ortsnamen im Bundesland, nur wenn eindeutig | gleich oder feiner (Ortsteil der Gemeinde) `vorhanden`; übergeordnet (Landkreis) `groeber`; sonst `abweichend` |
| P6375 Adresse | `de:"Straße Nr., PLZ Ort"` in der Schreibweise des Registers | PLZ in der Adresse weicht ab → `abweichend` |
| P281 PLZ | PLZ des Standorts | andere PLZ → `abweichend` |

Nicht bearbeitet (nur Bericht):
- **Teileinrichtungen am Standort der Haupteinrichtung:** Haupteinrichtung aus Feld 029R `$e` oder aus der
  ISIL-Form (`DE-7-050` → `DE-7`), gleiche Straße + PLZ oder weniger als 50 m. Teileinrichtungen mit
  eigenem Standort werden bearbeitet.
- **Nicht physische Items:** Sind alle Klassen (P31) Unterklassen von Datensatz, Datenbank, Normdatei,
  Katalog, Website, Webportal, virtueller/digitaler Bibliothek, virtuellem Museum, digitalisierter Sammlung,
  Fachinformationsdienst, Projekt oder Software (`locations.VIRTUAL_ROOTS`), bekommt das Item keinen Ort
  (`nicht_physisch`, z. B. GND Q36578 mit ISIL DE-588, DDB, EZB). Ist nur ein Teil der Klassen so
  (Bibliotheksverbund + Verbundkatalog, Archiv + Datenbank), werden die Vorschläge auskommentiert.
  Schon eingespielte eigene Ortsaussagen an nicht physischen Items (einzige Fundstelle S248 ISIL-Verzeichnis
  + S791) stehen als Löschzeilen in `<datum>_<P>_ort_Q183_loeschen_partNN.txt` (`-Q…|P6375|de:"…"`);
  Aussagen mit weiteren Fundstellen oder Qualifikatoren bleiben.
- **Ort am Sitz (P159):** Trägt eine P159-Aussage Ortsangaben als Qualifikator (P625, P6375 oder P281,
  z. B. die Deutsche Nationalbibliothek Q27302 mit Frankfurt und Leipzig), wird kein Ort nachgetragen
  (`sitz_p159`).

**Sitz (P159) befüllen.** Hat das Item P159 ohne Ortsqualifikator und liegt genau eine (nicht beendete)
P159-Aussage in der Gemeinde des Standorts (Wert = Gemeinde oder darin, z. B. ein Gebäude), bekommt diese
Aussage P625, P6375 und P281 als Qualifikatoren (`<datum>_P159_ort_Q183_neu`). Fehlende Hauptaussagen werden
dann nicht ergänzt (`am_sitz`), wie bei Q27302. Auskommentiert (`pruefen`), wenn der Name kaum passt, die
Ortsprobe scheitert oder vorhandene Hauptaussagen dem Register widersprechen. Steht in P159 nur Land oder
Landkreis, bleibt es bei den Hauptaussagen. Items mit mehreren ISIL an verschiedenen Standorten bekommen je
Standort eine P159-Aussage, immer auskommentiert; liegen zwei Standorte in derselben Gemeinde, würde
QuickStatements sie an eine Aussage hängen – dann von Hand anlegen.
- ISIL an mehreren Items, mehrere ISIL mit verschiedenen Standorten, ISIL nicht (aktiv) im Register,
  Eintrag ohne Standortadresse.
- Derselbe Wert steht in Wikidata schon mit Rang „veraltet“ (`abgelehnt`).

Passt der Name des Items kaum zum Registernamen (Ähnlichkeit < 0,5, wie `vorhanden_pruefen` im
Registerabgleich), stehen die Vorschläge auskommentiert in `…_pruefen_…` (Beschreibung mit `##`).

Ausgabe: `<datum>_<P>_ort_Q183_{neu,pruefen}_partNN.txt` je Property, Bericht `<datum>_ort_Q183.csv`
(eine Zeile je Item), Zusammenfassung `<datum>_ort_Q183.md`.

## Kontakt (P1329 Telefon, P968 E-Mail): Items mit deutscher ISIL

```bash
python -m glamsync kontakte --country Q183     # zunächst nur Deutschland
```

Quelle ist die **Standortangabe** des deutschen ISIL-Verzeichnisses (Feld 035B mit `$a = S`: `$d`/`$e`/`$f`
Landes-, Ortsvorwahl und Rufnummer, `$k` E-Mail; Post-, Rechnungs- und weitere Angaben wie „Sekretariat“
werden nicht verwendet), CC0. Von rund 17.100 Einträgen haben etwa 13.100 eine Telefonnummer, 6.600 eine
E-Mail und 5.000 Öffnungszeiten (032P `$i`). Zugeordnet wird nur über die ISIL am Item; Fundstelle wie bei
`locations` S248 Q28657655 + S791 (die ISIL) + S813. Portale wie archive.nrw.de sind keine Alternative
(Bot-Schutz, Lizenz unklar); sie speisen sich zum Teil aus denselben Angaben.

| Property | Schreibweise | Vergleich mit vorhandenen Werten |
|---|---|---|
| P1329 Telefon | `+49-2834-6598` (RFC 3966 wie die meisten vorhandenen Werte), Durchwahl `+49-30-20057-3247`, hinter einer Rufnummer mit mehr als 6 Ziffern ohne Bindestrich (`+49-30-31517370`, Format-Constraint); bei mehreren Nummern im Register („-141 und -145“, „(Fernleihe)“) die erste | gleiche Ziffern (Schreibweise egal) `vorhanden`, sonst `abweichend` |
| P968 E-Mail | `mailto:adresse`, Domain klein | ohne Groß-/Kleinschreibung |

Ergänzt wird nur, wenn die Property fehlt. Auskommentiert (`pruefen`, Beschreibung mit `##`): Name passt
kaum (Ähnlichkeit < 0,5), Klasse teils nicht physisch, oder der Wert steht im Register auch bei anderen ISIL
(Zentrale einer Universität, gemeinsame Fernleihstelle) bzw. eine E-Mail schon an einem anderen Item.
Nur Bericht: eine Telefonnummer, die schon an einem anderen Item steht oder für mehrere Items vorgeschlagen
würde (`geteilt`; P1329 hat eine Einzelwert-Beschränkung), verschiedene Werte bei mehreren ISIL
(`mehrdeutig`), Wert mit Rang „veraltet“ (`abgelehnt`), unbrauchbare Registerwerte (`ungueltig`). Übersprungen
werden Items mit ISIL an mehreren Items, nicht physische Items (wie bei `locations`) und Items mit P576.
Der Abgleich mit ganz Wikidata erfasst nur die genaue Schreibweise des Vorschlags; unter den Items mit
deutscher ISIL zählt jede Schreibweise.

**Öffnungszeiten** stehen nur im Bericht (Spalte `oeffnungszeiten_register`): Im Register sind sie
Freitext, in Wikidata bräuchte es je Wochentag eine P3025-Aussage mit P8626/P8627 – fehleranfällig und
schnell veraltet.

Ausgabe: `<datum>_<P>_kontakte_Q183_{neu,pruefen}_partNN.txt` je Property, Bericht `<datum>_kontakte_Q183.csv`
(eine Zeile je Item), Zusammenfassung `<datum>_kontakte_Q183.md`.

## Websites (P856): Museen, Bibliotheken, Archive in DE, AT, CH

```bash
python -m glamsync websites --country Q183   # DE (inkl. DDR); Q40 = AT, Q39 = CH
python -m glamsync websites --country Q40 --limit 40   # Trockenlauf
```

Die Website hat sich beim Abgleich als gutes Kriterium bewährt (Register, Organisationen Stufe 2),
fehlt aber an vielen Items. Das Kommando ergänzt P856 für Pool-Items (Museum/Bibliothek/Archiv,
P31/P279*) **ohne gültige P856**. Die Adressen kommen nur aus Quellen, die über eine Kennung am Item
hängen, es gibt keinen Namensabgleich:

| Quelle | Kennung am Item | Fundstelle |
|---|---|---|
| ISIL-Register DE/AT (Berlin) | P791 | S248 Q28657655 |
| ISIL-Verzeichnis CH | P791 | S854 Datensatz-Seite |
| GND-Homepage (Tabelle aus dem Dump) | P227 | S248 Q36578 |
| Museen in Österreich | P7917 | S854 Registereintrag |
| Europeana-`homepage` | P7704 | S248 Q234110 |
| DDB `website` (nur DE, über ISIL bzw. GND der DDB-Institution) | P791, P227 | S248 Q621630 |

Jeweils + S813. Nennen mehrere Quellen dieselbe Adresse, bekommt jede eine eigene Zeile mit
demselben Wert; QuickStatements hängt die weitere Fundstelle an dieselbe Aussage. Bei mehreren
Adressen derselben Domain gewinnt die mit den meisten Quellen, bei Gleichstand nach der
Übereinstimmung mit vorhandenen P856 in der Erkundung: Europeana (77 %), ISIL (72 %),
Museen in Österreich (64 %), GND (56 %), DDB (52 %).

**Linkprüfung** (`glamsync/sources/linkcheck.py`). Jede Adresse wird abgerufen, weil in der
Erkundung rund jede fünfte Quell-Adresse tot war (Unterseiten 34 %, reine Domains 6 %):

- GET mit Umleitungen und einer Stufe Meta-Refresh, höchstens 300 KB; neutraler User-Agent ohne
  Kontaktangabe (die Anfragen gehen an die Websites der Einrichtungen, nicht an Wikimedia);
- derselbe Host nacheinander mit 1 s Pause, 16 Hosts parallel;
- erkannt werden Park- und Platzhalterseiten (Domain zu verkaufen, Hoster-Standardseite), Fehlerseiten
  mit HTTP 200 („Seite nicht gefunden“) und Bot-Schutz („Just a moment…“);
- Zertifikatsfehler: zweiter Versuch ohne Zertifikatsprüfung;
- Cache `cache/linkcheck/`: 7 Tage, unklare Ergebnisse (Zeitüberschreitung, 403, 5xx) 24 Stunden;
  `--no-cache` prüft alles neu.

**Status je Item:**

| Status | Regel | Ausgabe |
|---|---|---|
| `neu` | erreichbar, keine Park-/Fehlerseite, an keinem anderen Item (P856, ganz Wikidata, alle Schreibweisen), Quell-Adresse nur dieses Items, Quellen widersprechen sich nicht, **Namensnachweis** | `<datum>_P856_<land>_neu_partNN.txt` |
| `pruefen` | erreichbar ohne Namensnachweis; oder **Umzug** auf eine andere Domain mit Namensnachweis (Vorschlag = neue Adresse) | `<datum>_P856_<land>_pruefen_partNN.txt`, **auskommentiert** |
| `umgeleitet` | andere Domain, kein Namensnachweis | Bericht |
| `tot` | 404/410, Domain unbekannt, Park- oder Fehlerseite | Bericht |
| `unklar` | 401/403/429/5xx, Zeitüberschreitung, Bot-Schutz, SSL | Bericht (beim nächsten Lauf erneut) |
| `geteilt` | Adresse ist P856 eines anderen Items (Dach, Gemeinde, Nachbar) oder Kandidat für mehrere Items | Bericht |
| `widerspruch` | erreichbare Adressen auf verschiedenen Domains | Bericht |
| `aufgeloest` | P576 am Item oder alle GND-Sätze des Items aufgelöst | Bericht |
| `veraltet_in_wikidata` | die Adresse steht am Item schon mit Rang „veraltet“ | Bericht |
| `ungueltig` | Leerzeichen, kaputte Umlaute (`RÃ¶misches`), Datei (PDF), E-Mail, soziale Netzwerke, Wikipedia | Bericht |

- **Namensnachweis:** Ein kennzeichnendes Wort aus Labels (alle Sprachen) oder Quellnamen steht im
  Seitentitel oder (ab 5 Zeichen) in der Adresse; Umlaute werden gefaltet (ö = oe). Allgemeine Wörter
  wie Museum, Stadtarchiv, Bibliothek, Schloss zählen nicht. Bei Namen nur aus kurzen oder allgemeinen
  Wörtern („Schloss Hof“) zählt der ganze Name als Wortfolge.
- **Gemeinde-Startseite:** Passt nur der Ortsname und ist die Adresse die Startseite einer Domain, die
  selbst nur der Ortsname ist (`weinsberg.de`, `stadt-spremberg.de`, nicht `museum.krumbach.de`),
  geht der Vorschlag nach `pruefen`. Unterseiten von Gemeinde-Websites
  (`…/kultur/stadtarchiv/`) sind dagegen normale Vorschläge.
- **Wert:** die Adresse nach den Umleitungen ohne Tracking-/Session-Parameter und Fragment. War die
  Quelle nur eine Domain, bleibt es die Startseite (auch wenn der Server auf `/start` oder `/de/`
  umleitet), mit Schema und Host des Ziels (meist `https://`).
- **P407 Sprache** aus `<html lang>`, nur in Landessprachen (DE/AT: de; CH: de, fr, it, rm); andere
  Angaben sind oft eine falsche Vorlage (`lang="en-US"`) und werden weggelassen.

Hinweiszeile und Befehl in `…_pruefen_…`:

```
## Q1792410 „Kunsthalle Krems“ ← GND 5072072-7 – Titel „Home | Kunstmeile Krems“ – umgezogen: http://www.kunstmeile-krems.at → https://www.kunstmeile.at/
#Q1792410	P856	"https://www.kunstmeile.at/"	P407	Q188	S248	Q36578	S813	+2026-11-28T00:00:00Z/11
```

Geprüfte Befehle entkommentieren, die übrigen `#`-Zeilen entfernen (`grep -v '^#'`), dann einspielen.

**Ausgabe:** `out/<datum>/<datum>_P856_webseiten_<land>.csv` (eine Zeile je Item mit Quell-Adresse: Status, Wert,
Sprache, Fundstellen, Nachweis, Seitentitel, Hinweis und Zustand jeder Quell-Adresse),
`out/<datum>/<datum>_P856_webseiten_<land>.md` (Zusammenfassung), die QS-Dateien oben (je 500 Zeilen).

**Ergebnis 28.11.2026** (Pool mit Unterklassen; Linkprüfung am selben Tag):

| | DE (Q183) | AT (Q40) | CH (Q39) |
|---|---:|---:|---:|
| Pool / mit P856 | 17.150 / 63 % | 3.263 / 53 % | 2.503 / 76 % |
| ohne P856, mit Quell-Adresse | 1.406 | 291 | 63 |
| geprüfte Adressen | 1.680 | 314 | 67 |
| **neu** | **626** | **183** | **36** |
| pruefen (#) | 110 | 17 | 5 |
| umgeleitet | 10 | 0 | 0 |
| tot | 276 | 26 | 5 |
| unklar | 64 | 7 | 3 |
| geteilt | 262 | 56 | 14 |
| widerspruch / aufgeloest | 5 / 24 | 1 / 1 | 0 / 0 |
| veraltet_in_wikidata / ungueltig | 26 / 3 | 0 / 0 | 0 / 0 |
| mit P407 (Vorschläge) | 684 von 736 | 184 von 200 | 36 von 41 |

- **Quellen der Vorschläge (DE, neu):** ISIL 432, DDB 94, GND 89, Europeana 11. 108 Vorschläge (neu und pruefen)
  stützen sich auf mehrere Quellen. In AT kommen fast alle aus Museen in Österreich, in CH aus dem
  ISIL-Verzeichnis.
- **Tote Adressen (DE, 411):** 360 × HTTP 404, 36 × Domain unbekannt, 7 Parkseiten, 6 Fehlerseiten
  mit HTTP 200, 2 × HTTP 410.
- **pruefen (DE):** 73 Umzüge (z. B. MAN-Museum → everllence.com, Sielhafenmuseum dshm.de →
  deutsches-sielhafenmuseum.de), 35 ohne Namensnachweis, 2 Gemeinde-Startseiten.
- **geteilt (DE):** 239 Adressen sind schon P856 eines anderen Items (meist Gemeinde, Dachorganisation
  oder Träger), 23 Adressen nennen die Quellen für mehrere Items. In Wien zeigen die Deep Links aller
  Bezirksmuseen auf dieselbe Veranstaltungsseite.
- Stichproben (20 neu DE, 12 neu AT, 12 neu CH) waren plausibel; Unterseiten von Gemeinde-Websites
  überwiegen bei Archiven.

## Dubletten-Verdacht: Hinweise je Item-Paar

```bash
python -m glamsync dubletten --country Q183   # auch Q40, Q39
```

Führt die Hinweise auf doppelte oder verwechselte Items zusammen, je Item-Paar eine Zeile. Am besten
direkt nach einem frischen `compare`-Lauf (`GLAMSYNC_WIKIDATA_CACHE_HOURS=0`), weil der neueste
`<datum>_report_<Land>.csv` die erste Quelle ist.

| Hinweisart | Woher |
|---|---|
| `bericht` | compare-Bericht: Schlüssel einer Quell-Einrichtung zeigen auf verschiedene Items („ISIL zeigt auf Q2“), Quellwert steht schon an einem anderen Item („Wert bereits an“), „Dubletten-Verdacht“ bei P7704 |
| `wert` | live: dieselbe ISIL (Präfix des Landes), DDB-ID (nur DE) oder GND (der Items im Bestand, Rückwärtssuche über ganz Wikidata) an mehreren Items |

Einschätzung je Paar (in dieser Reihenfolge, siehe `glamsync/duplicates.py`):

| Einschätzung | Bedingung | Vorgehen |
|---|---|---|
| `verschieden` | P1889 verbindet die Items schon | nichts |
| `verknuepft` | Beziehung zwischen den Items (P749, P355, P361, P527, P1365/P1366, P155/P156, P127, P137, P276, P466, P159 …) | nicht zusammenführen; Kennung ggf. verschieben |
| `gebaeude` | eines ist Bauwerk, das andere Organisation | verknüpfen (P276/P466), P1889 |
| `zwei_artikel` | beide haben einen Artikel in derselben Wikipedia | so nicht zusammenführbar |
| `anderer_ort` | Koordinaten mehr als 5 km auseinander | prüfen (Zweigstelle?) |
| `vorgaenger` | nur eines hat P576 | P1365/P1366 statt Zusammenführen |
| `dublette` | ein Name gleich oder sehr ähnlich (≥ 0,9) | **MERGE-Prüfdatei** |
| `teileinrichtung` | ein Name steckt im anderen | P749/P355 bzw. P361 |
| `unklar` | sonst | Handprüfung |

Ausgabe: `<datum>_dubletten_<Land>.csv` (je Paar Hinweise, Name, Abstand, P31, P131, Artikelzahl,
gemeinsame Wikis, Beziehung) und `.md`, dazu `<datum>_MERGE_<Land>_pruefen_partNN.txt` nur mit den
`dublette`-Paaren, auskommentiert und nach Zahl der Hinweisarten sortiert:

```
## Q1 „Stadtarchiv X“ ↔ Q2 „Stadtarchiv X“ – wert: P791 DE-… an beiden; Name gleich; Abstand 0.10 km; Artikel 1/0
#MERGE|Q1|Q2
```

QuickStatements führt ins Item mit der niedrigeren Nummer zusammen. Jedes Paar einzeln prüfen und nur
geprüfte Zeilen freigeben; verwandte Items verknüpfen statt zusammenführen und P1889 setzen.

## Museen, Bibliotheken und Archive in der Türkei: Lmul, Dde, P137, P6375

```bash
python -m glamsync tuerkei                                  # alles: lmul, dde, p137, p6375
python -m glamsync tuerkei --teile lmul,dde                 # nur Bezeichnungen
python -m glamsync tuerkei --gattungen bibliotheken,archive # nur diese Gattungen
```

Pool sind Items mit P31/P279* Museum (Q33506), Bibliothek (Q7075) oder Archiv (Q166118) und P17
Türkei (Q43). Lmul und Dde gelten für alle drei Gattungen, P137 und P6375 nur für Museen. Ein Item,
das zu mehreren Gattungen gehört, zählt zur ersten in der Reihenfolge Museum, Bibliothek, Archiv.
Das Kommando liest live und schreibt nur Dateien nach `out/<datum>/`, je Gattung mit `Q43-museen`,
`Q43-bibliotheken` oder `Q43-archive` im Namen. Die Regeln stehen in `glamsync/turkey.py`; die
Quellen sind unter „Türkei: Register und Listen“ beschrieben.

- **Lmul:** Für Items ohne mul-Label wird das türkische Label vorgeschlagen, wenn es genau einen
  lateinischen Namen in der Landessprache gibt. Anders als bei `labels --source wikidata` gilt das auch
  für Items mit en-Label.
  - Kein Lmul, wenn das Item schon ein deutsches und ein französisches Label hat oder Labels in mindestens drei
    europäischen Sprachen (wie bei `labels`).
  - In die Prüfdatei kommen Namen mit Klammer, mehrteilige Namen ganz in Großbuchstaben und
    fehlerhafte Labels.
  - Klammern werden nicht aufgelöst: Türkisch steht der Ort vorn („Bergama Müzesi (İzmir)“).
- **Dde:** Die Beschreibung lautet „<Art> in <Ort>, <Provinz>, Türkei“. Die Provinz entfällt, wenn sie
  wie der Ort heißt („Museum in Kars, Türkei“, „Museum in Çankaya, Ankara, Türkei“).
  - **Art** wie bei `descriptions` (`type_word`).
  - **Ort** ist der erste P131-Wert, der Stadt, Kreis oder Gemeinde ist. Mahalle, Viertel und Dörfer
    werden angehoben.
  - **Gemeindeschlüssel** gibt es nicht: Die Kreise tragen keine TÜİK-Kennung, und die Klassen der
    P131-Ziele sind uneinheitlich. Die Klassen stehen daher in `SETTLEMENT` und `BELOW`.
  - **Dateien:** `neu`, `schaerfen` („Museum in der Türkei“ → mit Ort) und `provinz` (nur eine Provinz
    bekannt: „… in der Provinz X, Türkei“).
  - **Prüfdatei:** mehrere Orte oder Provinzen, ein Ort ohne Provinz (Kreisnamen kommen mehrfach vor),
    Bauwerk, Arten verschiedener Gattungen, Label + Beschreibung nicht eindeutig (das vorgeschlagene
    mul-Label zählt mit).
- **P137 (Betreiber):** Quelle ist die [Liste der Privatmuseen](https://kvmgm.ktb.gov.tr/TR-135633/ozel-muzeler.html),
  Spalte „Bağlı Olduğu Kurum/Kişi“.
  - **Museum:** Der Name muss einem Label (tr/mul/de) oder tr-Alias genau eines Items gleichen und darf
    nur einmal in der Liste stehen. Die Provinz der Liste muss der Provinz des Items entsprechen.
  - **Träger:** Es muss genau ein Item mit diesem tr-Label geben, mit P17 Türkei und einer Klasse
    Hochschule, Behörde, staatliche Organisation, Stiftung, Bank, Partei, Unternehmen oder Verein.
  - **Warum die Klassen nötig sind:** Ein bloßer Namenstreffer reicht nicht; „Nilüfer Belediyesi“ ist
    in Wikidata eine Volleyballmannschaft.
  - **Prüfdatei:** Träger nur als Alias gefunden, oder ein anderer P137 ist schon eingetragen.
  - **Offen bleiben:** Gemeinden („… Belediyesi“) und Personen.
  - **Kein P127:** Die Liste nennt keinen Eigentümer.
- **P6375 (Adresse):** Quelle sind die Detailseiten von muze.gov.tr, und zwar nur die 61 Seiten der
  Sitemap.
  - **Warum nur die Sitemap:** Die vollständige Liste lädt die Seite per POST mit CSRF-Token; die
    wird nicht abgefragt.
  - **Zuordnung:** P856 zeigt auf genau diese Seite, oder Name gleich und ≤ 1 km Abstand.
  - **Nur vollständige Adressen:** Straße, Hausnummer sowie PLZ oder „Kreis/Provinz“. Die PLZ muss mit
    dem Kfz-Kennzeichen (P395) der Provinz beginnen.
  - **Prüfdatei:** alles andere. Viele Seiten nennen nur Mahalle oder Ort, einige haben Tippfehler.
  - **Wert:** der Text wie veröffentlicht, Sprache tr.
- **Belege:** P137 und P6375 erhalten S854 (Liste bzw. Detailseite) und S813. Labels und
  Beschreibungen tragen keine Referenzen.

### Ergebnis (Lauf 05.12.2026)

| | neu | schärfen | Provinz | prüfen | sonst |
|---|---:|---:|---:|---:|---|
| Lmul Museen (1.018) | 934 | – | – | 5 | 6 nur Hinweis (kein tr-Label), 49 übersprungen (de + fr vorhanden) |
| Lmul Bibliotheken (221) | 108 | – | – | – | 6 nur Hinweis, 3 übersprungen (de + fr) |
| Lmul Archive (8) | 5 | – | – | – | 2 übersprungen (de + fr) |
| Dde Museen | 552 | 201 | 37 | 144 | 25 ohne Ort, 6 ohne bekannte Art, 53 unverändert |
| Dde Bibliotheken | 110 | 9 | 5 | 42 | 43 ohne Ort, 6 online, 1 ohne bekannte Art, 5 unverändert |
| Dde Archive | 6 | – | – | 1 | 1 ohne Ort |
| P137 (Museen) | 21 | – | – | 4 | Liste 457: 277 ohne Item gleichen Namens, 138 Träger ohne eindeutiges Item, 12 Provinz anders, 5 mehrdeutig |
| P6375 (Museen) | 5 | – | – | 9 | 61 Seiten: 46 ohne eindeutiges Item, 1 schon vorhanden |

9 Bibliotheken und 4 Archive sind zugleich Museen und zählen bei den Museen. Die Prüfgründe bei Dde
sind vor allem „Item ist zugleich Bauwerk“ (Museen 83, Bibliotheken 36, Archive 1), „mehrere Orte“
(48) und „keine Provinz über P131“ (17). Bibliotheken ohne Ort haben meist gar kein P131.
Nichts davon ist eingespielt.

### Kreise, Dörfer und Mahalle: Dde und Lmul (`--teile kreise,doerfer`)

```bash
python -m glamsync tuerkei --teile kreise,doerfer                     # Dde und Lmul
python -m glamsync tuerkei --teile kreise,doerfer --orte-teile lmul   # nur Lmul
python -m glamsync tuerkei --teile mahalle                            # Mahalle (Q17051044): Dde und Lmul
```

Pool sind Items mit P31 = Bezirk in der Türkei (Q1147395) bzw. Köy (Q1529096), Dateien mit `Q43-kreise`
bzw. `Q43-doerfer` im Namen. Regeln in `glamsync/turkey_places.py`.

- **Kreis:** „Landkreis in der Provinz X, Türkei“. Ist das Item zugleich die Stadt (Kleinstadt, Stadt …),
  heißt es „Stadt und Landkreis in der Provinz X, Türkei“, wie in der deutschsprachigen Wikipedia.
- **Dorf:** „Dorf im Landkreis Y, Provinz X, Türkei“. Der Kreis ist der nächste Bezirk über P131. Zeigt
  P131 auf die Stadt des Kreissitzes, gilt der Kreis gleichen Namens in derselben Provinz (bei 2.543
  Dörfern). Der Kreisname steht ohne „ilçesi“ und Klammerzusatz. Ohne Kreis, mit genau einer Provinz:
  „Dorf in der Provinz X, Türkei“.
- **Mahalle** (Q17051044) wie Dörfer: „Mahalle im Landkreis Y, Provinz X, Türkei“. „Stadtteil“ passt nicht,
  viele Mahalle sind ehemalige Dörfer. Läuft `mahalle` ohne `kreise`, werden die Kreise trotzdem als Orte
  geladen (für Kreisstadt → Kreis), aber nicht beschrieben.
- **Geändert werden nur** fehlende und bloß allgemeine Beschreibungen („Ein Dorf in der Türkei“,
  „Siedlung in der Türkei“). Genauere wie „Ort in Araban, Provinz Gaziantep, Türkei“ bleiben.
- **`vereinheitlichen`** (nur Kreise): Die Provinz steht schon da, aber ohne Land oder in anderer Form
  („Distrikt von Kayseri“). Diese Datei ist eine Stilfrage und kann wegbleiben.
- **Prüfdatei:** zugleich Kreis und Dorf, mehrere Kreise oder Provinzen, aufgelöst (P576), Label +
  Beschreibung doppelt (meist gleichnamige Items im selben Kreis, also mögliche Dubletten).

| Lauf 19.12.2026 | neu | schärfen | vereinheitlichen | Provinz | prüfen | sonst |
|---|---:|---:|---:|---:|---:|---|
| Kreise (1.055) | 449 | 7 | 381 | – | 5 | 13 ohne Provinz, 200 unverändert |
| Dörfer (19.395) | 1.489 | 1.788 | – | 146 | 10 | 105 ohne Provinz, 15.857 unverändert |
| Mahalle (27.980) | 13.155 | 288 | – | 818 | 109 | 526 ohne Provinz, 13.084 unverändert |

**Lmul** wie bei den Museen: das türkische Label, wenn das Item weder ein mul-Label noch schon ein de- und
ein fr-Label hat. In die Prüfdatei kommen Namen mit Klammer („Efeler (ilçe)“), mit „ilçesi“ („İbradı
ilçesi“, oft ein zweites Item neben dem der Stadt), mit Komma („Tarlacık, Afşin“) und mehrteilige Namen
in Großbuchstaben. Die meisten Kreise, Dörfer und Mahalle haben schon ein mul-Label.

| Lmul, Lauf 19.12.2026 | neu | prüfen | nur Hinweis | übersprungen (de + fr) |
|---|---:|---:|---:|---:|
| Kreise | 11 | 57 | 22 (meist ohne Label) | 29 |
| Dörfer | 406 | 8 | 11 (ohne Label) | 904 |
| Mahalle (27.980) | 126 | 2 | – | 8 |

Nichts davon ist eingespielt.

### Einwohnerzahlen der Mahalle und Dörfer (`tuerkei-einwohner`)

```bash
python -m glamsync tuerkei-einwohner                           # neueste Datei unter data/einwohner/tr/, nur Mahalle
python -m glamsync tuerkei-einwohner --teile mahalle,doerfer --file <datei.xlsx>
```

P1082 aus der TÜİK-Datei „favori raporlar“ (ADNKS). Die Datei wird von Hand abgelegt; direkt ladbar war am 21.12.2026
nur der Stand 31.12.2021 (`https://www.tuik.gov.tr/indir/duyuru/favori_raporlar.xlsx`). Laut
[Yasal Uyarı](https://www.tuik.gov.tr/Kurumsal/Yasal_Uyari) ist die Wiederverwendung mit Quellenangabe ohne
Genehmigung erlaubt (kein CC0). Zuordnung nur über P12883 (Mahalle) bzw. P13588 (Dorf), Name als Gegenprobe;
Männer/Frauen als P1540/P1539. Regeln und Status: `glamsync/population_tr.py`. Altes `.xls` vorher als `.xlsx` speichern.

## Naturwissenschaftler: Sichtbarkeitslücken in Wikidata (`scientists`)

```bash
python -m glamsync scientists props                        # Properties, QIDs, Sperrliste, Staatenliste prüfen/erzeugen
python -m glamsync scientists baseline --kohorte material  # Ausgangslage der Kohorte per SPARQL
python -m glamsync scientists longlist --kohorte material  # Longlist, Shortlist, Dossiers (danach Auswahl)
python -m glamsync scientists aussagen --kohorte material  # Faktendatei → QuickStatements zur Prüfung
python -m glamsync scientists neue-personen --kohorte material  # Entwürfe für GND-Personen ohne Item
python -m glamsync scientists quellen --kohorte material   # freigegebene Fachquellen lesen → QS (--limit N = Probe)
python -m glamsync scientists institutionen --kohorte material  # Schritt 5: Institutionen (GND-Zuordnung, Zeitraum)
GLAMSYNC_WIKIDATA_CACHE_HOURS=0 python -m glamsync scientists verify --datum 2026-12-07,2026-12-08  # nach dem Einspielen
```

Gesucht werden europäische Naturwissenschaftlerinnen und Naturwissenschaftler, deren Wirken gut belegt,
in Wikidata aber kaum sichtbar ist. Bewertet wird die **Datenlücke im Verhältnis zur Beleglage**, nie die
Person. Das Kommando erzeugt nur lokale Dateien (`out/`, `data/`) und QuickStatements zur Prüfung.
Dossiers, Listen und Rohdaten zu Personen bleiben lokal; in diesem README stehen nur Zählungen.

**Suchprofil** `config/naturwissenschaft.yaml` (von Hand gepflegt): Fächer (Mathematik, Medizin,
Ingenieurwissenschaften nur per Schalter), Kohorten, Europa-Abgrenzung, Gewichte für `belegstaerke` und
`sichtbarkeitsluecke`, Shortlist-Regel. Vom Tool erzeugt, mit Stand und Abfrage:
`config/europa_staaten.yaml` und `config/sperrliste_p8274.yaml`. `NOTIZEN.md` enthält die aufgelösten
Properties, Constraints und QIDs (Abschnitt zwischen den Markierungen wird bei jedem `props` neu geschrieben).

**Europa** heißt Wirken: mindestens ein Wirkungszeitraum (P108, P1416, P937, P69 mit Ort) in einem Staat
der Liste; P27 gilt nur als zweites Merkmal. Die Liste umfasst die heutigen Staaten wie bei `cities`
(dazu Armenien und Aserbaidschan) und historische Staaten: P31/P279* Q3024240 „historical country“,
aufgelöst ab 1800, mit Kontinent Europa (P30 Q46) oder Hauptstadt in einem Staat der Liste. Grenzfälle
(Spalte `grenzfall`): Türkei/Osmanisches Reich `TR`, Kaukasus `kaukasus`, Russland und Kasachstan
`asiatisch_pruefen` (Wirkungsorte östlich des Urals). Wirken außerhalb (Israel, USA, Kolonien) wird
modelliert, zählt aber nicht als Europa.

**Pilotkohorte `material`:** Materialforschung, Metallkunde, Kristallographie und Mineralogie, geboren
1800–1945, verstorben. Ohne Sterbedatum gilt als lebend, wer vor weniger als 110 Jahren geboren ist
(Wikidata:Living people); solche Personen gehören in die Kohorte `lebend`.

### Schritt 0: Property-Prüfung (07.12.2026)

`scientists props` liest alle benutzten Properties über `wbgetentities`: Datentyp, Label, Constraints
(P2302). **Weicht der Datentyp ab, bricht das Kommando ab**; weicht nur das Label ab, wird gemeldet.
Für die geplanten Qualifikatoren (`props.QUALIFIER_PLAN`, z. B. P580/P582 an P108, P69, P463, P27, P101,
P2868 an P227, P518 an P571) wird der Constraint „allowed qualifiers“ geprüft.

| Prüfung | Ergebnis |
|---|---|
| Properties | 78 gelesen, alle mit erwartetem Datentyp; alle geplanten Qualifikatoren erlaubt |
| Labelabweichungen | 5, zur Entscheidung: P1026 „academic thesis“ (nicht „doctoral thesis“), P576 „dissolved, abolished or demolished“, P112 „founder“, P749 „parent organization or unit“, P355 „child organization or unit“ |
| QIDs (Code und Profil) | 58 aufgelöst, keine Abweichung (Label/Beschreibung in `NOTIZEN.md`) |
| Fundstellen | Q234110 Europeana, Q621630 DDB, Q36578 Integrated Authority File, Q28657655 directory of German Library Codes – bestätigt |
| P101 an Organisationen | erlaubt (Subjekttyp u. a. Q106559804 „person or organization“) |

**Berufe ohne Unterklassen.** Unter „materials scientist“ (Q21329070) und „metallurgist“ (Q18576582)
hängen per P279 Handwerks- und Betriebsberufe: Schweißer (Q836328), Kesselschmied (Q2926103),
Zinngießer (Q11980058), Hochofenarbeiter (Q18576630), Hüttenherr (Q3303297). Die Kohorte nutzt deshalb
eine ausdrückliche Liste: P106 metallurgist, metallographer, mineralogist, crystallographer, materials
scientist, materials physicist, materials chemist (metallurgical engineer nur per Schalter) und P101
Metallurgie (mit physical, powder, non-ferrous, electro-), Metallografie, Mineralogie, Kristallographie,
X-ray crystallography, crystal chemistry, Materialwissenschaft.

**Sperrliste** (`SELECT ?prop ?cls WHERE { ?prop wdt:P8274 ?cls . ?prop a wikibase:Property . }`):
51 Properties, 46 mit Q44601380 „property that may violate privacy“ (u. a. P19, P21, P39, P69, P106,
P108, P569, P1477), 24 mit Q44597997 „property likely to be challenged“ (u. a. P570, P140, P172). Für
Lebende gelten diese Properties nur mit Beleg aus offener Quelle. Nie erzeugt werden P172, P140, P91,
P102. Ohne den Filter `a wikibase:Property` erschien das Item Q134974859 (ein Wanderweg) mit P8274 –
ein Datenfehler in Wikidata.

**Staatenliste:** 53 heutige und 572 historische Staaten; 371 davon bestanden noch 1850 oder später
(Grenzfälle: 50 asiatisch, 21 Kaukasus, 6 Türkei).

### Schritt 0: Ausgangslage (07.12.2026)

`scientists baseline` sucht die Personen je Beruf bzw. Fach einzeln und liest die Merkmale in Paketen
zu 250 (kein Label-Service, kein `GROUP BY`; Abfragen in `glamsync/scientists/baseline.py`):

```sparql
SELECT DISTINCT ?p WHERE { ?p wdt:P106 wd:Q13416354 ; wdt:P31 wd:Q5 . }      # je Beruf; P101 je Fach
SELECT ?p ?sl ?hP101 … WHERE { VALUES ?p { … }                               # je Paket
  OPTIONAL { ?p wikibase:sitelinks ?sl }
  BIND(EXISTS { ?p wdt:P101 [] } AS ?hP101) … }
```

Ergebnis: `out/<datum>/<datum>_naturwissenschaft_ausgangslage_material.{md,csv}`, Rohdaten
`data/scientists/ausgangslage_material_<datum>.json`. Diese Zahlen sind Testfälle für spätere Läufe.

| Menge | Personen |
|---|---:|
| Beruf oder Fach (P31 Q5) | 8.836 (6.338 nur Beruf, 1.380 nur Fach, 1.118 beides) |
| geboren 1800–1945 | 4.393 (2.540 außerhalb, 1.903 ohne Geburtsjahr) |
| davon verstorben | 3.713 + 104 ohne Sterbedatum, vor 1916 geboren (576 lebend) |
| davon Europa: Wirken / nur P27 | 2.122 / 630 (539 nicht Europa, 526 ohne Angabe) |
| **Kohorte `material`** | **2.752** |

| Angabe (Kohorte, 2.752) | Anteil | | Angabe | Anteil |
|---|---:|---|---|---:|
| P106 | 99,3 % | | P227 GND | 56,0 % |
| P101 | 37,9 % | | P214 VIAF | 74,3 % |
| P108 | 50,0 % | | P7902 Deutsche Biographie | 34,3 % |
| P69 | 51,5 % | | **P7704 Europeana** | **0,3 % (7)** |
| P569 / P570 | 100 % / 98,6 % | | P463 / P166 | 34,0 % / 45,7 % |
| P27 | 86,9 % | | P184 / P1066 / P800 | 6,0 % / 2,3 % / 1,6 % |
| Label de / en / mul | 69,4 / 87,5 / 37,4 % | | Beschreibung de / en | 52,6 / 75,4 % |
| Sitelinks > 0 | 83,2 % (Median 1) | | mehrere Geburtsjahre (bester Rang) | 11 |

- **Land (P27, Mehrfachnennung):** Sowjetunion 647, Russisches Kaiserreich 334, Deutschland 327,
  Russland 173, Frankreich 141, Vereinigtes Königreich 131 (+ 100 vor 1927), Polen 85,
  Tschechoslowakei 82, Schweden 82. 816 Personen sind Grenzfall `asiatisch_pruefen`.
- **Geburtsdekade:** gleichmäßig 74–155 je Dekade bis 1870, danach Anstieg auf 351 (1900er) und 411
  (1920er). Ohne Sitelinks sind 462 (17 %), am meisten 1920er (97) und 1930er (74).
- **P21** (nur vorhandene Aussagen): Q6581097 „männlich“ 2.634, Q6581072 „weiblich“ 116, ohne 2. Frauen sind also mit
  4,2 % vertreten; das ist ein Befund über die Daten, nicht über die Geschichte des Fachs.
- **Folgerungen für die Gewichte:** Kernlücken mit hoher Trennschärfe sind P108 und P69 (je rund 50 %),
  P101 (38 %) und Wirkensaussagen (P800 1,6 %, P184 6 %). P569/P570/P106 fehlen fast nie und taugen nicht
  zur Unterscheidung. Lehrer-Schüler-Linien und Hauptwerke sind die größte inhaltliche Lücke.

### Schritt 1–2: Longlist und Shortlist (07.12.2026)

`scientists longlist` verbindet die Kohorte aus der Ausgangslage mit dem GND-Auszug
(`explore.explore_gnd_personen`) und bewertet jede Person nach **Belegstärke** (wie gut belegt) und
**Sichtbarkeitslücke** (was in Wikidata fehlt). Gelesen werden nur schon freigegebene Quellen:
Wikidata-Items mit Referenzen (`wbgetentities`), P138/P61 rückwärts, query-scholarly (gibt es Artikel mit
P50 = Person?), der GND-Personen-Dump (CC0) und die Europeana-Agents mit Objektzahl über `edm_agent`.
Fachquellen außerhalb von Wikidata (Kalliope, Deutsche Biographie, Akademielisten) sind **nicht**
abgerufen; sie brauchen vorher Lizenzprüfung und Freigabe.

**Belegquellen** stehen ausdrücklich im Profil (`belege`, Labels live geprüft). Gezählt wird ein eigener
Eintrag der Quelle: Kennung (z. B. ÖBL, ODNB, Leopoldina, Catalogus Professorum) oder P1343 „beschrieben
in“ (NDB/ADB, Wurzbach, Poggendorff, nationale Biographien; allgemeine Enzyklopädien per Schalter). P463,
P166 und Benennungen (P138: Mineralart, Taxon, Preis, Asteroid, Krater, Gesetz – keine Straßen oder
Schulen) zählen nur mit echter Referenz. Nur als Hinweis gelten **P7902 Deutsche Biographie und P9964
Kalliope**: Beide zeigen für jede GND-Person eine Seite, ohne dass es einen Artikel oder Bestand gibt
(Lehre 1). Kennung und P463 derselben Akademie zählen einmal (über P1629 der Kennung).

**Lücke** = Grundgewicht je fehlender Angabe × Anteil der Kohorte, der sie hat; dazu der Anteil der
Aussagen ohne Referenz; Skala 0–100. **`luecke_belegbar`** zählt nur Lücken, für die eine Quelle vorliegt:
maschinell aus dem GND-Satz (Lebensdaten, Orte, Pilotberuf, VIAF, Name) oder **zu lesen** aus einem
gezählten Fachlexikon- bzw. Professorenkatalog-Eintrag (`belegbar_aus` im Profil: P101, P108, P69,
P19, P20, Wirken). Der erste Lauf ohne die zweite Hälfte sortierte nach fehlenden Beschreibungen und
Labels (Beschreibung de war in 1.307 Fällen die einzige belegbare Lücke); deshalb die Erweiterung.

Ausgaben (lokal): `out/<datum>/<datum>_naturwissenschaft_material.xlsx` mit den Blättern Longlist,
Shortlist, Aussagen, Widersprüche, Fehlende Items, Institutionen, Material-Bezüge, Bilanz (Aussagen und
Institutionen bleiben bis Schritt 3/5 leer), dieselben Blätter als CSV, Zusammenfassung `.md`, je Person
der Shortlist ein Dossier in `out/<datum>/dossiers/` (eine Seite, jede Angabe mit Fundstelle, Hinweise
getrennt) und die Prüfabfrage `…_material_pruefung.rq`. QuickStatements entstehen erst nach der Auswahl.

| Kohorte `material` (07.12.2026) | Personen |
|---|---:|
| Kohorte aus Wikidata (Ausgangslage) | 2.752 |
| GND-Personen mit Pilotberuf (Mineraloge/-in, Werkstoffwissenschaftler/-in) | 5.285 |
| davon mit Wikidata-Verknüpfung in der GND / nur über P227 in Wikidata gefunden | 2.961 / 28 |
| GND-verknüpfte Items außerhalb der Kohorte / davon nach Zeitraum und Europa aufgenommen | 2.116 / 61 |
| **Longlist** | **2.813** |
| Belegstärke ≥ 5 und ≥ 2 Quellenklassen | 949 |
| **Shortlist** (luecke_belegbar) | **30** |
| Fehlende Items: GND-Person mit Pilotberuf, ohne Item, 1800–1945, verstorben, Europa | 94 |
| Widersprüche Lebensdaten Wikidata ↔ GND (davon unsicheres GND-Datum) | 74 (2) |
| Personen mit Europeana-Agent / mit Objekten | 10 / 5 |

| Belegklasse | Personen mit Beleg | | Belegklasse | Personen mit Beleg |
|---|---:|---|---|---:|
| fachlexikon (inkl. allgemein) | 1.106 | | nachlass (P485, Archivkennungen) | 247 |
| akademie | 518 | | gnd_inhalt | 1.512 |
| benennung | 292 | | scholarly_autor | 262 |
| preis | 354 | | professorenkatalog | 293 |

- **Ohne Referenz** (nur Hinweis): 967 Mitgliedschaften in Akademien der Liste, 3.846 Preise, 217 Benennungen.
  Für die Belegstärke zählen sie nicht; sie sind die nächsten Kandidaten für Referenzen.
- **Belegstärke** 0 bei 1.797 Personen (65 %): Für sie liegt in Wikidata kein gezählter Eintrag vor.
  Median der Lücke 26,4, der belegbaren Lücke 3,6.
- **Shortlist** (keine Quoten): Vereinigtes Königreich und Russland/Sowjetunion stellen die meisten
  Personen, weil ODNB/DNB und Brockhaus-Efron als P1343 gut erschlossen sind. Das ist eine Eigenschaft der
  Wikidata-Erschließung, nicht der Fachgeschichte. 4 Personen sind Grenzfall `asiatisch_pruefen`,
  16 haben Europa nur über P27, 6 keine Sitelinks, 2 kamen über die GND hinzu; P21 weiblich: 1.
- **Julianischer Kalender:** Tagesdaten aus dem Russischen Reich vor 1918 (u. a.) sind `zu_pruefen`
  (`kalender` im Profil); als Widerspruch erscheinen sie nur, wenn das Jahr abweicht.

### Schritt 3–4: Trockenlauf mit 6 Personen (07.12.2026)

Aus der Shortlist ausgewählt: 6 Personen (Ränge 3, 6, 10, 11, 20, 28). Die verlinkten Fachquelleneinträge
wurden **einzeln** gelesen (`glamsync/scientists/pages.py`, Cache `cache/<host>/pages/`). Die Fakten stehen
mit wörtlicher Fundstelle in einer lokalen Faktendatei `data/scientists/aussagen_<kohorte>_<datum>.yaml`
(nicht versioniert). `scientists aussagen` ordnet sie gegen den aktuellen Stand der Items ein:

| Art | Bedeutung | Anzahl |
|---|---|---:|
| `neu` | Wert fehlt → neue Aussage mit Referenz (S248 + Kennung bzw. S854, S813) | 34 |
| `korrektur` | Wert vorhanden → V1 ergänzt Referenz/Qualifikator an derselben Aussage (Lehre 3) | 13 |
| `pruefen` | Widerspruch, Ort/Item unklar, Qualifikator nicht geprüft, Beleg nicht unabhängig → auskommentiert mit `## `-Zeile | 14 |

| Property | neu | korrektur | pruefen | | Property | neu | korrektur | pruefen |
|---|---:|---:|---:|---|---|---:|---:|---:|
| P101 Fachgebiet | 8 | – | 1 | | P569/P570 | – | 3 | 1 |
| P108 Arbeitgeber | 8 | – | 2 | | P19/P20 | 1 | 2 | 5 |
| P69 Ausbildung | 5 | – | – | | P166 | 1 | 2 | – |
| P463 Mitglied | 3 | 2 | – | | P106 | 1 | 4 | 3 |
| Dde/Den/Lde | 7 | – | – | | P227, P1066 | – | – | 2 |

Befunde:

- **Widersprüche zwischen Quellen** sind häufiger als erwartet: 2 Sterbeorte (Lexikon gegen Lexikon bzw.
  Datenbank; ein dritter ist in der Quelle nur „bei Sheffield“), 1 Sterbedatum (NDB 18.2. gegen GND/Wikidata 17.2.; die bevorzugte Aussage in Wikidata ist
  nur durch Wikipedia-Import belegt), 1 Geburtsort (historischer Kreis passt nicht zum verknüpften Ort),
  1 mögliche GND-Dublette (Lexikon verweist auf eine andere GND-Nummer als Wikidata). Nichts davon wird
  automatisch entschieden. Sie bleiben offen (Entscheidung 07.12.).
- **GEPRIS-Kurztext ist kein Beleg:** Laut Datenhandbuch (4.3.16) baut der Kurztext auf der Wikidata-Beschreibung auf;
  Lebensdaten und Orte stammen überwiegend aus GND und Wikidata (4.3.9–4.3.13). Darauf gestützte Aussagen
  (3× P106, 1× P101) stehen deshalb nur zur Prüfung (Korrektur 07.12.).
- **Qualifikator P1027** „verliehen von“ an P166 ist laut Constraint erlaubt und seit 07.12. im Plan
  (`QUALIFIER_PLAN`).
- **SBL herausgenommen (08.12.):** Die robots.txt des SBL sperrt Claude-Crawler. Die 11 Aussagen aus dem
  SBL (4 neu, 5 korrektur, 2 pruefen) sind aus der Faktendatei entfernt, die zwischengespeicherte Seite ist
  gelöscht. Die Dateien vom 08.12. ersetzen die vom 07.12.
- **Fehlende Institutionen:** 2 Arbeitgeber aus den Quellen haben kein Item (eine Firma, eine
  Forschungsanstalt) – Stoff für Schritt 5.
- **Nicht lesbar** waren 3 von 11 Seiten: TNA Discovery (leere Antwort), Beliana (403), LAGIS (Inhalt per
  JavaScript). Sie werden nicht umgangen. ODNB ist ein Bezahlangebot und wurde nicht gelesen.
- **Lizenzen der gelesenen Quellen:** ÖBL Text CC BY-NC-SA 3.0 AT; Biografický slovník českých zemí
  CC BY-NC-SA; GEPRIS Historisch © DFG; DNB 1912 gemeinfrei (Wikisource); NDB, Marburger
  Professorenkatalog ohne Lizenzangabe auf der Seite. Übernommen werden nur Fakten mit Fundstelle.
  Vor einem Abruf in größerem Umfang: Nutzungsbedingungen je Quelle vorlegen.

Ausgaben: QS-Dateien `out/<datum>/<datum>_<P>_naturwissenschaft_material_<neu|korrektur|pruefen>_partNN.txt`,
Bericht `…_material_aussagen.csv` (Spalte `datei`, `(#)` = auskommentiert), Blatt „Aussagen“ der xlsx,
Zusammenfassung `…_material_trockenlauf.md`. Vor dem Einspielen `grep -v '^#'`. Danach Prüfabfrage mit
`GLAMSYNC_WIKIDATA_CACHE_HOURS=0`.

### Schritt 5a: Freigegebene Fachquellen (07.12.2026)

Freigegeben am 07.12.: ÖBL, Biografický slovník českých zemí (BSČZ), GEPRIS Historisch (nur der Zenodo-Datensatz,
CC BY 4.0) und der Datenabzug der Deutschen Biographie. Zurückgestellt: SBL (robots.txt sperrt Claude-Crawler),
Professorenkataloge (Marburg nur mit Zustimmung; TU Berlin, Halle, Leipzig nicht prüfbar) und weitere Quellen.
`scientists quellen` liest für die shortlist-tauglichen Personen mit lesbaren Lücken (664 von 2.813) nur die
freigegebenen Quellen. Vor jedem Abruf prüft es die robots.txt und hält den verlangten Abstand ein (ÖBL 1 s,
BSČZ 5 s; BSČZ über `/wiki/?curid=`, nicht über die gesperrten Pfade `/Personal/` oder `/api.php`).

| Quelle | Personen | gelesen | was maschinell gelesen wird |
|---|---:|---:|---|
| ÖBL | 85 | 85 | Kopfzeile „* Ort, Datum; † Ort, Datum“ bzw. „Geb. … gest. …“ → P569/P570, Orte nur als Bestätigung |
| BSČZ | 60 | 60 | Felder Datum/Místo narození/úmrtí → wie ÖBL |
| GEPRIS Historisch | 97 | 87 mit Anträgen | Antragsteller/in, Wirkungsort mit von GEPRIS recherchiertem Item → P108 (ohne Zeitqualifikatoren) |
| Deutsche Biographie (Datenabzug 2024) | – | – | nicht als Beleg: nur Jahre, Orte automatisch auf OSM geokodiert („?“), Berufe als Freitext |

Ergebnis (663 Aussagen zu 190 Personen):

| Property | neu | korrektur | vorhanden | pruefen |
|---|---:|---:|---:|---:|
| P569 Geburtsdatum | – | 82 | 47 | 11 |
| P570 Sterbedatum | – | 82 | 49 | 7 |
| P19 Geburtsort | – | 79 | 35 | 22 |
| P20 Sterbeort | – | 79 | 38 | 13 |
| P108 Arbeitgeber (GEPRIS) | 51 | 45 | – | 23 |
| **gesamt** | **51** | **367** | **169** | **76** |

Befunde:

- **Belege statt neuer Werte:** Lebensdaten und Orte sind fast immer schon vorhanden. Der Gewinn liegt in 367
  Referenzen an vorhandenen Aussagen, viele davon bisher nur durch Wikipedia-Import belegt.
- **Orte** bestätigt das Kommando nur, wenn der Ortsname der Quelle Label oder Alias des vorhandenen Werts ist.
  Es wählt nie ein neues Item (Lehre 2). Abweichende Namen (z. B. historische Namen, Ortsteile, Tippfehler der
  Quelle) und ungenaue Angaben („bei …“) stehen zur Prüfung.
- **Widersprüche bei Lebensdaten:** 16 Zeilen, davon 14 verschiedene Fälle (eine Person hat zwei ÖBL-Kennungen),
  meist 1–10 Tage Abstand, bei einigen Monate. In 3 Fällen führt Wikidata schon zwei Werte. Nichts wird
  automatisch entschieden.
- **GEPRIS:** 22 Wirkungsorte ohne Wikidata-Item (für Schritt 5), 1 Identitätskonflikt (GEPRIS-Kennung am Item,
  GEPRIS verweist auf ein anderes Item, mögliche Dublette). Lebensdaten, Orte, Kurztext und Geschlecht aus GEPRIS
  werden nicht verwendet, weil sie aus GND und Wikidata stammen (Datenhandbuch 4.3.9–4.3.16).
- **Fließtext** (Arbeitgeber, Mitgliedschaften, Auszeichnungen aus den Artikeln) wird nicht ausgewertet,
  weder maschinell noch durch Lesen (Entscheidung 08.12.).

Ausgaben: `out/<datum>/<datum>_<P>_naturwissenschaft_material_quellen_<art>_partNN.txt`, Bericht
`…_material_quellen_aussagen.csv`, Zusammenfassung `…_material_quellen.md`, Faktendatei
`data/scientists/quellen_<kohorte>_<datum>.yaml` (lokal).

### Schritt 5: Institutionen (08.12.2026)

`scientists institutionen` nimmt nur Institutionen mit **belegter Verbindung** zu Personen: Werte von
P108/P69/P463/P1416 in den Faktendateien (Trockenlauf und Schritt 5a) sowie GEPRIS-Wirkungsorte ohne
Wikidata-Item. Ein Namensabgleich findet nicht statt (Lehre 2): Eine GEPRIS-Einrichtung wird nur über die
GND, die GEPRIS recherchiert hat, dem Item zugeordnet, das genau diese GND als P227 trägt. Dazu muss der
Name des GND-Satzes zur Einrichtung oder zu ihrer Wurzeleinrichtung passen, die GND darf nicht umgelenkt
sein, und das Item darf weder nach dem ersten Antrag gegründet noch vor dem letzten aufgelöst sein.

**Typfilter Forschung.** Hergeleitet über die Sachbegriff-Hierarchie (siehe „Körperschaftstyp
Forschungseinrichtungen“ unter „Erkundung der Quellen“). Die Wurzeln sind Hochschule 4072560-1,
Forschungseinrichtung 4017909-6, Akademie 4138124-5, Wissenschaftliche Gesellschaft 4066581-1 und
Sternwarte 4183154-8. Die Tabelle `data/scientists/gnd_forschung.sqlite` (13.533 Sätze) enthält diese
Körperschaften und jede GND der Institutions-Items oder aus GEPRIS. Die GLAM-Tabelle bleibt unverändert.

| Befund | Anzahl |
|---|---:|
| Verknüpfungen Person → Institution aus den Faktendateien | 114 |
| Institutions-Items (davon neu über die GND zugeordnet) | 49 (4) |
| Items mit GND-Satz in der Forschungstabelle / GLAM-Items (Daten über `gnd-daten`) | 45 / 2 |
| am Item fehlt: P131 / Dde / Den / P17 / P227 / P571 | 13 / 3 / 3 / 2 / 2 / 2 |
| am Item vorhanden: GND / ROR / ISIL | 47 / 35 / 3 |

| GEPRIS-Wirkungsort ohne Item | Einrichtungen | Ergebnis |
|---|---:|---|
| `identisch` (über die GND) | 5 | P108 an 4 Items für 6 Personen (`…_P108_…_institutionen_neu_…`). Untereinheiten und Standorte werden der Wurzeleinrichtung zugeordnet |
| `pruefen` (Standort, Anträge in der Zeit des Vorgängersatzes) | 1 | P108 für 4 Personen an das Berliner KWI für Metallforschung, nur zur Prüfung |
| `fehlt_in_wikidata` (GND ohne Item) | 2 | KWI für Silikatforschung samt Röntgenabteilung → CREATE-Entwurf, P108 für 3 Personen im zweiten Lauf |
| `kein_treffer` (GEPRIS ohne GND) | 4 | Bericht mit Kandidaten aus GND und Wikidata (nur zur Handprüfung) |
| `kein_institut` („Einrichtung unbekannt“, Privatperson) | 3 | nichts |

**Zeitraum aus der GND-Kette** (Regeln aus `gnddates.py`; Quelle S248 GND + S227 + S813):

- 37 Items: 31-mal P580 an der vorhandenen P227, davon 10 auch mit P582, und 13-mal P2868 „früherer Name“
  an abgelösten GND-Sätzen (`…_P227_…_institutionen_zeitraum_…`, direkt);
- 1 P571 und 1 fehlende Nachfolger-GND nur zur Prüfung, 2 Umzüge nur im Bericht.

**Kaiser-Wilhelm-Institute (Testfall).** Wikidata führt einzelne KWI als eigene Items (P749
Kaiser-Wilhelm-Gesellschaft Q708038). Die Max-Planck-Nachfolger tragen dagegen teils P571 = Gründungsjahr des KWI
und nur die GND ihrer jüngsten Namensphase. Die GND führt je Namensphase einen Satz in einer Kette, etwa
KWI → MPI → heutiger Name; beim KWI für Silikatforschung endet sie beim Fraunhofer-Institut.
**Entscheidung 08.12.: Modell A.** Jedes KWI ist ein eigenes Item; Nachfolger sind eigene Items, verbunden über
P1365/P1366 nach der GND-Kette (nur 1:1-Übergänge, beide Items tragen die GND ihres Satzes). Die Regel
„Umbenennung = dieselbe Organisation“ aus `gnddates` gilt deshalb nicht für den Übergang KWI → MPI.
Entsprechende Vorschläge an KWI-Items stehen nur im Bericht.

| Ergebnis Modell A | Anzahl | Datei |
|---|---:|---|
| P1366 am KWI / P1365 am Nachfolger | 1 / 1 | `…_P1366_…_institutionen_neu_…`, `…_P1365_…_institutionen_neu_…` |
| CREATE-Entwurf (auskommentiert) | 1 | `…_P227_…_institutionen_neue_items_pruefen_…` |
| zweiter Lauf nach Anlage (P108) | 3 Personen | – |
| Handliste (keine Änderung durch das Werkzeug) | 3 | Zusammenfassung `…_institutionen_befund.md` |

Das Stuttgarter KWI für Metallforschung ist laut GND-Freitext eine „Neugründung 1.7.1934“. Das Ende 1933 am Item
des Berliner Instituts ist damit belegt. Es bekommt keinen Entwurf, weil keine Person einen Antrag aus der
Stuttgarter Phase hat (Schritt 5 nur mit belegter Verbindung). Die GEPRIS-Anträge „Standort Berlin“ fallen in
die Zeit des Berliner GND-Satzes. Bei einem KWI ohne Person mit Antrag kommt nur ein Eintrag auf die Handliste.

**ROR (P6782).** Freigegeben am 08.12. (Bedingungen: `out/2026-12-08/2026-12-08_naturwissenschaft_ror_bedingungen.md`).
Grundlage ist der Dump v2.16 vom 19.11.2026 von Zenodo (CC0, ZIP 40,9 MB, MD5 geprüft), nicht die API von ror.org:
Deren robots.txt war nicht lesbar. Entpackt wird nur die JSON-Datei nach `data/scientists/quellen/ror/<datum>/`
(152.297 Sätze, 65.141 mit Wikidata-Kennung). Ein ROR-Satz gilt nur für ein Item, wenn seine Wikidata-Kennung
genau dieses Item nennt; Namen werden nicht verglichen. Ein aufgelöstes Item mit aktivem ROR-Satz kommt nur in den
Bericht, damit kein Nachfolger-Datensatz übernommen wird. Fundstelle ist S248 Q110235640 „Research Organisation
Registry“ (laut P9073 an P6782, nicht das Kennungs-Item Q63565260).

Ergebnis: Die 35 vorhandenen ROR-Kennungen stimmen alle mit dem Dump überein. Für die 14 Items ohne ROR-Kennung
gibt es keinen Satz, also auch keine Vorschläge. Alle 14 sind historische Einrichtungen, z. B. Technische Hochschulen
vor der Umbenennung, Kaiser-Wilhelm-Institute oder preußische Landesanstalten. ROR erfasst sie nicht, auch nicht
unter gleichem Namen. Bericht: `…_institutionen_ror.csv`.

**Typfilter:** freigegeben am 08.12. **Forschungsschwerpunkt (P101):** Keine Aussage (bestätigt 08.12.). Die Fachsparten der GEPRIS-Anträge stehen nur als Hinweis
im Bericht. Sie beschreiben Anträge einzelner Institute, nicht die Hochschule als Ganzes.

**Bezeichnungen:** Nur 3 Items fehlt Dde und 3 Items Den. Die Erweiterung von `TYPE_WORDS` (Forschungsinstitut,
Sternwarte, Akademie, Hochschule) ist beschlossen, aber zurückgestellt (Entscheidung 08.12.).

Ausgaben (`out/<datum>/`): `…_naturwissenschaft_material_institutionen_bestand.csv` (Blatt „Institutionen“ der
xlsx), `…_institutionen_ohne_item.csv`, `…_institutionen_gnd_daten.csv`, `…_institutionen_befund.md`, QS
`<datum>_<P>_naturwissenschaft_material_institutionen_<art>_partNN.txt`, P108-Bericht
`…_institutionen_aussagen.csv`, Faktendatei `data/scientists/institutionen_<kohorte>_<datum>.yaml` (lokal).

### Kontrolle nach dem Einspielen (08.12.2026)

`scientists verify` liest alle QS-Dateien der Kohorte aus den angegebenen Ordnern, auch die auskommentierten
Prüfzeilen, und prüft sie live (Cache 0 h). Für `angekommen` müssen der Wert, alle Qualifikatoren und eine
Fundstelle mit gleichem S248 und gleicher Kennung vorhanden sein; das Abrufdatum zählt nicht. CREATE-Blöcke werden
über ihre GND gesucht.

| Dateien (direkte Zeilen) | Zeilen | angekommen | teilweise (Fundstelle/Qualifikator fehlt) | fehlt |
|---|---:|---:|---:|---:|
| Schritt 5 (Institutionen, 08.12.) | 52 | 52 | – | – |
| Trockenlauf (08.12.) | 47 | 47 | – | – |
| Fachquellen (`…_quellen_…`, 07.12.) | 418 | 418 | – | – |

Stand: dritter Lauf am 08.12.: alle 517 direkten Zeilen angekommen (Institutionen 52, Trockenlauf 47,
Fachquellen 418). Das KWI für Silikatforschung ist angelegt (Q142411364).

**Zweiter Institutionen-Lauf (08.12.).** Die eingespielten Dateien liegen unter `out/2026-12-08/eingespielt/` (für
`verify` als `--datum 2026-12-08/eingespielt` angeben). Mit dem neuen Item entstehen 3 P108 (neu), die übrigen 6 sind
`vorhanden`. Die `gnd-daten`-Regel hätte das Ende 1947 des KWI als Umbenennungsjahr zur Löschung vorgeschlagen. Nach
Modell A ist es ein echtes Ende. Löschvorschläge für P571/P576 an KWI- und Nachfolger-Items stehen deshalb nur im Bericht.

Bericht: `…_naturwissenschaft_material_verify.csv` (Spalte `datei`, Zeile, Status, Hinweis) und `.md`.

### Bilanz vorher/nachher (07.12. → 08.12.2026)

Eingespielt und per `verify` bestätigt: 520 direkte Zeilen, davon 96 neue Aussagen, 380 Ergänzungen (vor allem
Fundstellen an vorhandenen Aussagen) und 44 Zeitangaben an GND-Nummern. Dazu kommt ein neues Item (Q142411364).
Die Kohorte hat unverändert 2.752 Personen (`scientists baseline`, Messung vor dem Import der letzten 3 Zeilen möglich).

| Angabe | 07.12. | 08.12. | Personen neu mit Angabe (davon aus diesen Dateien) |
|---|---:|---:|---:|
| P108 Arbeitgeber | 1.375 (50,0 %) | 1.391 (50,5 %) | 16 (15) |
| P101 Fachgebiet | 1.043 (37,9 %) | 1.046 (38,0 %) | 3 (3) |
| P69 Ausbildung | 1.417 (51,5 %) | 1.419 (51,6 %) | 2 (2) |
| Beschreibung de | 1.447 (52,6 %) | 1.450 (52,7 %) | 3 (2) |
| Beschreibung en | 2.076 (75,4 %) | 2.079 (75,5 %) | 3 (3) |
| Label de | 1.910 (69,4 %) | 1.911 (69,4 %) | 1 (1) |

Die Abdeckung bewegt sich kaum: Die Dateien betreffen rund 200 Personen und Institutionen und ergänzen vor allem
Belege. Das misst die Abdeckungsquote nicht. P463 und P166 bleiben gleich, weil die Betroffenen schon andere Werte
hatten. **Verzerrung:** Die Quellen sind deutsch, österreichisch und tschechisch (ÖBL, BSČZ, GEPRIS); Personen
aus anderen Ländern gewinnen dadurch nicht.

### Weitere Fachquellen: Bedingungen (08.12.2026)

Geprüft: Treccani (ausdrücklicher TDM-Vorbehalt und Download-Verbot → nicht abrufen), Sächsische Biografie
(Urheberrecht beim ISGV, keine Lizenz, kein TDM-Vorbehalt, robots.txt frei) und Hessische Biografie (Rechtsseiten
ohne JavaScript nicht lesbar → zurückgestellt). Abruf erst nach Freigabe.
Einzelheiten: `out/2026-12-08/2026-12-08_naturwissenschaft_quellenbedingungen_treccani_saebi_lagis.md`.

Für die übrigen Shortlist-Quellen: lex.dk und snl.no sperren Claude-Crawler, Frankfurter Personenlexikon und
Polski Słownik Biograficzny untersagen das Speichern (→ nicht abrufen); Welsh Biography und Leopoldina haben
nicht lesbare Rechteseiten; S2A3 und Royal Society wären nutzbar, sind aber noch nicht freigegeben.
Einzelheiten: `out/2026-12-08/2026-12-08_naturwissenschaft_quellenbedingungen_shortlist.md`.

**Sächsische Biografie** (freigegeben am 08.12.): `scientists quellen --quelle saebi` liest nur die Felder
„geboren:“ und „gestorben:“ (Abstand 5 s). 38 Kennungen an 37 Personen → 151 Aussagen: 105 vorhanden, 26 Zeilen
ergänzen eine Fundstelle, 20 zu prüfen; keine neuen Werte. Läufe ohne GEPRIS schreiben
`data/scientists/fachquelle_<kohorte>_<quelle>_<datum>.yaml`, damit `institutionen` weiter die letzte
`quellen_…`-Datei mit den GEPRIS-Personen liest.

### Entwürfe für neue Personen-Items (08.12.2026)

`scientists neue-personen` prüft die GND-Personen mit Pilotberuf ohne Item erneut auf Dubletten (P227, VIAF,
Name mit Geburtsjahr) und schreibt nur auskommentierte Prüfdateien. Entwurf nur, wenn neben Name und Geburtsjahr
noch Sterbedatum, Kurzangabe oder Zugehörigkeit vorliegt und ein Vorname ausgeschrieben ist. Verwendet werden nur
Felder des GND-Satzes; P21 nur aus dem Geschlechtsfeld; Orte (P19, P20, P937), Zugehörigkeit (P1416) und
Fachgebiet (P101) nur über die GND des Ziel-Items; Namensvarianten als Aliase. Ergebnis (94 Personen):
75 Entwürfe, 10 zu dünn, 7 mögliche Dubletten, 2 Items mit gleicher VIAF.

## Universitäten und Forschungsinstitute (`forschung`, DE/AT/CH)

```bash
python -m glamsync forschung --country Q183   # auch Q40, Q39
```

Pool: P31/P279* Hochschule (Q38723) oder Forschungsinstitut (Q31855). Ergänzt werden P571/P576 und der Zeitraum
an P227 (Regeln wie `gnd-daten`, Löschvorschläge nur im Bericht), P6782 aus dem ROR-Dump, `Lmul`, `Dde`
(Untereinheiten: „Institut der <Hochschule>“, Träger über P749/P361 oder
am Anfang des Namens; sonst „<Art> in <Ort>, <Land>“, Ort nur mit Einwohnerzahl und im Land), P856 aus GND und ROR mit Linkprüfung und P159
aus der GND für Items ohne Ortsangabe. `Lde`/`Ade` aus der GND sind nur Prüfdateien (Verkettungen, fremdsprachige
Formen). Museum/Bibliothek/Archiv-GND bleiben den bestehenden Kommandos überlassen.

Aliase (`Ade`) werden streng ausgewählt (`research.trim_aliases`): je Item ein Name, bevorzugt der Hauptname eines
GND-Satzes, dazu höchstens ein Kürzel. Weg fallen fremdsprachige Formen und Umschriften, lateinische Namen,
Abkürzungsformen mit Punkt („u.“, „e. V.“), Schreibvarianten und Tippfehler des Labels, das Label mit angehängtem Ort
oder Zusatz, verkürzte oder abgeschnittene Labels und Ansetzungsformen mit Komma. Am 09.12.2026 blieben so
DE 1.253, AT 111, CH 97 von zuvor 4.796, 416, 342 Aliasen.

| Stand 08.12.2026 | DE | AT | CH |
|---|---:|---:|---:|
| Items im Pool | 5.933 | 456 | 484 |
| ohne GND | 4.165 | 302 | 332 |
| neu: P571 / P576 | 64 / 12 | 7 / 3 | 4 / 1 |
| neu: Zeitraum an P227 | 1.220 | 107 | 100 |
| neu: Lmul / Dde | 441 / 2.495 | 47 / 122 | 35 / 29 |
| neu: P856 / P159 | 84 / 94 | 1 / 3 | 9 / 8 |

### GND-Vorschläge für Einrichtungen ohne GND

```bash
python -m glamsync forschung --gnd-suche --country Q183,Q40,Q39   # ein Durchgang durch den GND-Dump
```

Verglichen werden Namen (auch andere Wortfolge), VIAF/ISNI und Website mit allen Körperschaften des Dumps.
Widersprechende Orte entfallen, mehrere gleich gute Treffer stehen nur im Bericht. `stark` = VIAF/ISNI oder
Vorzugsname und bestätigter Ort, jeweils ohne Widerspruch bei Ort, Träger, Gründung, Auflösung. Beide Stufen sind
auskommentiert; freigeben nach Prüfung mit `sed -n 's/^#Q/Q/p' <datei>`. Nach dem Einspielen `forschung` erneut
laufen lassen: Dann greifen Gründungsdaten, Sitz und Namen aus der GND.

| Stand 08.12.2026 | DE | AT | CH |
|---|---:|---:|---:|
| ohne GND | 4.165 | 302 | 332 |
| stark | 1.438 | 96 | 69 |
| pruefen | 441 | 43 | 72 |
| mehrdeutig / GND vergeben / Ort widerspricht | 95 / 60 / 46 | 11 / 2 / 6 | 8 / 4 / 18 |

## ROR-Dump ↔ Wikidata (`ror`, zuerst DE/AT/CH, danach EU)

```bash
python -m glamsync fetch --source ror                 # neuesten Dump von Zenodo laden, nur wenn neuer
python -m glamsync ror                                # Standard: --country Q183,Q40,Q39
python -m glamsync ror --country Q142 --felder P213,P3153
```

Grundlage ist der Dump der Research Organization Registry (Zenodo, Konzept-DOI 10.5281/zenodo.6347574, CC0),
nicht die API. Er liegt unter `data/scientists/quellen/ror/<datum>/` (gemeinsam mit `forschung` und `scientists`).
Ein ROR-Satz gilt für ein Item nur über Kennungen: P6782 am Item oder, für neue P6782, die Wikidata-Kennung im
ROR-Satz (`institutions.ror_check`). Namen werden nicht verglichen. Pool: Items mit P6782 und P17 = Land
(DE auch DDR) sowie Items, die ein ROR-Satz des Landes nennt. Items mit mehreren ROR-IDs oder einem
`withdrawn`-Satz bekommen keine Feldvorschläge. Nennt ein ROR-Satz eine QID, die inzwischen eine Weiterleitung
ist, gilt das Zielitem (seit 22.12.2026; vorher gingen solche Zeilen an die Weiterleitung, und QuickStatements
verwarf sie – Nachtrag in `out/2026-12-22/…_ror_weiterleitungen_neu_…` und `…_ror_Q43_nachtrag_neu_…`).

| Feld | Eigenschaft | Regel |
|---|---|---|
| ISNI | P213 | nur ohne Wert am Item und wenn kein anderes Item den Wert trägt; Format `0{7}\d{8}[\dX]` |
| Crossref-Funder-ID | P3153 | nur `preferred` oder die einzige ID; mehrere ohne `preferred` → Prüfdatei |
| GRID | P2427 | wie ISNI |
| Website | P856 | Linkprüfung wie `websites` (`websites.propose`); andere Domain als am Item → nur Bericht |
| Gründungsjahr | P571 | nur ohne P571 und für ROR-Typen education, facility, archive, nonprofit, funder (sonst Prüfdatei, z. B. Kliniken mit dem Jahr der Universität); nennt die GND des Items ein Gründungsjahr, ist `gnd-daten` zuständig (Bericht); nach P576 → Prüfdatei |
| übergeordnet | P749 | nur Prüfdatei, am Kind-Item; kein P355 |
| Nachfolger/Vorgänger | P1366/P1365 | nur Prüfdatei |
| Ort | – | nicht übernommen: GeoNames (CC BY), Koordinate der Stadt |

Fundstelle: `S248 Q110235640` (Research Organisation Registry) + `S6782 <ROR-ID>` + `S813`; bei P6782 selbst
ohne S6782. Abweichungen zwischen Wikidata und ROR stehen nur im Bericht `…_ror_<land>_bericht.csv`.
Die Übersicht steht in `…_ror_<land>.md`.

## Unternehmen ↔ GLEIF (`unternehmen`, EU)

```bash
python -m glamsync unternehmen                         # Standard: --country Q183
python -m glamsync unternehmen --country Q35,Q40 --bezug wissenschaft --felder P1448,P749
python -m glamsync unternehmen --country Q183 --limit 200   # Trockenlauf
python -m glamsync unternehmen --country Q43 --namensuche   # Türkei, auch Name + Sitz (Prüfdatei)
```

Pool je Land (P17): Unternehmen (P31 unter Q4830453, Q783794 oder Q6881511; ohne Hochschulen,
Bildungseinrichtungen und Behörden) mit mindestens einem Bezug: `wissenschaft` (P6782 oder P5785), `technik`
(P452 unter einer Technikbranche, `companies.TECH_ROOTS`) oder `glam` (P137/P127 eines Museums, Archivs oder
einer Bibliothek) oder `kennung` (ISIN P946 oder BIC P2627). Grundlage ist GLEIF (CC0, ohne Key): Level 1 über die API (100 LEIs je Anfrage, 1 Anfrage/s),
die direkte Mutter aus der Golden Copy der Beziehungen (`data/gleif/`, ~25 MB, höchstens wöchentlich neu).
Zuordnung nur über Kennungen: LEI (P1278) am Item oder die Registernummer des Landes (`companies.REGISTRY`:
DK, FR, NL, BE, SE, FI, CZ, PL, AT), dazu ISIN und BIC über die Zuordnungsdateien von GLEIF
(ISIN ↔ LEI mit ANNA, BIC ↔ LEI mit SWIFT; `data/gleif/`, höchstens wöchentlich neu). Mit `--namensuche`
zusätzlich Name + Sitz, nur als Prüfdatei. Items mit mehreren LEIs bekommen keine Feldvorschläge.

| Feld | Eigenschaft | Regel |
|---|---|---|
| LEI | P1278 | über die Registernummer, genau ein GLEIF-Satz im Land, kein anderes Item mit der LEI, ein gemeinsames Namenswort; sonst Prüfdatei |
| LEI | P1278 | über ISIN/BIC: alle Kennungen des Items führen zu genau einer LEI, Sitz laut GLEIF im Land, kein anderes Item mit der LEI, ein gemeinsames Namenswort; sonst Prüfdatei |
| LEI | P1278 | `--namensuche`: GLEIF-Volltextsuche im Land ohne Fonds; Namenskern ohne Rechtsform (auch „Anonim Şirketi“, „Türk Anonim Şirketi“) enthält den eines Labels/Alias/P1448 oder umgekehrt, Stadt (Rechts- oder Hauptsitz) gleich P159 oder einem Ort darüber; bei mehreren der mit den wenigsten zusätzlichen Wörtern. Immer nur Prüfdatei; mehrere gleich gute Kandidaten oder anderer Sitz → Bericht |
| rechtlicher Name | P1448 | nur ohne P1448 am Item; Sprache von GLEIF, sonst Landessprache (nicht BE/LU/FI); Wörter ab 5 Buchstaben in Großbuchstaben → nur mit gleich lautendem Label/Alias, sonst Prüfdatei; Namensänderung laut GLEIF → neuer Name mit P580, früherer mit P582 (Prüfdatei) |
| Rechtsform | P1454 | über den ELF-Code (P10421), nur wenn genau ein Item den Code trägt |
| Mutter | P749 | direkte Konsolidierung (IS_DIRECTLY_CONSOLIDATED_BY, aktiv), Mutter-LEI an genau einem Item; P361 auf dieselbe Mutter oder Beziehung nicht PUBLISHED → Prüfdatei |
| Auflösung | P576/P1366 | Unternehmen bei GLEIF INACTIVE → nur Prüfdatei, Nachfolger über die Nachfolge-LEI |
| Land | P17 | nur Bericht, wenn der Sitz laut GLEIF in einem anderen Land liegt |

Abgelaufene LEIs (LAPSED) liefern nur Prüfvorschläge, DUPLICATE/ANNULLED keine. Fundstelle: `S248 Q55259097`
(Global LEI Index) + `S1278 <LEI>` + `S813`; bei P1278 selbst ohne S1278. Bericht `…_unternehmen_<land>_bericht.csv`,
Übersicht `…_unternehmen_<land>.md`.

**Türkei (Lauf 19.12.2026, `--country Q43 --namensuche`).** Eine Property für die Handelsregister- oder
MERSİS-Nummer gibt es in Wikidata nicht. Pool 305 Unternehmen, 31 mit LEI. P1278: 1 neu (über ISIN/BIC),
16 Prüffälle über Name + Sitz (u. a. Tofaş, Roketsan, Baykar, Türksat; 5 davon LAPSED), 7 nur Bericht.
P1448: 1 neu, 25 Prüffälle (GLEIF schreibt meist Großbuchstaben); P749: 1 neu. Nichts eingespielt.

## Umsatz und Mitarbeiterzahl aus ESEF (`kennzahlen`, EU)

```bash
python -m glamsync kennzahlen                          # Standard: --country Q35
python -m glamsync kennzahlen --country Q34,Q33,Q142 --felder P2139
python -m glamsync kennzahlen --country Q35 --alle     # alle Items des Landes mit LEI, nicht nur der Unternehmen-Pool
python -m glamsync kennzahlen --country Q35 --limit 15 # Trockenlauf
```

Quelle sind die ESEF-Jahresfinanzberichte börsennotierter Unternehmen bei filings.xbrl.org (XBRL International,
offene API ohne Key, ~28.000 Berichte ab Geschäftsjahr 2020). Für Deutschland liegen dort keine Berichte vor. Die
Berichtsliste wird je Kalenderwoche einmal geladen; von jedem Bericht wird nur ein Auszug gecacht.
Zuordnung allein über die LEI (P1278): Pool wie bei `unternehmen` (oder `--alle`), Items mit genau einer LEI,
die kein anderes Item trägt. Je Item zählt der neueste Jahresbericht; Zwischenberichte (Quartal, Halbjahr,
9 Monate) werden übersprungen. Es zählen nur Fakten ohne Dimension, also Konzernwerte. Ein mitgezeigtes 4. Quartal macht einen Bericht nicht zum
Zwischenbericht, ein Halbjahres- oder 9-Monats-Zeitraum schon.

| Feld | Eigenschaft | Regel |
|---|---|---|
| Umsatz | P2139 | `ifrs-full:Revenue`, sonst `RevenueFromContractsWithCustomers`; 12 Monate bis Geschäftsjahresende, Berichtswährung als Einheit; neu, wenn das Item für den Jahrgang keinen und keinen neueren Wert hat; Sprung > Faktor 5 gegenüber dem Vorjahr im selben Bericht oder andere Währung als beim jüngsten Wert am Item → Prüfdatei (Emittenten zeichnen die Währung teils falsch aus) |
| Mitarbeiter | P1128 | nur, wenn der Bericht eine Zahl trägt (selten, z. B. ESRS `NumberOfEmployeesHeadCount`) → immer Prüfdatei |

Qualifikator `P585` = Geschäftsjahresende; Fundstelle `S854 <Bericht>` + `S813`. Gleicher Jahrgang mit gleichem
Wert (±0,5 %) → vorhanden; anderer Wert oder andere Währung im gleichen Jahrgang oder ein neuerer Jahrgang → nur
Bericht. Hat ein älterer Wert den Vorzugsrang, steht das im Bericht: QuickStatements setzt keine Ränge.

Zugehörigkeit und Plausibilität (die LEI im Bericht ist nicht immer die des Berichtenden):

| Prüfung | Beispiel | Folge |
|---|---|---|
| Name im Bericht passt weder zum Item noch zum GLEIF-Namen | EVN AG unter der LEI eines Einreichungsdienstleisters | nur Bericht |
| Name im Bericht passt zu GLEIF, nicht zum Item | Quadient am Item „Neopost“ | Prüfdatei |
| Name im Bericht ist der der direkten Mutter laut GLEIF | SPIE SA unter der LEI von SPIE Operations | nur Bericht |
| Gewinn / Ergebnis je Aktie ≥ 100-mal die Aktienzahl und > 10 Mrd. Aktien (ohne Aktienzahl: > 100 Mrd.) | Zest S.p.A.: Euro als Tausend Euro ausgezeichnet | Prüfdatei |
| Umsatz < 5 Mio. EUR und Gewinn / Ergebnis je Aktie < 100.000 Aktien | Ferro, Delko: Tausend als Einheiten | Prüfdatei |
| Umsatz < 5 Mio. EUR, Ergebnis je Aktie > 100 EUR | Brunello Cucinelli 2025: 188.000 EUR Umsatz | Prüfdatei |

Bericht `…_kennzahlen_<land>_bericht.csv`, Übersicht `…_kennzahlen_<land>.md`.

Für später vorgemerkt: dänische Jahresabschlüsse über Virk (`distribution.virk.dk/offentliggoerelser`, offen,
XBRL) – auch für nicht börsennotierte Firmen Umsatz und durchschnittliche Beschäftigtenzahl, Konzern- und
Einzelwerte getrennt.

## Baudenkmale und GLAM einer Gemeinde in Niedersachsen (`denkmale`)

```bash
python -m glamsync denkmale                          # Standard: Wolfenbüttel (Q4122), Teile denkmale + glam, mit OSM
python -m glamsync denkmale --gemeinde Q4122 --ohne-osm   # ohne Overpass-Abfrage
python -m glamsync denkmale --teile glam             # nur ISIL-Einrichtungen
python -m glamsync denkmale --keine-neuanlage        # ohne CREATE-Vorschläge
python -m glamsync denkmale --gemeinde Q2773 --ids-from oai   # Braunschweig: Startliste aus dem OAI-Abzug
```

Konzept und Lückenanalyse: [docs/konzept_wolfenbuettel.md](docs/konzept_wolfenbuettel.md).

**IDs:** alle Zeilen der Wikipedia-Listen „Liste der Baudenkmale in <Gemeinde>(-Ortsteil)“ und der
Ensembleseiten aus der Navigationsleiste der Gemeinde. Dazu kommen die Gruppen, auf die die Datensätze verweisen,
und IDs, die nur OSM kennt (`heritage:ref`/`ref:nld`). **Sachangaben:** DenkXweb-Datensätze des Denkmalatlas (ADABweb-ID →
UUID über die Weiterleitung, dann `metsresolver`). Gelesen werden nur die CC0-Metadaten, nie Beschreibung oder
Begründung (CC BY-SA). Koordinaten werden ohne Zusatzpaket von UTM 32N umgerechnet (`glamsync/geo.py`). Der erste
Lauf braucht rund 20 Minuten (1 Abruf/s), danach kommt alles aus dem Cache.

**Gemeinden ohne IDs in den Listen (Braunschweig, seit 21.12.2026):** Braunschweig hat 21 Teillisten
„Liste der Kulturdenkmale im Stadtbezirk …“ in der Vorlage `Denkmalliste1`, deren Feld `Nummer` (ADABweb-ID) fast
immer leer ist. `--ids-from auto` (Standard) nimmt dann zusätzlich den OAI-PMH-Vollabzug des Denkmalatlas:
~123.000 Kurzsätze (UUID, Kreis, Gemeinde, Ortsteil, Anschrift, Name, Bautyp) in
`data/denkmalatlas/oai_dc.json`, 30 Tage wiederverwendet (erster Abzug ~50 Minuten). Gefiltert wird nach Gemeinde,
bei kreisfreien Städten nach Kreis („Stadt Braunschweig (kreisfrei)“, dort ist `municipality` der Stadtteil),
endgültig nach `jointCommunity`. In den Kreisen heißen Stadtteile teils wie eigene Gemeinden (Hannover: Linden, Döhren,
List); `altgemeinden` holt je Gemeindename einen Datensatz und prüft dessen `jointCommunity`.

Listenzeilen ohne ID werden streng zugeordnet (`assign_rows`, unabhängig von der Zeilenreihenfolge): gleiche
Anschrift mit Hausnummer und passender Bautyp; ohne Hausnummer nur bei verwandtem Namen. Im Zweifel bleibt die Zeile
unzugeordnet, denn an ihr hängen Bild, Artikel und Commons-Kategorie. Die erste, lockere Fassung hatte in
Braunschweig sechs falsche Bilder geliefert.

**Zuordnung** (ein Item gehört höchstens zu einer ID):

| Status | Regel |
|---|---|
| vorhanden | P7900 steht schon in Wikidata |
| sicher | Liste nennt das Item (`Wikidata=`, Artikel), Ensembleseite ↔ Gruppe (Mehrheit der Zeilen), OSM `heritage:ref` + `wikidata`, oder Item in der Denkmalfläche und Name/Adresse passt |
| pruefen | ≤ 30 m und Name oder Adresse passt; OSM-Objekt in der Fläche mit gleicher Anschrift trägt `wikidata` (verhindert Dubletten wie Kanzleigebäude ↔ Neue Kanzlei); sichere Fälle mit Haken: Einrichtung statt Gebäude, Gruppe ↔ Item ohne Ensembleklasse, Artikel-Link mit anderem Namen > 50 m, Freifläche (Park, Mauer …) mit Gebäude-Item, ein Item für mehrere IDs |
| kein_item | sonst |

Kandidaten müssen eine Bauwerks-/Denkmalklasse haben. Einrichtungen (Organisation) bekommen kein P7900; ihr
Gebäude-Item braucht es. Ensembles passen nur zu Gruppen. Ortsnamen zählen beim Namensvergleich nicht. Die
Adresse passt auch bei kleinen Schreibunterschieden, wenn die Hausnummer gleich ist („Reichstraße 3“ ↔ „Reichsstraße 3“).

`doubt_reasons` stuft sichere Treffer auf „pruefen“ herab: Stolperstein, Stadt- oder Gedenktafel statt Bauwerk,
Hausnummer im Label ungleich Anschrift, Atlasname nennt nur einen Teil, Artikel-Link mit anderem Namen.

**Ergänzungen** an zugeordneten Items, nur wo die Eigenschaft fehlt:

- P7900.
- P1435 = Q126050321 (Baudenkmal in Niedersachsen) mit P2868 (Bautyp aus
  [config/denkmal_typen.yaml](config/denkmal_typen.yaml)), P1013 (Bedeutungen) und P1810 (Name im Atlas).
- P625, P361 (Gruppen-Item), P18 und P373 (aus der Liste, nur wenn auf Commons vorhanden).
- P6375 „Straße Nr., Gemeinde“ ohne PLZ, nur mit Hausnummer.
- P131: das Ortsteil-Item, sonst die Gemeinde. Ist P131 schon die Gemeinde, obwohl ein Ortsteil bekannt ist, steht
  das Korrekturpaar in `…_P131_<Q>_ortsteil_pruefen`.
- P571 nur bei einem einzelnen Jahr (fast alle Datierungen sind Spannen oder leer).

Jede Aussage trägt `S248 Q82981060 | S7900 | S813`.

**OSM-Kennung** (Node P11693, Way P10689, Relation P402; Nutzer 20.12.2026), nur für Items ohne jede OSM-Kennung:

- Quelle ist die Verknüpfung aus OSM selbst (`wikidata=Q…`, genau ein Objekt). Das gilt für alle Items der Gemeinde,
  auch Einrichtungen, Schulen und Straßen, wenn OSM-Objekt und Item-Punkt höchstens 300 m auseinanderliegen.
- Für Denkmale und Neuanlagen gilt das Objekt mit `heritage:ref`/`ref:nld` = ID. Sonst zählt das einzige Objekt
  mit gleicher Anschrift in der Denkmalfläche, das auch zu keinem anderen Denkmal passt.
- Aus OSM wird nichts weiter übernommen (ODbL).

**Neuanlage** (auskommentiert, `…_CREATE_<Q>_denkmale_partNN.txt`): nur Einzeldenkmale ohne Item mit Bild auf
Commons oder Artikel (Nutzerentscheidung 20.12.2026). Kirchen und öffentliche Bauten stehen zuerst. Wohnhäuser
und Gastronomie (in [config/denkmal_typen.yaml](config/denkmal_typen.yaml) `zurueckstellen: true`) stehen in
`…_CREATE_<Q>_denkmale_zurueckgestellt`, außer sie haben einen Wikipedia-Artikel.

- Label (Konvention 20.12.2026): Die Beschreibung lautet „<Bautyp> in <Ortsteil, Gemeinde>, Deutschland“.
  Reihenfolge:
  1. Eigenname des Objekts („St. Petrus und Paulus“); besteht er aus einem Wort, kommt die Anschrift dazu
     („Feierabendhaus Leibnizstraße 6“, „Beamtenwohnhaus Ziegenmarkt 11“), der Name allein wird Alias;
  2. Commons-Kategorie der Listenzeile, wenn sie nur zu diesem Vorschlag gehört oder den Bautyp nennt und keine
     bloße Anschrift ist („Hauptfriedhof Wolfenbüttel“);
  3. meint der Atlasname die ganze Anlage: „<Bautyp> <Anlagenname>“ („Torhaus Friedhof Wolfenbüttel“,
     „Herrenhaus Gut Groß Stöckheim“, „Erweiterungsbau Realschule“);
  4. „<Bautyp> <Ort>“ („Kirche Leinde“, „Rathaus Wolfenbüttel“), aber nur wenn spezifisch: kein weiteres
     Einzeldenkmal desselben Bautyps im Ort (gezählt über alle Atlas-Datensätze, nicht nur die Vorschläge) und
     kein Item der Gemeinde mit diesem Label;
  5. sonst „<Bautyp> <Anschrift>“ („Torhaus Am Herzogtore 5“, „Wohnhaus Kornmarkt 5“).
- Kein Eigenname sind: der Bautyp selbst, abgekürzte Namen („ehem. Kommisse d. Heinrichst.“, wird Alias),
  Anschriften („Krumme Straße 20“) und Teilbezeichnungen („linker Bauteil“). Anführungszeichen und spitze
  Klammern fallen weg, „Dom.“ → „Domäne“.
- Eindeutig muss Label + Beschreibung sein; bleibt ein Doppel, kommt die Anschrift dazu („Hofbeamtenhaus
  Harzstraße 27“), sonst der Atlasname oder die ADABweb-ID in Klammern.
- Hat ein Item der Gemeinde schon denselben Namen (oft ohne Koordinate, daher räumlich nicht gefunden), geht der
  Vorschlag nach `…_CREATE_<Q>_denkmale_dublette_pruefen`.
- P373 nur, wenn die Kategorie nicht die ganze Anlage meint (siehe Label).
- Abschnittslinks der Liste („Salzdahlum#Kloster …“) zählen nicht als Artikel.

**GLAM-Teil** (`glamsync/glam_gemeinde.py`): ISIL-Verzeichnis der Gemeinde ↔ Wikidata.

- ISIL fehlt, aber ein Item der Gemeinde hat (fast) denselben Namen → P791 zur Prüfung, dazu Lde, falls das Item
  kein de-/mul-Label hat. Ausnahme: Museums-ISIL (DE-MUS-…) an einem Item, das bisher nur eine Bibliotheks- oder
  Archiv-ISIL hat → zweite P791 direkt (`…_P791_<Q>_glam_neu`, Fall HAB).
- ISIL ohne Item → CREATE-Vorschlag.
- ISIL-Standort in einer anderen Gemeinde als P131 → Prüfdatei mit Löschzeile.
- Einrichtung liegt in der Fläche eines Baudenkmals mit Item → P276 zur Prüfung.

### Ergebnis Wolfenbüttel (Lauf 20.12.2026, nichts eingespielt)

1.315 Listenzeilen auf 21 Seiten. Im Denkmalatlas 1.390 Datensätze, davon 104 Gruppen; 3 IDs aus den Listen gibt
es dort nicht (3386317, 33865960, 33894572). Vorhanden 7, sicher 22, pruefen 16, kein Item 1.344, andere Gemeinde 1
(Elm-Asse).

- Sicher: 22 × P7900, 15 × P1435, 9 × P361, 6 × P6375, 1 × P18, 1 × P571; OSM-Kennungen 10 × P11693,
  22 × P10689, 3 × P402.
- Die Prüfdatei enthält vor allem Einrichtungen mit dem Gebäude im selben Item: HAB, Lessinghaus,
  Samson-Schule, JVA. Als Einrichtung gilt nur ein Item mit einer Klasse, die Organisation und nicht zugleich
  Bauwerk ist (das Zeughaus ist deshalb sicher).
- 11 Ortsteil-Korrekturen (Kirchen in Adersheim, Ahlum, Halchter …).
- Neuanlagen: 30 Vorschläge (Kirchen, Denkmäler, Torhäuser, öffentliche Bauten; 3 davon mit OSM-Kennung),
  dazu 508 zurückgestellt (Wohnhäuser; 173 davon mit OSM-Kennung) und 2 Dublettenverdachte (Martinskapelle
  Q105281286, Empfangsgebäude ↔ Bahnhof Q19274524).
- 4 Zuordnungen nur über OSM-Anschrift zur Prüfung: Filmpalast, Bankhaus Seeliger, Neue Kanzlei,
  Ostfalia-Bibliothek.
- GLAM: 11 ISIL verknüpft.
  - HAB-Museums-ISIL DE-MUS-162514 als zweite P791 an Q663820.
  - Gärtnermuseum (Q138673960) → P791 + Lde; NLA-Dienstbibliothek zur Prüfung.
  - Bürger Museum und Stadtbücherei → CREATE.
  - Heimathaus Schladen (Q76636534) → P131 Wolfenbüttel falsch.
- Stadt- und Kreisarchiv (Q134613969, Q134613965) sind Deposita im Landesarchiv, keine Einrichtungen: kein P131
  vorgeschlagen.
- Q32762414 ist ein zweites Item „Wolfenbüttel“ (Ort) neben Q4122 – Dublettenverdacht, nicht bearbeitet.

### Ergebnis Braunschweig (Lauf 21.12.2026, eingespielt und korrigiert)

584 Listenzeilen auf 21 Seiten, nur 29 mit ID; 227 der 555 übrigen zugeordnet (nach der Verschärfung). Im Denkmalatlas
1.732 Datensätze (1.625 aus dem OAI-Abzug). Zahlen unten: erster Lauf, vor der Korrektur.

- Korrektur: 5 falsche P7900 mit den daran hängenden Angaben und 6 falsche Bilder über eine Löschdatei
  entfernt (19 Zeilen, geprüft).
- Neu für vorhandene Items: 39 × P7900, 37 × P1435, 109 × P571, 250 × P6375, 10 × P361, 7 × P625, 2 × P18;
  OSM-Kennungen 439 × P10689, 39 × P11693, 25 × P402 (meist über das wikidata-Tag in OSM).
- Neuanlagen: 23 Vorschläge, dazu 44 zurückgestellt (Wohnformen). „Torhaus Humboldtstraße 2“ liegt 19 m neben
  „Torhäuser Fallersleber Tor“ (Q118206181) und fehlt deshalb in der einspielbaren Fassung (22).
- 34 Bautypen neu in `config/denkmal_typen.yaml` (Mehrfamilienhaus, Doppelhaus, Reihenhaus, Häusergruppe,
  Villenanwesen zurückgestellt); ~120 seltene Typen ohne Klasse (ohne P2868, bei Neuanlage ohne P31).
- Label-Regeln ergänzt: Kürzel aus Großbuchstaben („WL Mühlengraben“) gelten als Abkürzung, ein führendes
  „ehemalige(s)“ entfällt im Label (bleibt Alias), „Bautyp Stadt“ nur, wenn auch in den Ortsteilen kein weiteres
  Denkmal dieses Typs steht.

### Ergebnis Hannover (Lauf 21.12.2026, nichts eingespielt)

6.381 Datensätze, 2.712 Listenzeilen (1.888 mit ID, 360 weitere zugeordnet). Vorhanden 3.523, sicher 42,
pruefen 102, kein Item 2.711, andere Gemeinde 3. Die Dateien sind von Hand nachgeprüft:

- Acht „sichere“ Zuordnungen und sechs Items mit falschem Ort oder falscher Hausnummer entfernt.
- `P7900_Q1715_vorhandene_frei`: 11 Denkmale, für die der Lauf eine Neuanlage vorschlug, die aber unter anderem Namen
  schon ein Item haben. **Das Kommando erkennt solche Dubletten (anderer Name, wenige Meter entfernt) nicht selbst.**
- `CREATE_Q1715_denkmale_frei`: 18 der 140 Vorschläge. Der Rest sind meist Nebengebäude, Mauern, Fälle ohne P31 und
  rund 40 Gräber des Stadtfriedhofs Stöcken, deren Labels nur aus Anschrift und Abteilung bestehen.
- GLAM: 22 ISIL ohne Item (nur Vorschläge). DE-89-15 und DE-89-16 haben wohl schon Items ohne ISIL
  (Q101426633, Q101426632).

### Schleswig-Holstein und Saarland (seit 22.12.2026)

```bash
python -m glamsync denkmale --gemeinde Q1707   # Kiel
python -m glamsync denkmale --gemeinde Q1724   # Saarbrücken
```

Das Bundesland ergibt sich aus der P131-Kette der Gemeinde. Ohne Denkmalatlas kommen die Denkmale aus den
Wikipedia-Listen (`wplisten.fetch_land`, Vorlagen „Denkmalliste Schleswig-Holstein Tabellenzeile“ und „Denkmalliste
Saarland Tabellenzeile“, mit Teillisten aus Navigationsleiste bzw. Übersichtsseite). Übernommen werden nur
Sachangaben: Nummer, Bezeichnung, Anschrift, Koordinate, Jahr (Schleswig-Holstein: zweites Feld der Beschreibung,
Saarland: `Datierung`), Begründung (→ P1013), Bild, Commons-Kategorie, Artikel – kein Beschreibungstext.

| | Schleswig-Holstein | Saarland |
|---|---|---|
| ID | P6102 (Objektnummer, alle Zeilen) | keine Eigenschaft; Zeilen ohne Nummer bekommen einen Schlüssel `wp-…` nur für den Bericht |
| P1435 | Q85192696 Kulturdenkmal in Schleswig-Holstein | Q85192690 Kulturdenkmal des Saarlandes |
| Referenz | S248 Q58361547 + S6102; P625 aus der Wikipedia-Liste (S143 + S4656) | S143 dewiki + S4656 Liste |
| Gruppen | Abschnitte „Sachgesamtheiten“, „Mehrheit von baulichen Anlagen“; Teile über „Denkmaltyp: …, Sachgesamtheit: Name“ | Name „Ensemble …“ |
| Ortsteil | Teilliste „Kiel-Altstadt“ | Abschnitt der Übersichtsseite bzw. Teilliste |

Die Listen haben nur einen Punkt, keine Fläche. „Sicher“ räumlich daher nur, wenn eigener Name und Anschrift
passen und das Item höchstens 30 m entfernt ist (`name_adresse`). Der Bautyp kommt aus dem Kopf der Bezeichnung
(`head_phrase`: „ehem. Pastorat der Petrus-Kirche“ → „Pastorat“, nicht Kirche); als Wortende zählen nur
`SUFFIX_TYPES` („Lutherkirche“, nicht „Kontorhaus“ → Torhaus). Stolpersteine sind keine Kandidaten. Anschriften mit
Klammer oder Hinweistext entfallen, „35 - 37“ wird „35–37“. Items mit mehreren Denkmal-IDs bekommen keine Anschrift.

### Ergebnis Kiel und Saarbrücken (Lauf 22.12.2026, nichts eingespielt)

- **Kiel:** 950 Denkmale aus 30 Listen. Vorhanden 133 (P6102 schon gesetzt), sicher 4, pruefen 31. Einspielbar
  sind `P6102_Q1707_frei` (13 IDs: die 4 sicheren und 9 von Hand bestätigte, mit Ergänzungen),
  `CREATE_Q1707_denkmale_frei` (9 von 375 Vorschlägen) und die `…_neu`-Dateien (vor allem P1435 an Items mit P6102).
  Viele Kieler Bezeichnungen haben keinen Bautyp in `config/denkmal_typen.yaml` (Mietwohnungshaus, Schulen nach
  Namen …), daher oft kein P31.
- **Saarbrücken:** 1.326 Denkmale aus 7 Listen, 493 ohne Nummer. Sicher 58, pruefen 154 (`P1435_Q1724_pruefen`).
  Die meisten zugeordneten Items haben schon P1435 (meist Q811165 Baudenkmal), daher wenig Neues:
  P6375, OSM-Kennungen. `CREATE_Q1724_denkmale_frei`: 14 von 343 Vorschlägen.
- Dubletten unter anderem Namen sind von Hand gesucht (Nähe ≤ 40 m, ähnliche Namen, Volltextsuche), nicht im Code.
  Aussortiert u. a.: Neuapostolische Kirche Werftstraße (vermutlich Q137808315), Ulanen-Denkmal Am Staden
  (vermutlich Q99398813), Friedhof Am Bruchhübel (Waldfriedhof Burbach Q81285773), Evangelische Kirche Güdingen
  (Q18411609).

### Weitere niedersächsische Städte (Lauf 22.12.2026, nichts eingespielt)

Salzgitter (Q3200), Hildesheim (Q3185), Celle (Q3933) und Lüneburg (Q3920), je `python -m glamsync denkmale --gemeinde Q…`.
Hannover, Kiel und Saarbrücken sind seit dem 22.12. eingespielt (geprüft); in Hannover fehlen noch
`CREATE_Q1715_denkmale_frei` (18) und `P18_Q1715_neu` (267).

| Stadt | sicher (P7900) | einspielbare Ergänzungen | Neuanlagen frei | Vorschläge gesamt |
|---|---:|---:|---:|---:|
| Salzgitter | 25 | 167 Zeilen | 5 | 35 |
| Hildesheim | 24 | 160 Zeilen | 7 | 180 |
| Celle | 48 | 258 Zeilen + Garnisonkirche (`P7900_Q3933_frei`) | 6 | 162 |
| Lüneburg | 19 von 25 | 211 Zeilen | 12 | 292 |

Von Hand geprüft: alle sicheren Zuordnungen (Lüneburg: 6 auskommentiert – Straßen-Items, Forst, Zeitung, Bahnhof),
die kleinen `neu`-Dateien (P571, P18, P625) und die `frei`-Neuanlagen (Umkreis 75 m, Volltextsuche, Commons-Kategorie).
Ausgeschlossen als Dublette: Herrenhaus Gut Thiede (Q126197948), Priesterseminar Hildesheim (Q1353911),
Kreissparkasse Celle (Q142285156), Garnisonkirche Celle (Q106693480 – stattdessen Ergänzungen).

Code-Änderungen dabei: Items mit mehreren Denkmalen dieses Laufs bekommen kein P571/P18/P625/P6375
(Celle Q142387872 bekam zwei Baujahre, Lüneburg Q123141757 vier Bilder); Neuanlage-Vorschläge, deren Commons-Kategorie
schon an einem Item hängt, gehen nach `denkmale_dublette_pruefen` (`create_dupe`); „3 -5“ → „3–5“.
Seit dem Einspielen: Neuanlagen der vier Städte angelegt; drei Salzgitter-Neuanlagen scheiterten, weil ihr
`Sdewiki` eine Weiterleitung auf einen Abschnitt war (Nachtrag ohne Sitelink eingespielt). Solche Weiterleitungen
gelten jetzt als „kein Artikel“ (`wplisten.section_redirects`).

### Fünf weitere Städte (Lauf 22.12.2026 abends, nichts eingespielt)

Göttingen (Q3033), Oldenburg (Q2936), Osnabrück (Q2916), Wolfsburg (Q3014), Goslar (Q3896); Ausgabe ebenfalls in
`out/2026-12-22` (`GLAMSYNC_DATE=2026-12-22` legt das Datum der Ausgabe fest).

| Stadt | sicher (P7900) | Neuanlagen frei | Ergänzungen an vorhandenen Items | Vorschläge gesamt |
|---|---:|---:|---|---:|
| Göttingen | 175 von 178 | 9 | – | 110 |
| Oldenburg | 13 von 14 | 4 | Dragoner-Denkmal Q19962183 | 11 |
| Osnabrück | 40 von 43 | 18 | – | 92 |
| Wolfsburg | 9 | 8 | Kapelle Almke Q114562638 | 43 |
| Goslar | 14 von 17 | 17 | Kapelle am Alten Friedhof Q140392792 | 800 |

Auskommentiert: Bahnhöfe als Betriebsstelle (Osnabrück Hbf, Oldenburg Hbf, Goslar, Vienenburg), Pfalz Grona
(Denkmal ist nur der Gedenkstein), Gedenktafel statt Institutsgebäude, Friedenskirche statt Turm auf dem Hagenberg,
Sammelartikel „Jüdische Friedhöfe in Osnabrück“, Lagerhalle und Mönchehaus Museum (Einrichtung statt Gebäude);
P571 für Heger Friedhof und Löwenpudel; ein Foto, das vor allem den Dom zeigt. Nicht neu angelegt: Klosterkirchenruine
Riechenberg (Teil von Q1775854), Maria Königin des Friedens Sutthausen (nur Orgelfotos).

Code-Änderungen dabei: „Oldenburg (Oldb), Stadt“ wird als „Oldenburg“ erkannt (vorher alle 436 Denkmale
`andere_gemeinde`); scheitert die ISIL-Abfrage des GLAM-Teils, bleibt der Denkmal-Teil erhalten
(nachholen mit `--teile glam`, am 22.12. abends noch HTTP 503).

### Hamburg und drei kleinere Städte (Lauf 22./23.12.2026, nichts eingespielt)

**Hamburg (Q1055)** ist das dritte Landesprofil ohne Denkmalatlas: 108 Wikipedia-Stadtteillisten
(Vorlage „Denkmalliste Hamburg Tabellenzeile“) mit Nummer = P1822 (Denkmalliste Hamburg Objekt-ID), P1435 =
Kulturdenkmal in Hamburg (Q28661501), Quelle die Wikipedia-Liste. 18 656 Denkmale (1362 Ensembles); in Wikidata
trugen erst 545 Items eine P1822. Ergebnis: 158 sichere Zuordnungen (8 auskommentiert: Person Gustav Falke,
Begriffsartikel Brack/Bismarckdenkmal/Fernmeldeamt, Begriffsklärung, Literaturhaus, zwei Bahnhöfe),
`P1822_Q1055_frei` (12 vorhandene Items ohne Nummer, darunter eine Serie Hamburger Kirchen-Items ohne Koordinate
Q1085667xx) und `CREATE_Q1055_denkmale_frei` (7). Die übrigen 1971 Neuanlage-Vorschläge sind ungeprüft und
dublettenträchtig: viele Hamburger Objekte haben Items ohne P1822 oder ohne Koordinate, Kirchen stehen in der
Liste oft unter mehreren Nummern (Kirche, Turm, Ensemble).

**Herzberg am Harz (Q503181), Osterode am Harz (Q327727), Bassum (Q501865):** `CREATE_…_frei` 4/9/2; bei Bassum
entfiel die OSM-Stufe (Overpass 502).

Code-Änderungen dabei: Landesprofil `hh` (Hamburger Typen in `config/denkmal_typen.yaml`, Zusätze in Klammern
und nach Komma entfallen; „Artikel“ zählt nur, wenn der Kopf der Bezeichnung zum Titel passt – die Kandelaber
verweisen auf „Adolphsbrücke“); Ortsteile „Hamburg-Altstadt“ ↔ Liste „Altstadt“; interne Schlüssel „wp-…“ werden
nie als ID geschrieben; `_sh_info` liest bei leerem Wert nicht in die nächste Zeile; `sitelinks()` folgt
einfachen Weiterleitungen (Wikidata tut es trotz `redirects=yes` nicht) und behandelt Rotlinks sowie
Weiterleitungen ohne Item als „kein Artikel“ (sonst scheitert die Neuanlage am Sdewiki).

### Delmenhorst, Wilhelmshaven, Hameln, Emden, Stade (Lauf 23.12.2026, nichts eingespielt)

Ausgabe in `out/2026-12-23` (`--teile denkmale`, ISIL weiter 503). `CREATE_…_frei`: Delmenhorst (Q3907) 3,
Wilhelmshaven (Q3857) 8, Hameln (Q4062) 8, Emden (Q4174) 9, Stade (Q6949) 12. Drei Vorschläge gab es schon als
Item ohne Koordinate (St.-Martini-Kirche Hilligsfeld, St.-Annen-Kapelle Wangelist, Kriegerdenkmal
Güldenstern-Bastion): ID, Schutzstatus und Koordinate in `P7900_Q4062_frei` / `P7900_Q6949_frei`. Aus den
sicheren Treffern auskommentiert: Bahnhof Hameln (Stations-Item) und Kunsthalle Wilhelmshaven (Einrichtung);
Burg Kniphausen bekommt die Gruppe 35135218 statt des Marstalls. Bei Emden entfiel die OSM-Stufe (Overpass 502).

Code-Änderung dabei: Datensätze mit Rechtsstatus „Ehemaliges Denkmal“ (`Monument.is_former`) werden vor dem
Abgleich verworfen – in Stade hing sonst eine ehemalige Häuserzeile mit P1435 an einem Einzelhaus-Item.

### Übrige Städte Niedersachsens ab 20.000 Einwohnern (Lauf 23./24.12.2026, nichts eingespielt)

55 Städte (`--teile denkmale`, `GLAMSYNC_DATE=2026-12-23`), Ausgabe in `out/2026-12-23`: `CREATE_<Q>_denkmale_frei`
(257 Items in 43 Städten, nur eigenständige benennbare Objekte – Kirchen, Kapellen, Friedhöfe, Denkmäler, Mühlen,
Herrenhäuser, Rathäuser, Türme –, jeweils mit Dublettenprüfung: 75 m, Volltext, Items ohne Koordinate) und die
Sammeldatei `statements_sicher_niedersachsen_rest` (2972 Aussagen, live gegen Wikidata abgeglichen). Aus den
sicheren Treffern auskommentiert: Bahnhöfe, Einrichtungen (Justizvollzugsanstalten, Jugendherberge, Klöster als
Gemeinschaft), Typ- und Namenskonflikte. Nicht durchgesehen: die `*_pruefen`-Dateien und die zurückgestellten
Wohn- und Wirtschaftsbauten.

Code-Änderungen dabei: `place_key` vergleicht Gemeindenamen tolerant („Nienburg (Weser)“ = „Nienburg/Weser“,
„Buchholz i.d.N.“, „Neustadt am Rübenberge,St.“) – vorher galt dort alles als „andere_gemeinde“; die
Wikipedia-Listen heißen nach dem Artikeltitel („Lingen (Ems)“, „Leer (Ostfriesland)“), `wplisten.article_title`
liest ihn aus Wikidata.

## mul-Labels für Unternehmen (`labels --source firmen`, EU)

```bash
python -m glamsync labels --source firmen --country Q191            # ein Land
python -m glamsync labels --source firmen --country Q36,Q34,Q33     # Liste
```

Firmennamen sind Eigennamen; ohne de- und mul-Label erscheint ein Item in der deutschen Ansicht nur englisch oder
als QID. Grundmenge je Staat (P17): alle Items mit LEI (P1278) ohne mul- und ohne de-Label. Vorgeschlagen wird
wie bei den GLAM-Labels nur das vorhandene Label in einer Landessprache – nie ein eigener Name und nicht der
GLEIF-Name. Mehrere Landesnamen, nichtlateinische Schrift oder fehlerhafte Labels → nur Bericht.

| Prüfung | Beispiel | Folge |
|---|---|---|
| Label teilt kein Wort (ohne Rechtsform) mit dem heutigen GLEIF-Namen, aber mit einem früheren | Neopost / Quadient | Prüfdatei |
| Label teilt mit keinem GLEIF-Namen ein Wort | Abkürzung, Marke, falsche LEI | Prüfdatei |
| nur Großbuchstaben (außer kurzen Abkürzungen) oder kleiner Anfang | „OSAÜHING VATSON & VATSON“, „osaühing Marelarn“ | Prüfdatei |
| Sitz laut GLEIF in einem anderen Staat als P17 | Helaba-Item mit P17 Frankreich | Prüfdatei |
| Name mit höchstens 4 Buchstaben (nur Buchstaben gezählt) | „GCC“, „KPMG“, „E 43 AJ“ | nicht vorgeschlagen, nur Bericht |
| beschreibende Bezeichnung aus Art + Ort (Pfarrei, Genossenschaft, Eigentümergemeinschaft, Gewerkschaft, Krankenhaus …) | „Římskokatolická farnost Vratěnín“, „Zemědělské družstvo Bašnice“, „Asunto Oy Joukola“ | nicht vorgeschlagen, nur Bericht |
| Klammer im Namen | | Prüfdatei |

In DE und AT sind die Firmennamen deutsch; Items ohne Landeslabel bekommen dort ein deutsches Label (Lde) aus
einem vorhandenen Label (meist en), wenn alle seine Wörter ohne Rechtsform im heutigen GLEIF-Namen stehen
(„Stadtwerke Ahlen“ ↔ „Stadtwerke Ahlen GmbH“) – dann ist es der Name und keine Übersetzung. Früherer Name laut
GLEIF, Schreibweise, Klammern → Prüfdatei; kein passendes Label („Siemens Mexico“ ↔ „Siemens Aktiengesellschaft“)
→ nur Bericht `…_bezeichnungen_firmen_de_<land>.csv`.

Ausgabe `…_{Lmul,Lde}_firmen_<land>_{neu,pruefen}_partNN.txt`, Bericht `…_bezeichnungen_firmen_<land>.csv`.

## Erkundung der Quellen

```bash
python -m explore.explore_ddb          # DDB: wo stehen ISIL und GND?
python -m explore.explore_europeana    # Europeana: Umfang, sameAs-Abdeckung, ISIL?
python -m explore.explore_gnd          # GND-Dump Körperschaften: Felder, Typen, Wikidata-Lage
python -m explore.explore_gnd_personen # GND-Dump Personen: Felder, Datumsformen, Berufe (scientists)
python -m explore.explore_gnd_forschung --gnd-liste <datei>  # Körperschaftstyp Forschung (scientists, Schritt 5)
python -m explore.explore_europeana_agents  # Europeana-Agents: Felder, Objektzahl, Schnitt mit der Kohorte
```

### GND-Dump Körperschaften (Stand 21.11.2026)

**Bezug.** Die DNB stellt Gesamtabzüge unter <https://data.dnb.de/opendata/> bereit (CC0). Benötigt
werden drei Dateien, die nicht ins Repository gehören (`data/` ist über `.gitignore` ausgeschlossen):

```bash
mkdir -p data/gnd && cd data/gnd
D=https://data.dnb.de/opendata
curl -O $D/authorities-gnd-koerperschaft_lds_20261013.jsonld.gz   # 211 MB, 1.583.228 Datensätze
curl -O $D/authorities-gnd-sachbegriff_lds_20261013.jsonld.gz     #  25 MB, für den Körperschaftstyp
curl -O $D/authorities-gnd-geografikum_lds_20261013.jsonld.gz     #  44 MB, für Ortsnamen
```

`GND_DUMP_PATH` (in `.env`) zeigt auf den Körperschafts-Dump. Die beiden anderen Dumps sucht das
Tool im selben Ordner. Die Dateien ohne Datum (`…_lds.jsonld.gz`) sind stabile Links auf den
jeweils aktuellen Stand. Der Abzug erscheint etwa zweimonatlich, der hier verwendete hat den
Stand 13.10.2026.

**Format.** Expandiertes JSON-LD als **ein einziges, eingerücktes JSON-Array** (`[ [ {…}, {…} ] ]`),
nicht zeilenweise. Es besteht aus flachen Knoten, die nach `@id` sortiert sind:

| Knoten | Anzahl | Inhalt |
|---|---:|---|
| `https://d-nb.info/gnd/<id>` | 1.583.228 | der Datensatz |
| `https://d-nb.info/gnd/<id>/about` | 1.583.228 | Verwaltungsdaten (Erfasser als ZDB-ISIL-URI, Datum, Lizenz) |
| `_:node…` (leere Knoten) | 26.996 | Beziehungen (Gründer, beteiligte Person …), stehen gesammelt am Dateianfang |

Das Skript liest die Knoten einzeln mit `json.JSONDecoder.raw_decode` aus einem Puffer, nur mit der
Standardbibliothek. Ein Durchlauf dauert rund 2,5 Minuten. Der Dump enthält keine defekten Knoten,
der Parser würde sie aber überspringen und zählen.

**Felder** (Prädikate im Namensraum `gndo:` = `https://d-nb.info/standards/elementset/gnd#`):

| Feld | Quelle im Dump | alle 1.583.228 | DE Museum (4.560) | DE Bibliothek (3.356) | DE Archiv (1.882) |
|---|---|---:|---:|---:|---:|
| GND-ID | `gndo:gndIdentifier` (= Ende von `@id`, immer gültig) | 100 % | 100 % | 100 % | 100 % |
| Name | `gndo:preferredNameForTheCorporateBody` | 100 % | 100 % | 100 % | 100 % |
| Ort | `gndo:placeOfBusiness`: **nur GND-URI eines Geografikums**, Name aus dem Geografikum-Dump | 61,7 % | 99,7 % | 98,4 % | 97,9 % |
| Land | `gndo:geographicAreaCode` (`XA-DE`, `XA-DE-BY`, `XA-AT`, `XA-CH`, `XA-DDDE` = DDR, `XA-DXDE` = Deutsches Reich …) | 93,3 % | 100 % | 100 % | 100 % |
| Körperschaftstyp | `gndo:broaderTermInstantial` → Sachbegriff (siehe unten) | 20,0 % | 100 %¹ | 100 %¹ | 100 %¹ |
| Sachgruppe | `gndo:gndSubjectCategory` (z. B. `6.7`, `6.8`) | 30,3 % | 90,5 % | 66,4 % | 88,8 % |
| **ISIL** | **kommt nicht vor** | 0 | 0 | 0 | 0 |
| Wikidata | `owl:sameAs` `http://www.wikidata.org/entity/Q…` (nie mehr als eine) | 4,5 % | 29,8 % | 9,4 % | 45,4 % |
| VIAF | `owl:sameAs` `http://viaf.org/viaf/…` | 96,1 % | 96,6 % | 95,7 % | 96,0 % |
| ISNI | `owl:sameAs` `https://isni.org/isni/…` (ohne Leerzeichen) | 16,0 % | 24,0 % | 10,3 % | 21,7 % |
| aufgelöst | `gndo:dateOfTermination` | 7,8 % | 12,2 % | 22,0 % | 8,6 % |
| Homepage | `gndo:homepage` | 16,5 % | 38,9 % | 16,8 % | 27,6 % |
| übergeordnete Körperschaft | `gndo:hierarchicalSuperiorOfTheCorporateBody` | 27,4 % | 22,0 % | 39,7 % | 28,7 % |
| alte GND-URIs | `dnb:deprecatedUri` (zusammengeführte Sätze) | 10,5 % | 44,2 % | 24,7 % | 35,0 % |

¹ Die Teilmengen sind über diesen Oberbegriff definiert.

Fehlende bzw. nicht direkt vorhandene Felder:

- **ISIL:** Weder ein Prädikat noch ein Wert. Die ZDB-Organisations-URIs (`…/organisations/DE-1`)
  stehen nur im `/about`-Knoten und bezeichnen die **erfassende** Einrichtung. ISIL-förmige
  Literale (1.150) sind Namensteile wie `DG-Bank`. Auch lobid-gnd hat kein ISIL-Feld. Ob der
  MARC-Datensatz eine ISIL enthält, ließ sich nicht prüfen: Die DNB bietet keine MARC-Dumps mehr
  an, und die SRU-Schnittstelle antwortet mit HTTP 403.
- **Ortsname:** Der Dump enthält nur die GND-URI des Ortes. Alle Orte der Teilmengen lassen sich
  über den Geografikum-Dump auflösen (100 %).
- **Körperschaftstyp:** `@type` unterscheidet nur grob (`CorporateBody` 81 %, `OrganOfCorporateBody`,
  `Company`, `MusicalCorporateBody` …), Museum, Bibliothek und Archiv kommen darin nicht vor.

**Körperschaftstyp Museum/Bibliothek/Archiv.** Er ergibt sich über den Oberbegriff
(`broaderTermInstantial`), der auf einen Sachbegriff zeigt. Dessen Hierarchie
(`broaderTermGeneral`/`broaderTermGeneric`) führt zu einer der drei Wurzeln, die per exaktem Namen
im Sachbegriff-Dump gefunden werden: **Museum 4040795-0** (83 Sachbegriffe mit Unterbegriffen),
**Bibliothek 4006439-6** (84) und **Archiv 4002859-8** (50). Kein Sachbegriff liegt unter
mehreren Wurzeln. 180 Körperschaften haben Oberbegriffe aus mehreren Wurzeln, z. B.
„Stadtbibliothek Bielefeld“ (Bibliothek + Archiv).

| | DE | AT | CH | alle Länder |
|---|---:|---:|---:|---:|
| Museum | 4.560 | 738 | 603 | 13.156 |
| Bibliothek | 3.356 | 272 | 220 | 7.758 |
| Archiv | 1.882 | 223 | 145 | 3.926 |
| davon mit Wikidata-Link (AT/CH) | | 218 | 228 | |

Häufigste Oberbegriffe in DE: Museum (Museum 924, Heimatmuseum 857, Kunstmuseum 787, Technisches
Museum 291), Bibliothek (Leihbücherei 780, Öffentliche Bibliothek 633, Spezialbibliothek 241,
Klosterbibliothek 214), Archiv (Stadtarchiv 817, Archiv 256, Staatsarchiv 158, Kreisarchiv 104).

Gegenprobe DE: Die Sachgruppen 6.7 „Bibliothek. Information und Dokumentation“ und 6.8
„Archiv. Museum“ umfassen 9.758 Körperschaften, davon 7.515 auch über die Hierarchie. Der Rest
sind überwiegend Fördervereine, Verbände, Gedenkstätten und „Sammlung“ (146), außerdem 1.165 ohne
Oberbegriff. Über den Namen (museum|bibliothek|bücherei|archiv) kommen 17.468 Treffer zusammen,
davon nur 7.406 auch über die Hierarchie. Die übrigen sind vor allem Untereinheiten und Vereine,
etwa „Kreisverein für das Museum in Rendsburg“. Es gibt aber auch echte Einrichtungen ohne
Oberbegriff, z. B. „Universitätsarchiv (Tübingen)“. Der Typfilter über die Hierarchie ist daher
streng, verliert aber einen Teil der Einrichtungen.

**Wikidata-Lage (SPARQL, 21.11.2026).**

- **Fundstelle für P227:** `wd:P227 wdt:P9073` (anwendbarer „angegeben in“-Wert) =
  **Q36578 „Gemeinsame Normdatei“**. P1629 verweist dagegen auf Q54506313 „GND-Kennung“, also nicht
  auf die Datenbank. An P227 von Museen/Bibliotheken/Archiven in DE ist Q36578 die
  zweithäufigste S248-Angabe (82). Am häufigsten ist VIAF (336).
- **Alle 2.506 DE-Einrichtungen mit Wikidata-Link** (2.471 verschiedene QIDs, d. h. 35 QIDs
  tragen mehrere GND-Sätze) wurden geprüft:

  | Lage in Wikidata | Anzahl |
  |---|---:|
  | P227 identisch | 2.468 |
  | P227 fehlt | 2 (beide GND hängen schon an einem anderen Item → `mehrdeutig`) |
  | P227 anderer Wert | 1 (Q19963734 → `konflikt`) |

  **Die Wikidata-Links der GND sind Rückverweise auf vorhandene P227-Aussagen.** Fall 1 („GND
  nennt QID, P227 fehlt“) liefert deshalb für Deutschland keinen einzigen sicheren Vorschlag.
  Bei den Europeana-Personen war das ebenso.

**Mix'n'match-Import** (<https://meta.wikimedia.org/wiki/Mix%27n%27match/Import>, Stand 17.03.2026):
CSV oder TSV mit **genau einer Kopfzeile**. Die Spaltennamen werden ohne Beachtung der
Groß-/Kleinschreibung erkannt, eine Reihenfolge ist nicht vorgeschrieben.

| Spalte | Bedeutung |
|---|---|
| `id` | Pflicht: ID im Katalog (hier GND-ID) |
| `name` | Pflicht |
| `desc` / `description` | höchstens 255 Zeichen |
| `url` | optional, sonst aus dem Formatter (P1630) der Property + `id` |
| `type` | `Q…`, überschreibt den Standardtyp des Katalogs je Zeile (z. B. Q33506 Museum) |
| `born`, `died` | `YYYY`, `YYYY-MM` oder `YYYY-MM-DD` |
| `autoq` / `q` | `Q…` als automatische bzw. manuelle Zuordnung |
| `P…` | Property-Wert (Text oder Item; `P625` als `lat/lon`) |

Andere Spalten werden ignoriert. Aliasse sind nicht vorgesehen. „Test“ verarbeitet bis zu
1.000 Zeilen, ohne etwas zu ändern.

#### Zeitraum, Umlenkungen und Löschungen (erkundet 22.11.2026)

**Stand der Dateien.** Körperschafts-Dump 13.10.2026 (Dateiname; die jüngsten
`dcterms:modified` im Dump stammen aus Oktober 2026). Umlenkungs-/Löschdatei
`authorities-gnd_umlenk_loesch_20261113.jsonld.gz` (Stand 13.11.2026, 8,5 MB), also einen Monat
jünger. Auf <https://data.dnb.de/opendata/> gibt es dazu den stabilen Link
`authorities-gnd_umlenk_loesch.jsonld.gz`.

**Zeitangaben im Dump.** Es gibt vier Felder, alle als einfache Literale ohne Datentyp:

| Feld (`gndo:`) | Sätze (alle Körperschaften) | Formate |
|---|---:|---|
| `dateOfEstablishment` | 341.387 | `1606` (289.144), `15.09.1883` (42.318), `XX.05.1952`/`XX.XX.1902` (13.251), `192X`/`19XX` (1.098), drei- und weniger stellige Jahre (`529`), vereinzelt `13. Jh.` |
| `dateOfTermination` | 123.737 | wie oben; vereinzelt `1984,20.Nov.`, `1944-45` |
| `dateOfEstablishmentAndTermination` | 9.958 | Freitext: `ca. 1972-2002`, `ca. 1550-`, `ca. 1820 - vor 1897`, `16XX`, `19. Jh.`, `2. H. 19. Jh.`, `1939/40`, oft nur ein Jahr (`1975`), bei dem offen bleibt, ob Beginn oder Ende |
| `associatedDate` | 78 | Freitext, selten |

- Einige Sätze haben mehrere Werte, bei den 24.642 Einrichtungen der Tabelle 123 Sätze (z. B.
  Beginn `1619` und `1962` bei Neugründung).
- Ein Aktiv-Kennzeichen gibt es nicht. Ein fehlendes Ende beweist nicht, dass die Einrichtung
  besteht.
- Beispiel Gottorfer Hofbibliothek (`7659780-5`): `dateOfEstablishment` `1606`,
  `dateOfTermination` `1749`. Den Freitext dazu enthält `biographicalOrHistoricalInformation`.
- Die Tabelle speicherte bisher nur den ersten Wert von Beginn und Ende als Text; das kombinierte
  Feld fehlte.

**Einrichtungen der Tabelle (Museen, Bibliotheken, Archive):**

| Land | Einrichtungen | mit Beginn | abgeschlossen | Ende als genaues Jahr | nur kombiniertes Feld |
|---|---:|---:|---:|---:|---:|
| DE | 9.710 | 3.852 | 1.449 | 1.397 | 69 |
| DDR | 61 | 13 | 12 | 12 | 0 |
| DR | 486 | 237 | 151 | 142 | 17 |
| AT | 1.219 | 431 | 171 | 162 | 2 |
| CH | 963 | 433 | 130 | 128 | 4 |

„Abgeschlossen“ heißt: `dateOfTermination` vorhanden oder ein Bereich mit Ende im kombinierten
Feld. Die Zahlen für DE weichen leicht von früheren ab (9.788), weil Einrichtungen mit mehreren
Ländercodes hier nur einmal zählen.

**Ende heißt oft Umbenennung, nicht Auflösung.** Die GND legt bei Umbenennung oder Umbildung
einen **neuen Satz** an und beendet den alten. Der neue Satz verweist mit
`gndo:precedingCorporateBody` auf den alten; ein Feld für den Nachfolger gibt es im Dump nicht.
Von 1.913 abgeschlossenen Einrichtungen (DE, DDR, DR, AT, CH) haben **1.083 einen Nachfolger in
der Tabelle**. Echte Auflösungen wie die Gottorfer Hofbibliothek (kein Nachfolger) sind die
Minderheit. Entsprechend beginnt ein Nachfolgesatz oft erst mit dem neuen Namen. Das GND-Gründungsjahr
weicht deshalb bei 872 der Items mit P227 von P571 ab, z. B. Q449280 (P571 1779, GND 2001).

**Abgleich mit Wikidata (live, Items mit P227 aus der Tabelle, 6.719 Items):**

| Befund | Items |
|---|---:|
| GND abgeschlossen (DE, DDR, DR, AT, CH) | 328 |
| davon P576 (Auflösungsdatum) vorhanden | 65 |
| davon P576 fehlt | 280 (Nachfolger in der GND: 197; ohne Nachfolger: 83) |
| GND offen, aber P576 in Wikidata | 64 |
| Ende als genaues Jahr weicht von P576 ab | 22 |
| Beginn als genaues Jahr weicht von P571 ab | 872 (meist Umbenennung, siehe oben) |
| Beginn als genaues Jahr, P571 fehlt | 1.028 |

**Umlenkungs-/Löschdatei.** Es handelt sich um JSON-LD als Array, meist ein Objekt je Zeile.
Gelöschte Sätze stehen aber teils mit dem nächsten Objekt in derselben Zeile; die Datei muss daher
wie der Dump mit `raw_decode` gelesen werden.

| Art | Anzahl | Aufbau |
|---|---:|---|
| Umlenkung | 611.719 | `@id` alte GND, `owl:sameAs` und `dnb:canonicalUri` (gleicher Wert) = neue GND |
| Löschung | 32.287 | `@id` alte GND, `@type` `dnb:DeletedResource`, kein Ziel |

- Die Datei enthält keinen Entitätstyp, kein Datum und keine Art der Umlenkung.
- Jede Umlenkung hat **genau ein Ziel**. Aufspaltungen kommen nicht vor.
- 6.021 Umlenkungen zeigen auf ein Ziel, das selbst umgelenkt ist. Es gibt also Ketten, und das
  Endziel muss aufgelöst werden. 172 Ziele sind gelöscht.
- Gegen den Dump: Die alten IDs aus `dnb:deprecatedUri` (15.751 bei der Tabelle) stehen fast alle
  (15.748) auch in der Datei. **6 GND der Tabelle** sind nach dem Dump-Stand umgelenkt worden,
  keine gelöscht.

**P227 in Wikidata auf alte IDs** (live, alte IDs mit Endziel in der Tabelle, 15.764 Werte):

- 54 Aussagen an 53 Items.
- 50 davon sind schon `deprecated`, mit Qualifikator, und die neue GND steht am selben Item.
- **4 Aussagen mit normalem Rang:** Das ist der eigentliche Korrekturbestand.
- Auf gelöschte IDs zeigt keine P227 mit bestem Rang.

### Körperschaftstyp Forschungseinrichtungen (Stand 08.12.2026)

`explore.explore_gnd_forschung` liest die GND-Sätze der Institutionen mit Personenbezug (84 GND aus P227 der
Items und aus GEPRIS, 81 davon im Dump als Körperschaft) und verfolgt ihre Oberbegriffe in der
Sachbegriff-Hierarchie. 63 Sätze haben einen Oberbegriff, 10 keinen (z. B. „Deutsche Technische Hochschule
Brünn“, „Kaiser-Wilhelm-Institut für Metallforschung (Stuttgart)“). Häufigste Vorfahren: Hochschule (56),
Universität (55), Technische Universität (20), Forschungseinrichtung (7).

| Wurzel (exakter Name) | GND | Begriffe darunter | Körperschaften (DE/AT/CH) |
|---|---|---:|---:|
| Hochschule | 4072560-1 | 67 | 8.609 (5.380) |
| Forschungseinrichtung | 4017909-6 | 13 | 2.723 (1.644) |
| Akademie | 4138124-5 | 8 | 501 (280) |
| Wissenschaftliche Gesellschaft | 4066581-1 | 24 | 1.783 (952) |
| Sternwarte | 4183154-8 | 2 | 230 (120) |

„Universität“, „Technische Hochschule“, „Behörde“ und „Labor“ sind keine eindeutigen Wurzeln: Sie fehlen als
exakter Name oder liegen schon unter „Hochschule“. Unter „Akademie“ liegen auch Evangelische, Katholische,
Militär- und Ritterakademien. Unter „Hochschule“ liegen auch Kunst- und Filmhochschulen sowie „Lehrstuhl“.
Der Filter dient deshalb nur dazu, Kandidaten zur Handprüfung zu finden und die Tabelle abzugrenzen. Er
wird nicht zur Typisierung verwendet.

### GND-Dump Personen (Stand 07.12.2026)

```bash
curl -O https://data.dnb.de/opendata/authorities-gnd-person_lds_20261013.jsonld.gz   # 1,45 GB, nach data/gnd/
python -m explore.explore_gnd_personen --kohorte material   # ~20 min; Sachbegriff-Dump im selben Ordner
```

**Umfang.** 6.707.519 Datensätze, davon 6.675.862 Personen (alle `DifferentiatedPerson`; dazu Familie,
Herrscher, literarische Figuren u. a. als Zusatztyp). Ein Durchlauf dauert rund 20 Minuten. 17 % der
Namen stehen in NFD (zerlegte Umlaute) und werden nach NFC gebracht. Keine defekten Knoten, keine
falsche Prüfziffer in der Pilotmenge.

**Aufbau.** Wie beim Körperschafts-Dump flache Knoten (Datensatz, `/about`, leere Knoten). Neu: **Berufe
stehen nicht direkt am Satz**, sondern in einem leeren Knoten vom Typ `rdf:Seq` (`rdf:_1`, `rdf:_2` … →
Sachbegriff-URI), der im Dump **vor** dem Satz steht. 4.164.458 solche Listen; alle Verweise ließen
sich auflösen (2.782 Listen ohne Verweis). Ohne diese Auflösung erscheinen Berufe nur als `_:node…`.

**Felder** (Anteil aller Personen / Pilotmenge mit Pilotberuf, Biografie-Treffer oder Wikidata-Kohorte,
10.030 Sätze):

| Feld (`gndo:`) | alle | Pilot |
|---|---:|---:|
| `professionOrOccupation` (über `rdf:Seq`) | 62,3 % | 79,5 % |
| `dateOfBirth` / `dateOfDeath` | 51,6 / 18,8 % | 66,7 / 28,7 % |
| `periodOfActivity` | 19,3 % | 10,4 % |
| `placeOfBirth` / `placeOfDeath` / `placeOfActivity` | 22,0 / 6,8 / 18,1 % | 33,6 / 13,9 / 30,1 % |
| `affiliation` | 17,5 % | 40,7 % |
| `academicDegree` | 14,9 % | 46,1 % |
| `biographicalOrHistoricalInformation` | 44,7 % | 71,1 % |
| `geographicAreaCode` | 85,3 % | 88,4 % |
| `gndSubjectCategory` / `fieldOfStudy` | 14,7 / 2,2 % | 12,3 / 2,8 % |
| `variantNameForThePerson` | 43,2 % | 51,2 % |
| `owl:sameAs` Wikidata / VIAF | – | 60,4 / 90,4 % |
| `gender` | 100 % | 100 % |

**Datumsformen.** Anders als bei Körperschaften meist ISO: `dateOfBirth` `1872` (2,6 Mio.), `1872-09-06`
(0,8 Mio.), `1872-09`; daneben Klammerformen `[18XX]`, `[187X]`, `[XXXX]`, `[1872?]`, `[1872/1873]`,
`[06.09.1872]`, `[19. Jh.]`, `[um 1872]`, `[nach 1872]`, `[fl. 1872]`, v. Chr. als `-0050`.
`periodOfActivity` ist Freitext (`1872-`, `1872-1890`, `ca. vor 1872`, `ca. 19. Jh.`,
`ca. 2. H. 19. Jh.`). Der Datumsparser für Personen wird daran getestet.

**Berufe der Pilotkohorte.** Die GND hat **keine** Berufsbegriffe „Kristallograph“ oder „Metallurg“.
Vorhanden sind Mineraloge (4329065-6, 2.441 Personen), Mineralogin (7626391-5, 209),
Werkstoffwissenschaftler (1100324569, 2.113) und Werkstoffwissenschaftlerin (1100324631, 541); einige
Sätze tragen das Fach als Beruf (Metallurgie 27, Mineralogie 20, Werkstoffkunde 38). Welche Berufe die
GND-Sätze der Wikidata-Kohorte tragen (1.540 Sätze mit Wikidata-Link):

| GND-Beruf | Sätze | | GND-Beruf | Sätze |
|---|---:|---|---|---:|
| Mineraloge | 781 | | Physiker | 98 |
| Geologe | 475 | | Petrologe | 75 |
| Hochschullehrer | 188 | | Werkstoffwissenschaftler | 69 |
| Chemiker | 144 | | Bergingenieur | 32 |
| ohne Beruf | 143 | | Metallurgie (als Beruf) | 6 |
| Ingenieur | 115 | | | |

Metallkundler und Kristallographen sind in der GND also meist **Chemiker, Physiker, Ingenieur oder
Hochschullehrer**. Für sie reicht der GND-Beruf als Filter nicht. Der Biografie-Freitext (Kristallograph,
Metallurg, Metallkunde …) findet weitere 3.983 Sätze, aber ungenau; er dient nur als Hinweis für die
Longlist.

**Lücke (Rohschätzung).** Pilotberuf in der GND, geboren 1800–1945, verstorben: 1.342 Sätze; 1.204 mit
Wikidata-Link, **138 ohne** (58 `XA-DE`, 22 `XD-US`, 10 `XA-RU`). 2.264 Sätze mit Pilotberuf haben kein
Geburtsjahr. Weil die Wikidata-Links der GND Rückverweise auf P227 sind, ist „ohne Link“ meist „ohne
Item mit dieser P227“; das prüft die Longlist live.

**Geschlecht.** `gender` steht an jedem Satz. Ob es aus einer Quelle oder aus dem Vornamen stammt, ist
nicht erkennbar. Es wird deshalb **nicht** als Beleg für P21 verwendet. Die Berufsbezeichnung (Mineralogin,
Werkstoffwissenschaftlerin: 750 Sätze der Pilotmenge) dient nur zum Auffinden.

### Europeana-Agents (Stand 07.12.2026)

```bash
python -m explore.explore_europeana_agents --sample 200 --control Q6694
```

- **Felder** (200 zufällige volle Agents): Geburtsdatum 91,5 %, Sterbedatum 48 %, Geburtsort 32,5 %,
  Sterbeort 15,5 %, `professionOrOccupation` 36 % (immer als Europeana-Konzept-URI
  `concept/<n>`), `note` 99,5 %, `hasMet` 32,5 %. Keine `biographicalInformation`, kein `gender`.
- **Objektzahl: Suchfeld `edm_agent`.** An Positivkontrollen ist `edm_agent:"http://data.europeana.eu/agent/<n>"`
  gleich der Freitextsuche nach der URI und umfasst Urheber, Mitwirkende und Thema. `isAggregatedBy.recordCount`
  liegt darunter: Alexander von Humboldt (agent/166669) 373 statt 781, Karl von Rotteck 306 statt 517,
  Gustav Pfizer 367 statt 560 (`proxy_dc_creator` allein: 545, 396, 18).
- **`recordCount` 0 ist nicht immer 0:** Von 80 Agents mit `recordCount` 0 haben 2 laut Suche Objekte
  (18 bzw. 1). Das betrifft auch `fehlt_ohne_objekte` bei `persons` (Lauf 19.11.2026), das über
  `recordCount` entscheidet.
- **Kohorte `material`:** Nur **10 der 2.752** Personen haben einen Europeana-Agent, 7 davon schon mit
  P7704; 2 der 3 übrigen stehen in den Vorschlägen vom 19.11. Europeana ist für diese Kohorte keine
  Scouting-Quelle, sondern höchstens Beleg- und Materialquelle.

### DDB (Stand 15.11.2026)

**Authentifizierung:** `GET /institutions`, `/items/…` und `/search/index/…` funktionieren
**ohne Schlüssel**. Laut `openapi.yaml` brauchen nur Favoriten, gespeicherte Suchen und die
User-API eine Authentifizierung (Bearer/JWT); `/version/test-auth` liefert ohne Schlüssel 401.

| Endpunkt | Inhalt | ISIL | GND |
|---|---|---|---|
| `GET /institutions` | Baum (3.855 Wurzeln, 5.023 Knoten, Tiefe ≤ 2); `id`, `name`, `sector`, Koordinaten, `numberOfItems` | – | – |
| `GET /search/index/organization/select` (Solr) | 151.004 Dokumente: **5.008 `ddb-institution`**, 15 `ddb-aggregator`, 145.981 `gnd-organization` (GND-Normdaten, keine DDB-Teilnehmer) | – | **`variant_id`** = `http://d-nb.info/gnd/<GND>` (1.652 der 5.008 Institutionen) |
| `GET /items/{institutions-id}` | `provider-info`, `edm.RDF.Organization`, eingebettete View | **`provider-info.provider-isil`** bzw. `edm.RDF.Organization.sameAs` als `http://ld.zdb-services.de/resource/organisations/<ISIL>` | in `view…fields` (`variant_id`) |
| `GET /items/{id}/view` | `cortex-institution.isil` und `europeana-name` | in der Praxis immer `null` | über `fields` |
| `GET /items/{objekt-id}` | `provider-info.provider-isil`, `provider-ddb-id`; `aggregator-info` | ISIL des **datengebenden** Teils (kann eine Untereinrichtung sein) | – |

- Die GND kommt für alle Institutionen in einem Massenabruf aus Solr. Die ISIL gibt es nur
  über Einzelabrufe `/items/{id}` (rund 5.000 Anfragen, danach im Cache).
- Stichprobe von 200 Institutionen: 59 mit ISIL (30 %), 73 mit GND (37 %), 37 mit beidem, 105 ohne beides.
- `sameAs` von DDB-Institutionen enthält nur ISIL-Links (ZDB), **keine Wikidata-QID**.
- `AggregatorInfo` beschreibt den **Aggregator** eines Objekts (z. B. digiCULT), nicht die
  Institution; `aggregator-isil` und `aggregator-europeana-id` waren in allen Stichproben leer.
  Als Brücke DDB ↔ Europeana taugt das Feld nicht.
- Objekt-ISILs gehören zur `provider-ddb-id`, die eine Untereinrichtung sein kann
  (Beispiel: Objekte der SKD tragen `DE-MUS-845516`).

### Europeana (Stand 15.11.2026)

- **5.579 Organisationen** über `GET /entity/search?query=*&type=organization`
  (Paginierung mit `page`/`pageSize` ≤ 100). IDs haben die Form
  `http://data.europeana.eu/organization/<n>`, für P7704 ergibt das `organisation/<n>`.
- Länder: Norwegen 536, **Deutschland 487**, Spanien 436 …; bei 147 fehlt das Land.
- **Wikidata-`sameAs`: 1.040 (18,6 %)**, für Deutschland 147 von 487 (30,2 %);
  10 Organisationen haben mehr als eine QID.
- Weitere `sameAs`-Ziele (alle / DE): VIAF 807 / 129, GND 468 / 127, ISNI 268 / 30.
- **ISIL kommt in Europeana nicht vor.**
- `sameAs` enthält auch **alte, lange Europeana-IDs** (`organization/1482250000…`); solche
  P7704-Werte werden als veraltet gemeldet.

### Denkmalatlas Niedersachsen (Stand 25.11.2026; seit 20.12.2026 Quelle von `denkmale`)

Geprüft wurde, ob sich für Denkmäler P7900, P625, P131, P6375 und P31 aus dem
[Denkmalatlas](https://denkmalatlas.niedersachsen.de/viewer/) des NLD ergänzen lassen. Das
Erkundungsskript wurde danach wieder entfernt, weil der Nutzen zu klein war.

- **Schnittstellen** (Goobi viewer, ohne Schlüssel):
  - OAI-PMH `…/viewer/oai`: nur `oai_dc` mit eigenen Feldern, 122.896 Datensätze, 100 je Seite.
    Abfrage nur ohne `set`, denn die Sets sind leer.
  - Vollständiger Datensatz als DenkXweb-XML über `…/viewer/metsresolver?id=<uuid>`.
  - IIIF-Manifest unter `…/viewer/rest/iiif/manifests/<uuid>/manifest/`.
  - Koordinaten in EPSG:25832.
- **Lizenz:** Laut Nutzungsbedingungen stehen die Metadaten unter CC0 1.0. Bilder und Texte
  (Beschreibung, Denkmalbegründung) stehen unter CC BY-SA 4.0. Das Feld `<licence>` im
  DenkXweb-Datensatz nennt trotzdem CC BY-SA 4.0; vor einem Import wäre das beim NLD zu klären.
- **P7900:** Die Property enthält die ADABweb-ID (Format `[0-9]+`). Rund 26 % der Datensätze haben
  keine ADABweb-ID. 9.768 Items haben P7900, das sind nur rund 4 % der Datensätze mit
  ADABweb-ID. In Wikidata stehen 78 Werte an mehreren Items, 27 Werte haben eine falsche Form.
- **Stichprobe von 100 Items mit P7900:**
  - P625 fehlt bei 4 %. Vorhandene Koordinaten weichen im Median 4 m ab.
  - P131 und P31 sind fast immer vorhanden.
  - Nur die Adresse (P6375) fehlt häufiger: bei 43 %.
- **Grund für den Abbruch:** Bei den vorhandenen Items gibt es kaum etwas zu ergänzen. Neue Items
  für über 100.000 Denkmäler wären ein eigenes Bot-Vorhaben. Bei Bodendenkmälern wären exakte
  Koordinaten zudem heikel.

### Türkei: Register und Listen für Museen, Bibliotheken, Archive (Stand 05.12.2026)

Geprüft wurde, welche Quellen und Properties sich eignen. Für Museen ist ein Teil davon im Kommando
`tuerkei` umgesetzt (siehe „Museen, Bibliotheken und Archive in der Türkei“ oben).
Alle Property-IDs und Klassen sind live in Wikidata nachgeschlagen.

**Ausgangslage in Wikidata.** Gezählt wurden Items mit P17 = Q43 (Türkei) und P31/P279* =
Museum (Q33506), Bibliothek (Q7075) oder Archiv (Q166118):

| Angabe | Museen | Bibliotheken | Archive |
|---|---|---|---|
| Items | 1.018 | 230 | 12 |
| P131 Verwaltungseinheit | 97 % | 76 % | 75 % |
| P625 Koordinaten | 89 % | 72 % | 67 % |
| P571 Gründung | 30 % | 22 % | 67 % |
| P856 Website | 22 % | 21 % | 67 % |
| P6375 Adresse | 4 % | 11 % | 33 % |
| P281 Postleitzahl | 2 % | 6 % | 8 % |
| P1329 Telefon / P968 E-Mail | 1 % / 1 % | 2 % / 2 % | 17 % / 8 % |
| P137 Betreiber / P127 Eigentümer / P749 übergeordnete Organisation | 3 / 3 / 7 % | 2 / 3 / 5 % | 0 / 17 / 17 % |
| P1174 Besucher pro Jahr | 14 Items | 0 | 0 |
| P11729 Kulturenvanteri | 70 % | 47 % | 25 % |
| P791 ISIL | 0 | 0 | 0 |
| Label tr / mul / de | 1.013 / 11 / 108 | 225 / 105 / 8 | 12 / 1 / 3 |
| Beschreibung de | 306 | 19 | 2 |
| Artikel trwiki / dewiki | 515 / 72 | 68 / 7 | 8 / 2 |

Die größten Lücken sind Adresse, Kontakt, Träger, ISIL sowie deutsche Labels und Beschreibungen.

**Amtliche Register und Listen**

| Quelle | Inhalt | Properties | Zugriff, Hinweise |
|---|---|---|---|
| [muze.gov.tr](https://muze.gov.tr/muzeler), Museumsportal des Kulturministeriums (KVMGM) | Detailseite je staatlichem Museum und Grabungsort mit Kennung `SectionId`/`DistId` (z. B. `SGT01`/`SGT`). Felder: Adresse mit PLZ, E-Mail, Telefon, Koordinaten, Öffnungs- und Schließzeit, Ruhetage, Eintritt | P6375, P281, P968, P1329, P8626/P8627, P3025/P3026, P2555, P856; P625 nur zum Abgleich | robots.txt erlaubt alles. Die Sitemap nennt 64 Detailseiten; 37 Museums-Items haben schon P856 auf muze.gov.tr. Für die Kennung gibt es keine Property; ein Property-Vorschlag wäre möglich. Nutzungsbedingungen nicht geprüft |
| [Liste der Privatmuseen](https://kvmgm.ktb.gov.tr/TR-135633/ozel-muzeler.html) (KVMGM) | 457 Museen in 58 Provinzen. Spalten: Name, Provinz, Träger (Gemeinde, Universität, Stiftung, Firma, Person), aufsichtführendes Staatsmuseum | P131 (Provinz), P137 bzw. P127 (Träger) | Ohne Kennung, Adresse und Koordinaten. Der Abgleich gelingt nur über Name und Provinz, also nur mit Handprüfung. Für das aufsichtführende Museum gibt es keine passende Property (P5052 bedeutet „Aufsichtsratmitglied“) |
| [Bibliotheksliste](https://earsiv.gov.tr/Kutuphane-Listesi.aspx) der KYGM (Generaldirektion Bibliotheken; verlinkt unter „Kütüphanelerimizin İletişim Bilgileri“) | Öffentliche Bibliotheken des Ministeriums. Spalten: Provinz, Kreis, Name, Status, Adresse, Telefon, Web, E-Mail | P6375, P1329, P968, P856, P131 (Kreis) | 100 Zeilen je Seite, Blättern per ASP.NET-Postback. Status „geschlossen“ nur als Hinweis |
| [Websites der Bibliotheken](https://kygm.ktb.gov.tr/TR-134547/kutuphanelerimize-ait-internet-siteleri.html) (KYGM) | Rund 218 Zeilen Name → `https://<ort>.kutuphane.gov.tr` | P856 | Abgleich über Name, also nur unsicher |
| [Statistiken der KVMGM](https://kvmgm.ktb.gov.tr/TR-176422/istatistikler.html) | Die neueste verlinkte Museumsstatistik ist von 2016 | P1174 höchstens für 2016 | Veraltet |
| [Devlet Arşivleri](https://www.devletarsivleri.gov.tr/) (Staatsarchive), [Katalog](https://katalog.devletarsivleri.gov.tr/) | Bestände der Staatsarchive | P485 „archiviert in“ an Items von Beständen | Ein Verzeichnis der Archive in der Türkei wurde nicht gefunden |
| ISIL | – | P791 | In Wikidata gibt es keinen Wert mit `TR-`; eine türkische ISIL-Vergabestelle wurde nicht gefunden. P791 ist daher nicht zu füllen |

**Inventare mit eigener Wikidata-Property**

| Property | Quelle | Verwendungen (05.12.2026) | Hinweise |
|---|---|---|---|
| P11729 Kulturenvanteri monument ID | kulturenvanteri.com (privates Inventar) | 70.399, davon 70 % der Museen | Wichtigster vorhandener Schlüssel. robots.txt sperrt KI-Crawler (u. a. ClaudeBot, anthropic-ai); Inhalte nur von Hand nutzen |
| P8698 Turkey's Culture Portal ID | kulturportali.gov.tr (Kulturministerium) | 236, davon 16 Museen | robots.txt sperrt KI-Crawler (u. a. ClaudeBot, Claude-User) |
| P6117 Envanter.gov.tr Monument ID | envanter.gov.tr | 153 | Server antwortete am 05.12.2026 nicht |
| P13544 Black Sea Cultural Inventory ID | karadeniz.gov.tr (Schwarzmeerregion) | 4 | Erreichbar, robots.txt ohne Einschränkung |
| P14214 Foto Atlas taxonomy ID | fotoatlas.net | 2.496, davon 32 Museen und 16 Bibliotheken | – |
| P13022 Koha Kütüphane ID | koha.ekutuphane.gov.tr (Verbundkatalog, Normdaten) | 3.033 | Ob Körperschaftsdatensätze für Bibliotheken enthalten sind, ist ungeprüft |
| P7314 TDV Encyclopedia of Islam ID | islamansiklopedisi.org.tr | 43 Museen, 51 Bibliotheken | Für P1343 „beschrieben in“ und Gründungsdaten (P571) als Beleg |

**Schutzstatus der Gebäude (P1435).** Für die Türkei werden vor allem diese Werte verwendet:
- Q133462433 „korunması gerekli kültür varlığı“ (284 Items)
- Q135902215 und Q135902216, Gruppe 1 (127 Items) und Gruppe 2 (4 Items)

Die Grundlage wären die Beschlüsse der Denkmalräte. Die Seite „Tescil Kararları“ der KVMGM lieferte beim Abruf jedoch keinen Inhalt.

**Ortsangaben (P131).** Die Ortsangaben in den Listen (Provinz, Kreis, Mahalle) lassen sich über die
TÜİK-Kennungen an den Orts-Items auflösen: P14358 Provinz, P14366 Kreis, P12883 Mahalle und
P13588 Dorf.

**Weitere Listen, nur zum Finden fehlender Items** (nicht als Beleg):
- Türkische Wikipedia: „Türkiye'deki müzeler listesi“ und Listen je Stadt (Ankara, İstanbul, İzmir,
  Antalya, Samsun, Gaziantep), außerdem „Türkiye'deki kütüphaneler listesi“ sowie Bibliothekslisten für
  Ankara, İstanbul und Sakarya.
- Kommunale Open-Data-Portale wie [İzmir](https://acikveri.bizizmir.com/) und Kadıköy. Die Lizenz ist je
  Datensatz zu prüfen. Bei İzmir verbietet robots.txt den Pfad `/api/`.

**OpenStreetMap.** P11693, P10689 und P402 sind verbreitet. OSM-Daten stehen unter ODbL, deshalb werden
Koordinaten und Adressen nicht nach Wikidata (CC0) übernommen, sondern nur zum Vergleich genutzt.

**Labels und Beschreibungen.** 99 % der Museen haben ein türkisches Label, aber nur 11 ein mul-Label.
Lmul lässt sich daher aus dem tr-Label ableiten, nach demselben Schema wie bei `labels`. Für Dde gilt
das Schema „<Art> in <Ort>, Türkei“ wie bei `descriptions`. Dabei steht in der Beschreibung
„in der Türkei“ mit Artikel, wenn kein Ort bekannt ist.

**Belege.** Aussagen aus diesen Quellen erhalten S854 (URL der Detailseite oder Liste) und S813
(Abrufdatum). Die Listen haben keine Kennungen. Abgleiche nur über den Namen bleiben deshalb
Prüffälle und werden nie automatisch zu Aussagen.

### Folgerungen

1. **Europeana → Wikidata:** über `sameAs`-QID, sonst GND.
2. **DDB → Wikidata:** über ISIL und GND; die DDB enthält keine QIDs.
3. **Europeana ↔ DDB:** nur indirekt über gemeinsame GND oder die Wikidata-QID.

## Befunde zu Wikidata (geprüft 15.11.2026)

- **Q6955 ist „19. Jahrhundert“, nicht Europeana.** Verwendet wird Q234110, so auch in 228
  bestehenden P7704-Referenzen.
- **ISNI (P213) steht in Wikidata ohne Leerzeichen.** Der Format-Constraint ist
  `0{7}\d{8}[\dX]`; von 2.583.174 Werten haben nur 138 Leerzeichen. Werte mit Leerzeichen
  gelten daher als Formatfehler.
- **P7704 `organisation/<n>`** löst über den Formatter `https://data.europeana.eu/$1` auf,
  `organisation/base/<n>` dagegen nicht (404). Der Format-Constraint von P7704 lautete
  `(place|agent|concept|item|organisation)/base/[1-9][0-9]*` und wurde inzwischen angepasst.
- Rund 50 Werte sind Portal-URLs
  (`https://www.europeana.eu/en/collections/organisation/5053-…`); sie werden zu
  `organisation/<n>` korrigiert.
- Die amerikanische Schreibweise **`organization/<n>`** löst ebenfalls auf, verletzt aber den
  Format-Constraint von P7704 (`(place|agent|concept|item|organisation)(/base)?/[1-9][0-9]*`,
  geprüft 27.11.2026). Seit 27.11.2026 gilt sie deshalb als Formatfehler: Ohne Quellen und
  Qualifikatoren wird sie auf `organisation/<n>` korrigiert (Löschen + Neu, Fundstelle Europeana),
  sonst nur berichtet. Beim Vergleich zählen beide Schreibweisen weiterhin als gleich.

## Einwohnerzahlen (P1082): Gemeinden in Deutschland und Österreich

```bash
python -m glamsync einwohner Q4122 Q483522
python -m glamsync einwohner --file staedte.txt
```

| | Quelle | Stichtag | Schlüssel |
|---|---|---|---|
| DE | [Destatis Gemeindeverzeichnis](https://www.destatis.de/DE/Themen/Laender-Regionen/Regionales/Gemeindeverzeichnis/_inhalt.html), Jahresauszüge | 31.12. seit 1975 (bis 1989 früheres Bundesgebiet), Gebietsstand des Jahres; dazu 1950–1970 (s. u.) | P439 |
| AT | Statistik Austria, [data.statistik.gv.at](https://data.statistik.gv.at) (CC BY 4.0) | Jahresbeginn seit 2002; Volkszählungen 1869–2011 | P964 |

- Die GENESIS-Datenbank von Destatis führt Tabelle 12411-0015 nur auf Kreisebene (Stand 30.11.2026),
  deshalb dient das Gemeindeverzeichnis als Quelle. Es braucht kein Konto.
- Vorgeschlagen werden nur Jahre ohne Aussage; auch ein anderer Stichtag im selben Jahr zählt als
  vorhanden. Abweichungen stehen in `<datum>_P1082_einwohner_pruefen.csv`.
- QuickStatements V1 legt keine zweite Aussage mit gleichem Wert an, sondern hängt Datum und
  Fundstelle an die vorhandene. Solche Jahre werden nicht vorgeschlagen und stehen im Prüfbericht
  („von Hand anlegen“).
- Mit `--name NDS` heißen die Dateien `<datum>_P1082_einwohner_NDS_…`. Eine Entwurfsdatei mit
  freigegebenen Zeilen wird nie überschrieben.
- `--abstand 2` schlägt nur Jahre vor, die mindestens zwei Jahre von jedem Eintrag entfernt liegen
  (vorhandene Aussagen und schon gewählte Vorschläge, chronologisch von vorn); die übrigen stehen im
  Bericht als „zurückgestellt“ und kommen bei einem späteren Lauf ohne die Option.
- Entwürfe in `<datum>_P1082_einwohner_entwurf_partNN.txt`: Freigeben heißt, das `#` direkt vor der
  QID zu löschen; Kommentare beginnen mit `# `.
- Jede Aussage hat P854 und P813; P459 steht bei Fortschreibung (DE) und Volkszählung, P248 beim
  Gemeindeverzeichnis, wenn es ein Item für die Ausgabe gibt.
- `<datum>_P1082_einwohner.md` meldet je Stadt Jahre, Abweichungen und Sprünge. Österreich rechnet alle
  Werte auf den heutigen Gebietsstand um.
- Den Rang (bevorzugt) setzt QuickStatements V1 nicht; das bleibt Handarbeit.
- Männer/Frauen (DE alle Jahre, AT Jahresbeginn) stehen als Qualifikatoren P1540/P1539 an der
  P1082-Aussage, wie bei rund 11.000 deutschen Gemeinden üblich; der Hauptwert bleibt die Gesamtzahl.
  Nur wenn sich beide zur Gesamtzahl addieren. Vorhandene Aussagen (gleicher Wert und Stichtag, Wert am
  Item nur einmal) bekommen sie über `<datum>_P1082_einwohner_geschlecht_entwurf_partNN.txt`.
- Vor 1990 kann eine heutige AGS eine andere Gemeinde gemeint haben; solche Jahre werden nur übernommen,
  wenn der Gemeindename gleich ist (auch in früherer Form: „Münden“ für Hann. Münden, „Harzburg, Bad“).
- Auszüge 1950–1971 (Stände 13.09.1950 VZ, 31.12.1953, 25.09.1956, 06.06.1961 VZ, 27.05.1970 VZ auf
  Gebietsstand 31.12.1971) und Jahre, in denen die heutige AGS fehlt (Region Hannover vor 2001): Zuordnung
  über Land und Gemeindenamen, bei Gleichnamigen über den Kreis, sonst über den Zusatz „Stadt“; gemeindefreie
  Gebiete zählen nicht. Diese Werte stehen getrennt in `…_namenszuordnung_entwurf_partNN.txt`, mit
  Hinweisen (Name/Kreis damals, Fläche deutlich kleiner).
- Zeilen aus `…_frei_partNN.txt` (freigegeben, noch nicht eingespielt) werden nicht erneut vorgeschlagen.
- Die Auszüge 2022 und 2023 beruhen noch auf dem Zensus 2011; erst ab 2024 Zensus 2022.

## Projektstruktur

```
glamsync/
  config.py, http.py        # Konfiguration, HTTP-Client mit Cache, Drosselung und Retry
  sources/                  # wikidata.py, europeana.py, ddb.py, places.py (Europeana-Orte),
                            # agents.py (Europeana-Personen), gnd.py (lobid-Prüfung, GND-Dump),
                            # gnd_redirects.py (GND-Umlenkungen/-Löschungen),
                            # registry.py (ISIL-Verzeichnis, Museen in Österreich)
                            # linkcheck.py (Erreichbarkeit/Umleitungen der Websites)
                            # gleif.py (LEI-Sätze über die API, Mutter aus der Golden Copy)
                            # esef.py (ESEF-Jahresberichte von filings.xbrl.org)
                            # denkmalatlas.py (DenkXweb-Datensätze), wplisten.py (Wikipedia-Denkmallisten,
                            # Sitelinks, Commons-Prüfung), osm.py (Overpass, nur Verknüpfungen),
                            # bldam.py (amtliche Denkmalliste Brandenburg, PDF je Kreis),
                            # blfd.py (amtliche Denkmalliste Bayern, PDF je Gemeinde)
  normalize.py              # ID-Formate
  match.py                  # Zuordnung und Klassifikation (ohne Netz, getestet)
  registry.py               # Registerabgleich über Name + Website (ohne Netz, getestet)
  persons.py                # Personenabgleich Europeana-Agents (ohne Netz, getestet)
  orgs.py                   # Organisationen europaweit: sameAs, Website-/Kennungs-Kandidaten (ohne Netz, getestet)
  websites.py               # P856 aus Quellen mit Kennung am Item, Namensnachweis (ohne Netz, getestet)
  ror.py                    # ROR-Dump ↔ Wikidata: Kennungen, Website, Gründung, Beziehungen (ror)
  companies.py              # Unternehmen ↔ GLEIF: LEI, Name, Rechtsform, Mutter, Auflösung (unternehmen)
  kennzahlen.py             # Umsatz/Mitarbeiter aus ESEF über die LEI (kennzahlen)
  company_labels.py         # mul-Labels für Items mit LEI ohne de/mul (labels --source firmen)
  denkmale.py               # Baudenkmale einer Gemeinde in Niedersachsen ↔ Wikidata (Logik ohne Netz, getestet)
  glam_gemeinde.py          # ISIL-Einrichtungen einer Gemeinde ↔ Wikidata (denkmale --teile glam)
  brandenburg.py            # Baudenkmale Brandenburg: amtliche Liste ↔ Wikipedia ↔ Wikidata (brandenburg-denkmale)
  sachsenanhalt.py          # Kulturdenkmale Sachsen-Anhalt (P9148) über sachsen.py mit Profil (sachsen-anhalt-denkmale)
  bayern.py                 # Baudenkmäler Bayern (P4244): Wikipedia-Listen + amtliche Liste/Baujahr (bayern-denkmale)
  thueringen.py             # Kulturdenkmale Thüringen (ohne ID) über Wikidata-Feld/Artikel der Listen (thueringen-denkmale)
  geo.py                    # UTM 32N → WGS84, Punkt in Fläche, Abstand
  locations.py              # Ort aus dem ISIL-Verzeichnis (ohne Netz, getestet)
  contacts.py               # Telefon/E-Mail aus dem ISIL-Verzeichnis (ohne Netz, getestet)
  duplicates.py             # Dubletten-Verdacht je Item-Paar (ohne Netz, getestet)
  population.py             # Einwohnerzahlen DE/AT: Quellen und Abgleich (Abgleich getestet)
  turkey.py                 # GLAM in der Türkei: Lmul, Dde; Museen auch P137, P6375 (Logik ohne Netz, getestet)
  turkey_places.py          # Türkei: Dde und Lmul für Kreise, Dörfer und Mahalle (tuerkei --teile …)
  gnd.py                    # GND-Körperschaften: Name + Ort, Zeitraum, Umlenkungen, Mix'n'match,
                            # Bezeichnungen (ohne Netz, getestet)
  pipeline.py               # Ablauf fetch / compare / export-qs
  scientists/               # Naturwissenschaftler: profile.py (Suchprofil), props.py (Property-/QID-Prüfung),
                            # privacy.py (Sperrliste P8274), europe.py (Staatenliste), baseline.py (Ausgangslage),
                            # entities.py (Items mit Referenzen), dates.py (GND-Lebensdaten), evidence.py
                            # (Belegstärke, Lücke), longlist.py, report.py (xlsx/CSV/Dossiers),
                            # pages.py (Fachquellen-Seiten einzeln, robots.txt), statements.py (Aussagen → QS),
                            # quellen.py (ÖBL/BSČZ-Lebensdaten, GEPRIS-Anträge), institutions.py (Schritt 5),
                            # cli.py (Kommandogruppe scientists); Logik ohne Netz getestet
  export.py, __main__.py    # Ausgabe, CLI
explore/                    # Erkundungsskripte
tests/                      # pytest
openapi.yaml                # OpenAPI-Spezifikation der DDB-API
config/                     # denkmal_typen.yaml (Bautyp → QID); Suchprofil naturwissenschaft.yaml; erzeugt: europa_staaten.yaml, sperrliste_p8274.yaml
NOTIZEN.md                  # aufgelöste Properties, Constraints, QIDs (scientists props)
```

## Lizenz

Apache License 2.0, siehe [LICENSE](LICENSE).

## Anreicherung aus der GND (P214, P213, P131, P31)

```bash
python -m glamsync enrich --source gnd --country Q183   # bzw. Q40, Q39
```

Für Pool-Items (Museum/Bibliothek/Archiv des Landes) mit genau einer GND aus der Tabelle; die
Aussagen werden live über die Wikidata-API gelesen. Ergänzt wird nur, was fehlt; Quelle S248 GND
(Q36578) + S813.

| Property | Regel | Ausgabe |
|---|---|---|
| P214 VIAF / P213 ISNI | Wert aus dem GND-Satz; steht er schon an einem anderen Item → nur Bericht | `<datum>_P214_gnd_<land>_neu_…`, `<datum>_P213_…` |
| P131 Ort | genau ein GND-Ort mit QID; nennt der Name einen Ortsteil dieses Ortes, aber nicht den Ort selbst → nur Bericht | `<datum>_P131_…` |
| P31 Art | erster GND-Oberbegriff mit freigegebener Klasse ersetzt Museum/Bibliothek/Archiv; die allgemeine Aussage wird nur ohne Fundstellen/Qualifikatoren entfernt; gemischte P31 (z. B. Gebäude + Museum) bleiben | `<datum>_P31_gnd_<land>_ersetzen_…` |

Gründung und Auflösung (P571/P576) stehen seit 05.12.2026 im Kommando `gnd-daten` (nächster Abschnitt).

Zuordnung Oberbegriff → Klasse: `data/gnd_oberbegriff_p31.csv` (Spalte `freigegeben` = `ja`).
Neue Oberbegriffe werden bei jedem Lauf ergänzt (Suche über das deutsche Label, auch klein
geschrieben; nur Unterklassen von Museum/Bibliothek/Archiv). Bericht aller Vorschläge:
`out/<datum>/<datum>_anreicherung_gnd_<land>.csv`.

### ISIL Schweiz und Österreich

- **Schweiz (`registry --source isil --country Q39`):** Quelle ist das vollständige Schweizer
  ISIL-Verzeichnis der Nationalbibliothek (opendata.swiss, CSV, ~1.900 aktive von ~2.500 Einträgen;
  Namen in allen Landessprachen, Ort, Website). Fundstelle S854 auf die Datensatz-Seite. Inaktive
  ISIL gelten bei der Bereinigung als gültig (eine ISIL bleibt gültig, auch wenn die Einrichtung
  geschlossen ist) – Löschvorschläge nur für Werte, die das Verzeichnis gar nicht kennt.
- **Österreich (`--country Q40`):** Die Berliner ISIL-Datenbank führt nur ~110 AT-ISIL; ein
  offenes Gesamtverzeichnis gibt es nicht. Deshalb keine Löschvorschläge (nur Bericht).
- **`kandidat_sicher`** (zusätzlich zu `kandidat_stark`): genau ein Item am Registerort (P131/P276/P159,
  Ortsnamen de/fr/it/rm/en) ohne ISIL, dessen Label einem Registernamen sehr ähnlich ist (≥ 0,95,
  kompakt, Ortsname darf fehlen). Bei Berliner Datensätzen zählt nur der volle Name, nicht die
  Kurzform (die lässt Zusätze wie „…, Bibliothek“ weg). → `<datum>_P791_isil_<land>_neu_…`

## Gründung, Auflösung und Zeitraum aus der GND (P571, P576, P227-Qualifikatoren)

```bash
python -m glamsync gnd-daten --country Q183   # bzw. Q40, Q39
```

Ein GND-Satz einer Körperschaft beschreibt eine **Namensphase einer Organisation**, nie ein Gebäude.
Bei einer Umbenennung legt die GND einen neuen Satz an und verknüpft beide (Vorgänger/Nachfolger).
Ein Umzug allein erzeugt keinen neuen Satz. Beginn und Ende eines Satzes bedeuten deshalb je nach
Stellung in der Kette etwas anderes (Regeln in `glamsync/gnddates.py`):

| Beginn des Satzes | Bedeutung | Vorschlag |
|---|---|---|
| kein Vorgänger | Gründung | P571 – `neu` nur streng (s. u.), sonst `pruefen` |
| ein Vorgänger, der nur diesen Nachfolger hat | Umbenennung | kein P571, nur P580 an der P227 |
| mehrere Vorgänger | Fusion | P571 + P1365 je Vorgänger, nur wenn alle Vorgänger ein eigenes Item mit passendem Namen haben (`pruefen`), sonst Bericht |
| Vorgänger mit mehreren Nachfolgern | Ausgliederung | P571 + P807, Bedingung wie bei Fusion |

| Ende des Satzes | Bedeutung | Vorschlag |
|---|---|---|
| kein Nachfolger | Auflösung | P576 – `neu`, wenn P571 des Items = GND-Beginn, sonst `pruefen` |
| ein Nachfolger, der nur diesen Vorgänger hat | Umbenennung | kein P576; P582 an der P227. Steht die neue GND am selben Item, bekommt die alte P227 zusätzlich P2868 (Rolle) = Q29569274 „früherer Name“. Steht sie an keinem Item → P227 ergänzen (`pruefen`); hat sie ein eigenes Item → P1366 (`pruefen`) |
| Nachfolger mit mehreren Vorgängern | in Fusion aufgegangen | P576 + P1366, nur mit Nachfolger-Item (`pruefen`) |
| mehrere Nachfolger | Teilung | P576 + P1366 je Nachfolger, nur mit Items aller Nachfolger (`pruefen`) |

Ungenaue Daten (`19XX`, „ca.“) und mehrere Zeiträume (Wiedereröffnung, `1924 / 1965–1944`) stehen nur
im Bericht. Ein Umzug im Freitext ändert kein Datum der Organisation (nur Bericht).

**Strenge Regel für P571 `neu`:** Satz ohne Vorgänger und ohne Nachfolger, das Item trägt nur diese
GND (und sonst kein Item), der Freitext der GND (`biographicalOrHistoricalInformation`) deutet nicht
auf ältere Wurzeln hin („gegründet 1850“, „umbenannt“, „hervorgegangen“, „eröffnet“ …), einfacher
Zeitraum, das Item hat noch keine P571 (gleich welcher Rang). Alles andere ohne Vorgänger → `pruefen`.

**Belege (Exploration 05.12.2026, Dump 13.10.2026).** 24.642 GLAM-Sätze, davon 5.588 in 3.172
Ketten (84 % linear = Umbenennungen); Kanten 78 % 1:1, 15 % Fusion, 8 % Teilung; 16 % der Übergänge
mit Sitzwechsel. Verglichen mit unabhängig belegten P571 (DE/AT/CH):
- Beginn eines Satzes **mit** Vorgänger = P571 nur in 19 % (Kettenanfang 30 %, früher 50 %) → nie P571;
- Satz **ohne** Vorgänger (n = 684): 73 % gleich, 78 % ±1 Jahr; strenge Regel (n = 446): 76 %/81 %,
  ohne Gebäudehinweis 81 %/85 %; übrige Fälle nur 66 %;
- Fusion ohne Items aller Vorgänger: 38 % (n = 66) → nur Bericht;
- Ende mit Nachfolger ohne eigenes Item: 446 von 476 Items haben keine P576 → nie P576.

**Organisation oder Gebäude.** Hinweis eines Wikidata-Nutzers vom 29.11.2026 (z. B. Q1347881 ULB Tirol
mit P571 2007, Q1571914 Rupertinum). Hat das Item Gebäudehinweise (P84 Architekt, P1435 Denkmalstatus,
P149 Baustil oder eine P31-Klasse unter Bauwerk Q811979, die nicht zugleich Museum/Bibliothek/Archiv
ist – „Kunstmuseum“ ist Unterklasse von „Museumsgebäude“ und zählt nicht), bekommen P571/P576 den
Qualifikator P518 = Museum/Bibliothek/Archiv (an Museen in Wikidata üblich: P518 = Q33506, für das
Gebäude Q41176). Ein Nachbar-Item zählt nur, wenn sein Name zum GND-Satz passt (Ähnlichkeit ≥ 0,8;
falsche P227 wie GND 10192-8 „UB Innsbruck“ an Q114588747 „Bibliothek des Ferdinandeums“ 0,42–0,55).

**Nachprüfung von Aussagen mit der GND als einziger Quelle.** P571/P576 mit genau einer Fundstelle
S248 GND (höchstens mit S227, S813) werden nach denselben Regeln geprüft: Umbenennungsjahre als P571 oder
P576 → Löschzeile (nur wenn genau eine Aussage diesen Wert hat und kein Gründungssatz am Item im selben
Jahr beginnt); Fusions-/Ausgliederungsjahre ohne Vorgänger-Items → Löschzeile nur auskommentiert (das Item
kann die neu entstandene Organisation sein, z. B. UB Frankfurt 2005); P571 an Items mit Gebäudehinweisen
ohne P518 → P518 nachtragen. Solche P571 zählen auch nicht als Beleg für P576 `neu` (Biodiversitätsmuseum
Göttingen: P571 1818 aus der GND, GND-Satz 1818–1880 beschreibt die historische Sammlung).

Quelle neuer Aussagen: S248 Q36578 + S227 (GND des Satzes, also der Namensphase) + S813. Qualifikatoren
an P227 bekommen keine eigene Fundstelle.

| Datei (`out/<datum>/`) | Inhalt |
|---|---|
| `<datum>_P227_gnd_<land>_zeitraum_partNN.txt` | P580/P582 und P2868 an vorhandenen P227 (direkt) |
| `<datum>_P571_gnd_<land>_neu_…`, `<datum>_P576_gnd_<land>_neu_…` | strenge Fälle (direkt) |
| `<datum>_P571_gnd_<land>_pruefen_…` | Gründung, Fusion (P1365), Ausgliederung (P807) – auskommentiert (`## ` Grund, `#` Befehl) |
| `<datum>_P576_gnd_<land>_pruefen_…` | Auflösung, Aufgehen, Teilung (P1366), fehlende Nachfolger-GND (P227) – auskommentiert |
| `<datum>_P571_gnd_<land>_loeschen_…`, `<datum>_P576_gnd_<land>_loeschen_…` | Aussagen nur aus der GND, die ein Umbenennungsjahr sind (direkt) |
| `<datum>_P571_gnd_<land>_loeschen_pruefen_…` | P571 nur aus der GND = Fusions-/Ausgliederungsjahr – auskommentiert |
| `<datum>_P571_gnd_<land>_p518_neu_…` | P518 an eigenen P571 (Gebäudehinweise) |
| `<datum>_gnd_daten_<land>.csv` / `.md` | alle Vorschläge mit Regel und Hinweis / Zusammenfassung |

**Ergebnis 05.12.2026** (Dump 13.10.2026; DE 10.257 GND-Sätze an 4.324 Items, AT 1.219, CH 963):

| Vorschlag | DE | AT | CH | Datei |
|---|---:|---:|---:|---|
| P580/P582/P2868 an P227 | 1.862 (P2868: 94) | 169 (5) | 216 (2) | `zeitraum` (direkt) |
| P571 Gründung, streng | 146 | 2 | 1 | `P571_…_neu` (direkt) |
| P571 Gründung, zu prüfen | 46 (+1 Ausgliederung mit P807) | 0 | 0 | `P571_…_pruefen` |
| P576 Auflösung, sicher | 4 | 0 | 0 | `P576_…_neu` (direkt) |
| P576/P1366/P227 zu prüfen | 142 | 13 | 11 | `P576_…_pruefen` |
| P571/P576 = Umbenennungsjahr löschen | 11 + 1 | 0 | 0 | `loeschen` (direkt) |
| P571 = Fusionsjahr ohne Vorgänger-Items | 5 | 1 | 2 | `loeschen_pruefen` |
| P518 an P571 nachtragen | 1 | 0 | 0 | `p518_neu` (direkt) |

Ohne QuickStatements, nur im Bericht: DE 141 Beginn = Umbenennung, 25 Items mit mehreren GND-Sätzen,
10 Wiedereröffnungen, 23 Umzüge im Freitext. Die P571-Löschungen vom 29.11. (`enrich`) sind schon
eingespielt; die neue Löschdatei enthält nur Fälle, die die alte Regel nicht erkannte.

### Schleswig-Holstein: Lübeck, Flensburg, Neumünster, Norderstedt, Schleswig, Husum, Rendsburg, Itzehoe (Lauf 24.12.2026)

`wplisten.parse_land_rows` erkennt für SH auch stadteigene Zeilenvorlagen („Denkmalliste Lübeck Tabellenzeile“), und
`fetch_land` folgt Teillisten wie „Liste der Kulturdenkmale der Lübecker Altstadt (A–D)“. Eingespielt wird nichts: Die
sicheren Aussagen liegen gebündelt in `out/2026-12-24/2026-12-24_statements_sicher_schleswig_holstein.txt` (acht Städte;
Bahnhofs-, Hotel- und Wohnplatz-Treffer ausgeschlossen). Die Neuanlagen sind von Hand kuratiert (die SH-Bezeichnungen sind meist Freitext ohne
Typ; die P31-Klasse wurde je Objekt gesetzt, nicht über `denkmal_typen.yaml`): 44 benennbare Einzelobjekte in
`2026-12-24_CREATE_<Q>_denkmale_frei_part01` (Lübeck 10, Flensburg 15, Husum 3, Rendsburg 13, Itzehoe 3). Wohnhäuser,
Kaufmannshöfe und namenlose Nebengebäude bleiben zurückgestellt; 6 Kandidaten fielen nach der Dublettenprüfung
(75 m + Volltextsuche) weg, z. B. Arsenal Rendsburg und Johannsen Rum in Flensburg.

### Schleswig-Holstein: 22 weitere Städte ab 15.000 Einwohnern (Lauf 24.12.2026, nichts eingespielt)

Elmshorn, Pinneberg, Wedel, Ahrensburg, Geesthacht, Reinbek, Bad Oldesloe, Kaltenkirchen, Quickborn, Heide, Bad Schwartau,
Schenefeld, Mölln, Uetersen, Glinde, Bad Segeberg, Eutin, Schwarzenbek, Preetz, Bargteheide, Neustadt in Holstein,
Bad Bramstedt. Sichere Aussagen gebündelt in `2026-12-24_statements_sicher_schleswig_holstein_rest.txt` (934 Zeilen).
Neuanlagen kuratiert: 15 Items in 8 Städten (`CREATE_<Q>_denkmale_frei_part01`); Zeilen ohne Objektnummer (`wp-…`,
Pinneberg) werden nie vorgeschlagen. Zwei Kandidaten fielen als Dubletten weg (Buntenskampschule Geesthacht, Kriegerdenkmal
Mölln).

### Lübeck: eigene Denkmalnummern sind keine P6102 (Korrektur 25.12.2026)

Die Hansestadt Lübeck führt eine eigene Denkmalliste (Vorlage „Denkmalliste Lübeck Tabellenzeile“). Deren `Id` ist
keine Objektnummer des Landesamts; die Nummern kollidieren mit Objektnummern anderer Orte (vor allem Eutin und Kreis
Ostholstein). Der Lauf vom 24.12. hatte deshalb 1.047 Lübecker Zeilen über P6102 fremden Items zugeordnet („vorhanden“)
und deren Bild, Commons-Kategorie, Anschrift und P1435 vorgeschlagen; außerdem 67 Lübecker Nummern als P6102 an
Lübecker Items und P6102 als Beleg. Seitdem liest `parse_land_rows` aus stadteigenen Vorlagen keine Nummer (Schlüssel
`wp-…`, Beleg Wikipedia-Liste). Korrektur: `out/2026-12-25/2026-12-25_denkmale_Q2843_luebeck_loeschen_part01.txt`
(763 Löschbefehle, nur Werte, die jetzt in Wikidata stehen) und danach `…_luebeck_referenz_neu_part01.txt` (86 Aussagen
der richtigen Items mit Wikipedia-Beleg statt P6102). Die anderen 29 Städte und Kiel: alle Zuordnungen über P6102 liegen in der Gemeinde.

## Berliner Kulturdenkmale (`berlin-denkmale`, seit 25.12.2026)

```bash
python -m glamsync berlin-denkmale
```

Der WFS „Denkmale“ des Landes (gdi.berlin.de, Lizenz dl-de/zero-2.0) enthält nur Nummer, Art und Fläche; 8.290 der
8.319 Objekte haben schon ein Item mit P2424. Ergänzt werden deshalb nur vorhandene Items, aus den 113 Wikipedia-Listen
„Liste der Kulturdenkmale in Berlin-…“ (`glamsync/berlin.py`): P6375 (Baudenkmale mit Hausnummer), P571 (nur ein
einzelnes Jahr am Anfang der Beschreibung), P18 (nur vorhandene Commons-Dateien, nur in einer Listenzeile verwendet),
P625. Zuordnung nur über die Nummer; Nummern an mehreren Items, Items mit mehreren Nummern und Zeilen, deren Koordinate
mehr als 300 m vom Item liegt, kommen nicht in die freien Dateien. Zeilen mit Bestandteilen (rowspan) liefern weder
Baujahr noch Bild, weil Beschreibung und Bild der ersten Unterzeile zu einem Teil gehören.

Lauf 25.12.2026: 8.275 Zeilen, 7.972 zugeordnet, 76 zu weit entfernt, 114 mehrdeutig, 72 ohne Item. Frei: P6375 4.619,
P571 1.160, P18 527, P625 1; Prüfdateien: P571 2.109 (Zeiträume, „um …“), P6375 51 (Klammerzusätze), P18 3. Nichts eingespielt.

## Sächsische Kulturdenkmale (`sachsen-denkmale`, seit 25.12.2026)

```bash
python -m glamsync sachsen-denkmale
```

Wie `berlin-denkmale`, für die rund 91.000 Items mit Objekt-ID des LfD Sachsen (P1708); Quelle sind die 1.421
Wikipedia-Listen mit der Vorlage „Denkmalliste Sachsen Tabellenzeile“ (`glamsync/sachsen.py`). Zusätzliche Gegenprobe:
Nennt das Wikidata-Feld der Zeile ein anderes Item, kommt der Fall in die Prüfdatei. Anschrift mit der Gemeinde aus P131
(Stufe mit Gemeindeschlüssel P439); Adressen in Klammern („(Flurstück …)“) entfallen. P571 nur, wenn Datierung-sort ein
einzelnes Jahr ist und die Datierung damit beginnt, ohne „ältere“, „Kern“, „Teil“.

Lauf 25.12.2026: 108.796 Zeilen, 103.724 Nummern; 86.517 zugeordnet, 792 Prüffälle (Abstand > 300 m oder abweichendes
Wikidata-Feld), 3.160 mehrdeutig, 13.255 Nummern ohne Item. Frei: P18 12.884, P625 3.296, P6375 1.893, P571 123;
Prüfdateien: P571 3.195, P6375 220, P18 152, P625 6. Nichts eingespielt.

### Neuanlagen (`sachsen-denkmale --neuanlagen N`, Pilot 25.12.2026)

```bash
python -m glamsync sachsen-denkmale --neuanlagen 100
```

Vorschläge (CREATE) für LfD-Nummern ohne Item, auch ohne veraltete P1708 – wie in Niedersachsen/Schleswig-Holstein
(`denkmale.create_block`, Landesprofil `Q1202`: P1708, P1435 Q19413851, Beleg Wikipedia-Liste). Ausgeschlossen:
historische Listenfassungen (Jahr im Titel), Zeilen mit `ehemalig`, Sachgesamtheiten und Denkmalschutzgebiete, Zeilen
ohne Koordinate, ohne Ort (Ort aus dem Listentitel, Gemeinde mit Schlüssel 14… eine oder zwei P131-Stufen darüber),
ohne Bild auf Commons und ohne Artikel, Bautyp ohne QID sowie Wohnhäuser/Gastronomie (`zurueckstellen`). Bautyp aus dem
Namenskern (`short_name`: Teil nach Doppelpunkt, ohne „(ehem.)“, bis Klammer, Komma, „mit“, „in geschlossener
Bebauung“; Werktitel in „…“ bleiben ganz); „Denkmal für die Gefallenen …“ → Kriegerdenkmal. Label nach der
Konvention; beschreibende Bezeichnungen (Gefallenendenkmale, „Zwei …“, „Vierseitige …“, > 60 Zeichen, sachsenweit
≥ 3 Mal) zählen nicht als Eigenname. Commonscat nur, wenn sie den Bautyp nennt und nur in dieser Zeile steht. P1810 mit
der vollen Listenbezeichnung, P361 zur Sachgesamtheit, wenn deren Nummer genau ein Item hat.

Artikel: Feld „Artikel“ oder Link am Namensanfang. Hat der Artikel ein Item, gibt es kein CREATE, sondern einen
P1708-Vorschlag für dieses Item (`P1708_Q1202_artikel_item_pruefen`). Dublettenprobe vor jedem Vorschlag: Items ohne
P1708 im Umkreis von 50 m (Namenswort gemeinsam oder ≤ 15 m), Item gleichen Labels im Ort, Artikel mit dem Label oder
„<Name> (<Gemeinde>)“ als Titel → Prüfdatei; sieht ein Umkreis-Item nach demselben Objekt aus (gemeinsames Namenswort,
Bautyp im Label ≤ 25 m oder gleiche Anschrift; nicht Orte, Straßen, Orgeln, Bahnhofs-Items, Einrichtungen, Bäume),
steht im Block zusätzlich eine auskommentierte P1708-Zeile für dieses Item.

Pilot 25.12.2026 (höchstens 3 je Gemeinde, Kirchen, Schulen, Rathäuser, Denkmale usw. zuerst): 69 frei, 31 Prüffälle
(13 mit P1708-Alternative), 6 Artikel mit Item. Sitelinks: keiner (alle verlinkten Artikel haben schon ein Item).
Nichts eingespielt.

Alle Kandidaten (`--neuanlagen 2000 --alle`, 25.12.2026, Dateien `…_CREATE_Q1202_denkmale_neu_*`, enthalten die
Pilotfälle): 690 Kandidaten → 473 frei, 137 Prüffälle (42 mit P1708-Alternative, immer Prüffall), 79 Artikel mit Item
(`P1708_Q1202_artikel_item_pruefen`). Frei: P18 473, P6375 352, P571 68, P373 37, P361 16; kein Sitelink. Labels mit
mehreren Hausnummern „3; 5“ → „3/5“, bleibt Label + Ort doppelt, kommt die LfD-Nummer dazu. Nichts eingespielt.

## Brandenburgische Baudenkmale (`brandenburg-denkmale`, seit 25.12.2026)

```bash
python -m glamsync brandenburg-denkmale                          # Ergänzungen für vorhandene Items
python -m glamsync brandenburg-denkmale --neuanlagen 100         # Pilot: höchstens 3 je Gemeinde
python -m glamsync brandenburg-denkmale --neuanlagen 3000 --alle # alle Kandidaten (…_denkmale_neu_*)
```

Abgleich von drei Beständen (`glamsync/brandenburg.py`):

- **Amtliche Denkmalliste des Landes Brandenburg** (Q1188463): eine PDF je Landkreis/kreisfreie Stadt auf
  [bldam-brandenburg.de](https://bldam-brandenburg.de/denkmalinformationen/denkmalliste/), Stand 01.01.2026.
  `glamsync/sources/bldam.py` lädt die 18 PDFs (Cache `cache/bldam/`, 30 Tage) und zerlegt Teil D „Bau- und
  Kunstdenkmale“ aus dem Layout-Text von `pypdf` (Spalten aus der Kopfzeile, auch mit sorbischem Ortsnamen;
  Folgezeilen setzen die Spalten fort, Silbentrennung wird aufgelöst, Einträge ohne Nummer „siehe Landkreis …“ fallen
  weg): 14.393 Nummern mit Ort, Gemeinde, Anschrift, Bezeichnung. Bodendenkmale, Grabungsschutzgebiete und
  Denkmalbereiche bleiben draußen.
- **Wikipedia-Listen** mit der Vorlage „Denkmalliste Brandenburg Tabellenzeile“ (434 Gemeindelisten): Koordinate,
  Bild, Commons-Kategorie, Artikel, Wikidata. Zeilen mit `Id-Anzeige` ≠ `Id` sind Teilobjekte der BLDAM-Datenbank
  (4.655 Nummern, nicht in der amtlichen Liste) und werden nicht verwendet.
- **Wikidata**: BLDAM-Objekt-ID P2081 (Stand 25.12.2026: 4.458 Nummern; 4.336 davon amtlich, 10.057 amtliche Nummern
  ohne Item, 122 Wikidata-Nummern nicht in der amtlichen Liste → Bericht, Status `nicht_amtlich`).

Ergänzungen (Gegenprobe wie Sachsen/Berlin: Item > 300 m von der Listenkoordinate oder Wikidata-Feld nennt ein
anderes Item → Prüfdatei; Nummern an mehreren Items oder Items mit mehreren Nummern → nur Bericht):
P18 (Bild nur in einer Zeile, auf Commons vorhanden), P625 (Beleg Wikipedia-Liste), P6375 aus der **amtlichen**
Anschrift „Straße Nr., <Gemeinde>“ (nur eine Hausnummer bzw. Nummernfolge, ohne Komma, Klammer, „und“; Beleg
S248 Q1188463 + S2081), P2081 für Items, die das Wikidata-Feld einer Zeile nennt (`P2081_Q1208_liste_wikidata_*`,
Beleg Wikipedia-Liste; Prüffall bei vorhandener P2081, > 300 m, ohne Koordinate, mehreren Zeilen oder Klasse Ort,
Organisation u. ä.).

Lauf 25.12.2026: 4.202 zugeordnet, 78 Prüffälle, 56 mehrdeutig. Frei: P6375 1.432, P18 244, P625 239, P2081 38;
Prüfdateien: P2081 11, P18 5, P625 1. Freie Dateien ohne Kommentarzeilen. Nichts eingespielt.

Neuanlagen wie `sachsen-denkmale --neuanlagen` (Landesprofil `Q1208`: P2081, P1435 Q85101354 „Baudenkmal in
Brandenburg“ mit P2868 und P1810 = volle amtliche Bezeichnung; Beleg der Aussagen außer P625/P18 die Denkmalliste mit
S2081). Kandidaten: amtliche Nummern ohne Item (alle Ränge) mit Wikipedia-Zeile, Koordinate, Bild auf Commons oder
Artikel, Bautyp mit QID, nicht zurückgestellt (Wohnhaustypen, Gastronomie), keine Sammeleinträge („Alle Windmühlen
…“). Name und Anschrift aus der amtlichen Liste. P131 = Ortsteil (Item mit P131 Gemeinde und dem Ortsnamen der
Liste, Ortsteil oder Siedlung), sonst die Gemeinde; Gemeinde über Label, Alias oder dewiki-Titel in Varianten
(„Bad Freienwalde (Oder)“ = „Bad Freienwalde“, „Fürstenwalde/Spree“, „Märkisch-Linden“) und eindeutig über den
Kreisschlüssel (AGS 12051 … 12073, „Mittenwalde“ LDS/UM). Beschreibung und Anschrift mit dem amtlichen
Gemeindenamen. Dublettenprobe und P2081-Alternativen wie in Sachsen (`P2081_Q1208_artikel_item_pruefen`).
Brandenburg-Bautypen in `config/denkmal_typen.yaml` ergänzt (Gehöft, Gutsanlage, Wegweiser, Chausseehaus, Bock-/
Holländerwindmühle, Sowjetisches Ehrenmal …; QIDs über die dewiki-Artikel; „gehöft“ zählt als Wortende-Typ);
Amtsgericht und Bahnhof bewusst ohne QID (Institution bzw. Betriebsstelle).

Pilot 25.12.2026 (`--neuanlagen 100`): 2.325 Kandidaten (4.453 zurückgestellt, 1.427 Bautyp ohne QID, 1.122 ohne
Bild/Artikel, 528 ohne Wikipedia-Zeile, 179 ohne Koordinate) → 81 frei, 19 Prüffälle (5 mit P2081-Alternative),
15 Artikel mit Item. Nichts eingespielt.

## Kulturdenkmale in Sachsen-Anhalt (`sachsen-anhalt-denkmale`, seit 25.12.2026)

```bash
python -m glamsync sachsen-anhalt-denkmale                          # Ergänzungen + P9148 aus dem Wikidata-Feld
python -m glamsync sachsen-anhalt-denkmale --neuanlagen 100         # Pilot: höchstens 3 je Gemeinde
python -m glamsync sachsen-anhalt-denkmale --neuanlagen 8000 --alle # alle Kandidaten (…_denkmale_neu_*)
```

Kulturdenkmal-ID Sachsen-Anhalt P9148 (Stand 25.12.2026: 5.385 Nummern). Quelle sind die 371 Wikipedia-Listen mit der
Vorlage „Denkmalliste Sachsen-Anhalt Tabellenzeile“ (rund 36.000 Nummern); sie beruhen auf dem Denkmalverzeichnis, das
nur als Antwort auf Kleine Anfragen im Landtag veröffentlicht ist (Drs. 6/3905 von 2015, Nachträge Drs. 7/5874 von
2020). Das Denkmalinformationssystem des Landesamts ist kein offener Datensatz, eine amtliche Gegenprobe wie in
Brandenburg gibt es daher nicht.

Ablauf über `sachsen.run`/`sachsen.create` mit Landesprofil (`sachsen.Profil`; Sachsen = `SN`, Sachsen-Anhalt =
`sachsenanhalt.ST`: P9148, Gemeindeschlüssel 15…, P1435 Q85102127, Beleg Wikipedia-Liste). Besonderheiten
(`glamsync/sachsenanhalt.py`): IDs mit Leerzeichen („094 06227“) werden normalisiert; 11- oder 14-stellige Nummern
sind Teilobjekte. Ortsteil aus dem Feld oder der letzten Abschnittsüberschrift vor der Zeile („=== [[Osternienburg]]
===“); P131 nur dann auf den Ortsteil, wenn ein Ortsteil-/Siedlungs-Item mit dem Namen in der Gemeinde eindeutig
ist (gilt jetzt auch in Sachsen für Gemeindelisten). Listentitel: Unterseiten („Halle (Saale)/Altstadt“ → Halle),
„im Stadtteil …“, Straßenlisten „Breite Straße (Wernigerode)“, Begriffsklärung „Huy“ → „Huy (Gemeinde)“.
Neuanlagen nur für Ausweisungsart Baudenkmal oder Kleindenkmal mit achtstelliger Nummer, nicht für Sammelzeilen
(„Denkmale“, „Grabsteine“ …); geteilte Commons-Kategorien werden kein Label (auch Sachsen, Brandenburg). P9148 für
Items, die das Wikidata-Feld einer Zeile nennt (`P9148_Q1206_liste_wikidata_*`). Freie Dateien von `run`/`create`
haben seit 25.12.2026 keine Kommentarzeilen mehr (auch Sachsen). Sachsen-Anhalt-Bautypen in
`config/denkmal_typen.yaml` ergänzt (Ackerbürger-/Kaufmanns-/Tagelöhnerhaus zurückgestellt, Distanzstein, Mühlenhof,
Taubenturm, Stellwerk …).

Lauf 25.12.2026: 5.170 zugeordnet, 72 Prüffälle, 72 mehrdeutig, 30.637 Nummern ohne Item. Frei: P6375 2.251, P18 1.361,
P625 1.347, P571 309, P9148 147; Prüfdateien: P571 245, P6375 62, P9148 39, P18 5, P625 2. Sammeldatei
`2026-12-25_statements_sachsen_anhalt_denkmale_frei` (5.415). Neuanlagen: 6.330 Kandidaten (7.992 zurückgestellt,
7.259 ohne Bild/Artikel, 3.661 andere Ausweisungsart, 2.287 Teilobjekte, 1.607 Bautyp ohne QID, 1.124 ohne
Koordinate, 375 ohne Ort); Pilot 78 frei, 22 Prüffälle (12 mit P9148-Alternative), 19 Artikel mit Item. Nichts
eingespielt.

## Baudenkmäler in Bayern (`bayern-denkmale`, seit 25.12.2026)

```bash
python -m glamsync bayern-denkmale            # Ergänzungen + P4244 aus dem Wikidata-Feld
python -m glamsync bayern-denkmale --amtlich  # Baujahr (P571) und Abgleich mit der amtlichen Denkmalliste (BLfD-PDFs)
```

Aktennummer des BLfD P4244 (D-x-xx-xxx-n; E-… Ensembles, D-x-xxxx-xxxx Bodendenkmäler), P1435 Q17297633. Wikidata
kennt rund 165.000 Aktennummern, fast alle mit Koordinate und P131, aber nur 66.000 mit Bild und 4.300 mit Baujahr.
Quellen: die 2.301 Wikipedia-Listen mit „Tabellenzeile Baudenkmal Bayern“ bzw. „Denkmalliste Bayern Tabellenzeile“
(Nummer, Bezeichnung, Adresse, NS/EW – „x“ = keine Koordinate –, Bild, Artikel, Wikidata, Commonscat, Ortsteil) und
die amtliche Denkmalliste des BLfD als PDF je Gemeinde (`geodaten.bayern.de/denkmal_static_data/externe_denkmalliste/
pdf/denkmalliste_merge_<Gemeindeschlüssel ohne 09>.pdf`, Stand je Gemeinde verschieden). `glamsync/sources/blfd.py` lädt die PDFs
(Cache `cache/blfd/`, 60 Tage; leere Datei = 404) und zerlegt sie in Einträge (Aktennummer, Adresse nur mit
Hausnummer, Beschreibung).

`run` = `sachsen.run` mit dem Profil `bayern.BY` (P18, P625, P6375; Gegenprobe Abstand/Wikidata-Feld) und P4244 für
Items, die das Wikidata-Feld einer Zeile nennt. Ensembles bekommen keine Bilder/Koordinaten aus den Listen (eine Zeile,
viele Gebäude), deshalb nur D-Nummern. `--amtlich`: Baujahr aus der amtlichen Beschreibung, frei nur, wenn der
Hauptabschnitt vor dem ersten „;“ mit einem einzelnen Jahr endet und keine Bauphasen nennt („Jh.“, „im Kern“, „Umbau“,
„erweitert“ …); „wohl“, „um“, „bez.“, Zeiträume → Prüfdatei (`P571_Q980_denkmale_amtlich_*`, Beleg S248 Q812203 +
S4244). Bericht `denkmale_amtlich_bericht_Q980.csv`: amtliche Nummern ohne Item, Wikidata-Nummern geladener Gemeinden,
die nicht (mehr) in der amtlichen Liste stehen. Commons-Abfragen in Stücken (HTTP 414 bei langen Titellisten).

Lauf 25.12.2026: 107.499 zugeordnet, 1.464 Nummern ohne Item. `--amtlich`: 2.174 von 2.230 Gemeinde-PDFs geladen
(Stand je Gemeinde 09.09.–Dezember 2026), 108.287 Baudenkmäler, 50.612 Bodendenkmäler, 877 Ensembles; 1.109 amtliche
Baudenkmäler ohne Item, 117 mehrdeutig, 6.614 Wikidata-Nummern nicht (mehr) in der amtlichen Liste (nur Bericht).
P571 frei 8.985 (Stichprobe von 12 gegen den amtlichen Text ohne Fehler), Prüfdatei 25.031. Sammeldatei
`2026-12-25_statements_bayern_denkmale_frei` (28.150: P18 17.952, P571 8.985, P625 994, P6375 202, P4244 17). Nichts
eingespielt.

## Kulturdenkmale in Thüringen (`thueringen-denkmale`, seit 25.12.2026)

```bash
python -m glamsync thueringen-denkmale
```

Thüringen hat keine Denkmal-ID auf Wikidata (nur P14858 Archivportal), und das TLDA veröffentlicht keine landesweite
Denkmalliste (nur einzelne Städte, etwa Erfurt als PDF; Kreislisten nur auf Anfrage bei den unteren
Denkmalschutzbehörden). Quelle sind die 700 Wikipedia-Listen mit „Denkmalliste Thüringen Tabellenzeile“ (31.104
Zeilen, nur 1.831 mit einer Nummer, 4.371 mit Wikidata-Feld, 25.932 mit Koordinate, 14.064 mit Bild). Auf Wikidata
tragen rund 2.900 Items P1435 Q85192701 „Kulturdenkmal in Thüringen“.

Zuordnung (`glamsync/thueringen.py`) nur über das Wikidata-Feld der Zeile (frei, wenn die Gegenprobe passt) oder den
Artikel der Zeile mit Item (immer Prüfdatei). Gegenprobe: Item nur in einer Zeile, Item in Thüringen (P131 bis vier
Stufen; ohne P131 genügt die Item-Koordinate höchstens 300 m von der Liste), keine Orts-, Personen-, Organisations-
oder Bahnhofsklasse (P31), Abstand Liste ↔ Item höchstens 300 m, Wikidata-Feld und Artikel nennen nicht verschiedene
Items. Vorschläge: P1435 Q85192701 (wenn noch nicht vorhanden), P18, P625, P6375 (erste Adresszeile ohne Flurstück +
Gemeinde), P571 wie Sachsen; „Datierung“ ist in der Vorlage nicht definiert und nennt oft Sanierungen („Ernestiner
Hof“ Meiningen: 1767 erbaut, Datierung 2011), daher Jahre ab 1990 immer Prüfdatei. Beleg Wikipedia-Liste. Keine
Neuanlagen: ohne Nummer fehlt der Schlüssel für die Dublettenprüfung.

Lauf 25.12.2026: 3.858 Zeilen frei zugeordnet, 265 Prüffälle (235 nur über den Artikel), 656 verworfen (meist Item in
mehreren Zeilen), 26.325 Zeilen ohne Item. Frei: P1435 1.410, P6375 1.399, P18 61, P625 48, P571 30; Prüfdateien:
P6375 208, P1435 176, P571 124, P18 15, P625 4. Sammeldatei `2026-12-25_statements_thueringen_denkmale_frei` (2.948).
Nichts eingespielt.
