"""Ausgaben von `scientists longlist`: xlsx mit einem Blatt je Tabelle, CSV je Blatt, Dossiers (Markdown,
höchstens eine Seite, jede Angabe mit Fundstelle), Zusammenfassung und Prüfabfrage (SPARQL).

Alles unter out/<datum>/ (nicht versioniert). Lebende Personen kommen in keiner Ausgabe vor.
"""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from .. import export
from . import evidence as EV

SHEETS = ("Longlist", "Shortlist", "Aussagen", "Widersprüche", "Fehlende Items", "Institutionen",
          "Material-Bezüge", "Bilanz")
SHEET_FILE = {"Longlist": "longlist", "Shortlist": "shortlist", "Aussagen": "aussagen",
              "Widersprüche": "widersprueche", "Fehlende Items": "fehlende_items", "Institutionen": "institutionen",
              "Material-Bezüge": "material_bezuege", "Bilanz": "bilanz"}
GND_FIELDS = {"P569", "P570", "P19", "P20", "P106", "id:P227", "id:P214", "label_de", "label_en"}
LIST_COLUMNS = ["qid", "label", "beschreibung_de", "geburt", "tod", "status", "europa", "grenzfall", "laender",
                "via", "gnd", "belegstaerke", "quellenklassen", *EV.COUNTED_CLASSES, "hinweise", "luecke",
                "luecke_belegbar", "fehlend", "belegbar", "davon_zu_lesen", "sitelinks", "europeana_agent", "europeana_objekte",
                "widersprueche"]
GAP_NAMES = {"P106": "Beruf (P106)", "P101": "Fachgebiet (P101)", "P108": "Arbeitgeber (P108)",
             "P69": "Ausbildung (P69)", "P569": "Geburtsdatum (P569)", "P570": "Sterbedatum (P570)",
             "P27": "Staatsangehörigkeit (P27)", "P19": "Geburtsort (P19)", "P20": "Sterbeort (P20)",
             "id:P227": "GND (P227)", "id:P214": "VIAF (P214)", "id:P7902": "Deutsche Biographie (P7902)",
             "id:P7704": "Europeana (P7704)", "wirken": "Wirken (P800/P184/P1066 o. Ä., Benennung, Entdeckung)",
             "label_de": "Label de", "label_en": "Label en", "label_land": "Label Landessprache",
             "desc_de": "Beschreibung de", "desc_en": "Beschreibung en", "desc_land": "Beschreibung Landessprache",
             "sitelinks": "Wikipedia-Artikel (Sitelinks)"}


def list_row(r) -> dict:
    hints = sum(1 for e in r.evidence if not e.counted)
    return {"qid": r.qid, "label": r.label, "beschreibung_de": r.description, "geburt": r.birth, "tod": r.death,
            "status": r.status, "europa": r.europa, "grenzfall": r.grenzfall, "laender": ", ".join(r.countries),
            "via": r.via, "gnd": r.gnd, "belegstaerke": r.strength, "quellenklassen": r.classes,
            **{c: r.per_class.get(c, 0) for c in EV.COUNTED_CLASSES}, "hinweise": hints, "luecke": r.gap,
            "luecke_belegbar": r.gap_fillable, "fehlend": ", ".join(r.missing), "belegbar": ", ".join(r.fillable), "davon_zu_lesen": ", ".join(r.readable),
            "sitelinks": r.sitelinks, "europeana_agent": ", ".join(r.agents),
            "europeana_objekte": "" if r.objects is None else r.objects, "widersprueche": len(r.conflicts)}


def write_tables(tables: dict[str, tuple[list[str], list[dict]]], date: str, key: str) -> tuple[Path, list[Path]]:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    wb.remove(wb.active)
    csvs = []
    for name in SHEETS:
        cols, rows = tables.get(name, (["hinweis"], []))
        ws = wb.create_sheet(name)
        ws.append(cols)
        for c in ws[1]:
            c.font = Font(bold=True)
        for row in rows:
            ws.append([row.get(c, "") for c in cols])
        ws.freeze_panes = "A2"
        if rows:
            ws.auto_filter.ref = ws.dimensions
        path = export.out_path(date, f"naturwissenschaft_{key}_{SHEET_FILE[name]}", ".csv")
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, delimiter=";", extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        csvs.append(path)
    xlsx = export.out_path(date, f"naturwissenschaft_{key}", ".xlsx")
    wb.save(xlsx)
    return xlsx, csvs


