"""Kommandozeile: python -m glamsync {fetch,compare,export-qs,registry (isil, mure, gnd, iccu, ape),export-mnm,labels,descriptions,enrich,gnd-daten,locations,kontakte,dubletten,websites,einwohner,cities,persons,organisations,tuerkei,tuerkei-einwohner,forschung,register-ergaenzen,eingespielt,ror,unternehmen,kennzahlen,denkmale,berlin-denkmale,sachsen-denkmale,brandenburg-denkmale,sachsen-anhalt-denkmale,bayern-denkmale,thueringen-denkmale,scientists} …"""

from __future__ import annotations

import argparse
import logging
import re
import sys

from . import descriptions, export, pipeline, register_fill, ror
from .http import CachedClient
from .normalize import PROPERTIES


SUB_HELP = "Wikidata: P31/P279* einschließlich Unterklassen (Standard); --no-subclasses = nur direkte P31"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="glamsync", description="Abgleich Europeana/DDB ↔ Wikidata (nur Vorschläge, schreibt nie in Wikidata)")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--no-cache", action="store_true", help="HTTP-Cache ignorieren (Antworten werden neu geschrieben)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="Daten einer Quelle abrufen und unter data/ speichern")
    f.add_argument("--source", required=True, choices=["europeana", "ddb", "wikidata", "gnd", "ror"],
                   help="gnd = lokale Tabelle aus dem GND-Dump erzeugen (GND_DUMP_PATH); "
                        "ror = neuesten ROR-Dump von Zenodo laden, falls neuer als der lokale")
    f.add_argument("--country", default="Q183")
    f.add_argument("--types", default="museum,library,archive")
    f.add_argument("--subclasses", action=argparse.BooleanOptionalAction, default=True, help=SUB_HELP)
    f.add_argument("--rebuild", action="store_true", help="gnd: Tabelle auch dann neu erzeugen, wenn sie aktuell ist")

    c = sub.add_parser("compare", help="Abgleich durchführen, Bericht und Zusammenfassung schreiben")
    c.add_argument("--country", default="Q183")
    c.add_argument("--types", default="museum,library,archive")
    c.add_argument("--sources", default="europeana,ddb")
    c.add_argument("--limit", type=int, help="Trockenlauf: max. N Einrichtungen je Quelle")
    c.add_argument("--subclasses", action=argparse.BooleanOptionalAction, default=True, help=SUB_HELP)

    e = sub.add_parser("export-qs", help="QuickStatements aus dem letzten Abgleich schreiben")
    e.add_argument("--property", default="all", choices=PROPERTIES + ["all"])
    e.add_argument("--action", default="all", choices=["new", "fix", "delete", "all"],
                   help="new = ergänzen, fix = Formatkorrektur, delete = ungültige Werte löschen")
    e.add_argument("--date", help="Datum des Abgleichs (Standard: heute bzw. letzter)")
    e.add_argument("--country", default="Q183", help="Land des Abgleichs (Standard: Q183)")

    r = sub.add_parser("registry", help="Abgleich mit Registern ohne Wikidata-Link (Name + Website)")
    r.add_argument("--source", required=True, choices=["isil", "mure", "gnd", "iccu", "ape", "libris"],
                   help="isil = Deutsche ISIL-Agentur (P791), mure = Museen in Österreich (P7917), "
                        "gnd = GND-Dump Körperschaften (P227: Kandidaten nach Name + Ort, Mix'n'match), "
                        "iccu = Anagrafe delle biblioteche italiane (P791, Italien), "
                        "ape = Archives Portal Europe (P7764, europaweit; braucht APE_API_KEY), "
                        "libris = LIBRIS Biblioteksdatabasen (P13421, Schweden). "
                        "iccu/ape/libris schlagen neue Items nur vor (Mix'n'match, auskommentierte Prüfdatei)")
    r.add_argument("--country", help="Q183 (DE, Standard), Q40 (AT), Q39 (CH); mure nur Q40, iccu nur Q38, "
                                     "libris nur Q34, ape ohne Land (europa)")
    r.add_argument("--types", help="Kandidaten-Pool (Standard: isil = museum,library,archive; mure = museum; "
                                   "iccu/libris = library,archive,museum; ape ohne Pool)")
    r.add_argument("--subclasses", action=argparse.BooleanOptionalAction, default=True, help=SUB_HELP)
    r.add_argument("--limit", type=int, help="gnd: Trockenlauf mit max. N Einrichtungen")
    r.add_argument("--rebuild", action="store_true", help="gnd: Tabelle aus dem Dump neu erzeugen")
    r.add_argument("--include-historical", action="store_true",
                   help="gnd: auch aufgelöste Einrichtungen und frühere Namensformen suchen und exportieren")

    mn = sub.add_parser("export-mnm", help="Mix'n'match-CSV aus dem letzten GND-Abgleich (je Typ und Land)")
    mn.add_argument("--country", default="Q183", help="Q183 (DE inkl. DDR), Q40 (AT), Q39 (CH)")
    mn.add_argument("--date", help="Datum des Abgleichs (Standard: letzter)")
    mn.add_argument("--include-historical", action="store_true",
                    help="auch aufgelöste Einrichtungen und frühere Namensformen (mit Zeitraum in der Beschreibung)")

    lb = sub.add_parser("labels", help="Labels als QuickStatements: deutsche aus der GND, mul/en für Museen/Bibliotheken/Archive in Europa")
    lb.add_argument("--source", required=True, choices=["gnd", "wikidata", "firmen"],
                    help="gnd = deutsche Labels, Beschreibungen, Aliase; wikidata = mul-Label (Name der "
                         "Landessprache) und en-Label für Items ohne mul und en; firmen = mul-Label für Items "
                         "mit LEI ohne mul und de (Abgleich mit GLEIF)")
    lb.add_argument("--country", help="gnd: Q183 (DE inkl. DDR, Standard), Q40 (AT), Q39 (CH); "
                                      "wikidata: europa (Standard), ein Land (Q183) oder Liste (Q183,Q40); "
                                      "firmen: ein Land oder Liste (Standard Q35)")
    lb.add_argument("--types", default="museum,library,archive",
                    help="nur wikidata; denkmal = Kulturdenkmale (P1435) eines Staats, z. B. --country Q40")
    lb.add_argument("--rebuild", action="store_true", help="gnd: GND-Tabelle aus dem Dump neu erzeugen")

    de = sub.add_parser("descriptions", help="Deutsche Beschreibungen „<Art> in <Ort>, <Land>“ für Museen, "
                                            "Bibliotheken und Archive: fehlende ergänzen, generische schärfen")
    de.add_argument("--country", default="Q183", choices=list(descriptions.COUNTRIES),
                    help="Q183 (DE), Q40 (AT), Q39 (CH), Q142 (FR), Q38 (IT), Q31 (BE), Q55 (NL), Q29 (ES), "
                         "Q36 (PL), Q35 (DK)")
    de.add_argument("--types", default="museum,library,archive",
                    help="denkmal = Kulturdenkmale (P1435) statt Einrichtungen (glamsync/denkmal_texte.py)")

    en = sub.add_parser("enrich", help="Ergänzungen aus der GND für Items mit P227: P214, P213, P131, P31")
    en.add_argument("--source", required=True, choices=["gnd"])
    en.add_argument("--country", default="Q183", help="Q183 (DE inkl. DDR), Q40 (AT), Q39 (CH)")

    gd = sub.add_parser("gnd-daten", help="Gründung (P571), Auflösung (P576) und Zeitraum an P227 aus der GND – "
                                          "gedeutet nach Vorgänger/Nachfolger (Umbenennung, Fusion, Teilung)")
    gd.add_argument("--country", default="Q183", help="Q183 (DE inkl. DDR), Q40 (AT), Q39 (CH)")

    lo = sub.add_parser("locations", help="Ort (P625, P131, P6375, P281) für Items mit deutscher ISIL aus dem "
                                          "ISIL-Verzeichnis prüfen und ergänzen")
    lo.add_argument("--country", default="Q183", choices=["Q183"], help="zunächst nur Q183")

    ko = sub.add_parser("kontakte", help="Telefon (P1329) und E-Mail (P968) für Items mit deutscher ISIL aus dem "
                                         "ISIL-Verzeichnis prüfen und ergänzen (Öffnungszeiten nur im Bericht)")
    ko.add_argument("--country", default="Q183", choices=["Q183"], help="zunächst nur Q183")

    du = sub.add_parser("dubletten", help="Dubletten-Verdacht: Hinweise aus compare-Bericht und mehrfach "
                                          "vergebenen Werten (ISIL, DDB-ID, GND) je Item-Paar zusammenführen")
    du.add_argument("--country", default="Q183", choices=list(pipeline.DUPLICATE_PREFIX),
                    help="Q183 (DE), Q40 (AT), Q39 (CH)")

    ws = sub.add_parser("websites", help="P856 (Website) aus ISIL-Register, GND, Museen in Österreich, Europeana "
                                         "und DDB für Items ohne Website – mit Linkprüfung")
    ws.add_argument("--country", default="Q183", choices=list(pipeline.WEBSITE_COUNTRIES),
                    help="Q183 (DE inkl. DDR), Q40 (AT), Q39 (CH)")
    ws.add_argument("--types", default="museum,library,archive")
    ws.add_argument("--limit", type=int, help="Trockenlauf: höchstens N Items mit Quell-Adresse")

    st = sub.add_parser("cities", help="Städte: Europeana-Orte ↔ Wikidata (P7704 place/…), über sameAs")
    st.add_argument("--country", default="europa",
                    help="europa (Standard: alle souveränen Staaten Europas), ein Land (Q183) oder Liste (Q183,Q40)")
    st.add_argument("--class", dest="city_class", default=pipeline.BIG_CITY,
                    help="Wikidata-Klasse der Städte (Standard: Q1549591 Großstadt)")
    st.add_argument("--min-population", type=int, default=100_000,
                    help="zusätzlich jede Stadt (Q515) ab dieser Einwohnerzahl (Standard: 100000)")
    st.add_argument("--subclasses", action=argparse.BooleanOptionalAction, default=True, help=SUB_HELP)
    st.add_argument("--from-europeana", action="store_true",
                    help="alle europäischen Städte/Gemeinden mit Objekten in Europeana, ohne Einwohnergrenze "
                         "(--country/--class/--min-population werden ignoriert)")
    # Objektzahlen der Orte stammen aus der Europeana-Suche, s. sources/places.search_count
    st.add_argument("--only-population", action="store_true",
                    help="--min-population gilt auch für die Städteklasse (Dateien erhalten den Zusatz _ab<N>k)")

    pe = sub.add_parser("persons", help="Personen: Europeana-Agents ↔ Wikidata (P7704 agent/…, P227)")
    pe.add_argument("--gnd", action="store_true",
                    help="auch P227 vorschlagen: Items ohne GND suchen und über lobid prüfen (langsam, selten ergiebig)")

    ew = sub.add_parser("einwohner", help="Einwohnerzahlen (P1082) für Gemeinden in DE und AT aus amtlichen "
                                          "Quellen – nur QS-Entwürfe")
    ew.add_argument("qids", nargs="*", help="QIDs, z. B. Q4122 Q483522")
    ew.add_argument("--name", default="", help="Zusatz im Dateinamen, z. B. NDS")
    ew.add_argument("--file", help="Datei mit QIDs (beliebig getrennt, Zeilen mit '#' werden übergangen)")
    ew.add_argument("--abstand", type=int, default=0, metavar="JAHRE",
                    help="nur Jahre mit mindestens JAHRE Abstand zu vorhandenen und schon vorgeschlagenen "
                         "Einträgen vorschlagen (z. B. 2); die übrigen stehen als zurückgestellt im Bericht")

    og = sub.add_parser("organisations", help="Organisationen europaweit: Europeana ↔ Wikidata (P7704 organisation/…)")
    og.add_argument("--no-candidates", action="store_true",
                    help="nur Stufe 1 (sameAs); keine Kandidatensuche über Website/GND/VIAF/ISNI")

    fo = sub.add_parser("forschung", help="Universitäten und Forschungsinstitute (DE/AT/CH): P571/P576, ROR, "
                                          "Labels, Beschreibungen, Website, Sitz – nur Dateien")
    fo.add_argument("--country", default="Q183", help="Q183 (DE inkl. DDR), Q40 (AT), Q39 (CH)")
    fo.add_argument("--gnd-suche", action="store_true",
                    help="nur P227-Vorschläge für Items ohne GND (Länder kommagetrennt, ein Durchgang durch den Dump)")
    rf = sub.add_parser("register-ergaenzen", help="Vorhandene Items aus einem Register ergänzen (P856, P281, P625, "
                                                   "P6375, P131), Zuordnung nur über die Kennung – nur Dateien")
    rf.add_argument("--source", default="iccu", choices=["iccu", "libris"],
                    help="iccu = Anagrafe delle biblioteche italiane (ISIL, Italien); "
                         "libris = LIBRIS Biblioteksdatabasen (Sigel P13421, Schweden)")

    ro = sub.add_parser("ror", help="ROR-Dump ↔ Wikidata: P6782, ISNI, Funder-ID, GRID, Website, Gründung, "
                                    "übergeordnet, Nachfolger – nur Dateien")
    ro.add_argument("--country", default="Q183,Q40,Q39",
                    help="Land-QID oder Liste (Standard DE, AT, CH; DE inkl. DDR)")
    ro.add_argument("--felder", default=",".join(ror.FIELDS),
                    help="Auswahl aus " + ",".join(ror.FIELDS) + " (P1366 schließt P1365 ein)")
    un = sub.add_parser("unternehmen", help="Unternehmen mit Technik-, Wissenschafts- oder GLAM-Bezug ↔ GLEIF: "
                                            "LEI, rechtlicher Name, Rechtsform, Mutter, Auflösung – nur Dateien")
    un.add_argument("--country", default="Q183", help="Land-QID oder Liste (Q183,Q40)")
    un.add_argument("--felder", default="P1278,P1448,P1454,P749,P576",
                    help="Auswahl aus P1278, P1448, P1454, P749, P576 (P576 schließt P1366 ein)")
    un.add_argument("--bezug", default="wissenschaft,technik,glam,kennung",
                    help="Auswahl aus wissenschaft, technik, glam, kennung (ISIN/BIC → LEI)")
    un.add_argument("--limit", type=int, help="Trockenlauf mit höchstens N Unternehmen je Land")
    un.add_argument("--namensuche", action="store_true",
                    help="P1278 auch über Name + Sitz suchen (GLEIF-Volltextsuche, nur Prüfdatei)")
    kz = sub.add_parser("kennzahlen", help="Umsatz (P2139) und Mitarbeiterzahl (P1128) aus ESEF-Jahresberichten "
                                           "(filings.xbrl.org, Zuordnung über die LEI) – nur Dateien")
    kz.add_argument("--country", default="Q35", help="Land-QID oder Liste (Q35,Q34); für Q183 hat die Quelle keine Berichte")
    kz.add_argument("--felder", default="P2139,P1128", help="Auswahl aus P2139, P1128")
    kz.add_argument("--bezug", default="wissenschaft,technik,glam,kennung",
                    help="Pool wie bei unternehmen: Auswahl aus wissenschaft, technik, glam, kennung")
    kz.add_argument("--alle", action="store_true", help="alle Items des Landes mit LEI statt des Unternehmen-Pools")
    kz.add_argument("--limit", type=int, help="Trockenlauf mit höchstens N Items mit ESEF-Berichten je Land")
    tk = sub.add_parser("tuerkei", help="Museen, Bibliotheken, Archive in der Türkei: Lmul, Dde; für Museen "
                                        "auch P137 (Liste der Privatmuseen), P6375 (muze.gov.tr)")
    tk.add_argument("--teile", default="lmul,dde,p137,p6375",
                    help="Auswahl aus lmul, dde, p137, p6375; dazu kreise, doerfer, mahalle (Dde/Lmul; Mahalle nur Lmul)")
    tk.add_argument("--orte-teile", default="dde,lmul", help="für kreise/doerfer: Auswahl aus dde, lmul")
    tk.add_argument("--gattungen", default="museen,bibliotheken,archive",
                    help="Auswahl aus museen, bibliotheken, archive (P137/P6375 nur museen)")

    te = sub.add_parser("tuerkei-einwohner", help="Einwohnerzahlen (P1082) türkischer Mahalle und Dörfer aus einer "
                                                  "TÜİK-Datei (data/einwohner/tr/), Zuordnung über P12883/P13588")
    te.add_argument("--teile", default="mahalle", help="Auswahl aus mahalle, doerfer")
    te.add_argument("--file", help="Excel-Datei (Standard: neueste unter data/einwohner/tr/)")

    eg = sub.add_parser("eingespielt", help="Nach dem Einspielen: QuickStatements-Dateien live gegen Wikidata prüfen "
                                            "(angekommen, teilweise, fehlt, Weiterleitung) – nur Bericht")
    eg.add_argument("--datum", default=None, help="Ordner out/<datum>, auch Liste oder 'alle' (Standard: heute)")
    eg.add_argument("--muster", default="", help="Namensteile, die im Dateinamen vorkommen müssen, z. B. "
                                                 "libris oder P281,iccu (Komma = alle)")
    eg.add_argument("--mit-pruefen", action="store_true",
                    help="auch Prüfdateien: auskommentierte Befehle (von Hand freigegeben?) getrennt zählen")
    eg.add_argument("--cache-minuten", type=int, default=0,
                    help="Wikidata-Antworten jünger als N Minuten aus dem Cache nehmen (Fortsetzen nach Abbruch)")
    sx = sub.add_parser("sachsen-denkmale", help="Sächsische Kulturdenkmale (P1708): Bild, Koordinate, Anschrift, Baujahr aus "
                                                 "den Wikipedia-Listen für vorhandene Items (glamsync/sachsen.py)")
    sx.add_argument("--neuanlagen", type=int, default=0,
                    help="stattdessen bis zu N Neuanlage-Vorschläge (CREATE) für LfD-Nummern ohne Item")
    sx.add_argument("--alle", action="store_true",
                    help="mit --neuanlagen: ohne Begrenzung je Gemeinde (sonst höchstens 3, Pilot), Dateien …_denkmale_neu_*")
    by = sub.add_parser("bayern-denkmale", help="Baudenkmäler in Bayern (P4244): Bild, Koordinate, Anschrift, P4244 aus den "
                                                "Wikipedia-Listen für vorhandene Items (glamsync/bayern.py)")
    by.add_argument("--amtlich", action="store_true",
                    help="stattdessen Baujahr (P571) aus der amtlichen Denkmalliste (BLfD-PDF je Gemeinde) und Abgleich")
    sa = sub.add_parser("sachsen-anhalt-denkmale", help="Kulturdenkmale in Sachsen-Anhalt (P9148): Bild, Koordinate, Anschrift, "
                                                        "Baujahr, P9148 aus den Wikipedia-Listen (glamsync/sachsenanhalt.py)")
    sa.add_argument("--neuanlagen", type=int, default=0,
                    help="stattdessen bis zu N Neuanlage-Vorschläge (CREATE) für Listennummern ohne Item")
    sa.add_argument("--alle", action="store_true",
                    help="mit --neuanlagen: ohne Begrenzung je Gemeinde (sonst höchstens 3, Pilot), Dateien …_denkmale_neu_*")
    bb = sub.add_parser("brandenburg-denkmale", help="Brandenburgische Baudenkmale (P2081): Abgleich amtliche Denkmalliste "
                                                     "(BLDAM-PDFs) ↔ Wikipedia-Listen ↔ Wikidata; Bild, Koordinate, Anschrift, "
                                                     "P2081 für vorhandene Items (glamsync/brandenburg.py)")
    bb.add_argument("--neuanlagen", type=int, default=0,
                    help="stattdessen bis zu N Neuanlage-Vorschläge (CREATE) für amtliche Nummern ohne Item")
    bb.add_argument("--alle", action="store_true",
                    help="mit --neuanlagen: ohne Begrenzung je Gemeinde (sonst höchstens 3, Pilot), Dateien …_denkmale_neu_*")
    sub.add_parser("thueringen-denkmale", help="Thüringer Kulturdenkmale (ohne ID): P1435, Bild, Koordinate, Anschrift, Baujahr "
                                               "aus den Wikipedia-Listen für Items im Wikidata-Feld/Artikel (glamsync/thueringen.py)")
    sub.add_parser("berlin-denkmale", help="Berliner Kulturdenkmale (P2424): Anschrift, Baujahr, Bild, Koordinate aus den "
                                           "Wikipedia-Listen für vorhandene Items (glamsync/berlin.py)")
    dm = sub.add_parser("denkmale", help="Baudenkmale einer Gemeinde in Niedersachsen (Denkmalatlas, P7900), Schleswig-Holstein "
                                         "(Wikipedia-Listen, P6102) oder dem Saarland (Wikipedia-Listen, ohne ID) "
                                         "und ihre GLAM-Einrichtungen (ISIL) ↔ Wikidata")
    dm.add_argument("--gemeinde", default="Q4122", help="QID der Gemeinde (Standard: Wolfenbüttel)")
    dm.add_argument("--teile", default="denkmale,glam", help="Auswahl aus denkmale, glam")
    dm.add_argument("--ohne-osm", action="store_true",
                    help="OpenStreetMap nicht abfragen (sonst: Verknüpfungen über heritage:ref + wikidata und OSM-Kennungen "
                         "P11693/P10689/P402)")
    dm.add_argument("--keine-neuanlage", action="store_true", help="keine CREATE-Vorschläge für Denkmale ohne Item")
    dm.add_argument("--ids-from", choices=("auto", "wikipedia", "oai"), default="auto",
                    help="Startliste der ADABweb-IDs: Wikipedia-Listen, dazu OAI-Vollabzug des Denkmalatlas "
                         "(auto: wenn weniger als die Hälfte der Listenzeilen eine ID trägt, z. B. Braunschweig)")

    from .scientists import cli as scientists_cli

    scientists_cli.register(sub)

    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    client = CachedClient(use_cache=not args.no_cache)

    if args.cmd == "scientists":
        return scientists_cli.run(args, client)
    if args.cmd == "fetch":
        types = pipeline.parse_types(args.types)
        if args.source == "gnd":
            st = pipeline.gnd_table(args.rebuild)
            print(f"GND-Tabelle: {st.get('einrichtungen', 0)} Museen/Bibliotheken/Archive "
                  f"aus {st.get('datensaetze', 0)} Datensätzen, defekt: {st.get('defekt_knoten', 0)}")
            return
        if args.source == "ror":
            path, new = ror.fetch_dump(client)
            print(("Neu geladen: " if new else "Schon aktuell: ") + str(path))
            return
        if args.source == "europeana":
            n = len(pipeline.fetch_europeana(client))
        elif args.source == "ddb":
            n = len(pipeline.fetch_ddb(client, types, None))
        else:
            n = sum(len(v) for v in pipeline.fetch_wikidata(client, args.country, types, args.subclasses).values())
        print(f"{n} Datensätze gespeichert.")
    elif args.cmd == "compare":
        s = pipeline.compare(client, args.country, pipeline.parse_types(args.types), args.limit,
                             args.subclasses, tuple(x.strip() for x in args.sources.split(",")))
        print(f"Fertig. Siehe out/{s['date']}/{s['date']}_summary_{args.country}.md und out/{s['date']}/{s['date']}_report_{args.country}.csv")
    elif args.cmd == "registry" and args.source == "gnd":
        types = pipeline.parse_types(args.types) if args.types else None
        s = pipeline.gnd_compare(client, args.country or "Q183", types, args.subclasses, args.limit, args.rebuild,
                                 args.include_historical)
        print(f"Fertig. Siehe out/{s['date']}/{s['date']}_P227_register_gnd_{s['country']}.md")
        for name in [*s["mnm"], *s["qs"]]:
            print(export.shown(name))
    elif args.cmd == "export-mnm":
        for p, n in pipeline.export_mnm(args.country, args.date, args.include_historical):
            print(f"{p} ({n} Einträge)")
    elif args.cmd == "enrich":
        s = pipeline.gnd_enrich(client, args.country)
        print(f"{s['items']} Items mit GND; Bericht {export.shown(s['report'])}")
        for (prop, action), n in sorted(s["counts"].items()):
            print(f"  {prop} {action}: {n}")
        print(f"P31-Zuordnung: {s['map']} ({s['map_open']} Oberbegriffe noch nicht freigegeben)")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "labels" and args.source == "firmen":
        from . import company_labels
        for c in (args.country or "Q35").split(","):
            s = company_labels.run(client, c.strip())
            print(f"{c}: {s['pool']} Items mit LEI, {s['ohne_de_mul']} ohne de/mul; Lmul neu {s['neu']}, "
                  f"prüfen {s['pruefen']}, nur Bericht {s['nur_bericht']} ({export.shown(s['report'])})"
                  + (f"; Lde neu {s['lde_neu']}, prüfen {s['lde_pruefen']}" if s["lde_neu"] or s["lde_pruefen"] else "")
                  + f"; höchstens 4 Buchstaben {s['zu_kurz']}, beschreibend {s['beschreibend']}")
            for k, v in s["gruende"].most_common():
                print(f"  {k if k.startswith('Lde') else 'prüfen: ' + k} {v}")
            for name in s["files"]:
                print(export.shown(name))
    elif args.cmd in ("labels", "descriptions") and "denkmal" in (args.types or ""):
        if args.cmd == "labels" and args.source != "wikidata":
            raise SystemExit("--types denkmal nur mit --source wikidata")
        part = "Lmul" if args.cmd == "labels" else "Dde"
        s = pipeline.monument_texts(client, args.country or "Q40", part)
        print(f"Denkmale {part}: {s['items']} Items; " + ", ".join(f"{k} {v}" for k, v in s["status"].most_common()))
        print(f"Siehe {export.shown(s['summary'])} und {export.shown(s['report'])}")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "labels":
        if args.source == "wikidata":
            s = pipeline.wikidata_labels(client, args.country or "europa", pipeline.parse_types(args.types))
            print(f"{s['items']} Items ohne mul- und en-Label in {s['countries']} Staaten; "
                  f"Hinweise: {s['notes']} ({export.shown(s['report'])})")
            if s["failed"]:
                print("Nicht abrufbar: " + "; ".join(s["failed"]))
            print("Quellen en: " + (", ".join(f"{k} {v}" for k, v in s["en_sources"].items()) or "keine"))
        else:
            s = pipeline.gnd_labels(client, args.country or "Q183", args.rebuild)
            print(f"{s['items']} Items mit GND aus der Tabelle; Hinweise: {s['notes']} ({export.shown(s['report'])})")
        for kind, c in s["counts"].items():
            print(f"  {kind}: {c['items']} Items, {c['lines']} Befehle")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "registry":
        types = pipeline.parse_types(args.types) if args.types else None
        s = pipeline.registry_compare(client, args.source, args.country, types, args.subclasses)
        print(f"Fertig. Siehe out/{s['date']}/{s['date']}_{s['prop']}_register_{s['source']}_{s['country']}.md")
        for name in [*s["qs_files"], *s["new_files"], *(f for f, _ in s["mnm_files"])]:
            print(export.shown(name))
    elif args.cmd == "descriptions":
        s = pipeline.descriptions_compare(client, args.country, pipeline.parse_types(args.types))
        print(f"{s['items']} Items, {s['kept']} bleiben unverändert: "
              + ", ".join(f"{k} {v}" for k, v in s["status"].most_common()))
        print(f"Fertig. Siehe {export.shown(s['summary'])} und {export.shown(s['report'])}")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "locations":
        s = pipeline.locations_compare(client, args.country)
        print(f"{s['items']} Items mit deutscher ISIL: " + ", ".join(f"{k} {v}" for k, v in s["item_status"].items()))
        for prop, c in s["props"].items():
            print(f"  {prop}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items(), key=lambda x: -x[1])))
        print(f"Fertig. Siehe out/{s['date']}/{s['date']}_ort_{s['country']}.md")
    elif args.cmd == "gnd-daten":
        s = pipeline.gnd_dates(client, args.country)
        print(f"Fertig. Siehe out/{s['date']}/{s['date']}_gnd_daten_{s['country']}.md")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "kontakte":
        s = pipeline.contacts_compare(client, args.country)
        print(f"{s['items']} Items mit deutscher ISIL: " + ", ".join(f"{k} {v}" for k, v in s["item_status"].items()))
        for prop, c in s["props"].items():
            print(f"  {prop}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items(), key=lambda x: -x[1])))
        print(f"Fertig. Siehe out/{s['date']}/{s['date']}_kontakte_{s['country']}.md")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "dubletten":
        s = pipeline.duplicates_compare(client, args.country)
        print(f"{s['pairs']} Paare: " + ", ".join(f"{k} {v}" for k, v in sorted(s["status"].items(), key=lambda x: -x[1])))
        print(f"Fertig. Siehe out/{s['date']}/{s['date']}_dubletten_{s['country']}.md")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "websites":
        s = pipeline.websites_compare(client, args.country, pipeline.parse_types(args.types), args.limit)
        print(f"{s['items']} Items ohne P856 mit Quell-Adresse ({s['urls']} Adressen geprüft): "
              + ", ".join(f"{k} {v}" for k, v in s["status"].items()))
        print(f"Fertig. Siehe out/{s['date']}/{s['date']}_P856_webseiten_{s['country']}.md")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "cities":
        s = pipeline.cities_compare(client, args.country, args.city_class, args.subclasses,
                                    args.min_population, args.only_population, args.from_europeana)
        print(f"Fertig. Siehe out/{s['date']}/{s['date']}_P7704_staedte_{s['country']}.md")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "persons":
        s = pipeline.persons_compare(client, gnd_search=args.gnd)
        print(f"Fertig. Siehe out/{s['date']}/{s['date']}_personen.md")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "einwohner":
        text = " ".join(args.qids)
        if args.file:
            with open(args.file, encoding="utf-8") as fh:
                text += " " + " ".join(line for line in fh if not line.lstrip().startswith("#"))
        qids = list(dict.fromkeys(re.findall(r"\bQ[1-9]\d*\b", text)))
        if not qids:
            ap.error("keine QID angegeben")
        s = pipeline.population_compare(client, qids, args.name, args.abstand)
        for c in s["cities"]:
            if "error" in c:
                print(f"{c['qid']} {c['name']}: {c['error']}")
            else:
                print(f"{c['qid']} {c['name']}: gefunden {c['n_found']}, vorhanden {c['n_present']}, "
                      f"neu {c['n_new']}, von Hand {c['n_manual']}, Abweichungen {len(c['deviations'])}")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "organisations":
        s = pipeline.organisations_compare(client, candidates=not args.no_candidates)
        print(f"Fertig. Siehe out/{s['date']}/{s['date']}_P7704_organisationen.md")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "forschung":
        from . import research
        if args.gnd_suche:
            for c, r in research.gnd_search(client, args.country.split(",")).items():
                print(f"{c}: {r['ohne_gnd']} Items ohne GND; " + ", ".join(f"{k} {v}" for k, v in r["status"].items()))
            return 0
        s = research.run(client, args.country)
        print(f"Pool {s['pool']} Items; Lücken: " + ", ".join(f"{k} {v}" for k, v in s["gaps"].items()))
        for name, n in s["files"]:
            print(f"  {name}: {n}")
    elif args.cmd == "register-ergaenzen":
        s = register_fill.run(client, args.source)
        for prop in register_fill.PROPS[1:]:
            print(f"  {prop}: " + ", ".join(f"{a} {s['stats'].get((prop, a), 0)}" for a in ("neu", "pruefen", "bericht")))
        print("  P856: " + ", ".join(f"{k} {v}" for k, v in s["web"].most_common()))
        print(f"Fertig. Siehe {export.shown(s['summary'])}")
    elif args.cmd == "eingespielt":
        from . import config, eingespielt

        if args.datum == "alle":
            days = sorted(d.name for d in (config.PROJECT_ROOT / "out").iterdir() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d.name))
        else:
            days = [x.strip() for x in (args.datum or export.today()).split(",") if x.strip()]
        pats = [x.strip() for x in args.muster.split(",") if x.strip()]
        s = eingespielt.run(client, days, pats, args.mit_pruefen, max_age=args.cache_minuten * 60)
        for name, c in s["files"].items():
            print(f"  {name}: " + ", ".join(f"{k} {v}" for k, v in c.most_common()))
        print("Gesamt (direkte Zeilen): " + ", ".join(f"{k} {v}" for k, v in s["total"].most_common()))
        for name in s["not_applied"]:
            print(f"  vermutlich nicht eingespielt: {name}")
        print(f"Fertig. Siehe {export.shown(s['summary'])} und {export.shown(s['csv'])}")
    elif args.cmd == "ror":
        fields = tuple(x.strip() for x in args.felder.split(",") if x.strip())
        for c in [x.strip() for x in args.country.split(",") if x.strip()]:
            s = ror.run(client, c, fields)
            print(f"{c}: Pool {s['pool']} Items, {s['mit_ror']} mit ROR-ID; siehe out/{s['date']}/"
                  f"{s['date']}_ror_{c}.md")
            for name in s["files"]:
                print(f"  {name}")
    elif args.cmd == "unternehmen":
        from . import companies

        for c in [x.strip() for x in args.country.split(",") if x.strip()]:
            s = companies.run(client, c, tuple(x.strip() for x in args.felder.split(",") if x.strip()),
                              tuple(x.strip() for x in args.bezug.split(",") if x.strip()), args.limit,
                              args.namensuche)
            print(f"{c}: Pool {s['pool']} Unternehmen, {s['mit_lei']} mit LEI; siehe out/{s['date']}/"
                  f"{s['date']}_unternehmen_{c}.md")
            for name in s["files"]:
                print(f"  {name}")
    elif args.cmd == "kennzahlen":
        from . import kennzahlen

        for c in [x.strip() for x in args.country.split(",") if x.strip()]:
            s = kennzahlen.run(client, c, tuple(x.strip() for x in args.felder.split(",") if x.strip()),
                               tuple(x.strip() for x in args.bezug.split(",") if x.strip()), args.alle, args.limit)
            print(f"{c}: {s['mit_lei']} Items mit LEI, {s['mit_esef']} mit ESEF, {s['jahresbericht']} mit Jahresbericht; "
                  f"siehe out/{s['date']}/{s['date']}_kennzahlen_{c}.md")
            for name in s["files"]:
                print(f"  {name}")
    elif args.cmd == "tuerkei-einwohner":
        from . import population_tr

        s = population_tr.run(client, [x.strip() for x in args.teile.split(",") if x.strip()], args.file)
        for kind, k in s["kinds"].items():
            print(f"{kind} zum {k['date']}: {k['register']} in der Datei, {k['items']} Items, {k['ohne_item']} ohne Item; "
                  + ", ".join(f"{a} {b}" for a, b in k["status"].most_common()))
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "tuerkei":
        from . import turkey

        teile = [x.strip() for x in args.teile.split(",") if x.strip()]
        s = {"files": []}
        if orte := [x for x in teile if x in ("kreise", "doerfer", "mahalle")]:
            from . import turkey_places

            s.update(turkey_places.run(client, orte, tuple(x.strip() for x in args.orte_teile.split(",")
                                                           if x.strip())))
        if glam := [x for x in teile if x not in ("kreise", "doerfer", "mahalle")]:
            files = s["files"]
            s.update(turkey.run(client, glam, [x.strip() for x in args.gattungen.split(",") if x.strip()]))
            s["files"] = files + s["files"]
        for key, value in s.items():
            if key not in ("date", "files"):
                print(f"{key}: {dict(value) if isinstance(value, dict) else value}")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "sachsen-denkmale":
        from . import sachsen

        if args.neuanlagen and args.alle:
            s = sachsen.create(client, args.neuanlagen, per_place=args.neuanlagen, tag="denkmale_neu")
        elif args.neuanlagen:
            s = sachsen.create(client, args.neuanlagen)
        else:
            s = sachsen.run(client)
        print(s["stats"])
        for name in s["files"] + [s["bericht"]]:
            print(export.shown(name))
    elif args.cmd == "bayern-denkmale":
        from . import bayern

        s = bayern.amtlich(client) if args.amtlich else bayern.run(client)
        print(s["stats"])
        for name in s["files"] + [s["bericht"]]:
            print(export.shown(name))
    elif args.cmd == "sachsen-anhalt-denkmale":
        from . import sachsenanhalt

        if args.neuanlagen and args.alle:
            s = sachsenanhalt.create(client, args.neuanlagen, per_place=args.neuanlagen, tag="denkmale_neu")
        elif args.neuanlagen:
            s = sachsenanhalt.create(client, args.neuanlagen)
        else:
            s = sachsenanhalt.run(client)
        print(s["stats"])
        for name in s["files"] + [s["bericht"]]:
            print(export.shown(name))
    elif args.cmd == "brandenburg-denkmale":
        from . import brandenburg

        if args.neuanlagen and args.alle:
            s = brandenburg.create(client, args.neuanlagen, per_place=args.neuanlagen, tag="denkmale_neu")
        elif args.neuanlagen:
            s = brandenburg.create(client, args.neuanlagen)
        else:
            s = brandenburg.run(client)
        print(s["stats"])
        for name in s["files"] + [s["bericht"]]:
            print(export.shown(name))
    elif args.cmd == "thueringen-denkmale":
        from . import thueringen

        s = thueringen.run(client)
        print(s["stats"])
        for name in s["files"] + [s["bericht"]]:
            print(export.shown(name))
    elif args.cmd == "berlin-denkmale":
        from . import berlin

        s = berlin.run(client)
        print(s["stats"])
        for name in s["files"] + [s["bericht"]]:
            print(export.shown(name))
    elif args.cmd == "denkmale":
        from . import denkmale

        s = denkmale.run(client, args.gemeinde, tuple(x.strip() for x in args.teile.split(",") if x.strip()),
                         not args.ohne_osm, not args.keine_neuanlage, args.ids_from)
        if "status" in s:
            print(f"{s['gemeinde']}: {s['datensaetze']} Denkmal-Datensätze; Status {dict(s['status'])}; "
                  f"Neuanlage-Vorschläge {s['neuanlage']} (+ {s['zurueckgestellt']} zurückgestellt); OSM {s['osm']}")
        if "fehler" in s.get("glam", {}):
            print(f"GLAM übersprungen: {s['glam']['fehler']}")
        elif "glam" in s:
            print(f"GLAM: {s['glam']['isil']} ISIL-Einträge, {s['glam']['glam_items']} Items; {dict(s['glam']['status'])}")
        for name in s["files"]:
            print(export.shown(name))
    elif args.cmd == "export-qs":
        for p in pipeline.export_qs(args.property, args.action, args.date, args.country):
            print(p)


if __name__ == "__main__":
    sys.exit(main())
