"""Kommandogruppe `python -m glamsync scientists …`."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
import logging
import sys

from .. import config, export
from ..http import CachedClient
from ..sources.wikidata import Wikidata
from . import baseline, entities, europe, longlist, pages, privacy, profile, props, quellen, report, statements

log = logging.getLogger(__name__)

NOTES_PATH = config.PROJECT_ROOT / "NOTIZEN.md"
NOTES_START, NOTES_END = "<!-- scientists-props:start -->", "<!-- scientists-props:end -->"


def register(sub) -> None:
    sc = sub.add_parser("scientists", help="Europäische Naturwissenschaftler mit Sichtbarkeitslücken "
                                           "(Suchprofil config/naturwissenschaft.yaml)")
    ss = sc.add_subparsers(dest="scmd", required=True)
    ss.add_parser("props", help="Properties (Datentyp, Label, Constraints) und alle QIDs live prüfen; "
                                "Sperrliste P8274 und Staatenliste erzeugen; NOTIZEN.md schreiben")
    b = ss.add_parser("baseline", help="Ausgangslage der Kohorte per SPARQL")
    b.add_argument("--kohorte", default="material")
    b.add_argument("--ingenieur", action="store_true", help="auch Ingenieurberufe der Kohorte")
    ll = ss.add_parser("longlist", help="Longlist, Shortlist und Dossiers (Belegstärke, Sichtbarkeitslücke); "
                                        "danach Auswahl abwarten")
    ll.add_argument("--kohorte", default="material")
    ll.add_argument("--ohne-europeana", action="store_true", help="Europeana-Agents nicht abfragen")
    au = ss.add_parser("aussagen", help="Aussagen aus gelesenen Fachquellen (Faktendatei) einordnen und als "
                                         "QuickStatements zur Prüfung schreiben (Trockenlauf, Schritt 3–4)")
    au.add_argument("--kohorte", default="material")
    au.add_argument("--datei", default="", help="Faktendatei (Standard: neueste data/scientists/aussagen_<kohorte>_*.yaml)")
    qu = ss.add_parser("quellen", help="Freigegebene Fachquellen (ÖBL, BSČZ, GEPRIS-Zenodo, Sächsische Biografie) für die shortlist-tauglichen "
                                       "Personen lesen, Faktendatei schreiben und wie `aussagen` einordnen")
    qu.add_argument("--kohorte", default="material")
    qu.add_argument("--quelle", default="oebl,bscz,gepris", help="Auswahl, kommagetrennt")
    qu.add_argument("--limit", type=int, default=0, help="höchstens so viele Personen je Quelle (Probe)")
    ins = ss.add_parser("institutionen", help="Schritt 5: Institutionen mit belegter Verbindung zu den Personen – "
                                              "Bestand, Zuordnung über die GND, Zeitraum aus der GND-Kette")
    ins.add_argument("--kohorte", default="material")
    ins.add_argument("--neu-bauen", action="store_true", help="GND-Tabelle der Forschungseinrichtungen neu bauen")
    np_ = ss.add_parser("neue-personen", help="Entwürfe (auskommentiert) für GND-Personen mit Pilotberuf ohne Item, "
                                              "nach Dublettenprüfung über GND, VIAF und Namen")
    np_.add_argument("--kohorte", default="material")
    ve = ss.add_parser("verify", help="Nach dem Einspielen: QS-Dateien live gegen Wikidata prüfen "
                                      "(mit GLAMSYNC_WIKIDATA_CACHE_HOURS=0)")
    ve.add_argument("--kohorte", default="material")
    ve.add_argument("--datum", required=True, help="Ordner unter out/, kommagetrennt, z. B. 2026-12-07,2026-12-08")


def run(args, client: CachedClient) -> int:
    if args.scmd == "props":
        return cmd_props(client)
    if args.scmd == "baseline":
        return cmd_baseline(client, args.kohorte, args.ingenieur)
    if args.scmd == "longlist":
        return cmd_longlist(client, args.kohorte, not args.ohne_europeana)
    if args.scmd == "aussagen":
        return cmd_statements(client, args.kohorte, args.datei)
    if args.scmd == "quellen":
        return cmd_sources(client, args.kohorte, args.quelle.split(","), args.limit)
    if args.scmd == "institutionen":
        return cmd_institutions(client, args.kohorte, args.neu_bauen)
    if args.scmd == "neue-personen":
        return cmd_new_persons(client, args.kohorte)
    if args.scmd == "verify":
        return cmd_verify(client, args.kohorte, args.datum.split(","))
    return 2


# --- props ---------------------------------------------------------------------------------------
def _cell(v) -> str:
    return str(v).replace("|", "\\|")


def cmd_props(client: CachedClient) -> int:
    prof = profile.load()
    wd = Wikidata(client, patient=True)
    checks, qrows = props.run_checks(client, profile.annotated_qids(prof))

    # Sperrliste und Staatenliste
    raw = wd.query(privacy.QUERY)
    ids = sorted({r["prop"].rsplit("/", 1)[-1] for r in raw} | {r["cls"].rsplit("/", 1)[-1] for r in raw},
                 key=lambda x: (x[0], int(x[1:])))
    block = privacy.build(wd, props.fetch_entities(client, ids, "labels"))
    privacy.write(block, profile.BLOCKLIST_PATH)
    states = europe.build(wd, dict((prof["europa"].get("zusaetzlich") or {})), profile.borderline(prof))
    europe.write(states, profile.STATES_PATH)

    # Klassen aus Subjekt-/Werttyp-Constraints der geschriebenen Properties auflösen
    used = set(props.QUALIFIER_PLAN) | {"P31", "P21", "P27", "P569", "P570", "P19", "P20", "P106", "P101"}
    cls_ids = sorted({c for pc in checks if pc.prop in used for k in pc.constraints
                      if k["type"] in ("Q21503250", "Q21510865") for c in k["classes"]},
                     key=lambda q: int(q[1:]))
    cls_labels = {q: (e.get("labels", {}).get("en", {}) or {}).get("value", "")
                  for q, e in props.fetch_entities(client, cls_ids, "labels").items()}
    write_notes(checks, qrows, block, states, cls_labels, used)

    fatal = [pc for pc in checks if pc.fatal]
    label_diff = [pc for pc in checks if pc.status == "label_abweichung"]
    qid_diff = [r for r in qrows if r[2] != "ok"]
    qual = [pc for pc in checks if pc.qualifier_issues]
    print(f"Properties: {len(checks)} geprüft, Datentyp/fehlend: {len(fatal)}, Labelabweichung: {len(label_diff)}")
    for pc in label_diff:
        print(f"  Label {pc.prop}: erwartet „{pc.expected_label}“, Wikidata „{pc.label_en}“ ({pc.label_de})")
    for pc in qual:
        print(f"  Qualifikator nicht erlaubt an {pc.prop}: {', '.join(pc.qualifier_issues)}")
    print(f"QIDs: {len(qrows)} aufgelöst, Abweichungen: {len(qid_diff)}")
    for r in qid_diff:
        print(f"  {r[0]}: {r[2]} – erwartet „{r[1]}“, Wikidata „{r[3]}“ / „{r[4]}“")
    print(f"Sperrliste: {len(block['properties'])} Properties in {len(block['klassen'])} Klassen → "
          f"{profile.BLOCKLIST_PATH.relative_to(config.PROJECT_ROOT)}")
    print(f"Staaten: {len(states['heutig'])} heutige, {len(states['historisch'])} historische → "
          f"{profile.STATES_PATH.relative_to(config.PROJECT_ROOT)}")
    print(f"Notizen: {NOTES_PATH.name}")
    if fatal:
        for pc in fatal:
            print(f"ABBRUCH: {pc.prop} {pc.status}: erwartet {pc.expected_type}, Wikidata {pc.datatype or '–'}",
                  file=sys.stderr)
        return 1
    return 0


def write_notes(checks, qrows, block, states, cls_labels, used) -> None:
    date = export.today()
    lines = [NOTES_START, f"## Properties und QIDs (`scientists props`, Stand {date})", "",
             "Live gelesen über `wbgetentities`. Datentypabweichung = Abbruch; Labelabweichung = Rückfrage.", "",
             "| Property | erwartet | Label en | Label de | Datentyp | Status | geplante Qualifikatoren nicht erlaubt |",
             "|---|---|---|---|---|---|---|"]
    for pc in checks:
        lines.append(f"| {pc.prop} | {_cell(pc.expected_label)} | {_cell(pc.label_en)} | {_cell(pc.label_de)} | "
                     f"{pc.datatype} | {pc.status} | {', '.join(pc.qualifier_issues)} |")
    lines += ["", "### Constraints der geschriebenen Properties", "",
              "Subjekttyp/Werttyp: Klassen (Relation); erlaubte Qualifikatoren: vollständige Liste.", ""]
    for pc in checks:
        if pc.prop not in used:
            continue
        parts = []
        for c in pc.constraints:
            if c["type"] in ("Q21503250", "Q21510865"):
                kl = ", ".join(f"{q} {cls_labels.get(q, '')}".strip() for q in c["classes"])
                parts.append(f"{c['name']}: {kl} ({', '.join(c['relation'])})")
            elif c["type"] == props.ALLOWED_QUALIFIERS:
                parts.append(f"{c['name']}: {', '.join(c['properties'])}")
            elif c["type"] in ("Q19474404", "Q52060874", "Q54554025", "Q53869507", "Q21510856"):
                extra = ", ".join(c["properties"] + c["scope"])
                parts.append(c["name"] + (f": {extra}" if extra else ""))
        lines.append(f"- **{pc.prop}** {pc.label_en}: " + ("; ".join(parts) or "–"))
    lines += ["", "### QIDs im Code und im Suchprofil", "",
              "| QID | erwartet | Status | Label en | Label de | Beschreibung en |", "|---|---|---|---|---|---|"]
    for q, exp, st, en, de, desc in qrows:
        lines.append(f"| {q} | {_cell(exp)} | {st} | {_cell(en)} | {_cell(de)} | {_cell(desc)} |")
    lines += ["", f"### Sperrliste P8274 (Stand {block['stand']})", "",
              f"Abfrage: `{block['abfrage']}`. Vollständig in `config/sperrliste_p8274.yaml`.", ""]
    for c, lab in block["klassen"].items():
        ps = [p for p, v in block["properties"].items() if c in v["klassen"]]
        lines.append(f"- {c} „{lab}“: {len(ps)} Properties – " + ", ".join(
            f"{p} {block['properties'][p]['label']}" for p in ps))
    lines.append(f"- nie erzeugt (Aufgabenstellung): {', '.join(block['nie_erzeugen']) or '–'}")
    lines += ["", f"### Staatenliste (Stand {states['stand']})", "",
              f"{len(states['heutig'])} heutige und {len(states['historisch'])} historische Staaten "
              "(aufgelöst ab 1800) in `config/europa_staaten.yaml`.", "", NOTES_END]
    block_text = "\n".join(lines) + "\n"
    old = NOTES_PATH.read_text(encoding="utf-8") if NOTES_PATH.is_file() else \
        "# Notizen\n\nArbeitsnotizen zum Repository. Der Abschnitt zwischen den Markierungen wird erzeugt.\n\n"
    if NOTES_START in old and NOTES_END in old:
        new = old[:old.index(NOTES_START)] + block_text.rstrip("\n") + old[old.index(NOTES_END) + len(NOTES_END):]
    else:
        new = old.rstrip("\n") + "\n\n" + block_text
    NOTES_PATH.write_text(new, encoding="utf-8")


# --- baseline ------------------------------------------------------------------------------------
def cmd_baseline(client: CachedClient, key: str, engineering: bool) -> int:
    prof = profile.load()
    co = profile.cohort(prof, key)
    states = europe.load(profile.STATES_PATH)
    if not states:
        print("Zuerst `python -m glamsync scientists props` ausführen (Staatenliste fehlt).", file=sys.stderr)
        return 1
    eu = europe.state_set(states, co.active_from)
    names = {q: v["name"] for q, v in states["heutig"].items()}
    names.update({q: v["name"] for q, v in states["historisch"].items()})
    wd = Wikidata(client, patient=True)
    people = baseline.fetch(wd, co.occupation_qids(engineering), list(co.fields))
    date = export.today()
    raw = baseline.save_raw(people, key, date)
    res = baseline.summarize(people, co.born_from, co.born_to, profile.living_cutoff_year(prof), eu, names)
    s = res["summary"]
    md = export.out_path(date, f"naturwissenschaft_ausgangslage_{key}", ".md")
    write_baseline_md(md, s, co, date, engineering)
    csv_path = export.out_path(date, f"naturwissenschaft_ausgangslage_{key}", ".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["qid", "via", "geburtsjahr", "zeitraum", "status", "europa", "grenzfall", "kohorte",
                    "sitelinks", *baseline.SHARE_KEYS[:-1]])
        for q, p in sorted(people.items(), key=lambda kv: int(kv[0][1:])):
            c = res["classes"][q]
            w.writerow([q, "+".join(sorted(p.via)), c["birth"] or "", c["period"], c["status"], c["europa"],
                        c["grenzfall"], int(baseline.in_cohort(c)), p.sitelinks,
                        *[int(bool(p.flags.get(k))) for k in baseline.SHARE_KEYS[:-1]]])
    print(f"Personen (Beruf oder Fach): {s['gesamt']} – Kohorte {key}: {s['kohorte']}")
    for k, (n, pct) in s["anteile"].items():
        print(f"  {k:16} {n:6} ({pct:5.1f} %)")
    print(export.shown(md.name))
    print(export.shown(csv_path.name))
    print(f"Rohdaten: {raw}")
    return 0


def write_baseline_md(path, s: dict, co, date: str, engineering: bool) -> None:
    def table(counter: dict, head: str) -> list[str]:
        rows = [f"| {head} | Anzahl |", "|---|---:|"]
        rows += [f"| {k} | {v} |" for k, v in counter.items()]
        return rows + [""]

    L = [f"# Ausgangslage Kohorte „{co.key}“ ({date})", "", co.description, "",
         f"- Berufe (P106, ohne Unterklassen): {', '.join(co.occupation_qids(engineering))}",
         f"- Fächer (P101): {', '.join(co.fields)}",
         f"- geboren {co.born_from}–{co.born_to}; historisch = P570 vorhanden oder geboren vor der 110-Jahres-Grenze",
         "- Europa: Wirken (P108/P69/P937/P1416 → P17, P937 direkt) oder P27 in der Staatenliste "
         f"(historische Staaten, die bis mindestens {co.active_from} bestanden)", "",
         f"**{s['gesamt']} Personen** mit Beruf oder Fach, davon **{s['kohorte']} in der Kohorte**.", ""]
    L += table(dict(s["via"]), "über")
    L += table(dict(s["zeitraum"]), "Geburtsjahr")
    L += table(dict(s["status_im_zeitraum"]), "Status (im Zeitraum)")
    L += table(dict(s["europa_im_zeitraum_historisch"]), "Europa-Bezug (im Zeitraum, historisch)")
    L += ["## Anteile in der Kohorte", "", "| Angabe | Anzahl | Anteil |", "|---|---:|---:|"]
    L += [f"| {k} | {n} | {pct} % |" for k, (n, pct) in s["anteile"].items()]
    L += ["", f"Sitelinks Median: {s['sitelinks_median']}. Mehrere Geburtsjahre (bester Rang): "
          f"{s['geburtsjahr_widerspruch']}.", ""]
    L += table(s["dekade"], "Geburtsdekade")
    L += table(s["ohne_sitelinks_dekade"], "ohne Sitelinks, Geburtsdekade")
    L += table(s["p27_land"], "P27 (Staat der Liste, Mehrfachnennung)")
    L += table(dict(s["kohorte_europa"]), "Europa-Bezug in der Kohorte")
    L += table(dict(s["grenzfall"]), "Grenzfall")
    L += table(dict(s["p21"]), "P21 (nur vorhandene Aussagen)")
    path.write_text("\n".join(L), encoding="utf-8")


# --- longlist ------------------------------------------------------------------------------------
GENDER = {"Q6581097": "männlich", "Q6581072": "weiblich"}


def cmd_longlist(client: CachedClient, key: str, europeana: bool) -> int:
    prof = profile.load()
    co = profile.cohort(prof, key)
    states = europe.load(profile.STATES_PATH)
    if not states:
        print("Zuerst `python -m glamsync scientists props` ausführen (Staatenliste fehlt).", file=sys.stderr)
        return 1
    cnames = {q: v["name"] for q, v in states["heutig"].items()}
    cnames.update({q: v["name"] for q, v in states["historisch"].items()})
    inp = longlist.gather(client, prof, key, europeana=europeana)
    rows = longlist.evaluate(inp, prof, key, cnames)
    for r in rows:
        r.gender = ",".join(GENDER.get(g, g) for g in r.gender.split(",") if g)
    rows.sort(key=lambda r: (-r.gap_fillable, -r.gap, int(r.qid[1:])))
    s = prof["shortlist"]
    inp.stats["shortlist_tauglich"] = sum(1 for r in rows if r.strength >= int(s["min_belegstaerke"])
                                          and r.classes >= int(s["min_quellenklassen"]))
    short = longlist.shortlist(rows, prof, co.target)
    missing, why = longlist.missing_rows(inp.missing_items, co, profile.living_cutoff_year(prof))
    conflicts = [c for r in rows for c in r.conflicts]
    date = export.today()

    # Namen für Dossiers: Quellen, Akademien, Preise, Benennungen; GND-Orte/-Körperschaften über P227
    names = {k: v for k, v in profile.annotated_qids(prof).items() if v}
    ids = sorted({e.value for r in short for e in r.evidence if str(e.value).startswith("Q")}
                 | {"P463", "P166", "P485"}, key=lambda x: (x[0], int(x[1:])))
    for q, e in props.fetch_entities(client, ids, "labels", "de|mul|en").items():
        lab = e.get("labels") or {}
        v = next((lab[k]["value"] for k in ("de", "mul", "en") if lab.get(k)), "")
        if v:
            names[q] = v
    uris = sorted({u for r in short for f in ("placeOfBirth", "placeOfDeath", "affiliation")
                   for u in r.gnd_hints.get(f) or []}
                  | {"https://d-nb.info/gnd/" + g for r in short for g in r.gnd_hints.get("professions") or []})
    wd = Wikidata(client, patient=True)
    hits = wd.lookup("P227", [u.rsplit("/", 1)[-1] for u in uris]) if uris else {}
    qs = sorted({q for v in hits.values() for q in v}, key=lambda x: int(x[1:]))
    plabels = {q: next((e["labels"][k]["value"] for k in ("de", "mul", "en") if (e.get("labels") or {}).get(k)), q)
               for q, e in props.fetch_entities(client, qs, "labels", "de|mul|en").items()}
    places = {u: " / ".join(f"{plabels.get(q, q)} ({q})" for q in hits.get(u.rsplit("/", 1)[-1], []))
              or f"GND {u.rsplit('/', 1)[-1]} (kein Item)" for u in uris}
    gnd_terms = {g.rsplit("/", 1)[-1]: v for g, v in places.items() if "(kein Item)" not in v}
    gnd_terms.update(json.loads(longlist.latest("gnd_personen_pilot_*.json").read_text(encoding="utf-8"))["terms"])

    tables = {
        "Longlist": (report.LIST_COLUMNS, [report.list_row(r) for r in rows]),
        "Shortlist": (["rang", *report.LIST_COLUMNS, "dossier"],
                      [{"rang": i, **report.list_row(r), "dossier": f"dossiers/{date}_naturwissenschaft_{key}_{i:02d}_{r.qid}.md"}
                       for i, r in enumerate(short, 1)]),
        "Aussagen": (["qid", "property", "wert", "quelle", "status", "datei"], []),
        "Widersprüche": (["qid", "property", "wikidata", "wikidata_genau", "gnd", "gnd_status", "anmerkung"], conflicts),
        "Fehlende Items": (["gnd", "name", "geburt", "tod", "laendercode", "biografie", "status", "hinweis"], missing),
        "Institutionen": (["qid", "institution", "rolle", "quelle", "status"], []),
        "Material-Bezüge": (["qid", "label", "europeana_agent", "europeana_objekte", "suche"],
                            [{"qid": r.qid, "label": r.label, "europeana_agent": ", ".join(r.agents),
                              "europeana_objekte": r.objects,
                              "suche": " OR ".join(f'edm_agent:"{longlist.AGENT_URI}{a}"' for a in r.agents)}
                             for r in rows if r.agents]),
        "Bilanz": (["kennzahl", "wert"], [{"kennzahl": k, "wert": v} for k, v in inp.stats.items()]
                   + [{"kennzahl": "longlist", "wert": len(rows)}, {"kennzahl": "shortlist", "wert": len(short)},
                      {"kennzahl": "widersprueche", "wert": len(conflicts)},
                      {"kennzahl": "fehlende_items", "wert": len(missing)}]),
    }
    xlsx, csvs = report.write_tables(tables, date, key)
    dossiers = report.write_dossiers(short, date, key, names, inp.formatter, gnd_terms, places)
    rq = report.check_query(short, date, key)
    md = export.out_path(date, f"naturwissenschaft_{key}", ".md")
    report.summary_md(md, date, key, inp.stats, rows, short, missing, why, conflicts, prof)
    print(f"Longlist {len(rows)}, shortlist-tauglich {inp.stats['shortlist_tauglich']}, Shortlist {len(short)}, "
          f"Widersprüche {len(conflicts)}, Fehlende Items {len(missing)}")
    for p in (xlsx, md, rq):
        print(export.shown(p.name))
    print(f"{len(csvs)} CSV, {len(dossiers)} Dossiers in out/{date}/dossiers/")
    return 0


# --- aussagen ------------------------------------------------------------------------------------
UNIQUE_QUERY = """SELECT ?x WHERE {{ ?x schema:description {desc} ; rdfs:label ?l .
  FILTER(?l IN ({labels})) }} LIMIT 5"""


def _lit(text: str, lang: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"@' + lang


def cmd_statements(client: CachedClient, key: str, path: str, tag: str = "") -> int:
    from pathlib import Path as _P
    prof = profile.load()
    src_path = _P(path) if path else longlist.latest(f"aussagen_{key}_*.yaml")
    if not src_path or not src_path.is_file():
        print(f"Faktendatei fehlt (data/scientists/aussagen_{key}_<datum>.yaml).", file=sys.stderr)
        return 1
    sources, persons, facts = statements.load(src_path)
    block = privacy.load(profile.BLOCKLIST_PATH)
    ents = entities.fetch(client, persons)
    cutoff = profile.living_cutoff_year(prof)
    wd = Wikidata(client, patient=True)
    labels = {q: longlist._label(e) for q, e in ents.items()}
    for f in facts:
        e = ents[f.qid]
        births = [p[0] for p in (statements.dates.wd_parts(v) for v in entities.values(e, "P569")) if p]
        living = not entities.statements(e, "P570") and (not births or min(births) > cutoff)
        statements.classify(f, e, sources, block, living)
        # Lehre 4: Label + Beschreibung je Sprache eindeutig
        if f.art == "neu" and f.prop in ("Dde", "Den"):
            lang = f.prop[1:]
            labs = [x for x in ((e.get("labels") or {}).get(lang), (e.get("labels") or {}).get("mul")) if x]
            if labs:
                rows = wd.query(UNIQUE_QUERY.format(desc=_lit(f.value, lang),
                                                    labels=", ".join(_lit(x, lang) for x in labs)))
                hits = sorted({r["x"].rsplit("/", 1)[-1] for r in rows} - {f.qid})
                if hits:
                    f.art, f.note = "pruefen", "Label + Beschreibung nicht eindeutig: " + ", ".join(hits)
    date = export.today()
    vals = sorted({v for f in facts for v in [f.value, *f.qualifiers.values()] if v[:1] == "Q" and v[1:].isdigit()},
                  key=lambda q: int(q[1:]))
    vlabels = {q: next((e["labels"][k]["value"] for k in ("de", "mul", "en") if (e.get("labels") or {}).get(k)), q)
               for q, e in props.fetch_entities(client, vals, "labels", "de|mul|en").items()}
    groups = statements.commands(facts, sources, date, labels)
    written: dict[tuple[str, str], str] = {}
    for (prop, art), gs in sorted(groups.items()):
        for pth in export.write_qs_groups(gs, prop, f"naturwissenschaft_{key}{tag}", art, date):
            written[(prop, art)] = pth.name
    rows = []
    for f in facts:
        datei = written.get((f.prop, f.art), "") if f.art in statements.ARTS and f.value else ""
        if datei and f.art == "pruefen":
            datei = "(#) " + datei
        rows.append({"qid": f.qid, "person": labels.get(f.qid, ""), "property": f.prop,
                     "wert": f.value, "wert_label": vlabels.get(f.value, ""),
                     "qualifikatoren": "; ".join(f"{k}={v}" for k, v in f.qualifiers.items()),
                     "quelle": f.source, "fundstelle": f.fundstelle, "status": f.art,
                     "hinweis": f.note or f.hint, "datei": datei})
    cols = ["qid", "person", "property", "wert", "wert_label", "qualifikatoren", "quelle", "fundstelle", "status",
            "hinweis", "datei"]
    csv_path = export.out_path(date, f"naturwissenschaft_{key}{tag}_aussagen", ".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    xlsx = export.out_path(date, f"naturwissenschaft_{key}", ".xlsx")
    if xlsx.is_file():
        report.replace_sheet(xlsx, "Aussagen" + tag, cols, rows)
    md = export.out_path(date, f"naturwissenschaft_{key}{tag or '_trockenlauf'}", ".md")
    report.statements_md(md, date, key, persons, labels, facts, sources, written, src_path.name,
                         "Aussagen aus Fachquellen" if tag else "Trockenlauf Aussagen")
    counts = Counter(f.art for f in facts)
    print(f"Aussagen: {len(facts)} – " + ", ".join(f"{k} {v}" for k, v in counts.most_common()))
    for name in sorted(set(written.values())):
        print(export.shown(name))
    print(export.shown(csv_path.name))
    print(export.shown(md.name))
    return 0


def main_args(argv=None):  # pragma: no cover - Einstieg für Tests der Argumente
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    register(sub)
    return ap.parse_args(argv)


# --- quellen -------------------------------------------------------------------------------------
GEPRIS_DIR = config.PROJECT_ROOT / "data" / "scientists" / "quellen" / "gepris_historisch" / "2025_12_03"


def cmd_sources(client: CachedClient, key: str, which: list[str], limit: int) -> int:
    """Freigegebene Quellen lesen (robots.txt und Mindestabstand beachten) → Faktendatei → Einordnung."""
    import yaml
    from urllib.parse import urlsplit
    from .. import http

    prof = profile.load()
    states = europe.load(profile.STATES_PATH)
    cnames = {q: v["name"] for k in ("heutig", "historisch") for q, v in states[k].items()}
    inp = longlist.gather(client, prof, key, europeana=False)
    rows = longlist.evaluate(inp, prof, key, cnames)
    s = prof["shortlist"]
    ok = [r for r in rows if r.strength >= int(s["min_belegstaerke"]) and r.classes >= int(s["min_quellenklassen"])
          and r.readable]
    picks: dict[str, list[tuple[str, str]]] = {}
    for src in which:
        prop = quellen.SOURCES[src]["prop"]
        sel = sorted({(r.qid, str(e.value)) for r in ok for e in r.evidence if e.counted and e.source == prop},
                     key=lambda x: int(x[0][1:]))
        picks[src] = sel[:limit] if limit else sel
    qids = sorted({q for sel in picks.values() for q, _ in sel}, key=lambda q: int(q[1:]))
    ents = entities.fetch(client, qids)
    place_q = {v for q in qids for p in ("P19", "P20") for v in entities.values(ents[q], p)
               if isinstance(v, str) and v.startswith("Q")}
    places = entities.fetch(client, place_q)
    julian = profile.julian_until(prof)
    stats: Counter = Counter()
    fq: dict = {"quellen": {}, "personen": {}}

    def person(q: str) -> dict:
        return fq["personen"].setdefault(q, {"name": longlist._label(ents[q]), "identitaet": {
            "status": "kennung", "grund": "Kennung der Quelle steht am Item"}, "aussagen": []})

    gepris_a, gepris_wd = {}, {}
    if "gepris" in picks:
        gepris_a, gepris_wd = quellen.gepris_load(GEPRIS_DIR, {v for _, v in picks["gepris"]})
    for src, sel in picks.items():
        conf = quellen.SOURCES[src]
        stats[f"{src}:personen"] = len(sel)
        for q, ident in sel:
            # zwei Kennungen derselben Quelle an einem Item: je Kennung eine eigene Fundstelle
            skey = f"{src}_{q}" if f"{src}_{q}" not in fq["quellen"] else f"{src}_{q}_{ident}"
            entry = {"s248": conf["s248"], "kennung": [conf["prop"], ident], "lizenz": conf["lizenz"]}
            if src == "gepris":
                fq["quellen"][skey] = entry
                antraege = gepris_a.get(ident, [])
                facts = quellen.gepris_facts(q, ident, antraege, gepris_wd.get(ident, ""), skey)
                stats[f"{src}:mit_antraegen"] += bool(antraege)
            else:
                url = conf["url"].format(ident)
                host = urlsplit(url).netloc
                allowed, delay = pages.allowed(client, url)
                if not allowed:
                    stats[f"{src}:robots_gesperrt"] += 1
                    continue
                http.MIN_INTERVAL[host] = max(http.MIN_INTERVAL.get(host, 0.2), conf["abstand"], delay)
                page = pages.fetch(client, url)
                if page["status"] != 200 or not pages.allowed(client, page["final_url"])[0]:
                    stats[f"{src}:nicht_lesbar"] += 1
                    continue
                text = pages.html_text(page["html"])
                parse = {"oebl": quellen.oebl_header, "bscz": quellen.bscz_fields, "saebi": quellen.saebi_fields}
                ld = parse[src](text)
                if ld is None:
                    stats[f"{src}:ohne_lebensdaten"] += 1
                    continue
                stats[f"{src}:gelesen"] += 1
                fq["quellen"][skey] = entry
                facts = quellen.life_facts(ents[q], ld, skey, places, julian)
            if facts:
                person(q)["aussagen"].extend(facts)
    date = export.today()
    # Teilläufe ohne GEPRIS dürfen die Faktendatei nicht ersetzen, aus der `institutionen` die Personen liest
    name, tag = (f"quellen_{key}", "_quellen") if "gepris" in which else (f"fachquelle_{key}_{'_'.join(which)}",
                                                                          f"_{'_'.join(which)}")
    out = config.PROJECT_ROOT / "data" / "scientists" / f"{name}_{date}.yaml"
    out.write_text(yaml.safe_dump(fq, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    print("Quellen: " + ", ".join(f"{k} {v}" for k, v in sorted(stats.items())))
    print(f"Faktendatei data/scientists/{out.name} (lokal)")
    return cmd_statements(client, key, str(out), tag=tag)


# --- institutionen (Schritt 5) ---------------------------------------------------------------------
INST_COLS = ["qid", "institution", "p31", "gruendung", "aufloesung", "gnd", "gnd_typ", "ror", "isil", "personen",
             "verbindungen", "quellen", "luecken", "hinweis"]
GEPRIS_COLS = ["gepris_id", "einrichtung", "wurzeleinrichtung", "typ", "ort", "gnd", "gnd_name", "status", "qid",
               "nachfolger_gepris", "personen", "antraege", "jahre", "fachsparten", "kandidaten", "hinweis"]


def cmd_institutions(client: CachedClient, key: str, rebuild: bool = False) -> int:
    import yaml

    from .. import gnddates as D
    from .. import pipeline
    from ..orgs import norm_name
    from ..sources import gnd as G
    from . import institutions as I

    date = export.today()
    dry = longlist.latest(f"aussagen_{key}_*.yaml")
    qpath = longlist.latest(f"quellen_{key}_*.yaml")
    if not qpath:
        print(f"Faktendatei quellen_{key}_<datum>.yaml fehlt (erst `scientists quellen`).", file=sys.stderr)
        return 1
    links, dry_missing = I.links_from_facts([p for p in (dry, qpath) if p])
    qdata = yaml.safe_load(qpath.read_text(encoding="utf-8"))
    # GEPRIS-Personen; Personen mit Identitätskonflikt bleiben draußen
    conflict = {q for q, p in qdata["personen"].items()
                if any("Identität" in (a.get("hinweis") or "") for a in p.get("aussagen") or [])}
    pid_person = {v["kennung"][1]: k.split("_")[1] for k, v in qdata["quellen"].items()
                  if k.startswith("gepris_") and k.split("_")[1] not in conflict}
    unresolved = I.gepris_unresolved(GEPRIS_DIR, pid_person)

    # 1. Wikidata: Items der Verknüpfungen, Items mit der GND der GEPRIS-Einrichtungen, GEPRIS-Nachfolger
    wd = Wikidata(client, patient=True)
    gepris_gnds = {i.gnd for i in unresolved.values() if i.gnd}
    holders = wd.lookup("P227", gepris_gnds)
    nf = {i.nf_qid for i in unresolved.values() if i.nf_qid}
    ents = entities.fetch(client, {l.qid for l in links} | {q for g in gepris_gnds for q in holders.get(g, [])} | nf)

    # 2. GND-Tabelle der Forschungseinrichtungen (Wurzeln + alle GND der Items und aus GEPRIS)
    dump = config.gnd_dump_path()
    if not dump or not dump.is_file():
        print("GND-Dump nicht gefunden: GND_DUMP_PATH in .env setzen.", file=sys.stderr)
        return 1
    item_gnds = {v for e in ents.values() for v in entities.values(e, "P227") if isinstance(v, str)}
    tstats = I.ensure_table(dump, item_gnds | gepris_gnds, rebuild)
    by_gnd = {b.gnd: b for b in G.load_table(I.TABLE)}
    near = {n for g in item_gnds | gepris_gnds if g in by_gnd for n in (*by_gnd[g].predecessors, *by_gnd[g].successors)}
    if near - set(by_gnd):  # Vorgänger/Nachfolger ohne Wurzeltyp (z. B. KWI ohne Oberbegriff) nachziehen
        tstats = I.ensure_table(dump, item_gnds | gepris_gnds | near)
        by_gnd = {b.gnd: b for b in G.load_table(I.TABLE)}
    redirects, rinfo = pipeline.gnd_redirects()
    gnd_names = {g: [b.name, *b.variants] for g, b in by_gnd.items() if g in item_gnds | gepris_gnds}

    # 3. GEPRIS-Einrichtungen ohne Item zuordnen (nur über die GND)
    res = {eid: I.resolve(inst, holders, gnd_names, redirects, ents) for eid, inst in unresolved.items()}
    # Kandidaten für Einrichtungen ohne Item (nur Bericht, kein Namensabgleich als Zuordnung – Lehre 2)
    research = [b for b in by_gnd.values() if b.types]
    by_norm: dict[str, list] = {}
    for b in research:
        for n in {b.name, *b.variants}:
            by_norm.setdefault(norm_name(n), []).append(b)
    open_names = {n for eid, inst in unresolved.items() if res[eid][0] in (I.FEHLT, I.KEIN_GND)
                  for n in (inst.name, inst.root_name)}
    wd_hits = wd.label_hits(open_names, ["de", "mul"]) if open_names else {}

    def candidates(inst) -> str:
        out = []
        for n in dict.fromkeys((inst.name, inst.root_name)):
            out += [f"GND {b.gnd} „{b.name}“ ({', '.join(b.place_names) or '–'})"
                    for b in by_norm.get(norm_name(n), []) if b.gnd != inst.gnd]
            out += [f"Wikidata {q} (Label „{n}“)" for q in sorted(wd_hits.get(n, ()))]
        return "; ".join(dict.fromkeys(out))

    # 4. Institutions-Items: Bestand und Zeitraum aus der GND-Kette (Regeln gnddates)
    resolved_items = {qid for st, qid, _ in res.values() if st == I.UEBER_GND}
    inst_items = {l.qid for l in links} | resolved_items
    full = pipeline._full_entities(client, inst_items)
    glam_gnds = {b.gnd for b in G.load_table(config.GND_TABLE)}
    neighbors = {n for g in item_gnds | gepris_gnds if g in by_gnd
                 for n in (*by_gnd[g].predecessors, *by_gnd[g].successors)}
    holders_all = wd.lookup("P227", item_gnds | gepris_gnds | neighbors)
    others = {q for g in neighbors for q in holders_all.get(g, [])} - set(full)
    full.update(pipeline._full_entities(client, others))

    def all_labels(e: dict) -> list[str]:
        return [x["value"] for x in e.get("labels", {}).values()] + \
               [a["value"] for xs in e.get("aliases", {}).values() for a in xs]

    ctx = D.Context(holders=holders_all, labels={q: all_labels(e) for q, e in full.items()},
                    current_year=int(date[:4]))
    ctx.building_classes = pipeline._building_classes(
        wd, {c for q in inst_items if q in full for c in D.values(full[q].get("claims", {}), "P31")})
    dprops, bodies_of, skipped_glam = [], {}, set()
    for q in sorted(inst_items, key=lambda x: int(x[1:])):
        claims = (full.get(q) or {}).get("claims", {})
        gnds = [v for v in D.values(claims, "P227") if isinstance(v, str)]
        if set(gnds) & glam_gnds:
            skipped_glam.add(q)
            continue
        bodies = [by_gnd[g] for g in dict.fromkeys(gnds) if g in by_gnd]
        if bodies:
            bodies_of[q] = bodies
            dprops += D.item_proposals(q, claims, bodies, ctx)
    # KWI: übergeordnete Organisation KWG am Item oder GEPRIS-Einrichtungstyp „Kaiser-Wilhelm-Institute“
    kwi_items = {q for q in inst_items if I.KWG in D.values((full.get(q) or {}).get("claims", {}), "P749")} | \
                {res[eid][1] for eid, inst in unresolved.items() if inst.typ == I.KWI and res[eid][1]}
    # Nachfolger eines KWI: Items mit der GND eines Folgesatzes
    kwi_successors = {q for k in kwi_items for g in D.values((full.get(k) or {}).get("claims", {}), "P227")
                      if g in by_gnd for n in by_gnd[g].successors for q in holders_all.get(n, [])}
    dprops = I.hold_kwi(dprops, kwi_items, kwi_successors)

    # Kaiser-Wilhelm-Institute, Modell A: Kette P1365/P1366, CREATE-Entwürfe, Handliste
    kwi_gnds = {i.gnd for i in unresolved.values() if i.typ == I.KWI and i.gnd} | \
               {v for q in kwi_items for v in D.values((full.get(q) or {}).get("claims", {}), "P227") if isinstance(v, str)}
    kwi_names = set()
    for g in kwi_gnds:
        b = by_gnd.get(g)
        if b and not holders_all.get(g):
            kwi_names.add(re.sub(r"\s*\([^)]*\)$", "", b.name))
        if b:
            kwi_names.update(b.neighbors.get(n, {}).get("name", "") for n in b.successors)
    kwi_hits = wd.label_hits({n for n in kwi_names if n}, ["de", "mul"])
    kwi = I.kwi_model_a(kwi_gnds, by_gnd, holders_all, {q: e.get("claims", {}) for q, e in full.items()},
                        unresolved, kwi_hits, date)
    for eid, (q, hint) in kwi.p108.items():
        res[eid] = (I.PRUEFEN, q, hint)
    fq: dict = {"quellen": {}, "personen": {}}
    # mehrere GEPRIS-Einträge (Institut, Standort) können auf dasselbe Item führen → je Person und Item eine Aussage
    merged: dict[str, I.GeprisInst] = {}
    for eid, inst in unresolved.items():
        st, qid, hint = res[eid]
        if not qid or st not in (I.UEBER_GND, I.PRUEFEN):
            continue
        k = f"{st}|{qid}"
        if k in merged:
            m = merged[k]
            m.antraege += inst.antraege
            if inst.name not in m.name.split("; "):
                m.name += f"; {inst.name}"
            continue
        merged[k] = I.GeprisInst(inst.eid, inst.name, inst.typ, inst.typ_fein, inst.root_name, inst.ort, inst.land,
                                 inst.gnd, inst.nf_qid, list(inst.antraege))
        merged[k].hint = hint
    for k, inst in merged.items():
        st, qid = k.split("|")
        for person, facts in I.p108_facts(inst, st, qid, inst.hint).items():
            src = f"gepris_{person}"
            fq["quellen"][src] = qdata["quellen"][src]
            entry = fq["personen"].setdefault(person, {k: v for k, v in qdata["personen"][person].items()
                                                       if k != "aussagen"} | {"aussagen": []})
            entry["aussagen"].extend(facts)

    lab = {q: (e.get("labels", {}).get("de") or e.get("labels", {}).get("mul") or
               next(iter(e.get("labels", {}).values()), {})).get("value", "") for q, e in full.items()}
    gnd_of = {q: ", ".join(b.gnd for b in bs) for q, bs in bodies_of.items()}
    tag = f"naturwissenschaft_{key}_institutionen"
    files = pipeline.write_gnd_date_files(dprops, lab, gnd_of, tag, date)
    ref = lambda g: f'\tS248\tQ36578\tS227\t"{g}"\tS813\t+{date}T00:00:00Z/11'  # noqa: E731
    for prop in ("P1366", "P1365"):
        groups = [[f"{q}\t{p}\t{v}" + ref(g)] for q, p, v, g in kwi.chain if p == prop]
        files += export.write_qs_groups(groups, prop, tag, "neu", date)
    files += export.write_qs_groups(kwi.creates, "P227", tag, "neue_items_pruefen", date)

    # 5. Berichte
    kwi_nf = {i.nf_qid for i in unresolved.values() if i.typ == I.KWI and i.nf_qid}
    links_of: dict[str, list] = {}
    for l in links:
        links_of.setdefault(l.qid, []).append(l)
    for eid, inst in unresolved.items():
        st, qid, _ = res[eid]
        if st == I.UEBER_GND:
            links_of.setdefault(qid, []).extend(I.Link(a[0], "P108", qid, f"gepris_{a[0]}") for a in inst.antraege)
    inv_ents = entities.fetch(client, inst_items)
    inv = [I.inventory_row(q, inv_ents[q], links_of.get(q, []), bodies_of.get(q, []), q in skipped_glam, kwi_nf)
           for q in sorted(inst_items, key=lambda x: int(x[1:])) if q in inv_ents]
    # ROR (P6782) aus dem Dump – nur über die Wikidata-Kennung im ROR-Satz
    ror_rows, ror_info = [], ""
    rdump = I.ror_dump()
    if rdump:
        index = I.ror_index(rdump)
        by_qid: dict[str, list[str]] = {}
        for rid, r in index.items():
            for qq in r["wikidata"]:
                by_qid.setdefault(qq, []).append(rid)
        cand_ids = {rid for q in inst_items for rid in by_qid.get(q, [])}
        ror_holders = wd.lookup("P6782", cand_ids) if cand_ids else {}
        for q in sorted(inst_items, key=lambda x: int(x[1:])):
            if q in inv_ents:
                for action, rid, note in I.ror_check(q, inv_ents[q], index, by_qid, ror_holders):
                    ror_rows.append({"qid": q, "label": lab.get(q, ""), "ror": rid, "aktion": action, "hinweis": note})
        ror_info = rdump.name
        cmd = lambda r: f'{r["qid"]}\tP6782\t"{r["ror"]}"\tS248\t{I.ROR_ITEM}\tS813\t+{date}T00:00:00Z/11'  # noqa: E731
        files += export.write_qs_groups([[cmd(r)] for r in ror_rows if r["aktion"] == "neu"], "P6782", tag, "neu", date)
        files += export.write_qs_groups(
            [[f'## {r["qid"]} „{r["label"]}“ – {r["hinweis"]}', "#" + cmd(r)] for r in ror_rows if r["aktion"] == "pruefen"],
            "P6782", tag, "pruefen", date)
    grows = []
    for eid, inst in sorted(unresolved.items(), key=lambda x: -len(x[1].antraege)):
        st, qid, hint = res[eid]
        b = by_gnd.get(inst.gnd)
        if inst.typ == I.KWI and st in (I.FEHLT, I.KEIN_GND):
            hint += "; Kaiser-Wilhelm-Institut (Modell A): CREATE-Entwurf in …_neue_items_pruefen_…"
        grows.append({"gepris_id": eid, "einrichtung": inst.name, "wurzeleinrichtung": inst.root_name,
                      "typ": inst.typ_fein or inst.typ, "ort": inst.ort, "gnd": inst.gnd,
                      "gnd_name": b.name if b else "", "status": st, "qid": qid, "nachfolger_gepris": inst.nf_qid,
                      "personen": len({a[0] for a in inst.antraege}), "antraege": len(inst.antraege),
                      "jahre": "–".join(dict.fromkeys(str(y) for y in (inst.years[:1] + inst.years[-1:]))),
                      "fachsparten": "; ".join(f"{k} {v}" for k, v in inst.fachsparten.most_common(3)),
                      "kandidaten": candidates(inst) if st in (I.FEHLT, I.KEIN_GND) else "", "hinweis": hint})
    for m in dry_missing:
        grows.append({"gepris_id": "", "einrichtung": "", "wurzeleinrichtung": "", "typ": "", "ort": "", "gnd": "",
                      "gnd_name": "", "status": I.KEIN_GND, "qid": "", "nachfolger_gepris": "", "personen": 1,
                      "antraege": "", "jahre": "", "fachsparten": "", "kandidaten": "",
                      "hinweis": f"Trockenlauf ({m['quelle']}, {m['prop']}): {m['hinweis']}"})
    inv_csv = export.out_path(date, f"naturwissenschaft_{key}_institutionen_bestand", ".csv")
    gep_csv = export.out_path(date, f"naturwissenschaft_{key}_institutionen_ohne_item", ".csv")
    dat_csv = export.out_path(date, f"naturwissenschaft_{key}_institutionen_gnd_daten", ".csv")
    ror_csv = export.out_path(date, f"naturwissenschaft_{key}_institutionen_ror", ".csv")
    for path, cols, rows in ((inv_csv, INST_COLS, inv), (gep_csv, GEPRIS_COLS, grows),
                             (ror_csv, ["qid", "label", "ror", "aktion", "hinweis"], ror_rows)):
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, delimiter=";")
            w.writeheader()
            w.writerows(rows)
    with dat_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["qid", "label", "gnd_item", "gnd_satz", "property", "wert", "aktion", "regel", "qualifikatoren",
                    "hinweis"])
        for x in dprops:
            w.writerow([x.qid, lab.get(x.qid, ""), gnd_of.get(x.qid, ""), x.gnd, x.prop, x.value, x.action, x.rule,
                        x.qualifiers.strip().replace("\t", " "), x.note])
    # Kohorten-Arbeitsmappe des letzten Longlist-Laufs (Blatt „Institutionen“ wird ersetzt)
    xlsx = max(config.PROJECT_ROOT.joinpath("out").glob(f"*/*_naturwissenschaft_{key}.xlsx"), default=None)
    if xlsx:
        report.replace_sheet(xlsx, "Institutionen", INST_COLS, inv)
    summary = {"date": date, "key": key, "links": len(links), "items": len(inst_items), "inv": inv,
               "gepris": grows, "status": Counter(r["status"] for r in grows), "dprops": dprops,
               "rules": Counter((x.rule, x.action) for x in dprops), "files": [p.name for p in files],
               "skipped_glam": len(skipped_glam), "with_bodies": len(bodies_of), "table": tstats,
               "redirects": rinfo, "p108_persons": len(fq["personen"]), "xlsx": xlsx.name if xlsx else "",
               "reports": [inv_csv.name, gep_csv.name, dat_csv.name, ror_csv.name], "kwi": kwi, "lab": lab,
               "ror": ror_rows, "ror_dump": ror_info}
    md = export.out_path(date, f"naturwissenschaft_{key}_institutionen_befund", ".md")
    report.institutions_md(md, summary)
    print(f"Institutionen: {len(inst_items)} Items ({len(resolved_items)} neu über GND zugeordnet), "
          f"GEPRIS ohne Item: " + ", ".join(f"{k} {v}" for k, v in summary["status"].most_common()))
    print("GND-Daten: " + ", ".join(f"{r}/{a} {n}" for (r, a), n in sorted(summary["rules"].items())))
    for name in [*summary["files"], *summary["reports"], md.name]:
        print(export.shown(name))
    if fq["personen"]:
        out = DATA_DIR_SC / f"institutionen_{key}_{date}.yaml"
        out.write_text(yaml.safe_dump(fq, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
        print(f"Faktendatei data/scientists/{out.name} (lokal)")
        return cmd_statements(client, key, str(out), tag="_institutionen")
    return 0


DATA_DIR_SC = config.PROJECT_ROOT / "data" / "scientists"


# --- verify (nach dem Einspielen) ----------------------------------------------------------------
def cmd_verify(client: CachedClient, key: str, days: list[str]) -> int:
    from . import verify as V

    if config.WIKIDATA_CACHE_HOURS > 0:
        print(f"Hinweis: Wikidata-Cache {config.WIKIDATA_CACHE_HOURS} h – für die Kontrolle "
              "GLAMSYNC_WIKIDATA_CACHE_HOURS=0 setzen.", file=sys.stderr)
    files = sorted(p for d in days for p in (config.PROJECT_ROOT / "out" / d).glob(f"*_naturwissenschaft_{key}*.txt")
                   if V.NAME.match(p.name))
    cmds = [c for p in files for c in V.parse_file(p)]
    wd = Wikidata(client, patient=True)
    creates = {c.create_gnd for c in cmds if c.prop == "CREATE" and c.create_gnd}
    created = wd.lookup("P227", creates) if creates else {}
    ents = entities.fetch(client, {c.qid for c in cmds if c.qid})
    rows = []
    for c in cmds:
        if c.prop == "CREATE":
            qs = created.get(c.create_gnd, [])
            st, note = ("angekommen", f"Item {', '.join(qs)}") if qs else ("fehlt", f"kein Item mit GND {c.create_gnd}")
        else:
            st, note = V.check(c, ents.get(c.qid))
        rows.append({"datei": c.datei, "zeile": c.zeile, "auskommentiert": "ja" if c.commented else "", "qid": c.qid,
                     "property": c.prop, "wert": c.value, "status": st, "hinweis": note})
    date = export.today()
    out = export.out_path(date, f"naturwissenschaft_{key}_verify", ".csv")
    cols = ["datei", "zeile", "auskommentiert", "qid", "property", "wert", "status", "hinweis"]
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    L = [f"# Kontrolle nach dem Einspielen, Kohorte „{key}“ ({date})", "",
         f"Wikidata-Cache: {config.WIKIDATA_CACHE_HOURS} h. Geprüft: Ordner {', '.join(days)}. "
         "Auskommentierte Zeilen zählen getrennt (von Hand freigegeben?).", "",
         "| Datei | Befehle | angekommen | teilweise | fehlt | ausk. angekommen | ausk. fehlt |", "|---|---:|---:|---:|---:|---:|---:|"]
    for f in dict.fromkeys(r["datei"] for r in rows):
        rs = [r for r in rows if r["datei"] == f]
        d = Counter(r["status"] for r in rs if not r["auskommentiert"])
        k = Counter(r["status"] for r in rs if r["auskommentiert"])
        L.append(f"| `{f}` | {len(rs)} | {d['angekommen']} | {d['teilweise']} | {d['fehlt']} | "
                 f"{k['angekommen'] + k['teilweise']} | {k['fehlt']} |")
    tot = Counter(r["status"] for r in rows if not r["auskommentiert"])
    L += ["", f"Direkte Zeilen gesamt: angekommen {tot['angekommen']}, teilweise {tot['teilweise']}, fehlt {tot['fehlt']}.",
          "", "## Teilweise oder fehlend (direkte Zeilen)", ""]
    L += [f"- `{r['datei']}` Z. {r['zeile']}: {r['qid']} {r['property']} {r['wert']} – {r['status']}"
          + (f" ({r['hinweis']})" if r["hinweis"] else "") for r in rows
          if not r["auskommentiert"] and r["status"] != "angekommen"] or ["- keine"]
    md = export.out_path(date, f"naturwissenschaft_{key}_verify", ".md")
    md.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"Befehle {len(rows)}: direkt " + ", ".join(f"{k} {v}" for k, v in tot.most_common()))
    print(export.shown(out.name))
    print(export.shown(md.name))
    return 0


# --- neue-personen -------------------------------------------------------------------------------------
NEW_COLS = ["gnd", "name", "geburt", "tod", "status", "items", "hinweis"]


def cmd_new_persons(client: CachedClient, key: str) -> int:
    import csv

    from . import newitems as N

    gpath = longlist.latest("gnd_personen_pilot_*.json")
    listed = sorted(config.PROJECT_ROOT.glob(f"out/*/*_naturwissenschaft_{key}_fehlende_items.csv"))
    if not gpath or not listed:
        print("GND-Auszug oder …_fehlende_items.csv fehlt (erst `scientists longlist`).", file=sys.stderr)
        return 1
    with listed[-1].open(encoding="utf-8-sig", newline="") as fh:
        wanted = [r["gnd"] for r in csv.DictReader(fh, delimiter=";")]
    by_id, _ = longlist.load_gnd(gpath)
    recs = [by_id[g] for g in wanted if g in by_id]
    mapping = profile.cohort(profile.load(), key).gnd_occupations
    wd = Wikidata(client, patient=True)

    p227 = wd.lookup("P227", [r["gnd"] for r in recs])
    p214 = wd.lookup("P214", [v for r in recs for v in r.get("viaf") or []])
    hits = wd.label_hits({n for r in recs for n in N.search_names(r)}, ["de", "en", "mul"])
    ents = entities.fetch(client, {q for qs in hits.values() for q in qs})

    # Berufe: Profiltabelle, sonst Item mit der GND des Berufsbegriffs; Orte: Item mit der GND und Koordinate
    jobs = sorted({g for r in recs for g in r.get("professions") or []})
    places = sorted({N.gnd_ref(v) for r in recs for k in ("placeOfBirth", "placeOfDeath", "placeOfActivity")
                     for v in r.get(k) or []})
    others = sorted({N.gnd_ref(v) for r in recs for k in ("affiliation", "fieldOfStudy") for v in r.get(k) or []})
    held = wd.lookup("P227", jobs + places + others)
    ref_ents = entities.fetch(client, {q for qs in held.values() for q in qs} | {v["p106"] for v in mapping.values()})
    job_item = {g: v["p106"] for g, v in mapping.items()}
    for g in jobs:
        qs = [q for q in held.get(g, []) if N.OCCUPATION_CLASSES & set(entities.values(ref_ents[q], "P31"))]
        if g not in job_item and len(qs) == 1:
            job_item[g] = qs[0]
    place_item = {}
    for g in places:
        qs = [q for q in held.get(g, []) if entities.values(ref_ents[q], "P625")]
        if len(qs) == 1:
            place_item[g] = qs[0]
    link_item = {g: held[g][0] for g in others
                 if len(held.get(g, [])) == 1 and "Q5" not in entities.values(ref_ents[held[g][0]], "P31")}
    date = export.today()
    drafts, assign, rows, stats = [], [], [], Counter()
    pilot = {v["p106"] for v in mapping.values()}
    # Bezeichnung wie in der GND (nicht das Wikidata-Label: „Materialwissenschaft“ ist ein Anachronismus)
    names_f = {v["p106"]: v["name"] for v in mapping.values() if v["name"].endswith("in")}
    names_m = {v["p106"]: v["name"] for v in mapping.values() if not v["name"].endswith("in")}

    def describe(q: str) -> str:
        e = ents.get(q) or ref_ents.get(q) or entities.fetch(client, [q])[q]
        text = (e.get("descriptions") or {}).get("de") or (e.get("descriptions") or {}).get("en") or "ohne Beschreibung"
        return f"{q} ({text[:80]}{', hat GND' if entities.values(e, 'P227') else ''})"

    for r in recs:
        name = N.natural_name(r["preferredNameForThePerson"][0])
        born, died = (N.life_date(r, k)[0] for k in ("dateOfBirth", "dateOfDeath"))
        status, items = N.duplicate(r, p227, p214, hits, ents)
        note = ""
        if not status and (note := N.is_thin(r)):
            status = N.DUENN
        if not status:
            occ = []
            for q in dict.fromkeys(job_item[g] for g in r.get("professions") or [] if g in job_item):
                lab = (ref_ents.get(q) or {}).get("labels") or entities.fetch(client, [q])[q].get("labels", {})
                occ.append({"qid": q, "de": names_m.get(q) or lab.get("de"), "de_f": names_f.get(q),
                            "en": lab.get("en"), "pilot": q in pilot})
            d = N.build(r, occ, place_item, date, link_item)
            info = [f"GND-Angabe: {x[:160]}" for x in r.get("biographicalOrHistoricalInformation") or []]
            info += [f"{prop}: {link_item[g]} {(ref_ents[link_item[g]].get('labels') or {}).get('de', '')}"
                     for prop, key_ in (("P1416", "affiliation"), ("P101", "fieldOfStudy"))
                     for g in map(N.gnd_ref, r.get(key_) or []) if g in link_item]
            info += [f"P937: {place_item[g]} {(ref_ents[place_item[g]].get('labels') or {}).get('de', '')}"
                     for g in map(N.gnd_ref, r.get("placeOfActivity") or []) if g in place_item]
            hint = [f"## {name} – https://d-nb.info/gnd/{r['gnd']} – vor dem Anlegen Identität und Relevanz prüfen"]
            if items:
                info.append("Namensgleich ohne Geburtsdatum, vorher ausschließen: " + "; ".join(map(describe, items)))
            drafts.append(hint + [f"## {x}" for x in info + d.notes] + d.lines)
            status, note = N.NEU, "; ".join(d.notes)
        elif status in (N.VIAF_TREFFER, N.DUBLETTE):
            why = "dieselbe VIAF-Kennung" if status == N.VIAF_TREFFER else "gleicher Name, passendes Geburtsjahr"
            for q in items:
                assign.append([f"## {name}, geb. {born.text()} (GND {r['gnd']}): {describe(q)} – {why} – Person prüfen",
                               f'#{q}\tP227\t"{r["gnd"]}"\tS813\t+{date}T00:00:00Z/11'])
        stats[status] += 1
        rows.append({"gnd": r["gnd"], "name": name, "geburt": born.text(), "tod": died.text(), "status": status,
                     "items": " ".join(items), "hinweis": note})

    written = []
    for groups, prop, art in ((drafts, "P31", "neue_items_pruefen"), (assign, "P227", "zuordnen_pruefen")):
        stem = export.qs_stem(date, prop, "naturwissenschaft", key, "personen", art)
        for i in range(0, len(groups), 50):          # höchstens 50 CREATE je Datei
            path = export.day_dir(date) / f"{stem}_part{i // 50 + 1:02d}.txt"
            path.write_text("\n".join(x for g in groups[i:i + 50] for x in g) + "\n", encoding="utf-8")
            written.append(path)
    table = export.out_path(date, f"naturwissenschaft_{key}_personen_ohne_item", ".csv")
    with table.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=NEW_COLS, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    print("GND-Personen der Liste „ohne Item“: " + ", ".join(f"{k} {v}" for k, v in stats.most_common()))
    for path in written + [table]:
        print(path.relative_to(config.PROJECT_ROOT))
    return 0