# --- Dossier -----------------------------------------------------------------------------------------
def _link(prop: str, value: str, formatter: dict) -> str:
    f = formatter.get(prop)
    return f.replace("$1", value) if f else ""


def _wd(q: str) -> str:
    return f"https://www.wikidata.org/wiki/{q}"


def dossier(r, rank: int, date: str, key: str, names: dict[str, str], formatter: dict, gnd_terms: dict,
            places: dict[str, str]) -> str:
    """Ein Dossier (Markdown). `names`: Label je Q-/P-ID; `places`: GND-Ort-URI → Text."""
    n = lambda x: names.get(x, x)  # noqa: E731
    gnd = r.gnd_hints
    L = [f"# {r.label or r.qid} ({r.qid})", "",
         f"Kohorte {key}, Shortlist Rang {rank}, Stand {date}. Nur Angaben aus den genannten Quellen; "
         "Hinweise sind keine Belege.", "",
         "| Angabe | Wert | Fundstelle |", "|---|---|---|",
         f"| Lebensjahre (Wikidata) | {r.birth or '–'} – {r.death or '–'} | [{r.qid}]({_wd(r.qid)}) P569/P570 |"]
    if r.gnd:
        gd = f"{(gnd.get('dateOfBirth') or ['–'])[0]} – {(gnd.get('dateOfDeath') or ['–'])[0]}"
        L.append(f"| Lebensdaten (GND) | {gd} | [GND {r.gnd}](https://d-nb.info/gnd/{r.gnd}) |")
        occ = [gnd_terms.get(g, g) for g in gnd.get("professions") or []]
        if occ:
            L.append(f"| Beruf (GND) | {', '.join(occ)} | GND {r.gnd} |")
        for fld, lab in (("placeOfBirth", "Geburtsort (GND)"), ("placeOfDeath", "Sterbeort (GND)")):
            if gnd.get(fld):
                L.append(f"| {lab} | {', '.join(places.get(u, u) for u in gnd[fld])} | GND {r.gnd} |")
    L.append(f"| Länder (Wirken/P27) | {', '.join(r.countries) or '–'} | Wikidata P108/P69/P937/P1416 → P17, P27 |")
    L.append(f"| Belegstärke | {r.strength} ({', '.join(f'{c} {k}' for c, k in r.per_class.items())}) | unten |")
    L.append(f"| Lücke / belegbar | {r.gap} / {r.gap_fillable} | unten |")
    if r.objects is not None:
        L.append(f"| Europeana | {r.objects} Objekte | Agent {', '.join(r.agents)}, Suchfeld edm_agent |")
    L += ["", "## Belege (gezählt)", ""]
    for e in [e for e in r.evidence if e.counted]:
        if e.source == "P1343":
            L.append(f"- {e.cls}: beschrieben in {n(e.value)} ([{e.value}]({_wd(e.value)})) – Wikidata P1343")
        elif e.source in ("P463", "P166", "P485"):
            L.append(f"- {e.cls}: {n(e.source)} {n(e.value)} ([{e.value}]({_wd(e.value)})) – Aussage mit Referenz")
        elif e.source == "P138":
            L.append(f"- benennung: {n(e.value)} ([{e.value}]({_wd(e.value)})) – P138 mit Referenz")
        elif e.cls == "gnd_inhalt":
            L.append(f"- gnd_inhalt: GND-Satz mit Beruf/Biografie ([GND {e.value}](https://d-nb.info/gnd/{e.value}))")
        elif e.cls == "scholarly_autor":
            L.append("- scholarly_autor: mindestens ein Artikel mit P50 = Person (query-scholarly)")
        else:
            url = _link(e.source, e.value, formatter)
            L.append(f"- {e.cls}: {n(e.source)} `{e.value}`" + (f" – {url}" if url else ""))
    hints = [e for e in r.evidence if not e.counted]
    if hints or gnd.get("biographicalOrHistoricalInformation") or gnd.get("affiliation"):
        L += ["", "## Hinweise (nicht gezählt)", ""]
        for e in hints[:12]:
            if e.source in ("P463", "P166", "P138"):
                L.append(f"- {e.note}: {n(e.value)} ([{e.value}]({_wd(e.value)}))")
            else:
                url = _link(e.source, e.value, formatter)
                L.append(f"- {n(e.source)} `{e.value}` ({e.note})" + (f" – {url}" if url else ""))
        if len(hints) > 12:
            L.append(f"- … {len(hints) - 12} weitere")
        for b in (gnd.get("biographicalOrHistoricalInformation") or [])[:2]:
            L.append(f"- GND-Biografietext (nur Hinweis): „{b[:240]}“ – GND {r.gnd}")
        for a in (gnd.get("affiliation") or [])[:3]:
            L.append(f"- GND-Affiliation (nur Hinweis): {places.get(a, a)} – GND {r.gnd}")
        if gnd.get("hinweis"):
            L.append(f"- {gnd['hinweis']}")
    if r.conflicts:
        L += ["", "## Widersprüche", ""]
        for c in r.conflicts:
            L.append(f"- {c['property']}: Wikidata {c['wikidata'] or '–'} ({c['wikidata_genau'] or '–'}), "
                     f"GND {c['gnd']} ({c['gnd_status']}{', ' + c['anmerkung'] if c['anmerkung'] else ''})")
    L += ["", "## Lücken", ""]
    for k in r.missing:
        if k in r.readable:
            how = "aus gezähltem Eintrag zu lesen (Fachlexikon/Professorenkatalog oben)"
        elif k in r.fillable:
            how = "Wert aus GND" if k in GND_FIELDS else "aus vorhandenen Angaben zu bilden"
        else:
            how = "keine Quelle zur Hand – leer lassen"
        L.append(f"- {GAP_NAMES.get(k, k)} – {how}")
    L += ["", "Nächster Schritt: nach Auswahl Identität prüfen (Schritt 3), dann Aussagen mit Fundstelle "
              "vorschlagen. Nichts davon ist eingespielt."]
    return "\n".join(L) + "\n"


def write_dossiers(rows, date: str, key: str, names, formatter, gnd_terms, places) -> list[Path]:
    d = export.day_dir(date) / "dossiers"
    d.mkdir(exist_ok=True)
    out = []
    for i, r in enumerate(rows, 1):
        p = d / f"{date}_naturwissenschaft_{key}_{i:02d}_{r.qid}.md"
        p.write_text(dossier(r, i, date, key, names, formatter, gnd_terms, places), encoding="utf-8")
        out.append(p)
    return out


# --- Prüfabfrage --------------------------------------------------------------------------------------
def check_query(rows, date: str, key: str) -> Path:
    keys = [k for k in GAP_NAMES if k.startswith("P") or k.startswith("id:")]
    props = [k.split(":")[-1] for k in keys]
    binds = "\n  ".join(f"BIND(EXISTS {{ ?p wdt:{p} [] }} AS ?{p})" for p in props)
    values = " ".join(f"wd:{r.qid}" for r in rows)
    text = (f"# Prüfabfrage Kohorte {key}, Shortlist vom {date}\n"
            "# Nach dem Einspielen mit GLAMSYNC_WIKIDATA_CACHE_HOURS=0 bzw. direkt auf query.wikidata.org ausführen.\n"
            f"SELECT ?p {' '.join('?' + p for p in props)} ?sitelinks WHERE {{\n  VALUES ?p {{ {values} }}\n"
            f"  OPTIONAL {{ ?p wikibase:sitelinks ?sitelinks }}\n  {binds}\n}}\n")
    path = export.out_path(date, f"naturwissenschaft_{key}_pruefung", ".rq")
    path.write_text(text, encoding="utf-8")
    return path


# --- Zusammenfassung ----------------------------------------------------------------------------------
def summary_md(path: Path, date: str, key: str, stats: dict, rows, short, missing, why, conflicts, prof) -> None:
    def table(head: str, counter) -> list[str]:
        return [f"| {head} | Anzahl |", "|---|---:|", *[f"| {k} | {v} |" for k, v in counter], ""]

    sl = prof["shortlist"]
    L = [f"# Longlist und Shortlist, Kohorte „{key}“ ({date})", "",
         f"Ausgangslage: `{stats['ausgangslage']}`, GND-Auszug: `{stats['gnd_auszug']}`. "
         "Nur verstorbene Personen (P570 oder geboren vor der 110-Jahres-Grenze).", "",
         "| Schritt | Anzahl |", "|---|---:|",
         f"| Kohorte aus Wikidata (Beruf/Fach) | {stats['kohorte_wikidata']} |",
         f"| GND-Personen mit Pilotberuf | {stats['gnd_pilot']} |",
         f"| davon mit Wikidata-Verknüpfung in der GND | {stats['gnd_pilot_mit_wikidata']} |",
         f"| davon ohne Verknüpfung, aber P227 in Wikidata | {stats['gnd_ohne_link_ueber_p227']} |",
         f"| GND-verknüpfte Items außerhalb der Wikidata-Kohorte | {stats['gnd_ausserhalb_kohorte']} |",
         f"| davon nach Zeitraum/Europa zusätzlich in der Kohorte | {stats['gnd_zusaetzlich_in_kohorte']} |",
         f"| **Longlist** | **{len(rows)}** |",
         f"| erfüllt Belegstärke ≥ {sl['min_belegstaerke']} und ≥ {sl['min_quellenklassen']} Quellenklassen | "
         f"{stats['shortlist_tauglich']} |",
         f"| **Shortlist** (Sortierung {sl['sortierung']}) | **{len(short)}** |",
         f"| Fehlende Items (GND ohne Item, Kandidaten) | {len(missing)} |",
         f"| Widersprüche (Lebensdaten Wikidata ↔ GND) | {len(conflicts)} |",
         f"| Europeana abgefragt | {'ja' if stats['europeana_abgefragt'] else 'nein'} |", ""]
    L += ["## Belegklassen in der Longlist", "", "| Klasse | Personen mit ≥ 1 Beleg | Aussagen ohne Referenz (nur Hinweis) |",
          "|---|---:|---:|"]
    hint = Counter(e.note.split(":")[0] for r in rows for e in r.evidence if not e.counted and ":" in e.note)
    for c in EV.COUNTED_CLASSES:
        L.append(f"| {c} | {sum(1 for r in rows if r.per_class.get(c))} | {hint.get(c, 0)} |")
    L += ["", f"Normdaten-/Registerverknüpfungen (nur Hinweis): "
              f"{sum(1 for r in rows for e in r.evidence if e.note == 'Normdaten-/Registerverknüpfung')}", ""]
    L += table("Belegstärke", sorted(Counter(min(r.strength // 5 * 5, 30) for r in rows).items()))
    L += table("Lücke (Zehnerstufe)", sorted(Counter(int(r.gap // 10 * 10) for r in rows).items()))
    L += ["## Shortlist", "",
          "| Rang | Person | QID | Lebensjahre | Länder | Belegstärke | Klassen | Lücke | belegbar | Europeana |",
          "|---:|---|---|---|---|---:|---:|---:|---:|---:|"]
    for i, r in enumerate(short, 1):
        L.append(f"| {i} | {r.label} | {r.qid} | {r.birth}–{r.death} | {', '.join(r.countries[:3])} | {r.strength} "
                 f"| {r.classes} | {r.gap} | {r.gap_fillable} | {'' if r.objects is None else r.objects} |")
    L += ["", "### Zusammensetzung der Shortlist (keine Quoten)", ""]
    L += table("Geburtsdekade", sorted(Counter(r.decade for r in short).items()))
    L += table("Land (Mehrfachnennung)", Counter(c for r in short for c in r.countries).most_common())
    L += table("P21 (nur vorhandene Aussagen)", Counter(r.gender or "ohne" for r in short).most_common())
    L += table("Fehlende Items: Auswahl", why.most_common())
    path.write_text("\n".join(L), encoding="utf-8")


# --- Aussagen (Trockenlauf) ---------------------------------------------------------------------------
def replace_sheet(xlsx: Path, name: str, cols: list[str], rows: list[dict]) -> None:
    """Ein Blatt der Kohorten-xlsx ersetzen (Reihenfolge der Blätter bleibt)."""
    from openpyxl import load_workbook
    from openpyxl.styles import Font

    wb = load_workbook(xlsx)
    idx = wb.sheetnames.index(name) if name in wb.sheetnames else len(wb.sheetnames)
    if name in wb.sheetnames:
        wb.remove(wb[name])
    ws = wb.create_sheet(name, idx)
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append([r.get(c, "") for c in cols])
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = ws.dimensions
    wb.save(xlsx)


def statements_md(path: Path, date: str, key: str, persons: dict, labels: dict, facts, sources, written,
                  fact_file: str, title: str = "Trockenlauf Aussagen") -> None:
    arts = ("neu", "korrektur", "vorhanden", "pruefen")
    L = [f"# {title}, Kohorte „{key}“ ({date})", "",
         f"Faktendatei `data/scientists/{fact_file}` (lokal). Jede Aussage mit Fundstelle; nichts ist eingespielt.",
         "Vor dem Einspielen: `grep -v '^#' <datei>`; Prüfdateien nur nach Klärung einzeln.", "",
         "## Identität", "", "| Person | QID | Status | Begründung |", "|---|---|---|---|"]
    for q, p in persons.items():
        i = p.get("identitaet") or {}
        L.append(f"| {labels.get(q, q)} | {q} | {i.get('status', '')} | {' '.join(str(i.get('grund', '')).split())} |")
    L += ["", "## Aussagen je Person", "", "| Person | " + " | ".join(arts) + " |", "|---|" + "---:|" * len(arts)]
    for q in persons:
        c = Counter(f.art for f in facts if f.qid == q)
        L.append(f"| {labels.get(q, q)} | " + " | ".join(str(c.get(a, 0)) for a in arts) + " |")
    c = Counter(f.art for f in facts)
    L.append("| **gesamt** | " + " | ".join(f"**{c.get(a, 0)}**" for a in arts) + " |")
    L += ["", "## Je Property", "", "| Property | " + " | ".join(arts) + " |", "|---|" + "---:|" * len(arts)]
    for prop in sorted({f.prop for f in facts}, key=lambda p: (p[0] != "P", int(p[1:]) if p[1:].isdigit() else 0, p)):
        c = Counter(f.art for f in facts if f.prop == prop)
        L.append(f"| {prop} | " + " | ".join(str(c.get(a, 0)) for a in arts) + " |")
    L += ["", "## Zur Prüfung", ""]
    for f in facts:
        if f.art == "pruefen":
            L.append(f"- {labels.get(f.qid, f.qid)} ({f.qid}) {f.prop}{' ' + f.value if f.value else ''}: "
                     f"{f.note or f.hint}")
    L += ["", "## Quellen", "", "| Schlüssel | S248 | Kennung/URL | Lizenz/Bedingungen |", "|---|---|---|---|"]
    for s in sources.values():
        ref = f"{s.id_prop} {s.id_value}" if s.id_prop else s.url
        L.append(f"| {s.key} | {s.s248} | {ref} | {s.lizenz} |")
    L += ["", "## Dateien", ""] + [f"- `{n}`" for n in sorted(set(written.values()))]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def institutions_md(path: Path, s: dict) -> None:
    """Zusammenfassung Schritt 5 (Institutionen). Enthält keine Personennamen."""
    from . import institutions as I

    inv, grows = s["inv"], s["gepris"]
    L = [f"# Institutionen, Kohorte „{s['key']}“ ({s['date']})", "",
         "Nur Institutionen mit belegter Verbindung zu Personen (Werte von P108/P69/P463/P1416 in den Faktendateien)",
         "und GEPRIS-Wirkungsorte ohne Wikidata-Item. Zuordnung nur über die GND (kein Namensabgleich). Nichts ist "
         "eingespielt; vor dem Einspielen `grep -v '^#'`.", "",
         "## Bestand", "",
         f"- Verknüpfungen aus den Faktendateien: {s['links']}; Institutions-Items: {s['items']}",
         f"- Items mit GND-Satz in der Forschungstabelle: {s['with_bodies']}; GLAM-Items (Daten über `gnd-daten`): "
         f"{s['skipped_glam']}",
         f"- GND-Tabelle Forschungseinrichtungen: {s['table'].get('einrichtungen', '?')} Sätze "
         f"(Wurzeln: {', '.join(I.RESEARCH_ROOTS.values())})", ""]
    gaps = Counter(g for r in inv for g in r["luecken"].split(", ") if g)
    L += ["| Lücke am Item | Anzahl |", "|---|---:|"] + [f"| {k} fehlt | {v} |" for k, v in gaps.most_common()]
    ids = Counter(k for r in inv for k in ("gnd", "ror", "isil") if r[k])
    L += ["", "| Kennung vorhanden | Anzahl |", "|---|---:|"] + [f"| {k.upper()} | {v} |" for k, v in ids.items()]
    L += ["", "## GEPRIS-Wirkungsorte ohne Item", "", "| Status | Einrichtungen | Anträge |", "|---|---:|---:|"]
    by = Counter()
    for r in grows:
        by[r["status"]] += r["antraege"] or 0
    for st, n in s["status"].most_common():
        L.append(f"| `{st}` | {n} | {by[st]} |")
    L += ["", "| GEPRIS | Einrichtung | Wurzel | GND | Status | Item | Nachfolger laut GEPRIS | Hinweis |",
          "|---|---|---|---|---|---|---|---|"]
    for r in grows:
        if r["gepris_id"]:
            L.append(f"| {r['gepris_id']} | {r['einrichtung']} | {r['wurzeleinrichtung']} | {r['gnd']} | {r['status']} "
                     f"| {r['qid']} | {r['nachfolger_gepris']} | {r['hinweis']}"
                     + (f"; Kandidaten: {r['kandidaten']}" if r["kandidaten"] else "") + " |")
    L += ["", "## Zeitraum aus der GND-Kette (Regeln gnddates)", "", "| Regel | Aktion | Anzahl |", "|---|---|---:|"]
    for (rule, action), n in sorted(s["rules"].items()):
        L.append(f"| {rule} | {action} | {n} |")
    k, lab = s["kwi"], s["lab"]
    L += ["", "## Kaiser-Wilhelm-Institute (Modell A, Entscheidung 08.12.)", "",
          "Eigenes Item je KWI; Nachfolger sind eigene Items, verbunden über P1365/P1366 nach der GND-Kette "
          "(nur 1:1-Übergänge, beide Items tragen die GND ihres Satzes). Quelle S248 GND + S227 + S813.", ""]
    L += [f"- {q} „{lab.get(q, '')}“ {p} {v} „{lab.get(v, '')}“ (GND {g})" for q, p, v, g in k.chain] or ["- keine Kette"]
    L += ["", f"CREATE-Entwürfe (auskommentiert): {len(k.creates)}", ""]
    L += [f"- {c[0][3:]}" for c in k.creates]
    if k.later:
        L += ["", "Nach dem Anlegen (zweiter Lauf, wenn die neue QID bekannt ist):", ""]
        L += [f"- {q if q != 'P108' else v} {p if q != 'P108' else 'P108 für ' + p} {v if q != 'P108' else ''} (GND {g})"
              for q, p, v, g in k.later]
    if k.handliste:
        L += ["", "Handliste (keine Löschungen oder Änderungen durch das Werkzeug):", ""]
        L += [f"- {q} „{lab.get(q, '')}“: {t}" for q, t in k.handliste]
    if s.get("ror_dump"):
        c = Counter(r["aktion"] for r in s["ror"])
        L += ["", f"## ROR (P6782), Dump `{s['ror_dump']}` (CC0)", "",
              "Zuordnung nur über die Wikidata-Kennung im ROR-Satz; aufgelöste Items mit aktivem ROR-Satz nur Bericht "
              "(Nachfolger-Datensatz nicht übernehmen). Quelle S248 Q110235640 + S813.", "",
              "| Aktion | Anzahl |", "|---|---:|"] + [f"| {k} | {v} |" for k, v in c.most_common()]
        L += [""] + [f"- {r['qid']} „{r['label']}“ {r['ror']} ({r['aktion']}): {r['hinweis']}"
                     for r in s["ror"] if r["aktion"] in ("pruefen", "bericht")]
    L += ["", "## Dateien", ""] + [f"- `{n}`" for n in [*s["files"], *s["reports"]]]
    if s["xlsx"]:
        L.append(f"- Blatt „Institutionen“ in `{s['xlsx']}`")
    if s["p108_persons"]:
        L.append(f"- P108 für {s['p108_persons']} Personen: `…_P108_naturwissenschaft_{s['key']}_institutionen_…` "
                 f"(Bericht `…_institutionen_aussagen.csv`)")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
