"""Ablaufsteuerung für fetch / compare / export-qs."""

from __future__ import annotations

import csv
import json
import logging
import re
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from . import config, export
from .http import CachedClient, SkippedRequest
from .match import (
    RecordMatch,
    build_lookups,
    classify_record,
    decide_qid,
    hold_duplicate_fixes,
    hold_name_mismatches,
    name_candidates,
    p7704_duplicates,
    resolve_collisions,
    wikidata_format_findings,
)
from .models import FEHLT, FORMATFEHLER, IDENTISCH, KEIN_TREFFER, KONFLIKT, MEHRDEUTIG, Finding, SourceRecord, Statement, WikidataItem
from .normalize import PROPERTIES, compare_key, normalize
from .orgs import NAME_PRUEFEN  # neuer Wert, Name abweichend → auskommentiert zur Handprüfung
from .sources import ddb, europeana
from .sources.wikidata import TYPES, Wikidata

log = logging.getLogger(__name__)
STATUSES = [IDENTISCH, FEHLT, NAME_PRUEFEN, FORMATFEHLER, KONFLIKT, MEHRDEUTIG]
NAME_CHECK_PROPS = ("P13081",)  # neue Werte nur bei gleichem Namen direkt, sonst <datum>_<P>_<land>_pruefen_…


# --- Persistenz ----------------------------------------------------------------
def _data_path(name: str) -> Path:
    return config.DATA_DIR / f"{name}.json"


def _save(name: str, obj) -> Path:
    p = _data_path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def _load(name: str):
    """Lädt data/<name>.json; Wikidata-Grundmengen nur, solange jünger als GLAMSYNC_WIKIDATA_CACHE_HOURS."""
    import time

    p = _data_path(name)
    if not p.is_file():
        return None
    if name.startswith("wikidata_") and time.time() - p.stat().st_mtime > config.WIKIDATA_CACHE_HOURS * 3600:
        log.info("%s ist älter als %g h – wird neu von Wikidata geladen", p.name, config.WIKIDATA_CACHE_HOURS)
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def _items_from_json(d: dict) -> dict[str, WikidataItem]:
    out = {}
    for q, it in d.items():
        claims = {p: [Statement(**s) for s in sts] for p, sts in it["claims"].items()}
        out[q] = WikidataItem(q, it["labels"], it["p31"], it["p17"], claims)
    return out


def parse_types(types: str) -> list[str]:
    ts = [t.strip() for t in types.split(",") if t.strip()]
    unknown = [t for t in ts if t not in TYPES]
    if unknown:
        raise SystemExit(f"Unbekannte Typen: {unknown} (erlaubt: {', '.join(TYPES)})")
    return ts


# --- fetch -----------------------------------------------------------------------
def fetch_europeana(client: CachedClient) -> list[SourceRecord]:
    records = europeana.fetch(client)  # alle Länder; gefiltert wird in compare
    _save("europeana", [r.to_dict() for r in records])
    return records


def fetch_ddb(client: CachedClient, types: list[str] | None, limit: int | None) -> list[SourceRecord]:
    sectors = {ddb.TYPE_TO_SECTOR[t] for t in types} if types else None
    records = ddb.fetch(client, sectors=sectors, limit=limit)
    if not limit:
        _save("ddb_" + ("-".join(sorted(types)) if types else "alle"), [r.to_dict() for r in records])
    return records


def fetch_wikidata(client: CachedClient, country: str, types: list[str], subclasses: bool) -> dict[str, dict]:
    wd = Wikidata(client, patient=True)  # lange Abfrageserie: bei Drosselung warten statt abbrechen
    result = {}
    for t in types:
        qids = wd.base_set(country, TYPES[t], subclasses)
        log.info("Wikidata %s/%s: %d Items", country, t, len(qids))
        items = wd.fetch_items(qids)
        result[t] = {q: asdict(it) for q, it in items.items()}
        _save(f"wikidata_{country}_{t}{'_sub' if subclasses else ''}", result[t])
    return result


# --- compare ---------------------------------------------------------------------
def compare(client: CachedClient, country: str, types: list[str], limit: int | None = None,
            subclasses: bool = True, sources: tuple[str, ...] = ("europeana", "ddb")) -> dict:
    wd = Wikidata(client, patient=True)  # wie organisations/websites: bei 429 warten
    date = export.today()
    notes: list[str] = []

    # 1. Quellen laden – immer frisch aus dem HTTP-Cache aufgebaut, damit Änderungen
    #    an der Normalisierung sofort wirken (data/*.json ist nur Ausgabe).
    country_en = wd.country_label_en(country)
    all_eu = fetch_europeana(client)
    europeana_org_ids = {r.source_id for r in all_eu}
    records: list[SourceRecord] = []
    if "europeana" in sources:
        eu = [r for r in all_eu if r.country == country_en]
        records += eu[:limit] if limit else eu
    if "ddb" in sources:
        if country != "Q183":
            notes.append("DDB nur für Deutschland (Q183) berücksichtigt.")
        else:
            records += fetch_ddb(client, types, limit)
    log.info("Quell-Einrichtungen: %s", dict(Counter(r.source for r in records)))

    # 2. Grundmenge (nur ohne --limit, sonst Trockenlauf ohne Gesamtstatistik)
    base: dict[str, dict[str, WikidataItem]] = {}
    if not limit:
        for t in types:
            name = f"wikidata_{country}_{t}{'_sub' if subclasses else ''}"
            d = _load(name) or fetch_wikidata(client, country, [t], subclasses)[t]
            base[t] = _items_from_json(d)
    else:
        notes.append("Trockenlauf: Wikidata-Grundmenge nicht geladen, Formatprüfung nur für zugeordnete Items.")

    # 3. Rückwärtssuche der Identifikatoren in Wikidata
    raw_lookups: dict[str, dict[str, list[str]]] = {}
    for prop in ("P791", "P227", "P214", "P213", "P13081"):
        vals = {v for r in records for v in r.ids.get(prop, [])}
        if prop == "P791":  # Groß-/Kleinschreibung: beide Varianten suchen
            vals |= {v.upper() for v in vals}
        if prop == "P213":  # falls mit Leerzeichen eingetragen
            vals |= {" ".join(v[i:i + 4] for i in range(0, 16, 4)) for v in vals}
        raw_lookups[prop] = wd.lookup(prop, vals) if vals else {}
    p7704_scan = wd.p7704_non_agent()
    raw_lookups["P7704"] = {}
    for r in p7704_scan:
        if "deprecated" not in r["rank"].lower():
            raw_lookups["P7704"].setdefault(r["value"], []).append(r["qid"])
    lookups = build_lookups(raw_lookups)

    # 4. Zuordnung
    redirects = wd.resolve_redirects({q for r in records for q in r.qids})
    matches: list[RecordMatch] = [decide_qid(r, lookups, redirects) for r in records]

    # 5. Detaildaten für alle beteiligten Items
    org_scan_qids = {r["qid"] for r in p7704_scan
                     if (normalize("P7704", r["value"]) or "").startswith("organisation/")
                     or not normalize("P7704", r["value"])}
    needed = {m.qid for m in matches if m.qid} | org_scan_qids
    items: dict[str, WikidataItem] = {}
    for t in base.values():
        items.update(t)
    items.update(wd.fetch_items(needed - set(items)))

    for m in matches:
        if m.qid and not (items[m.qid].labels or items[m.qid].p31 or items[m.qid].claims):
            m.note = (m.note + "; " if m.note else "") + "QID existiert nicht (gelöscht?)"
            m.qid, m.status = None, "kein_treffer"
        classify_record(m, items, lookups)

    findings = [f for m in matches for f in m.findings]
    already = {(f.qid, f.prop, f.old_value) for f in findings if f.old_value}
    wd_scope = {q: items[q] for q in (set(items) if base else needed)}
    wd_findings = wikidata_format_findings(wd_scope, europeana_org_ids, already)
    wd_findings += p7704_duplicates(p7704_scan)
    hold_duplicate_fixes(findings + wd_findings)
    resolve_collisions(findings + wd_findings)

    # 5b. Namensprüfung wie bei organisations: Eine DDB-ID über eine gemeinsame ISIL/GND kann zu
    #     einer Haupt- oder Teileinrichtung gehören. Ohne gleichen Namen (Label/Alias, alle Sprachen)
    #     nur auskommentiert zur Handprüfung.
    checked = [f for f in findings if f.prop in NAME_CHECK_PROPS and f.action == "new" and f.status == FEHLT]
    if checked:
        raw_names = wd.all_names({f.qid for f in checked})
        wd_names = {q: list(d["labels"].values()) + d["aliases"] for q, d in raw_names.items()}
        src_names = {r.source_id: r.label for r in records}
        n = hold_name_mismatches(checked, src_names, wd_names)
        log.info("Namensprüfung %s: %d von %d neuen Werten zur Handprüfung", "/".join(NAME_CHECK_PROPS), n, len(checked))

    # 6. Ausgabe
    match_rows = []
    for m in matches:
        r = m.record
        match_rows.append({
            "source": r.source, "source_id": r.source_id, "label": r.label, "url": r.url,
            "qid": m.qid or "", "wikidata_label": items[m.qid].label if m.qid else "",
            "match_via": m.via if m.qid else "", "match_status": m.status or "zugeordnet",
            "note": m.note, "findings": [f.to_dict() for f in m.findings],
        })
    # Land im Namen (seit 28.11.2026), damit Läufe für mehrere Länder am selben Tag nebeneinander bestehen
    export.write_report(match_rows, wd_findings, export.out_path(date, f"report_{country}", ".csv"))

    unmatched = [m.record for m in matches if not m.qid]
    pool = {q: it for q, it in items.items()}
    cands = name_candidates(unmatched, pool)
    export.write_candidates(cands, export.out_path(date, f"kandidaten_namen_{country}", ".csv"))

    results = {
        "date": date, "country": country, "types": types, "limit": limit, "subclasses": subclasses,
        "matches": match_rows, "wikidata_findings": [f.to_dict() for f in wd_findings],
    }
    results_path = export.out_path(date, f"results_{country}", ".json")
    results_path.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")

    summary = build_summary(results, base, notes)
    summary["candidates"] = len(cands)
    export.write_summary(summary, export.out_path(date, f"summary_{country}", ".md"))
    return summary


def build_summary(results: dict, base: dict[str, dict[str, WikidataItem]], notes: list[str]) -> dict:
    all_findings = [Finding(**f) for m in results["matches"] for f in m["findings"]]
    all_findings += [Finding(**f) for f in results["wikidata_findings"]]
    new = {(f.qid, f.prop) for f in all_findings if f.action == "new" and f.status != NAME_PRUEFEN}

    base_rows = {}
    for t, items in base.items():
        def has(it: WikidataItem, p: str) -> bool:
            return bool(it.values(p))
        before = Counter()
        after = Counter()
        for q, it in items.items():
            for key, props in (("isil", ["P791"]), ("gnd", ["P227"]), ("either", ["P791", "P227"]),
                               ("europeana", ["P7704"]), ("ddb", ["P13081"])):
                b = any(has(it, p) for p in props)
                before[key] += b
                after[key] += b or any((q, p) in new for p in props)
        base_rows[t] = {"total": len(items), "before": before, "after": after}

    matching: dict[str, Counter] = {}
    for m in results["matches"]:
        c = matching.setdefault(m["source"], Counter())
        c["total"] += 1
        c[m["match_via"] if m["qid"] else m["match_status"]] += 1

    qs = []
    regular = [f for f in all_findings if f.status != NAME_PRUEFEN]
    held = [f for f in all_findings if f.status == NAME_PRUEFEN]
    for prop in PROPERTIES:
        for action, groups in [(a, export.qs_commands(regular, prop, a, results["date"])) for a in ("new", "fix", "delete")] \
                + [("pruefen (#)", export.qs_commented(held, prop, results["date"], {}))]:
            if groups:
                qs.append({"prop": prop, "action": action, "commands": len(groups),
                           "files": len(export.split_parts(groups))})

    return {
        "date": results["date"], "country": results["country"], "types": results["types"],
        "limit": results["limit"], "subclasses": results.get("subclasses"), "base": base_rows, "matching": matching,
        "classification": export.count_classification(results["matches"], [Finding(**f) for f in results["wikidata_findings"]]),
        "statuses": STATUSES, "qs": qs, "notes": notes,
    }


# --- export-qs -------------------------------------------------------------------
def export_qs(prop: str, action: str, date: str | None = None, country: str = "Q183") -> list[Path]:
    """QS aus <datum>_results_<land>.json (sonst dem letzten Lauf für das Land) schreiben:
    <datum>_<P>_<land>_{neu,korrektur,loeschen}_partNN.txt; neue Werte mit abweichendem Namen
    (Status name_pruefen) auskommentiert in <datum>_<P>_<land>_pruefen_partNN.txt."""
    requested = date
    date = date or export.today()
    exact = export.find(f"{date}_results_{country}.json")
    path = exact[-1] if exact else None
    if path is None:
        candidates = export.find(f"????-??-??_results_{country}.json")
        if not candidates:  # ältere Läufe (bis 28.11.2026) ohne Land im Namen
            candidates = [p for p in export.find("????-??-??_results.json")
                          if (not requested or p.name.startswith(requested))
                          and json.loads(p.read_text(encoding="utf-8")).get("country") == country][-1:]
        if not candidates:
            raise SystemExit(f"Keine Ergebnisse für {country} gefunden – zuerst `compare --country {country}` ausführen.")
        path = candidates[-1]
    results = json.loads(path.read_text(encoding="utf-8"))
    log.info("QuickStatements aus %s", path.name)
    findings = [Finding(**f) for m in results["matches"] for f in m["findings"]]
    findings += [Finding(**f) for f in results["wikidata_findings"]]
    props = PROPERTIES if prop == "all" else [prop]
    actions = ["new", "fix", "delete"] if action == "all" else [action]
    info = {(m["qid"], f["source_id"]): f"{f['source_value']} „{_flat(m['label'])}“ ↔ {m['qid']} "
                                        f"„{_flat(m['wikidata_label'])}“ – über {m['match_via']}; {_flat(f['note'])}"
            for m in results["matches"] for f in m["findings"] if f["status"] == NAME_PRUEFEN}
    regular = [f for f in findings if f.status != NAME_PRUEFEN]
    tag, day = results["country"], results["date"]
    written = []
    for p in props:
        for a in actions:
            written += export.write_qs(regular, p, a, day, tag=tag)
            if a == "new":
                # höchste Ähnlichkeit zuerst: oben stehen die fast gleichen Namen
                held = sorted((f for f in findings if f.prop == p and f.status == NAME_PRUEFEN),
                              key=lambda f: -_similarity(f.note))
                written += export.write_qs_groups(export.qs_commented(held, p, day, info), p, tag, "pruefen", day)
    return written


def _flat(s: str) -> str:
    return " ".join((s or "").split())


def _similarity(note: str) -> float:
    """Ähnlichkeitswert aus dem Hinweis „kein Name gleich (Ähnlichkeit 0.59)“."""
    m = re.search(r"Ähnlichkeit (\d+(?:\.\d+)?)", note or "")
    return float(m.group(1)) if m else 0.0


# --- Register ohne gemeinsamen Schlüssel (ISIL-Verzeichnis, Museen in Österreich) -----
REGISTRY_SOURCES = {
    # Quelle: (Property, Standard-Typen)
    "isil": ("P791", ["museum", "library", "archive"]),
    "mure": ("P7917", ["museum"]),
    "iccu": ("P791", ["library", "archive", "museum"]),
    "ape": ("P7764", []),  # kein Pool: Zuordnung über ISIL und exakten Namen im selben Land
    "libris": ("P13421", ["library", "archive", "museum"]),
}
# Länderpräfix der ISIL je Land
ISIL_PREFIX = {"Q183": "DE", "Q40": "AT", "Q39": "CH"}
# Standardland je Quelle, wenn --country fehlt
REGISTRY_COUNTRY = {"isil": "Q183", "mure": "Q40", "iccu": "Q38", "ape": "europa", "libris": "Q34"}
# Quellen mit Vorschlägen für neue Items und Namenssuche außerhalb des Pools
REGISTRY_PROPOSALS = ("iccu", "ape", "libris")
# Sprachen der Pool-Labels und -Aliase je Quelle (der Pool-Cache führt nur de/en)
REGISTRY_LANGS = {"iccu": ("it", "mul"), "libris": ("sv", "mul")}


def registry_compare(client: CachedClient, source: str, country: str | None = None, types: list[str] | None = None,
                     subclasses: bool = True) -> dict:
    from . import registry as reg
    from .sources import registry as reg_src

    wd = Wikidata(client, patient=source in REGISTRY_PROPOSALS)
    date = export.today()
    prop, default_types = REGISTRY_SOURCES[source]
    types = types if types is not None else default_types
    country = country or REGISTRY_COUNTRY[source]

    # 1. Register laden
    if source == "isil":
        prefix = ISIL_PREFIX.get(country)
        if not prefix:
            raise SystemExit(f"Kein ISIL-Präfix für {country} hinterlegt ({ISIL_PREFIX}).")
        # Schweiz: vollständiges Verzeichnis der Nationalbibliothek statt der wenigen CH-ISIL in Berlin
        records = reg_src.fetch_isil_ch(client) if country == "Q39" else reg_src.fetch_isil(client, prefix)
        value_prefix = prefix + "-"
    elif source == "iccu":
        if country != "Q38":
            raise SystemExit("Die Anagrafe delle biblioteche italiane gibt es nur für --country Q38.")
        records = reg_src.fetch_iccu(client)
        value_prefix = "IT-"
    elif source == "ape":
        records = reg_src.fetch_ape(client, config.APE_API_KEY)
        value_prefix = None
    elif source == "libris":
        if country != "Q34":
            raise SystemExit("LIBRIS wird nur für --country Q34 abgeglichen (der Abzug enthält auch "
                             "nordische Nachbarn, die aber nur als bekannte Sigel zählen).")
        all_records = reg_src.fetch_libris(client)
        records = [r for r in all_records if r.country == "SE"]
        value_prefix = None
    else:
        if country != "Q40":
            raise SystemExit("Museen in Österreich gibt es nur für --country Q40.")
        records = reg_src.fetch_mure(client)
        value_prefix = None

    # 2. Wikidata: vorhandene Werte (ganz Wikidata) und Kandidaten-Pool (Land × Typen)
    statements = wd.all_statements(prop, value_prefix)
    value_rows = [(st["qid"], st["value"]) for st in statements]
    value_index: dict[str, set[str]] = {}
    item_values: dict[str, list[str]] = {}
    for q, v in value_rows:
        value_index.setdefault(compare_key(prop, normalize_value(prop, v)), set()).add(q)
        item_values.setdefault(q, []).append(v)

    items: dict[str, WikidataItem] = {}
    for t in types:
        name = f"wikidata_{country}_{t}{'_sub' if subclasses else ''}"
        d = _load(name) or fetch_wikidata(client, country, [t], subclasses)[t]
        items.update(_items_from_json(d))
    extra_langs = REGISTRY_LANGS.get(source, ())
    alias_langs = (*extra_langs, "de", "en")
    if extra_langs:
        wd.add_labels(items, extra_langs)
    extras = wd.fetch_extras(items, langs=alias_langs) if items else {}
    pool = reg.Pool(dict(items), extras)  # Kopie: items wird unten für den Bericht ergänzt

    # 3. Abgleich
    matches = reg.classify_registry(records, pool, value_index, item_values)
    extra_stats: dict = {}
    if items:
        sure = reg.mark_sure(matches, pool, wd.locations(pool.items), item_values, prop)
        log.info("Register: %d sichere Kandidaten (Ort gleich, Label sehr ähnlich)", sure)
    if source in REGISTRY_PROPOSALS:
        extra_stats = _registry_extra_keys(wd, source, matches, item_values, prop)

    # Löschvorschläge nur gegen ein vollständiges Register: CH inkl. inaktiver ISIL (eine ISIL bleibt
    # gültig, auch wenn die Einrichtung geschlossen ist); AT-ISIL führt Berlin nur vereinzelt → nur Bericht.
    # Archives Portal Europe liefert nur Archive mit offenen Daten → nur Bericht.
    known = reg_src.fetch_isil_ch(client, include_inactive=True) if source == "isil" and country == "Q39" else records
    if source == "libris":
        # Abzug aller Länder + geschlossene Bibliotheken einzeln (ein Sigel bleibt gültig, auch wenn die
        # Bibliothek geschlossen ist) → nur wirklich unbekannte Sigel landen in der Bereinigung
        keys = {compare_key(prop, r.value) for r in all_records}
        missing = sorted({st["value"] for st in statements if compare_key(prop, st["value"]) not in keys})
        closed = reg_src.fetch_libris_sigel(client, missing)
        log.info("LIBRIS: %d Wikidata-Sigel nicht im Abzug, davon %d geschlossen, %d unbekannt",
                 len(missing), len(closed), len(missing) - len(closed))
        known = all_records + list(closed.values())
    registry_keys = {compare_key(prop, r.value) for r in known}
    complete = not (source == "isil" and country == "Q40") and source != "ape"
    cleanup = reg.registry_cleanup(statements, registry_keys, prop, value_prefix, complete)
    # Labels für Items außerhalb des Pools nachladen (für Bericht)
    outside = {q for m in matches for q in m.qids} | {c.qid for c in cleanup}
    items.update(wd.fetch_items(outside - set(items)))

    # 4. Ausgabe
    out = export.day_dir(date)
    stem = export.out_path(date, f"register_{source}_{country}", "", prop).name
    export.write_registry_report(matches, items, out / f"{stem}.csv")
    export.write_registry_cleanup(cleanup, items, prop, out / f"{stem}_bereinigung.csv")
    qs_files = export.write_registry_qs(matches, prop, source, country, date)
    qs_files += export.write_registry_sure_qs(matches, prop, source, country, date)
    qs_files += export.write_registry_delete_qs(cleanup, prop, country, date)
    new_files, mnm_files = [], []
    if source in REGISTRY_PROPOSALS:
        new_files, mnm_files = _registry_proposals(wd, source, country, matches, prop, date, extra_stats)
    counts = Counter(m.status for m in matches)
    summary = {
        "date": date, "source": source, "prop": prop, "country": country, "types": types, "subclasses": subclasses,
        "records": len(records), "pool": len(pool.items), "counts": counts,
        "cleanup": Counter((c.kind, c.action or "bericht") for c in cleanup),
        "qs_files": [p.name for p in qs_files], "statuses": reg.STATUSES,
        "qs_commands": counts.get(reg.STARK, 0),
        "new_files": [p.name for p in new_files], "mnm_files": [(p.name, n) for p, n in mnm_files],
        "extra": extra_stats,
    }
    export.write_registry_summary(summary, out / f"{stem}.md")
    return summary


def _registry_extra_keys(wd: Wikidata, source: str, matches, item_values: dict[str, list[str]], prop: str) -> dict:
    """ICCU/APE/LIBRIS: Nebenschlüssel (ACNP, RISM, CEI bzw. ISIL; LIBRIS hat keinen) und gleichnamige
    Items außerhalb des Pools."""
    from . import neuanlage as N
    from . import registry as reg

    stats: dict = {}
    open_ = [m for m in matches if m.status in (reg.SCHWACH, reg.KEIN_TREFFER)]
    # a) Nebenschlüssel → Item
    hits: dict[str, set[str]] = {}
    if source == "iccu":
        for p in N.ICCU_SECONDARY.values():
            by_value: dict[str, list] = {}
            for m in open_:
                v = N.iccu_secondary(m.record).get(p)
                if v:
                    by_value.setdefault(v, []).append(m.record.value)
            for v, qs in wd.lookup(p, by_value).items():
                for key in by_value.get(v, []):
                    hits.setdefault(key, set()).update(qs)
        via = "ACNP/RISM/CEI-Kennung"
    elif source == "libris":
        via = ""
    else:
        by_isil = {m.record.extra["isil"]: m.record.value for m in open_ if m.record.extra.get("isil")}
        for isil, qs in wd.lookup("P791", by_isil).items():
            hits.setdefault(by_isil[isil], set()).update(qs)
        via = "ISIL (P791)"
    if via:
        stats["nebenschluessel"] = reg.mark_by_key(matches, {k: sorted(v) for k, v in hits.items()},
                                                   item_values, prop, via)
        log.info("Register: %d sichere Kandidaten über %s", stats["nebenschluessel"], via)

    # b) gleicher Name an einem Item außerhalb des Pools
    rest = [m for m in matches if m.status == reg.KEIN_TREFFER]
    names = {n for m in rest for n in [m.record.name, *m.record.alt_names] if n}
    if source in REGISTRY_LANGS:
        langs = (REGISTRY_LANGS[source][0], *N.BASE_LANGS)
    else:
        langs = tuple(dict.fromkeys(lg for c in {m.record.country for m in rest}
                                    for lg in N.APE_COUNTRIES.get(c, (None, ()))[1])) + N.BASE_LANGS
    found = wd.label_hits(names, langs) if names else {}
    cand = {m.record.value: sorted(set().union(*(found.get(n, set()) for n in [m.record.name, *m.record.alt_names])))
            for m in rest}
    cand = {k: v for k, v in cand.items() if v}
    qids = {q for v in cand.values() for q in v}
    if source in ("iccu", "libris"):
        # nur Items am selben Ort; Items ganz ohne Ortsangabe zählen auch (Vorsicht vor Dubletten)
        locs = wd.locations(qids) if qids else {}
        city = {m.record.value: reg.norm_name(m.record.city) for m in rest}
        cand = {k: [q for q in v if not locs.get(q) or city[k] in {reg.norm_name(lbl) for _, lbl in locs[q]}]
                for k, v in cand.items()}
    else:
        # nur Items im selben Land
        facts = wd.country_and_classes(qids) if qids else {}
        land = {m.record.value: N.APE_COUNTRIES.get(m.record.country, (None, ()))[0] for m in rest}
        cand = {k: [q for q in v if land[k] and land[k] in facts.get(q, (set(), set()))[0]] for k, v in cand.items()}
    stats["name_ausserhalb_pool"] = reg.mark_outside_pool(matches, {k: v for k, v in cand.items() if v})
    log.info("Register: %d Einträge mit gleichnamigem Item außerhalb des Pools", stats["name_ausserhalb_pool"])
    return stats


def _registry_proposals(wd: Wikidata, source: str, country: str, matches, prop: str, date: str, stats: dict):
    """Neue Items nur als Vorschlag: Mix'n'match-CSV und (ICCU, LIBRIS) auskommentierte CREATE-Prüfdatei;
    APE: gleichnamige Archive im selben Land als auskommentierte Kandidaten-Prüfdatei."""
    from . import neuanlage as N
    from . import registry as reg

    files = []
    if source == "iccu":
        comuni = wd.values_of_class("P635", "Q747074")  # ISTAT-Code → Comune
        groups, new_stats = N.iccu_new_items(matches, comuni, date)
        stats["neue_items"] = dict(new_stats)
        files += export.write_qs_groups(groups, prop, f"{source}_{country}", "neue_items_pruefen", date)
    elif source == "libris":
        kommuner = wd.values_of_class("P525", "Q127448")  # Kommunkod → Kommun
        groups, new_stats = N.libris_new_items(matches, kommuner, date)
        stats["neue_items"] = dict(new_stats)
        files += export.write_qs_groups(groups, prop, f"{source}_{country}", "neue_items_pruefen", date)
    else:
        groups = [N.ape_candidate_block(m, date) for m in matches
                  if m.status == reg.SCHWACH and "außerhalb des Pools" in m.note]
        files += export.write_qs_groups(groups, prop, f"{source}_{country}", "kandidaten_pruefen", date)
    rows = N.mnm_rows(matches, source)
    mnm = export.write_registry_mnm(rows, source, country, prop, date)
    stats["mnm"] = len(rows)
    return files, [mnm] if rows else []


def normalize_value(prop: str, v: str) -> str:
    return (normalize(prop, v) if prop in PROPERTIES else v.strip().upper()) or v


# --- Städte: Europeana-Orte ↔ Wikidata (P7704 place/<n>) ----------------------
BIG_CITY = "Q1549591"  # Großstadt
CITY_ROOTS = ("Q515", "Q3957")  # Stadt (city, town)
MUNICIPALITY = "Q15284"  # Gemeinde – viele Städte sind in Wikidata nur so eingeordnet


def _cities_from_europeana(client: CachedClient, wd: Wikidata):
    """Gegenrichtung: alle Europeana-Orte mit Objekten → sameAs → europäische Städte und Gemeinden."""
    from .sources import places

    counts = places.places_with_objects(client)
    log.info("Europeana: %d Orte mit Objekten", len(counts))
    raw = places.fetch_all(client)
    missing = [n for n in counts if n not in raw]
    if missing:
        log.warning("%d Orte aus der Facette fehlen in der Ortsliste (veraltete IDs)", len(missing))
    recs = {n: places.place_record(n, raw[n]) for n in counts if n in raw}
    redirects = wd.resolve_redirects({q for r in recs.values() for q in r.qids})
    resolved: dict[str, list[str]] = {}
    for n, r in recs.items():
        for q in {redirects.get(q, q) for q in r.qids}:
            resolved.setdefault(q, []).append(n)
    log.info("%d Orte mit Objekten verweisen auf %d Wikidata-Items",
             sum(1 for r in recs.values() if r.qids), len(resolved))
    countries = wd.european_countries()
    facts = {q: (cs, ts) for q, (cs, ts) in wd.country_and_classes(resolved).items() if cs & set(countries)}
    classes = {t for _, ts in facts.values() for t in ts}
    log.info("%d Items in Europa, %d Klassen zu prüfen", len(facts), len(classes))
    city_classes = set().union(*(wd.subclasses_of(classes, root) for root in CITY_ROOTS))
    muni_classes = wd.subclasses_of(classes - city_classes, MUNICIPALITY)
    city_country, municipalities = {}, set()
    for q, (cs, ts) in facts.items():
        if not ts & (city_classes | muni_classes):
            continue
        city_country[q] = countries[min(cs & set(countries))]
        if not ts & city_classes:
            municipalities.add(q)
    stats = {"places": len(counts), "linked_items": len(resolved), "europe": len(facts),
             "other": len(facts) - len(city_country)}
    resolved = {q: sorted(resolved[q], key=int) for q in city_country}
    return countries, city_country, municipalities, resolved, recs, counts, stats


def cities_compare(client: CachedClient, country: str = "europa", city_class: str = BIG_CITY,
                   subclasses: bool = True, min_population: int = 100_000,
                   only_population: bool = False, from_europeana: bool = False) -> dict:
    from . import persons as P
    from .match import classify_city
    from .sources import places

    wd = Wikidata(client, patient=True)  # je Land eine Abfrage: bei Drosselung warten
    date = export.today()

    municipalities: set[str] = set()
    stats: dict = {}
    failed: list[str] = []
    if from_europeana:
        tag_country = "europa_alle"
        countries, city_country, municipalities, resolved, recs, counts, stats = _cities_from_europeana(client, wd)
        qids = sorted(city_country, key=lambda q: int(q[1:]))
        items = wd.fetch_items(qids)
        log.info("Wikidata: %d Städte und Gemeinden, davon %d nur Gemeinde", len(qids), len(municipalities))
    else:
        # 1. Städte aus Wikidata – je Land einzeln abfragen (vermeidet Timeouts)
        if country.lower() in ("europa", "europe"):
            countries = wd.european_countries()
            tag_country = "europa"
        else:
            countries = {c.strip(): c.strip() for c in country.split(",")}
            tag_country = country.replace(",", "-")
        city_country: dict[str, str] = {}
        for c, name in countries.items():
            try:
                found = wd.big_cities(c, city_class, min_population, subclasses, only_population)
            except Exception as exc:  # z. B. SPARQL-Timeout bei einem Land
                log.warning("Städte für %s (%s) nicht abrufbar: %s", name, c, exc)
                failed.append(f"{name} ({c})")
                continue
            for q in found:
                city_country.setdefault(q, name)
            log.info("Wikidata: %s – %d Städte", name, len(found))
        qids = sorted(city_country, key=lambda q: int(q[1:]))
        items = wd.fetch_items(qids)
        log.info("Wikidata: %d Städte insgesamt", len(qids))

        # 2. Europeana-Orte je Stadt über sameAs auflösen
        resolved = {q: places.resolve_qid(client, q) for q in qids}
        raw = {n: places.fetch_place(client, n) for ns in resolved.values() for n in ns}
        recs = {n: places.place_record(n, d) for n, d in raw.items()}
        counts = {n: places.search_count(client, n) for n in raw}

    # 3. Rückwärtssuche: Hängt ein Ort schon an einem anderen Item?
    vals = {v for n in recs for v in (f"place/base/{n}", f"place/{n}")}
    lookups = build_lookups({"P7704": wd.lookup("P7704", vals) if vals else {}})

    # 4. Klassifikation
    findings = []
    for q in qids:
        f = classify_city(q, items[q], [recs[n] for n in resolved[q]], lookups, counts)
        findings.append(f)
    resolve_collisions(findings)
    # Orte ohne Objekte in Europeana: eigene QS-Datei (wie bei den Personen)
    log.info("Neu-Vorschläge ohne Objekte in Europeana: %d", P.mark_without_objects(findings, counts))
    # Formatprüfung bereits vorhandener P7704-Werte der Städte (Korrektur/Löschung)
    already = {(f.qid, f.prop, f.old_value) for f in findings if f.old_value}
    wd_findings = [f for f in wikidata_format_findings(items, set(), already) if f.prop == "P7704"]

    # 5. Ausgabe
    if only_population:
        tag_country += f"_ab{min_population // 1000}k"
    tag = f"staedte_{tag_country}"
    files = []
    regular = [f for f in findings + wd_findings if f.status != P.OHNE_OBJEKTE]
    for action in ("new", "fix", "delete"):
        files += export.write_qs([f for f in regular if f.qid not in municipalities], "P7704", action, date, tag=tag)
        files += export.write_qs([f for f in regular if f.qid in municipalities], "P7704", action, date,
                                 tag=f"{tag}_gemeinden")
    files += export.write_qs([f for f in findings if f.status == P.OHNE_OBJEKTE], "P7704", "new", date,
                             tag=tag, label="ohne_objekte")

    rows = []
    for f in findings + wd_findings:
        nums = (f.source_id or "").split(",") if f.source_id else []
        rec = recs.get(nums[0]) if len(nums) == 1 else None
        rows.append({
            "land": city_country.get(f.qid, ""), "qid": f.qid, "wikidata_label": items[f.qid].label, "europeana_id": f.source_id or "",
            "europeana_label": rec.label if rec else "", "europeana_url": rec.url if rec else "",
            "status": f.status, "P7704_vorschlag": f.source_value or "",
            "P7704_wikidata": f.old_value or "|".join(f.wikidata_values), "aktion": f.action or "",
            "hinweis": f.note,
            "objekte": sum(counts[n] for n in nums if n in counts) if nums else "",
            "art": "gemeinde" if f.qid in municipalities else "stadt",
        })
    rows.sort(key=lambda r: (r["land"], r["status"], r["wikidata_label"]))
    export.write_city_report(rows, export.out_path(date, f"staedte_{tag_country}", ".csv", "P7704"))

    per_country: dict[str, Counter] = {}
    for f in findings:
        per_country.setdefault(city_country[f.qid], Counter())[f.status] += 1

    summary = {
        "date": date, "country": tag_country, "countries": len(countries), "failed": failed,
        "per_country": {k: dict(v) for k, v in sorted(per_country.items())}, "class": city_class, "subclasses": subclasses, "cities": len(qids),
        "min_population": min_population, "only_population": only_population, "from_europeana": stats,
        "status": dict(Counter(f.status for f in findings).most_common()),
        "files": [p.name for p in files],
        "duplicates": [f"{city_country[q]}: {q} {items[q].label}: " + ", ".join(f"place/{n} ({counts[n]} Objekte)" for n in ns)
                       for q, ns in resolved.items() if len(ns) > 1],
    }
    if wd_findings:
        summary["status"]["formatpruefung_wikidata"] = len(wd_findings)
    export.write_city_summary(summary, export.out_path(date, f"staedte_{tag_country}", ".md", "P7704"))
    return summary


# --- Personen: Europeana-Agents ↔ Wikidata (P7704 agent/<n>, P227) -------------
def persons_compare(client: CachedClient, gnd_search: bool = False) -> dict:
    from collections import defaultdict

    from . import persons as P
    from .sources import agents as agent_src
    from .sources import places
    from .sources.gnd import gnd_info, gnd_problem

    wd = Wikidata(client)
    date = export.today()

    # 1. Europeana-Agents
    recs = [agent_src.to_record(a) for a in agent_src.fetch_all(client)]
    by_num = {r.source_id: r for r in recs}

    # 2. Alle agent/…-Werte in Wikidata (eine Abfrage, ~160.000 Zeilen)
    scan = wd.agent_query("""
SELECT ?item ?v WHERE {
  ?item p:P7704 ?st . ?st ps:P7704 ?v ; wikibase:rank ?rank .
  FILTER(STRSTARTS(?v, "{prefix}")) FILTER(?rank != wikibase:DeprecatedRank)
}""")
    present: dict[str, set[str]] = defaultdict(set)
    value_owner: dict[str, set[str]] = defaultdict(set)
    for r in scan:
        q, v = r["item"].rsplit("/", 1)[-1], normalize("P7704", r["v"]) or r["v"]
        present[q].add(v)
        value_owner[v].add(q)
    log.info("Wikidata: %d agent-Werte an %d Items", len(scan), len(present))
    # veraltete Werte (wenige): blockieren denselben Neu-Vorschlag am Item
    deprecated: dict[str, set[str]] = defaultdict(set)
    for r in wd.query("""
SELECT ?item ?v WHERE {
  ?item p:P7704 ?st . ?st ps:P7704 ?v ; wikibase:rank wikibase:DeprecatedRank . FILTER(STRSTARTS(?v, "agent/"))
}"""):
        deprecated[r["item"].rsplit("/", 1)[-1]].add(normalize("P7704", r["v"]) or r["v"])

    # 3. Gruppierung nach QID (sameAs); Agents mit mehreren QIDs nur Bericht
    groups: dict[str, list] = defaultdict(list)
    multi: list[Finding] = []
    no_qid = []
    for r in recs:
        if len(r.qids) == 1:
            groups[r.qids[0]].append(r)
        elif r.qids:
            multi.append(Finding("P7704", MEHRDEUTIG, "", "europeana", r.source_id, P.agent_value(r), [],
                                 note=f"sameAs nennt mehrere QIDs: {', '.join(r.qids)}"))
        else:
            no_qid.append(r)
    # Rückfall ohne QID: GND → P227 (nur bei eindeutigem Treffer)
    if no_qid:
        owners = wd.lookup("P227", {g for r in no_qid for g in r.ids["P227"]})
        for r in no_qid:
            hits = {q for g in r.ids["P227"] for q in owners.get(g, [])}
            if len(hits) == 1:
                groups[hits.pop()].append(r)
            else:
                multi.append(Finding("P7704", MEHRDEUTIG if hits else KEIN_TREFFER, "", "europeana",
                                     r.source_id, P.agent_value(r), [],
                                     note=f"ohne QID; GND trifft {', '.join(sorted(hits)) or 'nichts'}"))

    # 4. Detaildaten: Items ohne agent-Wert und – nur mit gnd_search – zugeordnete Items ohne GND
    #    (die P227-Suche ist teuer und hat zuletzt keine Vorschläge ergeben → standardmäßig aus)
    gap = {q for q in groups if not present.get(q)}
    gnd_cands: set[str] = set()
    if gnd_search:
        no_gnd = {r["item"].rsplit("/", 1)[-1] for r in wd.agent_query("""
SELECT ?item WHERE { ?item wdt:P7704 ?v . FILTER(STRSTARTS(?v, "{prefix}")) FILTER NOT EXISTS { ?item wdt:P227 ?g } }""")}
        gnd_cands = {q for q in groups if q in no_gnd and any(r.ids["P227"] for r in groups[q])}
    items = wd.fetch_items(gap | gnd_cands)
    missing = {q for q, it in items.items() if not (it.labels or it.p31 or it.claims)}
    redirects = wd.resolve_redirects(missing) if missing else {}
    for old, new in redirects.items():
        groups[new].extend(groups.pop(old))
        items.pop(old, None)
    new_targets = {t for t in redirects.values() if t not in items and not present.get(t)}
    if new_targets:
        items.update(wd.fetch_items(new_targets))
    log.info("Personen: %d Items ohne agent-Wert, %d Kandidaten für P227, %d Weiterleitungen",
             len(gap), len(gnd_cands), len(redirects))

    # 5. Wem gehören die GND in Wikidata?
    relevant_gnd = {g for q in groups if q in items for r in groups[q] for g in r.ids["P227"]}
    gnd_owner = {g: set(qs) for g, qs in wd.lookup("P227", relevant_gnd).items()} if relevant_gnd else {}

    # 6. Europeana-Dubletten: Objektzahlen nur dort abrufen, wo nötig
    counts: dict[str, int] = {}
    for q, rs in groups.items():
        if len(rs) > 1 and not present.get(q) and q in items:
            for r in rs:
                counts[r.source_id] = places.record_count(agent_src.fetch_agent(client, r.source_id))

    # 7. Klassifikation P7704
    findings: list[Finding] = list(multi)
    matched: dict[str, object] = {}
    for q, rs in groups.items():
        item = None if q in missing else items.get(q)  # verbliebene „missing“ = gelöschte Items
        f, rec = P.classify_person(q, rs, present.get(q, set()), item, value_owner, gnd_owner, counts)
        findings.append(f)
        if rec is not None and f.status in (IDENTISCH, FEHLT):
            matched[q] = rec
    resolve_collisions(findings)
    log.info("Neu-Vorschläge mit veraltetem Wert in Wikidata: %d", P.mark_deprecated(findings, deprecated))

    # 7b. Objektzahl je Neu-Vorschlag: Agents ohne Objekte kommen in eine eigene QS-Datei
    todo_counts = [f.source_id for f in findings
                   if f.prop == "P7704" and f.status == FEHLT and f.action == "new" and f.source_id not in counts]
    log.info("Europeana: Objektzahl für %d neue Agents", len(todo_counts))
    for i, sid in enumerate(todo_counts, 1):
        counts[sid] = places.record_count(agent_src.fetch_agent(client, sid)) or 0
        if i % 2000 == 0:
            log.info("Objektzahl: %d/%d", i, len(todo_counts))
    log.info("Neu-Vorschläge ohne Objekte in Europeana: %d", P.mark_without_objects(findings, counts))

    # 8. P227 aus Europeana, geprüft über lobid (nur mit gnd_search)
    gnd_problems: dict[str, str | None] = {}
    todo: set[str] = set()
    gnd_findings: list[Finding] = []
    if gnd_search:
        todo = {r.ids["P227"][0] for q, r in matched.items()
                if q in items and len(r.ids["P227"]) == 1 and not items[q].values("P227")
                and "Q5" in items[q].p31 and not (gnd_owner.get(r.ids["P227"][0], set()) - {q})}
        log.info("lobid: prüfe %d GND", len(todo))
        for g in sorted(todo):
            try:
                gnd_problems[g] = gnd_problem(g, gnd_info(client, g))
            except SkippedRequest as exc:  # ungeprüfte GND → kein Vorschlag
                log.warning("lobid %s: %s", g, exc)
        # ungeprüfte (übersprungene) GND → person_gnd meldet „GND nicht geprüft“ (nur Bericht)
        gnd_findings = [f for q, r in matched.items()
                        if (f := P.person_gnd(q, r, items.get(q), gnd_owner, gnd_problems)) is not None]

    # 9. Rückwärts: Wikidata-Werte, deren Nummer Europeana nicht (mehr) führt
    orphan = [(q, v) for q, vs in present.items() for v in vs if v.rsplit("/", 1)[-1] not in by_num]
    log.info("Wikidata-Werte ohne Europeana-Agent in der Liste: %d", len(orphan))
    orphan_items = wd.fetch_items({q for q, _ in orphan}) if orphan else {}
    cleanups = []
    for q, v in orphan:
        st = next((s for s in orphan_items.get(q, WikidataItem(q)).values("P7704")
                   if normalize("P7704", s.value) == v), None)
        if st is None:
            # Wert steht nicht mehr am Item (z. B. schon gelöscht, Query-Service hinkt nach) –
            # ohne Rohwert wäre ein Löschbefehl ohnehin wirkungslos
            log.info("%s: %s nicht mehr in Wikidata – übersprungen", q, v)
            continue
        c = P.agent_cleanup(q, v, agent_src.fetch_agent(client, v.rsplit("/", 1)[-1]),
                            bool(st and st.has_refs), bool(st and st.has_qualifiers), value_owner)
        if c:
            c.old_raw = st.value  # Rohwert, wie er in Wikidata steht (ggf. mit base)
            cleanups.append(c)
    cleanup_findings = [
        Finding("P7704", FORMATFEHLER if c.kind == "zusammengefuehrt" else KONFLIKT, c.qid, "europeana",
                (c.new_value or "").rsplit("/", 1)[-1], c.new_value,
                sorted(present.get(c.qid, set())), old_value=c.old_raw, action=c.action, note=c.note)
        for c in cleanups]
    for f in cleanup_findings:
        if f.action == "fix" and f.source_value in f.wikidata_values:
            f.note += "; korrekter Wert bereits vorhanden – nur löschen"

    # 10. Ausgabe
    files = []
    files += export.write_qs([f for f in findings if f.status != P.OHNE_OBJEKTE], "P7704", "new", date,
                             tag="personen")
    files += export.write_qs([f for f in findings if f.status == P.OHNE_OBJEKTE], "P7704", "new", date,
                             tag="personen", label="ohne_objekte")
    files += export.write_qs(gnd_findings, "P227", "new", date, tag="personen")
    files += export.write_qs(cleanup_findings, "P7704", "fix", date, tag="personen")
    files += export.write_qs(cleanup_findings, "P7704", "delete", date, tag="personen", label="loeschen_pruefen")

    labels = {q: it.label for q, it in {**orphan_items, **items}.items()}
    rows = []
    for f in findings + gnd_findings + cleanup_findings:
        if f.prop == "P7704" and f.status == IDENTISCH:
            continue  # nur Abweichungen in den Bericht (identische zählt die Zusammenfassung)
        rec = by_num.get((f.source_id or "").split(",")[0])
        rows.append({
            "qid": f.qid, "wikidata_label": labels.get(f.qid, ""), "property": f.prop, "status": f.status,
            "europeana_id": f.source_id or "", "europeana_label": rec.label if rec else "",
            "europeana_url": rec.url if rec else "", "vorschlag": f.source_value or "",
            "wikidata": f.old_value or "|".join(f.wikidata_values), "aktion": f.action or "", "hinweis": f.note,
        })
    rows.sort(key=lambda r: (r["property"], r["status"], r["qid"]))
    export.write_person_report(rows, export.out_path(date, "personen", ".csv"))

    summary = {
        "date": date, "agents": len(recs), "wikidata_values": len(scan), "items": len(groups),
        "p7704": dict(Counter(f.status for f in findings).most_common()),
        "p227": dict(Counter(f.status for f in gnd_findings).most_common()),
        "cleanup": dict(Counter(f"{c.kind}/{c.action or 'bericht'}" for c in cleanups).most_common()),
        "gnd_checked": len(gnd_problems), "files": [p.name for p in files],
    }
    export.write_person_summary(summary, export.out_path(date, "personen", ".md"))
    return summary


# --- Organisationen: Europeana ↔ Wikidata europaweit (P7704 organisation/<n>) ----------------
ORG_CLASS_CACHE = "klassen_organisation"  # data/klassen_organisation.json: Klasse → Unterklasse von Q43229?


def _org_classes(wd: Wikidata, classes: set[str]) -> dict[str, bool]:
    """P279*-Prüfung gegen Organisation (Q43229) mit dauerhaftem Zwischenspeicher (teure Abfrage)."""
    from .orgs import ORGANIZATION

    known: dict[str, bool] = _load(ORG_CLASS_CACHE) or {}
    todo = sorted(classes - set(known))
    if todo:
        log.info("Klassenprüfung (Organisation): %d neue Klassen", len(todo))
        ok = wd.subclasses_of(todo, ORGANIZATION)
        known.update({c: c in ok for c in todo})
        _save(ORG_CLASS_CACHE, dict(sorted(known.items())))
    return known


def population_compare(client: CachedClient, qids: list[str], tag: str = "", min_gap: int = 0) -> dict:
    """P1082 für Gemeinden (DE: P439, AT: P964): QS-Entwürfe, Prüfbericht und Zusammenfassung."""
    import csv

    from . import population as P

    wd = Wikidata(client)
    date = export.today()
    stem = "_".join(x for x in ("einwohner", tag) if x)
    for old in [f for label in ("entwurf", "geschlecht_entwurf", "namenszuordnung_entwurf")
                for f in export.find(f"{export.qs_stem(date, 'P1082', stem, label)}_part*{export.QS_EXT}")]:
        if any(line.startswith("Q") for line in old.read_text(encoding="utf-8").splitlines()):
            raise SystemExit(f"{export.shown(old.name)} enthält freigegebene Zeilen und würde überschrieben – "
                             "mit --name einen anderen Dateinamen wählen oder die Datei verschieben.")
    editions = {}
    for r in wd.query('SELECT ?item ?l WHERE { ?item wdt:P123 wd:Q764739 ; rdfs:label ?l . '
                      'FILTER(LANG(?l)="de" && REGEX(?l, "^Gemeindeverzeichnis [0-9]{4}$")) }'):
        editions[int(r["l"][-4:])] = r["item"].rsplit("/", 1)[1]
    log.info("Items für Gemeindeverzeichnis-Ausgaben: %d", len(editions))
    released = P.released_lines(export.find(f"*_P1082_einwohner*_frei_part*{export.QS_EXT}"))
    germany = P.Germany(client.session, refresh=not client.use_cache, editions=editions)
    austria = P.Austria(client.session, refresh=not client.use_cache)

    entities: dict[str, dict] = {}
    for i in range(0, len(qids), 50):
        d = client.get_json(config.WIKIDATA_API, params={
            "action": "wbgetentities", "ids": "|".join(qids[i:i + 50]), "props": "claims|labels", "format": "json"})
        entities.update((d or {}).get("entities", {}))

    groups, old_groups, sex_groups, report, cities = [], [], [], [], []
    for qid in qids:
        e = entities.get(qid)
        if e is None or "missing" in e:  # fehlend oder weitergeleitet
            cities.append({"qid": qid, "name": "", "error": "Item nicht gefunden (gelöscht oder weitergeleitet?)"})
            continue
        labels = e.get("labels", {})
        name = next((labels[x]["value"] for x in ("de", "mul", "en") if x in labels), qid)
        claims = e.get("claims", {})
        keys = {prop: sorted({c["mainsnak"]["datavalue"]["value"] for c in claims.get(prop, [])
                              if c.get("rank") != "deprecated" and "datavalue" in c["mainsnak"]})
                for prop in ("P439", "P964")}
        if bool(keys["P439"]) == bool(keys["P964"]):
            why = "P439 und P964 zugleich" if keys["P439"] else "weder P439 noch P964"
            cities.append({"qid": qid, "name": name, "error": why})
            continue
        prop = "P439" if keys["P439"] else "P964"
        source, notes = (germany if prop == "P439" else austria).series(keys[prop])
        statements = P.parse_statements(claims.get("P1082", []))
        res = P.compare(source, statements)
        sex_add, sex_review = P.sex_additions(res, statements)
        res.review += sex_review
        # schon in einer frei-Datei (noch nicht eingespielt) → nicht erneut vorschlagen
        res.new = [v for v in res.new if (qid, v.value, v.date) not in released]
        later = []
        if min_gap:
            res.new, later = P.spread(res.new, statements, min_gap)
        sex_add = [(v, st) for v, st in sex_add if (qid, v.value, "") not in released]
        notes += P.jumps(source)
        if later:
            notes.append(f"zurückgestellt (weniger als {min_gap} Jahre Abstand zu einem Eintrag): "
                         f"{P.year_ranges(sorted({int(v.year) for v in later}))}")
        preferred = max((s.date for s in statements if s.rank == "preferred" and s.date), default=None)
        if preferred and res.new and res.new[-1].date > preferred:
            notes.append(f"neuer Wert {res.new[-1].date} ist jünger als der bevorzugte ({preferred}): "
                         "Rang von Hand umstellen")
        head = f"# {name} ({qid}), {prop} {', '.join(keys[prop])}"
        old = [v for v in res.new if v.by_name]
        for tag, items in (("", [v for v in res.new if v.precision == 11 and v not in old]),
                           (": Volkszählungen auf heutigem Gebietsstand", [v for v in res.new if v.precision == 9])):
            if items:
                groups.append([head + tag, *(P.qs_line(qid, v, date) for v in items)])
        if old:
            lines = [head + ": Zuordnung über Land, Gemeindename und Kreis"]
            for v in old:
                if v.note:
                    lines.append(f"# {v.date}: {v.note}")
                lines.append(P.qs_line(qid, v, date))
            old_groups.append(lines)
        if sex_add:
            sex_groups.append([head, *(P.qs_sex_line(qid, v, st, date) for v, st in sex_add)])
        for src, st, hint in res.review:
            report.append({"qid": qid, "name": name,
                           "wd_datum": st.date if st else "", "wd_wert": st.value if st else "",
                           "quelle_datum": src.date if src else "", "quelle_wert": src.value if src else "",
                           "differenz": st.value - src.value if hint.startswith("Abweichung") else "",
                           "hinweis": hint, "quelle_url": src.url if src else ""})
        cities.append({"qid": qid, "name": name, "key": f"{prop} {', '.join(keys[prop])}",
                       "found": P.year_ranges(sorted({int(v.year) for v in source})), "n_found": len(source),
                       "present": P.year_ranges(sorted({int(v.year) for v, _ in res.present})),
                       "n_present": len(res.present), "n_new": len(res.new),
                       "n_manual": len(res.manual), "n_sex": len(sex_add), "n_old": len(old),
                       "n_new_sex": sum(1 for v in res.new if v.sexes),
                       "manual": P.year_ranges(sorted({int(v.year) for v in res.manual})),
                       "new": P.year_ranges(sorted({int(v.year) for v in res.new})),
                       "deviations": [f"{v.date}: Wikidata {s.value}, Quelle {v.value} ({s.value - v.value:+d})"
                                      for v, s, h in res.review if h.startswith("Abweichung")],
                       "notes": notes})

    files = []
    if groups:
        intro = "# P1082 Einwohnerzahlen – Entwürfe. Freigeben: das # direkt vor der QID löschen."
        groups[0] = [intro, *groups[0]]
    files += export.write_qs_groups(groups, "P1082", stem, "entwurf", date)
    if old_groups:
        old_groups[0] = ["# P1082 aus Jahren, in denen die heutige AGS nicht gilt (1950–1971 und z. B. Region "
                         "Hannover vor 2001): Zuordnung über Land, Gemeindename, bei Gleichnamigen über Kreis bzw. "
                         "Zusatz „Stadt“. Werte gelten für das Gemeindegebiet von damals. Freigeben: '#' vor der "
                         "QID löschen.", *old_groups[0]]
    files += export.write_qs_groups(old_groups, "P1082", stem, "namenszuordnung_entwurf", date)
    if sex_groups:
        sex_groups[0] = ["# P1082: Männer (P1540) / Frauen (P1539) an vorhandene Aussagen – QuickStatements V1 "
                         "findet die Aussage über den Wert (am Item nur einmal vorhanden). Freigeben: '#' vor der "
                         "QID löschen.", *sex_groups[0]]
    files += export.write_qs_groups(sex_groups, "P1082", stem, "geschlecht_entwurf", date)
    check = export.out_path(date, f"{stem}_pruefen", ".csv", "P1082")
    with check.open("w", newline="", encoding="utf-8") as fh:
        cols = ["qid", "name", "wd_datum", "wd_wert", "quelle_datum", "quelle_wert", "differenz", "hinweis",
                "quelle_url"]
        w = csv.DictWriter(fh, cols)
        w.writeheader()
        w.writerows(report)
    summary = export.out_path(date, stem, ".md", "P1082")
    export.write_population_summary(cities, summary, date)
    return {"date": date, "cities": cities, "files": [p.name for p in [*files, check, summary]]}


def organisations_compare(client: CachedClient, candidates: bool = True) -> dict:
    from collections import defaultdict

    from . import orgs as O
    from .persons import ABGELEHNT, OHNE_OBJEKTE

    wd = Wikidata(client, patient=True)  # lange Abfrageserien: bei Drosselung warten statt abbrechen
    date = export.today()

    # 1. Europeana-Organisationen (alle Länder, auch ohne Land)
    orgs = {o.num: o for o in (O.org_from_raw(r) for r in europeana.fetch_all_raw(client))}

    # 2. Wikidata: alle P7704 außer agent/… (Organisationen, Orte, Fehlformen)
    scan = wd.p7704_non_agent()
    value_owner: dict[str, set[str]] = defaultdict(set)
    scan_qids: set[str] = set()
    for r in scan:
        v = normalize("P7704", r["value"])
        if not v or v.startswith("organisation/"):
            scan_qids.add(r["qid"])
        if v and v.startswith("organisation/") and "deprecated" not in r["rank"].lower():
            value_owner[v].add(r["qid"])
    log.info("Wikidata: %d organisation-Werte, %d Items mit organisation-/Fehlform-Werten",
             sum(len(q) for q in value_owner.values()), len(scan_qids))

    # 3. Stufe 1: sameAs → QID (Weiterleitungen aufgelöst)
    redirects = wd.resolve_redirects({q for o in orgs.values() for q in o.qids})
    groups: dict[str, list] = defaultdict(list)
    multi, no_qid = [], []
    for o in orgs.values():
        o.qids = sorted({redirects.get(q, q) for q in o.qids})
        if len(o.qids) == 1:
            groups[o.qids[0]].append(o)
        elif o.qids:
            multi.append(o)
        else:
            no_qid.append(o)
    claimed: dict[str, list[str]] = defaultdict(list)
    for o in orgs.values():
        for q in o.qids:
            claimed[q].append(o.num)

    # 4. Stufe 2: Organisationen ohne sameAs – Kandidaten über Website (P856) und GND/VIAF/ISNI
    cands: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    todo = [o for o in no_qid if o.value not in value_owner]
    if candidates:
        full_map: dict[str, set[str]] = defaultdict(set)
        dom_map: dict[str, set[str]] = defaultdict(set)
        for o in todo:
            for h in o.homepages:
                full, dom = O.website_variants(h)
                for v in full:
                    full_map[v].add(o.num)
                for v in dom:
                    dom_map[v].add(o.num)
        log.info("Stufe 2: %d Organisationen ohne sameAs, %d Website-Varianten", len(todo),
                 len(set(full_map) | set(dom_map)))
        for iri, qs in wd.by_website(set(full_map) | set(dom_map)).items():
            for kind, m in (("website", full_map), ("domain", dom_map)):
                for num in m.get(iri, ()):
                    for q in qs:
                        cands[num][q].add(kind)
        for prop in O.ID_PROPS:
            vals = {v for o in todo for v in o.ids.get(prop, [])}
            owners = wd.lookup(prop, vals) if vals else {}
            for o in todo:
                for v in o.ids.get(prop, []):
                    for q in owners.get(v, []):
                        cands[o.num][q].add(prop)
        log.info("Stufe 2: Kandidaten für %d Organisationen", len(cands))

    # 5. Detaildaten, Namen (alle Sprachen) und Klassenprüfung
    cand_q = {q for d in cands.values() for q in d}
    items = wd.fetch_items(set(groups) | {q for o in multi for q in o.qids} | cand_q | scan_qids)
    missing = {q for q, it in items.items() if not (it.labels or it.p31 or it.claims)}
    gap = {q for q in groups if q not in missing and not O.present_values(items[q])}
    name_q = (gap | cand_q) - missing
    raw_names = wd.all_names(name_q)
    names = {q: list(d["labels"].values()) + d["aliases"] for q, d in raw_names.items()}
    known = _org_classes(wd, {c for q in name_q for c in items[q].p31})
    # Gemeinden, Regionen u. Ä. liegen oft auch unter Organisation; die Einwohnerzahl (P1082)
    # kennzeichnet das Gebiet – die Verwaltung (Ministerium, Bistum, County Council) hat keine.
    populated = wd.having(name_q, "P1082")
    is_org = {q: any(known.get(c) for c in items[q].p31) and q not in populated for q in name_q}

    def label(q: str) -> str:
        it, ls = items.get(q), raw_names.get(q, {}).get("labels", {})
        return (it.label if it else "") or ls.get("de") or ls.get("en") or ls.get("mul") or next(iter(ls.values()), "")

    # 6. Klassifikation
    stage1 = []
    for q, os_ in groups.items():
        f, _ = O.classify_org(q, os_, None if q in missing else items[q], names.get(q, []),
                              is_org.get(q, False), value_owner)
        stage1.append(f)
    stage1 += [O.multi_qid(o, items) for o in multi]
    stage2 = [O.classify_candidate(o, cands.get(o.num, {}), items, names, is_org, claimed, value_owner)
              for o in no_qid]
    resolve_collisions(stage1 + stage2)
    territory = "Gebiet: Item hat eine Einwohnerzahl (P1082)"
    for f in stage1:
        if f.status == O.KEIN_ORGANISATION and f.qid in populated:
            f.note = f"{territory}; {f.note}"
    for f in stage2:
        for q in populated & set(cands.get(f.source_id, {})):
            f.note = f.note.replace(f"{q} keine Organisation", f"{q} keine Organisation ({territory})")

    # 7. Formatprüfung vorhandener Werte (organization/ → organisation/, Fehlformen) und Dubletten
    already = {(f.qid, f.prop, f.old_value) for f in stage1 + stage2 if f.old_value}
    scope = {q: items[q] for q in scan_qids | set(groups) if q in items and q not in missing}
    wd_findings = [f for f in wikidata_format_findings(scope, set(orgs), already) if f.prop == "P7704"]
    wd_findings += p7704_duplicates(scan)
    hold_duplicate_fixes(wd_findings)

    # 8. Ausgabe
    def country_key(f):
        o = orgs.get((f.source_id or "").split(",")[0])
        return ((o.country or "~") if o else "~", (o.label if o else "").casefold())

    stage1.sort(key=country_key)
    stage2.sort(key=lambda f: (f.status != O.KANDIDAT_STARK, *country_key(f)))
    labels = {q: label(q) for q in items}
    commented = {O.NAME_PRUEFEN, O.KANDIDAT_SCHWACH}
    tag = "organisationen"

    def write(fs, name):
        return export.write_qs_groups(O.qs_groups(fs, date, orgs, labels, commented), "P7704", tag, name, date)

    def objects(f):
        return orgs[f.source_id].record_count if f.source_id in orgs else 0

    cand_fs = [f for f in stage2 if f.status in (O.KANDIDAT_STARK, O.KANDIDAT_SCHWACH)]
    files = []
    files += write([f for f in stage1 if f.status == FEHLT], "neu")
    files += write([f for f in stage1 if f.status == OHNE_OBJEKTE], "ohne_objekte")
    files += write([f for f in stage1 if f.status == O.NAME_PRUEFEN and objects(f)], "pruefen")
    files += write([f for f in stage1 if f.status == O.NAME_PRUEFEN and not objects(f)], "pruefen_ohne_objekte")
    files += write([f for f in cand_fs if objects(f)], "kandidaten")
    files += write([f for f in cand_fs if not objects(f)], "kandidaten_ohne_objekte")
    files += export.write_qs(wd_findings, "P7704", "fix", date, tag=tag)
    files += export.write_qs(wd_findings, "P7704", "delete", date, tag=tag)

    def target(f, stage):
        if f.action == "new" and f.qid:
            if stage == 1:
                if f.status == O.NAME_PRUEFEN:
                    return ("pruefen" if objects(f) else "pruefen_ohne_objekte") + " (#)"
                return {FEHLT: "neu", OHNE_OBJEKTE: "ohne_objekte"}.get(f.status, "")
            return ("kandidaten" if objects(f) else "kandidaten_ohne_objekte") + \
                (" (#)" if f.status == O.KANDIDAT_SCHWACH else "")
        return {"fix": "korrektur", "delete": "loeschen"}.get(f.action or "", "")

    rows = []
    for stage, fs in ((1, stage1), (2, stage2), (0, wd_findings)):
        for f in fs:
            o = orgs.get((f.source_id or "").split(",")[0])
            rows.append({
                "stufe": {1: "sameAs", 2: "kandidat", 0: "wikidata"}[stage], "land": (o.country or "") if o else "",
                "europeana_id": f.source_id or "", "europeana_label": o.label if o else "",
                "objekte": o.record_count if o else "", "homepage": " ".join(o.homepages) if o else "",
                "europeana_url": o.url if o else "", "qid": f.qid or "", "wikidata_label": labels.get(f.qid, ""),
                "status": f.status, "vorschlag": f.source_value or "",
                "wikidata": f.old_value or "|".join(f.wikidata_values), "datei": target(f, stage), "hinweis": f.note,
            })
    export.write_org_report(rows, export.out_path(date, "organisationen", ".csv", "P7704"))

    def count(fs):
        return dict(Counter(f.status for f in fs).most_common())

    new_by_country: dict[str, Counter] = defaultdict(Counter)
    for f in stage1 + cand_fs:
        if f.action == "new" and f.qid:
            o = orgs.get(f.source_id)
            new_by_country[(o.country if o else None) or "–"][f.status] += 1
    summary = {
        "date": date, "orgs": len(orgs), "with_qid": len(orgs) - len(no_qid), "multi_qid": len(multi),
        "wikidata_values": sum(len(q) for q in value_owner.values()), "candidates": candidates,
        "no_qid": len(no_qid), "no_qid_searched": len(todo), "with_candidates": len(cands),
        "stage1": count(stage1), "stage2": count(stage2),
        "wikidata": dict(Counter(f"{f.status}/{f.action or 'bericht'}" for f in wd_findings).most_common()),
        "by_country": {k: dict(v) for k, v in sorted(new_by_country.items(), key=lambda kv: -sum(kv[1].values()))},
        "files": [p.name for p in files], "classes": len(known),
    }
    export.write_org_summary(summary, export.out_path(date, "organisationen", ".md", "P7704"))
    log.info("Neu-Vorschläge mit veraltetem Wert: %d", sum(1 for f in stage1 + stage2 if f.status == ABGELEHNT))
    return summary


# --- GND-Dump: Körperschaften ↔ Wikidata (Kandidaten nach Name + Ort, Mix'n'match) --------
GDR = "Q16957"  # Deutsche Demokratische Republik: Pool-Items mit P17 = DDR zählen bei Q183 mit


def gnd_table(rebuild: bool = False) -> dict:
    """Stellt die lokale GND-Tabelle bereit (baut sie bei Bedarf aus dem Dump)."""
    from .sources import gnd as gnd_src

    dump = config.gnd_dump_path()
    if not dump or not dump.is_file():
        raise SystemExit("GND-Dump nicht gefunden: GND_DUMP_PATH in .env setzen (siehe README, „GND-Dump Körperschaften“).")
    return gnd_src.ensure_table(dump, config.GND_TABLE, rebuild)


def gnd_redirects(rebuild: bool = False) -> tuple[dict, dict]:
    """Umlenkungen/Löschungen (GND_REDIRECTS_PATH) → (alte GND → Redirect, Angaben zur Datei).

    Fehlt die Datei, läuft der Abgleich ohne diese Prüfung weiter (mit Warnung und Hinweis im Bericht).
    """
    from .sources import gnd_redirects as rd

    path = config.gnd_redirects_path()
    if not path or not path.is_file():
        log.warning("GND-Umlenkungsdatei nicht gefunden (GND_REDIRECTS_PATH, siehe README) – Prüfung entfällt.")
        return {}, {}
    stats = rd.ensure(path, config.GND_TABLE, rebuild)
    return rd.load(config.GND_TABLE), {"file": path.name, "date": rd.file_date(path), "stats": stats}


def gnd_compare(client: CachedClient, country: str = "Q183", types: list[str] | None = None,
                subclasses: bool = True, limit: int | None = None, rebuild: bool = False,
                include_historical: bool = False) -> dict:
    from . import gnd as g
    from . import registry as reg
    from .sources import gnd as gnd_src
    from .sources.gnd_redirects import file_date, resolve

    if country not in gnd_src.COUNTRY_GROUPS:
        raise SystemExit(f"--country für die GND: {', '.join(gnd_src.COUNTRY_GROUPS)}")
    types = types or list(TYPES)
    wd = Wikidata(client, patient=True)  # lange Abfrageserie: bei Drosselung warten statt abbrechen
    date = export.today()

    # 1. GND-Tabelle (aus dem Dump) und Umlenkungen laden, nach Land und Typ filtern
    dump_stats = gnd_table(rebuild)
    redirects, rd_info = gnd_redirects(rebuild)
    meta = gnd_src.table_meta(config.GND_TABLE)
    bodies = [b for b in gnd_src.load_table(config.GND_TABLE, gnd_src.COUNTRY_GROUPS[country])
              if set(b.types) & set(types)]
    total = len(bodies)
    if limit:
        bodies = bodies[:limit]
    log.info("GND: %d Einrichtungen (%s)%s", len(bodies), country, f", Trockenlauf von {total}" if limit else "")

    # 2. Wikidata: P227 (aktuelle und alte GND) und Kandidaten-Pool (Land × Typen, bei Q183 auch DDR)
    values = {b.gnd for b in bodies} | {o for b in bodies for o in b.old_ids}
    value_index = {v: set(qs) for v, qs in wd.lookup("P227", values).items()}
    items: dict[str, WikidataItem] = {}
    for c in [country] + ([GDR] if country == "Q183" else []):
        for t in types:
            name = f"wikidata_{c}_{t}{'_sub' if subclasses else ''}"
            d = _load(name) or fetch_wikidata(client, c, [t], subclasses)[t]
            items.update(_items_from_json(d))
    extras = wd.fetch_extras(items)
    pool = reg.Pool(dict(items), extras)
    gp = g.GndPool(pool, wd.locations(items))
    item_values = {q: [s.value for s in it.values("P227")] for q, it in items.items() if it.values("P227")}

    # 3. Abgleich
    matches = g.classify_gnd(bodies, gp, value_index, item_values, redirects, include_historical)
    log.info("GND: %d sichere Kandidaten (Ort gleich, Label sehr ähnlich) → P227-QuickStatements",
             g.mark_sure(matches, gp, item_values))
    fmt_findings = g.p227_format_findings(items)

    # 4. Zeitraum: Anmerkungen bei vorhandenen GND-IDs (P571/P576 live)
    present = {q for m in matches if m.status == g.VORHANDEN for q in m.qids}
    wd_years = wd.years(present) if present else {}
    annotations = {m.body.gnd: g.period_annotation(m.body, *wd_years.get(m.qids[0], (set(), set()))[:2])
                   for m in matches if m.status == g.VORHANDEN and m.qids}

    # 5. P227-Werte auf umgelenkte/gelöschte GND: Werte im Pool und alte IDs, deren Endziel hier liegt
    redirect_findings: list = []
    if redirects:
        gnds = {b.gnd for b in bodies}
        scope = {v for vs in item_values.values() for v in vs}
        scope |= {o for o in redirects if resolve(redirects, o)[0] in gnds}
        statements = wd.p227_statements(scope & set(redirects))
        targets = {resolve(redirects, st["value"])[0] for st in statements} - {None}
        owners = wd.lookup("P227", targets) if targets else {}
        redirect_findings = g.p227_redirect_findings(statements, redirects, owners)
    outside = ({q for m in matches for q in m.qids} | {f.qid for f in redirect_findings}) - set(items)
    items.update(wd.fetch_items(outside))

    # 6. Ausgabe
    out = export.day_dir(date)
    stem = export.out_path(date, f"register_gnd_{country}", "", "P227").name
    export.write_gnd_report(matches, items, out / f"{stem}.csv", annotations)
    export.write_gnd_format(fmt_findings, items, out / f"{stem}_formatfehler.csv")
    export.write_gnd_redirects(redirect_findings, items, out / f"{stem}_umlenkungen.csv")
    tag = f"gnd_{country}"
    qs_files = export.write_qs_groups(g.p227_commands(matches, date), "P227", tag, "neu", date)
    qs_files += export.write_qs_groups(g.redirect_commands(redirect_findings, date), "P227", tag, "korrektur", date)
    _save(f"gnd_results_{country}_{date}", [m.to_dict() for m in matches])
    mnm_files = export_mnm(country, date, include_historical)
    counts = Counter(m.status for m in matches)
    by_group = Counter((t, m.body.country) for m in matches for t in m.body.types if t in types)
    linked = Counter((t, m.body.country) for m in matches for t in m.body.types if t in types and m.body.wikidata)
    summary = {
        "date": date, "country": country, "types": types, "subclasses": subclasses, "limit": limit,
        "total": total, "records": len(bodies), "pool": len(pool.items), "counts": counts,
        "statuses": g.STATUSES, "dump": meta.get("dump"), "dump_date": file_date(config.gnd_dump_path()),
        "built": meta.get("built"), "dump_stats": dump_stats,
        "groups": {f"{t}/{c}": [by_group[(t, c)], linked[(t, c)]] for (t, c) in sorted(by_group)},
        "mnm": {p.name: n for p, n in mnm_files}, "format": len(fmt_findings),
        "in_wikidata": sum(m.in_wikidata for m in matches),
        "include_historical": include_historical,
        "period": {
            "historisch": sum(m.body.period_status == "historisch" for m in matches),
            "vorgaenger": sum(m.body.period_status == "vorgaenger" for m in matches),
            "annotations": Counter(n for a in annotations.values() for n in a["anmerkung"].split(", ") if n),
        },
        "redirects": {**rd_info, "findings": Counter((f.status, f.action) for f in redirect_findings)},
        "qs": [p.name for p in qs_files],
    }
    export.write_gnd_summary(summary, out / f"{stem}.md")
    return summary


def _latest_gnd_results(country: str, date: str | None) -> tuple[str, list[dict]]:
    if date:
        d = _load(f"gnd_results_{country}_{date}")
        if d is None:
            raise SystemExit(f"Kein GND-Abgleich vom {date} für {country} (data/gnd_results_{country}_{date}.json).")
        return date, d
    files = sorted(config.DATA_DIR.glob(f"gnd_results_{country}_*.json"))
    if not files:
        raise SystemExit(f"Noch kein GND-Abgleich für {country}: zuerst `registry --source gnd` ausführen.")
    return files[-1].stem.rsplit("_", 1)[-1], json.loads(files[-1].read_text(encoding="utf-8"))


def export_mnm(country: str = "Q183", date: str | None = None,
               include_historical: bool = False) -> list[tuple[Path, int]]:
    """Mix'n'match-CSV je Typ und Land aus dem letzten GND-Abgleich (nur GND ohne P227 in Wikidata).

    Historische Einrichtungen und frühere Namensformen nur mit include_historical.
    """
    from . import gnd as g
    from .sources.gnd import COUNTRY_GROUPS

    date, rows = _latest_gnd_results(country, date)
    matches = [g.GndMatch.from_dict(d) for d in rows]
    return export.write_mnm(g.mnm_rows(matches, include_historical), date, lands=COUNTRY_GROUPS[country])


def gnd_labels(client: CachedClient, country: str = "Q183", rebuild: bool = False) -> dict:
    """Deutsche Labels, Beschreibungen und Aliase aus der GND für Items mit passender P227.

    Liest Wikidata live (Cache-Dauer: GLAMSYNC_WIKIDATA_CACHE_HOURS) und schreibt nur Dateien:
    QuickStatements je Art (Lde/Dde/Ade) und einen Bericht. Vorhandenes wird nie überschrieben.
    """
    from . import gnd as g
    from .sources import gnd as gnd_src

    if country not in gnd_src.COUNTRY_GROUPS:
        raise SystemExit(f"--country für die GND: {', '.join(gnd_src.COUNTRY_GROUPS)}")
    date = export.today()
    gnd_table(rebuild)
    bodies = {b.gnd: b for b in gnd_src.load_table(config.GND_TABLE, gnd_src.COUNTRY_GROUPS[country])}
    terms = Wikidata(client).gnd_terms(bodies)
    log.info("GND-Bezeichnungen: %d Items mit P227 aus %d Einrichtungen", len(terms), len(bodies))
    proposals = g.term_proposals(terms, bodies)
    # strenge Alias-Auswahl wie bei `forschung`: ein Name + höchstens ein Kürzel je Item, ohne Schreib-,
    # Abkürzungs- und Übersetzungsformen (Nutzerwunsch 09.12.2026)
    from .research import trim_aliases
    for p in proposals:
        p.aliases = trim_aliases(p.label_now or p.label, p.aliases,
                                 [g.de_label(bodies[x]) for x in p.gnd if x in bodies])

    tag = f"gnd_{country}"
    report = export.out_path(date, f"bezeichnungen_{tag}", ".csv")
    export.write_terms_report(proposals, report)
    files, counts = [], {}
    for kind in export.TERM_KINDS:
        groups = g.term_commands(proposals, kind)
        counts[kind] = {"items": len(groups), "lines": sum(len(x) for x in groups)}
        files += export.write_qs_groups(groups, kind, tag, "neu", date)
    return {"date": date, "country": country, "items": len(terms), "counts": counts,
            "notes": sum(bool(p.note) for p in proposals), "report": report.name,
            "files": [p.name for p in files]}


def wikidata_labels(client: CachedClient, country: str = "europa", types: list[str] | None = None) -> dict:
    """mul- und englische Labels für Museen, Bibliotheken und Archive (P31/P279*) ohne mul- und
    ohne en-Label, je Staat abgefragt (siehe glamsync/labels.py).

    Labels und Aliase live über die API; englische Namen aus P1448 und – für Items mit
    Europeana-Organisation (P7704 in Wikidata, sonst einzige sameAs-QID) – aus Europeana.
    Schreibt nur Dateien.
    """
    from collections import defaultdict

    from . import descriptions as D
    from . import labels as L
    from . import orgs as O

    wd = Wikidata(client, patient=True)
    date = export.today()
    types = types or list(TYPES)
    if country.lower() in ("europa", "europe"):
        countries = wd.european_countries()
        tag = "europa"
    else:
        countries = {c.strip(): c.strip() for c in country.split(",")}
        tag = country.replace(",", "-")

    # 1. Pool je Staat und Typ
    item_countries: dict[str, set[str]] = defaultdict(set)
    failed = []
    for c, name in countries.items():
        for t in types:
            try:
                found = wd.without_en_mul(c, TYPES[t])
            except Exception as exc:  # z. B. SPARQL-Timeout
                log.warning("%s/%s nicht abrufbar: %s", name, t, exc)
                failed.append(f"{name} ({c}) {t}")
                continue
            for q in found:
                item_countries[q].add(c)
            log.info("Wikidata %s/%s: %d Items ohne en- und mul-Label", name, t, len(found))
    log.info("Pool: %d Items", len(item_countries))

    # 2. Bezeichnungen live, Amtssprachen, offizielle englische Namen
    terms = wd.terms(item_countries)
    official = wd.country_languages(countries)
    off_en = wd.official_names(terms)
    items = {q: {**t, "countries": sorted(item_countries[q]), "official_en": off_en.get(q, [])}
             for q, t in terms.items()}

    # 3. Europeana-Verknüpfungen (für englische Namen)
    orgs = {o.num: o for o in (O.org_from_raw(r) for r in europeana.fetch_all_raw(client))}
    owner: dict[str, set[str]] = defaultdict(set)
    for r in wd.p7704_non_agent():
        v = normalize("P7704", r["value"])
        if v and v.startswith("organisation/") and "deprecated" not in r["rank"].lower():
            owner[v].add(r["qid"])
    redirects = wd.resolve_redirects({q for o in orgs.values() for q in o.qids})
    linked: dict[str, list] = defaultdict(list)
    for o in orgs.values():
        qs = owner.get(o.value, set())
        same = sorted({redirects.get(q, q) for q in o.qids})
        q = next(iter(qs)) if len(qs) == 1 else (same[0] if not qs and len(same) == 1 else None)
        if q in items:
            linked[q].append(o)

    proposals = L.label_proposals(items, official, linked)

    # 4. Namen mit Klammern: Ortsnamen der Items laden, deutsche Orts-Klammern auflösen
    bracketed = {p.qid for p in proposals if "(" in p.mul}
    if bracketed:
        ents = wd.entities(bracketed, D.ITEM_PROPS)
        places = _place_chain(wd, ents)
        L.resolve_parentheses(proposals, {q: D.chain_names(t, places) for q, t in ents.items()})
    # Items aus Denkmallisten: beschreibende Bezeichnungen zur Handprüfung
    L.hold_monuments(proposals, wd.having_any({p.qid for p in proposals if p.mul}, L.MONUMENT_PROPS))

    # 5. Ausgabe
    report = export.out_path(date, f"bezeichnungen_{tag}", ".csv")
    export.write_label_report(proposals, report, countries)
    files, counts = [], {}
    for kind in ("Lmul", "Len"):
        groups = L.label_commands(proposals, kind)
        counts[kind] = {"items": len(groups), "lines": sum(len(x) for x in groups)}
        files += export.write_qs_groups(groups, kind, tag, "neu", date)
    held = L.held_commands(proposals)
    counts["Lmul pruefen (auskommentiert)"] = {"items": len(held), "lines": len(held)}
    files += export.write_qs_groups(held, "Lmul", tag, "pruefen", date)
    return {"date": date, "items": len(items), "countries": len(countries), "failed": failed,
            "counts": counts, "notes": sum(bool(p.note) for p in proposals), "report": report.name,
            "files": [p.name for p in files], "en_sources": Counter(p.en_source for p in proposals if p.en)}


# --- Denkmale: Dde und Lmul (glamsync/denkmal_texte.py) -----------------------------------
def monument_texts(client: CachedClient, country: str, part: str) -> dict:
    """part = "Dde" (deutsche Beschreibungen) oder "Lmul" für Kulturdenkmale (P1435) eines Staats.
    Liest live, schreibt nur Dateien."""
    from . import denkmal_texte as M
    from . import descriptions as D
    from . import labels as L

    if country not in M.DESIGNATIONS:
        raise SystemExit(f"Denkmale: kein Denkmalstatus für {country} hinterlegt (denkmal_texte.DESIGNATIONS)")
    wd = Wikidata(client, patient=True)
    date = export.today()
    land = D.COUNTRIES[country]
    pool = wd.with_designation(country, M.DESIGNATIONS[country])
    log.info("Denkmale %s: %d Items", country, len(pool))
    items = wd.entities(pool, M.ITEM_PROPS, languages="|".join(("de", "mul", "en", *D.LOCAL_LANGS)))
    places = _place_chain(wd, items, languages=land.place_langs)
    p31 = {c for t in items.values() for c in t["claims"].get("P31", [])}
    classes = M.build_classes(wd.labels_of(p31, "de"), wd.superclasses(p31))
    tag = f"{country}_denkmale"
    files, counts = [], {}
    if part == "Dde":
        proposals = M.description_proposals(items, places, classes, country)
        report = export.out_path(date, f"beschreibungen_{tag}", ".csv", prop="Dde")
        export.write_description_report(proposals, report)
        for status in ("neu", "schaerfen", "bundesland", "genauer", "pruefen"):
            groups = D.description_commands(proposals, status)
            counts[status] = len(groups)
            files += export.write_qs_groups(groups, "Dde", tag, status, date)
        summary = export.out_path(date, f"beschreibungen_{tag}", ".md", prop="Dde")
        summary.write_text("\n".join(M.summary_lines(country, date, len(items), proposals, counts)), encoding="utf-8")
        status = Counter(p.status for p in proposals)
    else:
        langs = L.country_langs(wd.country_languages([country]), [country])
        cand = [q for q, t in items.items() if not ({"mul", "en"} & set(t["labels"]))]
        titles = wd.sitelink_titles(cand, langs)
        proposals = M.label_proposals(items, places, titles, langs, classes)
        report = export.out_path(date, f"bezeichnungen_{tag}", ".csv", prop="Lmul")
        with report.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["qid", "label", "status", "gruppe", "grund", "artikel"])
            for p in proposals:
                w.writerow([p.qid, p.value, p.status, p.group, p.reason, " | ".join(titles.get(p.qid, {}).values())])
        groups = M.label_commands(proposals, "frei")
        counts["frei"] = len(groups)
        files += export.write_qs_groups(groups, "Lmul", tag, "frei", date)
        for old in export.day_dir(date).glob(export.qs_stem(date, "Lmul", tag, "pruefen") + "_part*.txt"):
            old.unlink()  # früher eine einzige Prüfdatei
        for g in M.GROUPS:
            groups = M.label_commands(proposals, "pruefen", g)
            name = f"{g}_frei" if g in M.FREE_GROUPS else f"pruefen_{g}"
            for old in export.day_dir(date).glob(export.qs_stem(date, "Lmul", tag, f"pruefen_{g}") + "_part*.txt"):
                old.unlink()
            counts[name] = len(groups)
            files += export.write_qs_groups(groups, "Lmul", tag, name, date)
        summary = report
        status = Counter(p.status for p in proposals)
    return {"date": date, "items": len(items), "counts": counts, "status": status,
            "summary": summary.name, "report": report.name, "files": [p.name for p in files]}


# --- Deutsche Beschreibungen „<Art> in <Ort>, Deutschland“ --------------------------------
def _place_chain(wd: Wikidata, items: dict[str, dict], extra: set[str] = frozenset(),
                 languages: str = "de|mul") -> dict[str, dict]:
    """Orte der Items samt übergeordneten Einheiten bis zur Gemeinde."""
    from . import descriptions as D

    places: dict[str, dict] = {}
    for _ in range(D.PLACE_DEPTH):
        todo = D.missing_places(items, places, extra)
        if not todo:
            break
        got = wd.entities(todo, D.PLACE_PROPS, languages=languages)
        places.update({q: got.get(q, {"labels": {}, "descriptions": {}, "claims": {}}) for q in todo})
        log.info("Orte: %d geladen", len(places))
    return places


def _museofile_register(wd: Wikidata, client: CachedClient, items: dict[str, dict]) -> dict:
    """QID → Gemeinde(n) laut Muséofile (P539) für Items aus `items`."""
    from collections import defaultdict

    from . import descriptions as D
    from . import locations as L
    from .sources import registry as reg_src

    records = {r.value: r for r in reg_src.fetch_museofile(client)}
    holders: dict[str, set[str]] = defaultdict(set)
    ids_of: dict[str, list[str]] = defaultdict(list)
    for s in wd.all_statements("P539"):
        holders[s["value"]].add(s["qid"])
        if s["qid"] in items:
            ids_of[s["qid"]].append(s["value"])
    wanted = {c for keys in ids_of.values() for k in keys if k in records for c in D.register_cities(records[k].city)}
    wanted |= {c.replace(" ", "-") for c in wanted}  # „Saint Denis“ → „Saint-Denis“
    communes: dict[str, set[tuple[str, str]]] = defaultdict(set)
    names = sorted(wanted)
    for i in range(0, len(names), 100):
        values = " ".join('"%s"@fr' % n.replace("\\", "").replace('"', "") for n in names[i:i + 100])
        for r in wd.query(f"SELECT ?item ?l ?code WHERE {{ VALUES ?l {{ {values} }} ?item rdfs:label ?l ; wdt:P374 ?code . }}"):
            communes[L.norm_place(r["l"])].add((r["item"].rsplit("/", 1)[-1], r["code"]))
    log.info("Muséofile: %d Items mit Nummer, %d von %d Ortsnamen als Gemeinde gefunden", len(ids_of),
             len({L.norm_place(n) for n in names} & set(communes)), len({L.norm_place(n) for n in names}))
    return D.museofile_places(ids_of, holders, records, communes)


def descriptions_compare(client: CachedClient, country: str = "Q183", types: list[str] | None = None) -> dict:
    """Deutsche Beschreibungen für Museen, Bibliotheken und Archive: fehlende ergänzen, nur
    generische um den Ort schärfen (siehe glamsync/descriptions.py). Liest live, schreibt nur Dateien.
    """
    from . import descriptions as D

    wd = Wikidata(client, patient=True)
    date = export.today()
    types = types or list(TYPES)

    # 1. Pool und Items
    pool: set[str] = set()
    for t in types:
        found = wd.base_set(country, TYPES[t], subclasses=True)
        log.info("Wikidata %s/%s: %d Items", country, t, len(found))
        pool |= set(found)
    items = wd.entities(pool, D.ITEM_PROPS, languages="|".join(("de", "mul", "en", *D.LOCAL_LANGS)))
    # Gegenprobe: Gemeinde laut ISIL-Verzeichnis
    land = D.COUNTRIES[country]
    prefix = ISIL_PREFIX.get(country)  # Frankreich: kein ISIL-Verzeichnis, dafür Muséofile
    register = {}
    if prefix:
        sites = _isil_sites(client, prefix)
        holders, isils_of = _isil_items(wd, prefix + "-")
        mine = {q: v for q, v in isils_of.items() if q in items}
        if country == "Q183":
            register = D.isil_places(mine, holders, sites, *_ags_index(wd))
        else:
            names_de, city_index = _city_index(wd, land.key)
            register = D.isil_places(mine, holders, sites, {}, {}, names_de, city_index)
    elif country == "Q142":
        register = _museofile_register(wd, client, items)
    log.info("Gegenprobe %s: %d Items mit Gemeinde laut Verzeichnis", land.register or "–", len(register))
    places = _place_chain(wd, items, {m for seats in register.values() for m in seats}, land.place_langs)

    # 2. Klassen: deutsches Label, Gattung, Bauwerk
    p31 = {c for t in items.values() for c in t["claims"].get("P31", [])}
    names = wd.labels_of(p31, "de")
    classes = {c: D.ClassInfo(names.get(c, "")) for c in p31}
    for root, kind in D.ROOTS.items():
        for c in wd.subclasses_of(p31, root):
            classes[c].roots.add(kind)
    for c in wd.subclasses_of(p31, D.STRUCTURE):
        classes[c].structure = True

    proposals = D.description_proposals(items, places, classes, country, register)

    # 3. Ausgabe
    report = export.out_path(date, f"beschreibungen_{country}", ".csv", prop="Dde")
    export.write_description_report(proposals, report)
    files, counts = [], {}
    for status in ("neu", "schaerfen", "bundesland", "genauer", "klein", "pruefen"):
        groups = D.description_commands(proposals, status)
        counts[status] = len(groups)
        files += export.write_qs_groups(groups, "Dde", country, status, date)
    summary = {"date": date, "country": country, "items": len(items), "counts": counts,
               "status": Counter(p.status for p in proposals),
               "kept": len(items) - len(proposals),
               "register": land.register, "register_check": Counter(p.register_check for p in proposals if p.new),
               "unmapped": Counter(names.get(c, c) + f" ({c})" for p in proposals if p.status == "kein_typ"
                                   for c in items[p.qid]["claims"].get("P31", [])),
               "report": report.name, "files": [p.name for p in files]}
    md = export.out_path(date, f"beschreibungen_{country}", ".md", prop="Dde")
    export.write_description_summary(summary, proposals, md)
    summary["summary"] = md.name
    return summary


# --- Anreicherung aus der GND (P214, P213, P131, P31) -----------------------------
def gnd_enrich(client: CachedClient, country: str = "Q183") -> dict:
    """QuickStatements für Items mit GND (Pool des Landes): fehlende VIAF/ISNI/Ort und genauere Art (P31)
    aus dem GND-Satz. Siehe glamsync/enrich.py (Gründung/Auflösung: gnd_dates)."""
    from . import enrich as E
    from .sources import gnd as gnd_src

    wd = Wikidata(client)
    date = export.today()
    by_gnd = {b.gnd: b for b in gnd_src.load_table(config.GND_TABLE, gnd_src.COUNTRY_GROUPS[country])}

    # 1. Pool des Landes (Museum/Bibliothek/Archiv, bei Q183 auch DDR), Aussagen live über die API
    qids: set[str] = set()
    for c in [country] + ([GDR] if country == "Q183" else []):
        for t in TYPES:
            # nur die QIDs werden gebraucht (Aussagen kommen live über die API) → auch ältere Datei
            path = _data_path(f"wikidata_{c}_{t}_sub")
            d = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else fetch_wikidata(client, c, [t], True)[t]
            qids |= set(d)
    log.info("Pool %s: %d Items – lade Aussagen über die Wikidata-API", country, len(qids))
    ents = wd.entity_claims(qids, E.PROPS)
    pairs = []
    for q, e in ents.items():
        gnds = [s["value"] for s in e["claims"].get("P227", []) if s["rank"] != "deprecated" and s["value"] in by_gnd]
        if len(gnds) == 1:
            pairs.append((q, e, by_gnd[gnds[0]]))
    log.info("Items mit genau einer GND aus der Tabelle: %d", len(pairs))

    # 2. VIAF/ISNI: in ganz Wikidata schon vergeben?
    cand = {"P214": set(), "P213": set()}
    for q, e, b in pairs:
        for prop, raw in (("P214", b.viaf[:1]), ("P213", b.isni[:1])):
            if raw and not E._values(e, prop) and (v := normalize(prop, raw[0])):
                cand[prop].add(v)
    owners = {p: wd.lookup(p, vs) if vs else {} for p, vs in cand.items()}

    # 3. Ortsteile der GND-Orte (nur für P131-Kandidaten)
    pc = {p["qid"] for q, e, b in pairs if not E._values(e, "P131")
          for p in b.places if p.get("qid") and len({x.get("qid") for x in b.places if x.get("qid")}) == 1}
    districts = wd.settlement_labels(pc) if pc else {}

    # 4. P31: Zuordnungstabelle Oberbegriff → Klasse (neue Begriffe als Entwurf ergänzen)
    map_path = config.DATA_DIR / "gnd_oberbegriff_p31.csv"
    class_map, class_root, rows = E.load_class_map(map_path)
    generic_items = [(q, e, b) for q, e, b in pairs
                     if (v := E._values(e, "P31")) and all(x in E.GENERIC for x in v) and b.broader]
    need: dict[str, int] = Counter(t for _, _, b in generic_items for t in b.broader if t not in E.GENERIC.values())
    new_terms = [t for t in need if not rows.get(t, {}).get("qid")]
    found = wd.class_by_label(new_terms, E.GENERIC) if new_terms else {}
    for t, n in need.items():
        r = rows.setdefault(t, {"oberbegriff": t, "qid": "", "wurzel": "", "alternativen": "", "freigegeben": ""})
        r[f"anzahl_{country}"] = str(n)
        r["anzahl"] = str(sum(int(r.get(f"anzahl_{c}") or 0) for c in ("Q183", "Q40", "Q39")))
        if t in found and not r["qid"]:
            hits = sorted(set(found[t]))
            r["qid"], r["wurzel"] = hits[0]
            r["alternativen"] = ", ".join(f"{c} ({w})" for c, w in hits[1:])
    E.write_class_map(map_path, rows)

    # 5. Vorschläge
    props: list = []
    for q, e, b in pairs:
        props += E.id_proposals(q, e, b, owners)
        props += [x for x in (E.place_proposal(q, e, b, districts), E.class_proposal(q, e, b, class_map, class_root)) if x]

    # 6. Ausgabe
    tag = f"gnd_{country}"
    files = []
    for prop, label in (("P214", "neu"), ("P213", "neu"), ("P131", "neu"), ("P31", "ersetzen")):
        groups = [x.commands(date) for x in props if x.prop == prop and x.action == "neu"]
        files += export.write_qs_groups(groups, prop, tag, label, date)
    lab = {q: (e["labels"].get("de") or e["labels"].get("mul") or next(iter(e["labels"].values()), "")) for q, e in ents.items()}
    gnd_of = {q: b.gnd for q, _, b in pairs}
    report = export.out_path(date, f"anreicherung_{tag}", ".csv")
    with report.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["qid", "label", "gnd", "property", "wert", "entfernt", "aktion", "hinweis"])
        for x in props:
            w.writerow([x.qid, lab.get(x.qid, ""), gnd_of.get(x.qid, ""), x.prop, x.value, x.remove, x.action, x.note])
    counts = Counter((x.prop, x.action) for x in props)
    return {"date": date, "country": country, "items": len(pairs), "counts": counts,
            "files": [p.name for p in files], "report": report.name, "map": str(map_path),
            "map_open": sum(1 for t in need if t not in class_map)}


# --- Datumsangaben aus der GND (P571, P576, P227-Qualifikatoren) ------------------------------
def _building_classes(wd: Wikidata, classes: Iterable[str]) -> set[str]:
    """P31-Klassen, die Bauwerke sind (Unterklasse von Q811979), aber nicht Museum/Bibliothek/Archiv
    (Kunstmuseum ist zugleich Museumsgebäude → kein Gebäudehinweis)."""
    from . import gnddates as D

    classes = sorted({c for c in classes if isinstance(c, str)})
    glam = " ".join("wd:" + k for k in D.GENERIC)
    out: set[str] = set()
    for i in range(0, len(classes), 100):
        values = " ".join("wd:" + c for c in classes[i:i + 100])
        for r in wd.query(f"""SELECT DISTINCT ?c WHERE {{ VALUES ?c {{ {values} }} ?c wdt:P279* wd:{D.STRUCTURE} .
  FILTER NOT EXISTS {{ VALUES ?g {{ {glam} }} ?c wdt:P279* ?g . }} }}"""):
            out.add(r["c"].rsplit("/", 1)[-1])
    return out


def _full_entities(client: CachedClient, qids: Iterable[str]) -> dict[str, dict]:
    """Volle Aussagen (Rang, Qualifikatoren, Fundstellen), Labels und Aliase über die Wikidata-API."""
    out: dict[str, dict] = {}
    qids = sorted(set(qids), key=lambda x: int(x[1:]))
    for i in range(0, len(qids), 50):
        d = client.get_json(config.WIKIDATA_API, params={"action": "wbgetentities", "ids": "|".join(qids[i:i + 50]),
                                                         "props": "claims|labels|aliases", "format": "json"})
        out.update((q, e) for q, e in (d or {}).get("entities", {}).items() if "missing" not in e)
    return out


def write_gnd_date_files(props: list, lab: dict[str, str], gnd_of: dict[str, str], tag: str, date: str) -> list:
    """QS-Dateien der Datumsvorschläge (glamsync/gnddates.py): direkte Dateien und auskommentierte
    Prüfdateien (`## ` Hinweis, `#` Befehl), je Item eine Gruppe. Auch für `scientists institutionen`."""
    from . import gnddates as D

    def hint(x) -> str:
        return f"## {x.qid} „{_flat(lab.get(x.qid, ''))}“ (GND {gnd_of.get(x.qid, '')}) – {x.rule}" + \
               (f": {x.note}" if x.note else "")

    def grouped(sel, commented: bool) -> list[list[str]]:
        """Je Item eine Gruppe; Prüfzeilen: Beschreibung mit '## ', Befehl mit '#'."""
        by_item: dict[str, list] = {}
        for x in props:
            if sel(x):
                by_item.setdefault(x.qid, []).append(x)
        out = []
        for q, xs in by_item.items():
            lines = [hint(x) for x in xs if commented or x.action == D.LOESCHEN]
            lines += [("#" if commented else "") + c for x in xs for c in x.commands(date)]
            out.append(lines)
        return out

    start = ("P571", "P1365", "P807")
    files = []
    files += export.write_qs_groups(grouped(lambda x: x.prop == "P227" and x.action == D.QUALIFIZIEREN, False),
                                    "P227", tag, "zeitraum", date)
    files += export.write_qs_groups(grouped(lambda x: x.prop == "P571" and x.action == D.NEU, False),
                                    "P571", tag, "neu", date)
    files += export.write_qs_groups(grouped(lambda x: x.prop == "P576" and x.action == D.NEU, False),
                                    "P576", tag, "neu", date)
    files += export.write_qs_groups(grouped(lambda x: x.prop in start and x.action == D.PRUEFEN, True),
                                    "P571", tag, "pruefen", date)
    files += export.write_qs_groups(grouped(lambda x: x.prop not in start and x.action == D.PRUEFEN, True),
                                    "P576", tag, "pruefen", date)
    for prop in ("P571", "P576"):
        files += export.write_qs_groups(grouped(lambda x: x.prop == prop and x.action == D.LOESCHEN, False),
                                        prop, tag, "loeschen", date)
    files += export.write_qs_groups(grouped(lambda x: x.action == D.LOESCHEN_PRUEFEN, True), "P571", tag,
                                    "loeschen_pruefen", date)
    files += export.write_qs_groups(grouped(lambda x: x.prop == "P571" and x.action == D.QUALIFIZIEREN, False),
                                    "P571", tag, "p518_neu", date)
    return files


def gnd_dates(client: CachedClient, country: str = "Q183") -> dict:
    """Gründung, Auflösung und Zeitraum der Namensphase aus der GND – nach der Bedeutung des Datums in
    der Kette der GND-Sätze (siehe glamsync/gnddates.py). Schreibt nur Dateien."""
    from . import gnddates as D
    from .sources import gnd as gnd_src

    if country not in gnd_src.COUNTRY_GROUPS:
        raise SystemExit(f"--country für die GND: {', '.join(gnd_src.COUNTRY_GROUPS)}")
    gnd_table()
    wd = Wikidata(client, patient=True)
    date = export.today()

    # 1. GND-Sätze des Landes; Nachbarn (Vorgänger/Nachfolger) auch aus anderen Ländern
    by_gnd = {b.gnd: b for b in gnd_src.load_table(config.GND_TABLE)}
    own = {b.gnd for b in by_gnd.values() if b.country in gnd_src.COUNTRY_GROUPS[country]}
    neighbors = {n for g in own for n in (*by_gnd[g].predecessors, *by_gnd[g].successors)}
    log.info("GND %s: %d Sätze, %d Nachbarsätze", country, len(own), len(neighbors - own))

    # 2. Wikidata: wer trägt welche GND (ohne deprecated), volle Aussagen der Items
    holders = wd.lookup("P227", own | neighbors)
    items = {q for g in own for q in holders.get(g, [])}
    others = {q for g in neighbors for q in holders.get(g, [])} - items
    log.info("Wikidata: %d Items mit GND des Landes, %d weitere mit Nachbar-GND – lade Aussagen", len(items), len(others))
    ents = _full_entities(client, items | others)

    def labels(e: dict) -> list[str]:
        return [x["value"] for x in e.get("labels", {}).values()] + \
               [a["value"] for xs in e.get("aliases", {}).values() for a in xs]

    ctx = D.Context(holders=holders, labels={q: labels(e) for q, e in ents.items()},
                    current_year=int(date[:4]))
    ctx.building_classes = _building_classes(wd, {c for q in items if q in ents
                                                  for c in D.values(ents[q].get("claims", {}), "P31")})
    log.info("Bauwerk-Klassen: %d", len(ctx.building_classes))

    # 3. Regeln je Item (nur Sätze des Landes; Items mit GND anderer Länder bleiben deren Lauf)
    props: list = []
    bodies_of: dict[str, list] = {}
    for q in sorted(items, key=lambda x: int(x[1:])):
        e = ents.get(q)
        if not e:
            continue
        claims = e.get("claims", {})
        gnds = [v for v in D.values(claims, "P227") if isinstance(v, str)]
        bodies = [by_gnd[g] for g in dict.fromkeys(gnds) if g in by_gnd]
        if not any(b.gnd in own for b in bodies):
            continue
        bodies_of[q] = bodies
        props += D.item_proposals(q, claims, bodies, ctx)

    # 4. Ausgabe
    lab = {q: (e.get("labels", {}).get("de") or e.get("labels", {}).get("mul") or next(iter(e.get("labels", {}).values()), {})
               ).get("value", "") for q, e in ents.items()}
    gnd_of = {q: ", ".join(b.gnd for b in bs) for q, bs in bodies_of.items()}
    tag = f"gnd_{country}"

    files = write_gnd_date_files(props, lab, gnd_of, tag, date)
    report = export.out_path(date, f"gnd_daten_{country}", ".csv")
    with report.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["qid", "label", "gnd_item", "gnd_satz", "property", "wert", "aktion", "regel", "qualifikatoren",
                    "hinweis"])
        for x in props:
            w.writerow([x.qid, lab.get(x.qid, ""), gnd_of.get(x.qid, ""), x.gnd, x.prop, x.value, x.action, x.rule,
                        x.qualifiers.strip().replace("\t", " "), x.note])
    counts = Counter((x.rule, x.action) for x in props)
    kinds = Counter((D.start_kind(by_gnd[g]), D.end_kind(by_gnd[g])) for g in own)
    summary = {"date": date, "country": country, "records": len(own), "items": len(bodies_of), "counts": counts,
               "kinds": kinds, "files": [p.name for p in files], "report": report.name,
               "dump": gnd_src.table_meta(config.GND_TABLE).get("dump")}
    export.write_gnd_dates_summary(summary, export.out_path(date, f"gnd_daten_{country}", ".md"))
    return summary


# --- Websites (P856) aus ISIL-Register, GND, Museen in Österreich, Europeana, DDB ---------------
WEBSITE_COUNTRIES = ("Q183", "Q40", "Q39")


def websites_compare(client: CachedClient, country: str = "Q183", types: list[str] | None = None,
                     limit: int | None = None) -> dict:
    """P856 für Pool-Items ohne Website: Adressen aus Quellen, die über eine Kennung am Item hängen,
    werden abgerufen und geprüft (siehe glamsync/websites.py). Schreibt nur Dateien."""
    from collections import defaultdict

    from . import orgs as O
    from . import websites as W
    from .registry import norm_url
    from .sources import gnd as gnd_src
    from .sources import linkcheck
    from .sources import registry as reg_src

    if country not in WEBSITE_COUNTRIES:
        raise SystemExit(f"websites: nur {', '.join(WEBSITE_COUNTRIES)} (Quellen nur für DE/AT/CH).")
    wd = Wikidata(client, patient=True)
    date = export.today()
    types = types or list(TYPES)

    # 1. Pool des Landes (bei Q183 auch DDR); Aussagen live über die API
    qids: set[str] = set()
    for c in [country] + ([GDR] if country == "Q183" else []):
        for t in types:
            path = _data_path(f"wikidata_{c}_{t}_sub")
            d = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else fetch_wikidata(client, c, [t], True)[t]
            qids |= set(d)
    log.info("Pool %s: %d Items – lade Aussagen über die Wikidata-API", country, len(qids))
    ents = wd.entity_claims(qids, W.PROPS)

    # 2. Quellen
    gnd_by = {b.gnd: b for b in gnd_src.load_table(config.GND_TABLE)} if config.GND_TABLE.is_file() else {}
    if not gnd_by:
        log.warning("GND-Tabelle fehlt (%s) – GND-Homepages werden nicht berücksichtigt", config.GND_TABLE)
    isil_recs = reg_src.fetch_isil_ch(client) if country == "Q39" else reg_src.fetch_isil(client, ISIL_PREFIX[country])
    isil_by = {r.value.upper(): r for r in isil_recs}
    mure_by = {r.value.upper(): r for r in reg_src.fetch_mure(client)} if country == "Q40" else {}
    orgs = {o.value: o for o in (O.org_from_raw(x) for x in europeana.fetch_all_raw(client))}
    ddb_isil: dict[str, list] = defaultdict(list)
    ddb_gnd: dict[str, list] = defaultdict(list)
    if country == "Q183":
        recs = [SourceRecord(**r) for r in (_load("ddb_archive-library-museum") or [])] or fetch_ddb(client, list(TYPES), None)
        for r in recs:
            web = ddb.fetch_website(client, r.source_id)
            if not web:
                continue
            s = W.SourceUrl("ddb", r.source_id, web, r.url, r.label)
            for v in r.ids.get("P791", []):
                ddb_isil[v.upper()].append(s)
            for v in r.ids.get("P227", []):
                ddb_gnd[v].append(s)
        log.info("DDB: %d Institutionen, Website über ISIL %d / GND %d", len(recs), len(ddb_isil), len(ddb_gnd))

    # 3. Items ohne gültige P856 mit mindestens einer Quell-Adresse
    def vals(cl: dict, prop: str) -> list[str]:
        return [s["value"] for s in cl.get(prop, []) if s["rank"] != "deprecated" and isinstance(s["value"], str)]

    with_p856 = 0
    infos: list = []
    for q in sorted(ents, key=lambda x: int(x[1:])):
        e = ents[q]
        cl = e["claims"]
        if vals(cl, "P856"):
            with_p856 += 1
            continue
        labels = e["labels"]
        info = W.ItemInfo(q, labels.get("de") or labels.get("mul") or labels.get("en") or next(iter(labels.values()), ""),
                          names=list(labels.values()))
        hist = []
        for g in vals(cl, "P227"):
            b = gnd_by.get(g)
            if b:
                hist.append(b.historical)
                info.names += [b.name, *b.variants]
                info.places += b.place_names
                info.sources += [W.SourceUrl("gnd", b.gnd, u, f"https://d-nb.info/gnd/{b.gnd}", b.name) for u in b.homepages]
            info.sources += ddb_gnd.get(g, [])
        for v in vals(cl, "P791"):
            r = isil_by.get(v.upper())
            if r:
                info.names += [r.name, *r.alt_names]
                info.places += [r.city] if r.city else []
                info.sources += [W.SourceUrl(r.source, r.value, u, r.url, r.name) for u in r.websites]
            info.sources += ddb_isil.get(v.upper(), [])
        for v in vals(cl, "P7917"):
            r = mure_by.get(v.upper())
            if r:
                info.names.append(r.name)
                info.places += [r.city] if r.city else []
                info.sources += [W.SourceUrl("mure", r.value, u, r.url, r.name) for u in r.websites]
        for v in vals(cl, "P7704"):
            o = orgs.get(normalize("P7704", v) or v)
            if o:
                info.names += o.names
                info.sources += [W.SourceUrl("europeana", o.value, u, o.url, o.label) for u in o.homepages]
        uniq = {}
        for s in info.sources:
            uniq.setdefault((s.source, s.url.strip()), s)
        info.sources = list(uniq.values())
        if not info.sources:
            continue
        if vals(cl, "P576"):
            info.dissolved = "P576 (aufgelöst) am Item"
        elif hist and all(hist):
            info.dissolved = "GND: aufgelöst (ohne Nachfolger)"
        info.deprecated = [s["value"] for s in cl.get("P856", []) if s["rank"] == "deprecated"]
        infos.append(info)
    log.info("Items ohne P856: %d, davon mit Quell-Adresse: %d", len(ents) - with_p856, len(infos))
    if limit:
        infos = infos[:limit]
        log.info("Trockenlauf: nur die ersten %d Items", len(infos))

    # 4. Linkprüfung
    urls = {s.url.strip() for i in infos for s in i.sources if not W.url_problem(s.url)}
    checks = linkcheck.check_urls(urls, use_cache=client.use_cache)

    # 5. P856 an anderen Items (ganz Wikidata), alle Schreibweisen von Quell- und Zieladresse
    forms = set(urls) | {W.proposed_value(c.url, c.final) for c in checks.values() if c.final}
    variants: set[str] = set()
    for u in forms:
        variants |= O.website_variants(u)[0]
    owners: dict[str, set[str]] = defaultdict(set)
    for iri, qs in wd.by_website(variants).items():
        owners[norm_url(iri)] |= set(qs)
    shared: dict[str, set[str]] = defaultdict(set)
    for i in infos:
        for s in i.sources:
            shared[norm_url(s.url)].add(i.qid)

    # 6. Klassifikation
    proposals = [W.classify_item(i, checks, owners, shared, country) for i in infos]
    collisions = W.resolve_collisions(proposals)

    # 7. Ausgabe
    out = export.day_dir(date)
    files = []
    for status in (W.NEU, W.PRUEFEN):
        groups = [W.commands(p, date) for p in proposals if p.status == status]
        files += export.write_qs_groups(groups, "P856", country, status, date)
    report = export.out_path(date, f"webseiten_{country}", ".csv", "P856")
    export.write_website_report(proposals, report)
    states = Counter(f.state for p in proposals for f in p.urls)
    summary = {
        "date": date, "country": country, "pool": len(ents), "with_p856": with_p856,
        "without_p856": len(ents) - with_p856, "items": len(infos), "urls": len(urls),
        "status": {s: n for s in W.STATUSES if (n := sum(p.status == s for p in proposals))},
        "url_states": dict(states.most_common()),
        "sources": dict(Counter(s.source for i in infos for s in i.sources).most_common()),
        "first_source": {st: dict(Counter(p.sources[0].source for p in proposals if p.status == st and p.sources))
                         for st in (W.NEU, W.PRUEFEN)},
        "multi_source": sum(1 for p in proposals if p.status in (W.NEU, W.PRUEFEN) and len(p.sources) > 1),
        "evidence": dict(Counter(p.evidence or "–" for p in proposals if p.status in (W.NEU, W.PRUEFEN))),
        "p407": dict(Counter(p.lang or "ohne" for p in proposals if p.status in (W.NEU, W.PRUEFEN))),
        "collisions": collisions, "files": [p.name for p in files], "report": report.name,
    }
    export.write_website_summary(summary, export.out_path(date, f"webseiten_{country}", ".md", "P856"))
    return summary


# --- Ort: P625, P131, P6375, P281 aus dem ISIL-Verzeichnis (nur DE) ----------------------
def _isil_items(wd: Wikidata, prefix: str = "DE-") -> tuple[dict[str, set[str]], dict[str, list[str]]]:
    """(ISIL → QIDs, QID → ISIL) für alle Items mit ISIL dieses Präfixes (ohne deprecated)."""
    from collections import defaultdict

    holders: dict[str, set[str]] = defaultdict(set)
    isils_of: dict[str, list[str]] = defaultdict(list)
    for r in wd.all_statements("P791", prefix=prefix):
        v = r["value"].upper()
        holders[v].add(r["qid"])
        if v not in isils_of[r["qid"]]:
            isils_of[r["qid"]].append(v)
    return holders, isils_of


def _virtual_classes(wd: Wikidata, ents: dict[str, dict]) -> set[str]:
    """Klassen (P31 der Items) ohne physischen Ort: Unterklassen von locations.VIRTUAL_ROOTS
    (Datenbank, Normdatei, Portal …)."""
    from .locations import VIRTUAL_ROOTS

    classes = sorted({s["value"] for e in ents.values() for s in e["claims"].get("P31", []) if isinstance(s["value"], str)})
    roots = " ".join("wd:" + k for k in VIRTUAL_ROOTS)
    virtual: set[str] = set()
    for i in range(0, len(classes), 100):
        values = " ".join("wd:" + c for c in classes[i:i + 100])
        for r in wd.query(f"SELECT DISTINCT ?c WHERE {{ VALUES ?c {{ {values} }} VALUES ?k {{ {roots} }} ?c wdt:P279* ?k . }}"):
            virtual.add(r["c"].rsplit("/", 1)[-1])
    log.info("Klassen: %d, davon nicht physisch %d", len(classes), len(virtual))
    return virtual


def _isil_sites(client: CachedClient, prefix: str = "DE") -> dict:
    """ISIL → Standort laut ISIL-Verzeichnis (CH: Liste der Nationalbibliothek)."""
    from . import locations as L
    from .sources import registry as reg_src

    records = reg_src.fetch_isil_ch(client) if prefix == "CH" else reg_src.fetch_isil(client, prefix)
    sites = {r.value.upper(): L.site_from_record(r) for r in records}
    log.info("ISIL %s: %d Einträge, %d mit Koordinaten, %d mit AGS", prefix, len(sites),
             sum(s.lat is not None for s in sites.values()), sum(bool(s.ags) for s in sites.values()))
    return sites


def _city_index(wd: Wikidata, key: str) -> tuple[dict[str, str], dict[str, set[str]]]:
    """Aktuelle Gemeinden mit Schlüssel `key` (AT, CH): (QID → deutscher Name, Ortsname → QIDs).
    Kantonskürzel und Klammerzusätze („Wil SG“) zählen nicht zum Namen."""
    from collections import defaultdict

    from . import descriptions as D
    from . import locations as L

    classes = " ".join(f"wd:{c}" for c in sorted(D.MUNICIPALITY_KEYS[key]))
    names: dict[str, str] = {}
    index: dict[str, set[str]] = defaultdict(set)
    for r in wd.query(f"""
SELECT ?item ?lang ?label WHERE {{
  VALUES ?class {{ {classes} }}
  ?item wdt:P31 ?class ; p:{key} ?s ; rdfs:label ?label .
  BIND(LANG(?label) AS ?lang) FILTER(?lang IN ("de", "fr", "it", "mul"))
  FILTER NOT EXISTS {{ ?s pq:P582 ?end }}
  FILTER NOT EXISTS {{ ?item wdt:P576 [] }}
}}"""):
        q = r["item"].rsplit("/", 1)[-1]
        name = re.sub(r"\s*\([^)]*\)$| [A-Z]{2}$", "", r["label"])
        index[L.norm_place(name)].add(q)
        if r["lang"] == "de":
            names[q] = name
    log.info("Gemeinden mit %s: %d", key, len({q for v in index.values() for q in v}))
    return names, index


def _ags_index(wd: Wikidata) -> tuple[dict, dict, dict[str, str]]:
    """Gemeinden: (AGS → [(QID, aufgelöst)], (Länderschlüssel, Name) → QIDs bestehender, QID → Name)."""
    from collections import defaultdict

    from . import locations as L

    ags_map: dict[str, list[tuple[str, bool]]] = defaultdict(list)
    name_index: dict[tuple[str, str], set[str]] = defaultdict(set)
    names: dict[str, str] = {}
    for r in wd.query("""
SELECT ?item ?ags ?label (BOUND(?end) AS ?gone) WHERE {
  ?item wdt:P439 ?ags .
  OPTIONAL { ?item rdfs:label ?label . FILTER(LANG(?label) = "de") }
  OPTIONAL { ?item wdt:P576 ?end }
}"""):
        q, ags, gone = r["item"].rsplit("/", 1)[-1], r["ags"].strip(), r.get("gone") == "true"
        if (q, gone) not in ags_map[ags]:
            ags_map[ags].append((q, gone))
        if r.get("label"):
            names[q] = r["label"]
            if not gone and re.fullmatch(r"\d{8}", ags):
                name_index[(ags[:2], L.norm_place(r["label"]))].add(q)
    log.info("Gemeinden mit AGS: %d", len(ags_map))
    return ags_map, name_index, names


def locations_compare(client: CachedClient, country: str = "Q183") -> dict:
    """Prüft und ergänzt Koordinaten, Gemeinde, Adresse und PLZ für Items mit deutscher ISIL
    (siehe glamsync/locations.py). Schreibt nur Dateien."""
    from collections import defaultdict

    from . import locations as L
    from .orgs import names_match

    if country != "Q183":
        raise SystemExit("locations: zunächst nur Q183 (Koordinaten und AGS nur im deutschen ISIL-Verzeichnis).")
    wd = Wikidata(client, patient=True)
    date = export.today()

    # 1. Register: Standorte je ISIL
    sites = _isil_sites(client)

    # 2. Items mit deutscher ISIL, Aussagen live über die API
    holders, isils_of = _isil_items(wd)
    log.info("Wikidata: %d Items mit deutscher ISIL – lade Aussagen über die API", len(isils_of))
    ents = wd.entity_claims(isils_of, (*L.PROPS, "P159", "P31"))
    virtual = _virtual_classes(wd, ents)

    # 3. Gemeinden: AGS (P439) → Item, Name je Bundesland
    ags_map, name_index, _ = _ags_index(wd)

    # 4. Standort je Item bestimmen
    decided: dict[str, tuple[str, object, str]] = {}  # QID → (Item-Status, Site | None, Hinweis)
    multi: dict[str, list] = {}  # QID → Standorte bei mehreren ISIL (P159 je Standort, nur pruefen)
    for q, isils in isils_of.items():
        if q not in ents:
            continue
        phys_status, phys_note = L.physical_check(ents[q]["claims"], virtual)
        if phys_status:
            decided[q] = (phys_status, None, phys_note)
            continue
        if seat := L.seat_with_location(ents[q]["claims"]):
            decided[q] = (L.SITZ, None, seat)  # Ort steht schon am Sitz – nichts nachtragen
            continue
        shared = [i for i in isils if len(holders[i]) > 1]
        known = [sites[i] for i in isils if i in sites]
        if shared and len(shared) == len(isils):
            decided[q] = (L.ISIL_MEHRDEUTIG, None, f"{', '.join(shared)} auch an "
                          + ", ".join(sorted({x for i in shared for x in holders[i]} - {q})))
            continue
        if not known:
            decided[q] = (L.NICHT_IM_REGISTER, None, ", ".join(isils))
            continue
        own = {s.isil.upper() for s in known}
        # Teileinrichtungen, deren Haupteinrichtung ebenfalls am Item steht, zählen nicht
        known = [s for s in known if not ((p := L.parent_of(s, sites)) and p.isil.upper() in own)] or known
        if any(not L.same_site(known[0], s) for s in known[1:]):
            decided[q] = (L.MEHRERE_ISIL, None, ", ".join(s.isil for s in known))
            multi[q] = [s for i, s in enumerate(known) if not any(L.same_site(s, t) for t in known[:i])]
            continue
        site = known[0]
        if L.is_sub_at_parent(site, sites):
            decided[q] = (L.TEIL, site, f"Standort wie Haupteinrichtung {L.parent_of(site, sites).isil}")
        elif not (site.address or site.lat is not None or site.postal_code):
            decided[q] = (L.OHNE_ADRESSE, site, "")
        else:
            decided[q] = (L.BEARBEITET, site, "")

    # 5. übergeordnete Einheiten (P131+) für den Gemeindevergleich
    work = {q: d for q, d in decided.items() if d[0] == L.BEARBEITET}
    munis = {q: L.municipality(d[1], ags_map, name_index) for q, d in work.items()}
    multi_munis = {q: [(s, *L.municipality(s, ags_map, name_index)) for s in ss] for q, ss in multi.items()}
    wd131 = {v for q in (*work, *multi) for p in ("P131", "P159") for s in ents[q]["claims"].get(p, [])
             if s["rank"] != "deprecated" for v in [s["value"]] if isinstance(v, str)}
    roots = sorted(wd131 | {m for m, _ in munis.values() if m} | {m for x in multi_munis.values() for _, m, _ in x if m})
    ancestors: dict[str, set[str]] = defaultdict(set)
    for i in range(0, len(roots), 200):
        values = " ".join(f"wd:{x}" for x in roots[i:i + 200])
        for r in wd.query(f"SELECT ?x ?a WHERE {{ VALUES ?x {{ {values} }} ?x wdt:P131+ ?a . }}"):
            ancestors[r["x"].rsplit("/", 1)[-1]].add(r["a"].rsplit("/", 1)[-1])
    # Koordinaten der Gemeinden und vorhandenen P131-Werte für die Ortsprobe
    points: dict[str, tuple[float, float]] = {}
    for i in range(0, len(roots), 300):
        values = " ".join(f"wd:{x}" for x in roots[i:i + 300])
        for r in wd.query(f"SELECT ?x ?c WHERE {{ VALUES ?x {{ {values} }} ?x wdt:P625 ?c . }}"):
            m = re.match(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)", r["c"])
            if m:
                points.setdefault(r["x"].rsplit("/", 1)[-1], (float(m.group(2)), float(m.group(1))))

    # 6. DDB-Koordinaten als Gegenprobe (über die ISIL der DDB-Institution)
    ddb_pt: dict[str, tuple[float, float]] = {}
    tree = client.get_json(f"{config.DDB_API}/institutions") or []
    coords: dict[str, tuple[float, float]] = {}
    stack = list(tree)
    while stack:
        n = stack.pop()
        if n.get("latitude") and n.get("longitude"):
            coords[n["id"]] = (float(n["latitude"]), float(n["longitude"]))
        stack += n.get("children") or []
    for r in _load("ddb_archive-library-museum") or []:
        for v in r["ids"].get("P791", []):
            if r["source_id"] in coords:
                ddb_pt.setdefault(v.upper(), coords[r["source_id"]])

    # 7. Klassifikation
    proposals: list = []
    rows: list[dict] = []
    info: dict[str, str] = {}
    for q in sorted(decided, key=lambda x: int(x[1:])):
        status, site, note = decided[q]
        labels = ents[q]["labels"]
        label = labels.get("de") or labels.get("en") or next(iter(labels.values()), "")
        row = {"qid": q, "label": label, "isil": site.isil if site else ", ".join(isils_of[q]),
               "register_name": site.name if site else "", "status": status, "hinweis": note}
        if status == L.BEARBEITET:
            same, ratio = names_match([site.name, *site.alt_names], list(labels.values()))
            held = not same and ratio < L.NAME_MIN
            if held:
                row["hinweis"] = f"Name passt kaum (Ähnlichkeit {ratio:.2f}) – Vorschläge nur auskommentiert"
            if part_virtual := L.physical_check(ents[q]["claims"], virtual)[1]:
                held = True
                row["hinweis"] = "; ".join(x for x in (row["hinweis"], part_virtual) if x)
            muni, muni_note = munis[q]
            ps = L.classify(q, ents[q]["claims"], site, muni, muni_note, ancestors, held, points)
            seat = L.seat_fill(q, ents[q]["claims"], site, muni, muni_note, ancestors, held, points)
            if seat:
                odd = [p.prop for p in ps if p.status in (L.ABWEICHEND, L.WEIT)]
                if seat.status == L.NEU and odd:  # Hauptaussage widerspricht dem Register
                    seat.status = L.PRUEFEN
                    seat.note = "; ".join(x for x in (seat.note, f"Wikidata weicht ab: {', '.join(odd)}") if x)
                if seat.status in (L.NEU, L.PRUEFEN):  # Ort an den Sitz statt in die Hauptaussagen
                    for p in ps:
                        if p.status in (L.NEU, L.PRUEFEN):
                            p.status, p.note = L.AM_SITZ, "als Qualifikator an P159"
                ps.append(seat)
            proposals += ps
            info[q] = f"{site.isil} „{_flat(site.name)}“ ↔ {q} „{_flat(label)}“"
            for p in ps:
                row.update({f"{p.prop}_status": p.status, f"{p.prop}_register": p.register,
                            f"{p.prop}_wikidata": p.wikidata, f"{p.prop}_hinweis": p.note})
                if p.prop == "P625":
                    row["P625_abstand_km"] = "" if p.km is None else f"{p.km:.3f}"
                    if site.isil.upper() in ddb_pt and p.wikidata:
                        pts = [tuple(map(float, x.split(","))) for x in p.wikidata.split("; ")]
                        d = ddb_pt[site.isil.upper()]
                        row["P625_ddb_zu_wikidata_km"] = f"{min(L.distance_km(d, x) for x in pts):.3f}"
                        if site.lat is not None:
                            row["P625_ddb_zu_register_km"] = f"{L.distance_km(d, (site.lat, site.lon)):.3f}"
        elif q in multi:
            ps = L.seat_new(q, ents[q]["claims"], multi_munis[q], points)
            proposals += ps
            info[q] = f"{', '.join(x.isil for x in multi[q])} ↔ {q} „{_flat(label)}“"
            row.update({"P159_status": ", ".join(sorted({p.status for p in ps})),
                        "P159_register": " | ".join(f"{p.isil}: {p.register}" for p in ps if p.register),
                        "P159_wikidata": ps[0].wikidata if ps else "",
                        "P159_hinweis": " | ".join(f"{p.isil}: {p.note}" for p in ps if p.note)})
        rows.append(row)

    # 8. Ausgabe
    tag = f"ort_{country}"
    files = []
    hint = {r["qid"]: "" if r["status"] == L.MEHRERE_ISIL else r["hinweis"] for r in rows}  # ISIL schon in info
    for prop in (*L.PROPS, "P159"):
        new = [[L.qs_line(p, date)] for p in proposals if p.prop == prop and p.status == L.NEU]
        held = [[f"## {info[p.qid]} – " + "; ".join(x for x in (hint[p.qid], p.note) if x),
                 "#" + L.qs_line(p, date)] for p in proposals if p.prop == prop and p.status == L.PRUEFEN]
        files += export.write_qs_groups(new, prop, tag, "neu", date)
        files += export.write_qs_groups(held, prop, tag, "pruefen", date)
    # Eigene, schon eingespielte Ortsaussagen an nicht physischen Items wieder löschen
    gone = sorted((q for q, d in decided.items() if d[0] == L.NICHT_PHYSISCH), key=lambda x: int(x[1:]))
    full: dict = {}
    for i in range(0, len(gone), 50):
        d = client.get_json(config.WIKIDATA_API, params={"action": "wbgetentities", "ids": "|".join(gone[i:i + 50]),
                                                         "props": "claims", "format": "json"})
        full.update((d or {}).get("entities", {}))
    removals: dict[str, list] = {}
    for q in gone:
        for prop, value, isil in L.own_statements(full.get(q, {})):
            removals.setdefault(prop, []).append(
                [f"## {q} „{_flat(ents[q]['labels'].get('de', ''))}“ – {decided[q][2]}; Fundstelle ISIL {isil}",
                 f"-{q}|{prop}|{value}"])
    for prop, lines in removals.items():
        files += export.write_qs_groups(lines, prop, tag, "loeschen", date)
    report = export.out_path(date, tag, ".csv")
    export.write_location_report(rows, report)
    summary = {
        "date": date, "country": country, "register": len(sites), "items": len(isils_of),
        "item_status": dict(Counter(d[0] for d in decided.values())),
        "props": {prop: dict(Counter(p.status for p in proposals if p.prop == prop)) for prop in (*L.PROPS, "P159")},
        "p131_via": dict(Counter(m[1] if m[0] else "ungeklärt" for m in munis.values())),
        "removals": {p: len(v) for p, v in removals.items()},
        "files": [f.name for f in files], "report": report.name,
    }
    export.write_location_summary(summary, export.out_path(date, tag, ".md"))
    return summary


# --- Kontakt: P1329, P968 aus dem ISIL-Verzeichnis (nur DE) ------------------------------
def contacts_compare(client: CachedClient, country: str = "Q183") -> dict:
    """Prüft und ergänzt Telefon und E-Mail für Items mit deutscher ISIL (siehe glamsync/contacts.py).
    Schreibt nur Dateien."""
    from collections import defaultdict

    from . import contacts as K
    from . import locations as L
    from .orgs import names_match
    from .sources import registry as reg_src

    if country != "Q183":
        raise SystemExit("kontakte: zunächst nur Q183 (deutsches ISIL-Verzeichnis).")
    wd = Wikidata(client, patient=True)
    date = export.today()

    # 1. Register: Kontakt je ISIL; welche ISIL denselben Wert haben
    contacts = {r.value.upper(): K.contact_from_record(r) for r in reg_src.fetch_isil(client, "DE")}
    register_holders: dict[tuple[str, str], set[str]] = defaultdict(set)
    for c in contacts.values():
        for prop in K.PROPS:
            v = K.register_value(prop, c)[0]
            if v:
                register_holders[(prop, K.KEYS[prop](v))].add(c.isil)
    log.info("ISIL DE: %d Einträge, Telefon %d, E-Mail %d, Öffnungszeiten %d", len(contacts),
             sum(bool(c.phone_local) for c in contacts.values()), sum(bool(c.email) for c in contacts.values()),
             sum(bool(c.opening_hours) for c in contacts.values()))

    # 2. Items mit deutscher ISIL, Aussagen live über die API
    holders, isils_of = _isil_items(wd)
    log.info("Wikidata: %d Items mit deutscher ISIL – lade Aussagen über die API", len(isils_of))
    ents = wd.entity_claims(isils_of, (*K.PROPS, "P31", "P576"))
    virtual = _virtual_classes(wd, ents)

    # 3. Klassifikation
    proposals: list = []
    rows: list[dict] = []
    info: dict[str, str] = {}
    item_status: Counter = Counter()
    for q in sorted(isils_of, key=lambda x: int(x[1:])):
        if q not in ents:
            continue
        claims, labels = ents[q]["claims"], ents[q]["labels"]
        label = labels.get("de") or labels.get("mul") or labels.get("en") or next(iter(labels.values()), "")
        isils = isils_of[q]
        known = [contacts[i] for i in isils if i in contacts and len(holders[i]) == 1]
        own = {c.isil.upper() for c in known}
        known = [c for c in known if c.parent.upper() not in own] or known
        row = {"qid": q, "label": label, "isil": ", ".join(isils),
               "register_name": " | ".join(c.name for c in known), "hinweis": "",
               "oeffnungszeiten_register": " | ".join(c.opening_hours for c in known if c.opening_hours)}
        phys_status, phys_note = L.physical_check(claims, virtual)
        if [i for i in isils if len(holders[i]) > 1] and not known:
            status = K.ISIL_MEHRDEUTIG
            row["hinweis"] = "auch an " + ", ".join(sorted({x for i in isils for x in holders[i]} - {q}))
        elif not known:
            status = K.NICHT_IM_REGISTER
        elif phys_status:
            status, row["hinweis"] = K.NICHT_PHYSISCH, phys_note
        elif [s for s in claims.get("P576", []) if s.get("rank") != "deprecated"]:
            status = K.AUFGELOEST
        else:
            status = K.BEARBEITET
            same, ratio = names_match([n for c in known for n in (c.name, *c.alt_names)], list(labels.values()))
            held = [] if same or ratio >= K.NAME_MIN else [f"Name passt kaum (Ähnlichkeit {ratio:.2f})"]
            if phys_note:
                held.append(phys_note)
            row["hinweis"] = "; ".join(held)
            for prop in K.PROPS:
                p = K.classify(q, claims, known, prop, "; ".join(held))
                proposals.append(p)
            info[q] = f"{', '.join(c.isil for c in known)} „{_flat(' | '.join(c.name for c in known))}“ ↔ {q} „{_flat(label)}“"
        item_status[status] += 1
        row["status"] = status
        rows.append(row)

    # 4. Neue Werte an anderen Items: ISIL-Items (alle Schreibweisen) und ganz Wikidata (genaue Form)
    owners: dict[tuple[str, str], set[str]] = defaultdict(set)
    for q, e in ents.items():
        for prop in K.PROPS:
            for v in K._values(e["claims"], prop):
                owners[(prop, K.KEYS[prop](v))].add(q)
    new_values = sorted({(p.prop, p.value) for p in proposals if p.status in (K.NEU, K.PRUEFEN)})
    for prop in K.PROPS:
        vals = [v for pr, v in new_values if pr == prop]
        for i in range(0, len(vals), 200):
            values = " ".join(export._qs_string(v) for v in vals[i:i + 200])
            for r in wd.query(f"SELECT ?item ?v WHERE {{ VALUES ?v {{ {values} }} ?item wdt:{prop} ?v . }}"):
                owners[(prop, K.KEYS[prop](r["v"]))].add(r["item"].rsplit("/", 1)[-1])
    shared = K.resolve_shared(proposals, owners, register_holders, isils_of)

    by_item = {(p.qid, p.prop): p for p in proposals}
    for row in rows:
        for prop in K.PROPS:
            p = by_item.get((row["qid"], prop))
            if p:
                row.update({f"{prop}_status": p.status, f"{prop}_register": p.register,
                            f"{prop}_vorschlag": p.value, f"{prop}_wikidata": p.wikidata, f"{prop}_hinweis": p.note})

    # 5. Ausgabe
    tag = f"kontakte_{country}"
    files = []
    for prop in K.PROPS:
        new = [[K.qs_line(p, date)] for p in proposals if p.prop == prop and p.status == K.NEU]
        held = [[f"## {info[p.qid]} – {p.note}", "#" + K.qs_line(p, date)]
                for p in proposals if p.prop == prop and p.status == K.PRUEFEN]
        files += export.write_qs_groups(new, prop, tag, "neu", date)
        files += export.write_qs_groups(held, prop, tag, "pruefen", date)
    report = export.out_path(date, tag, ".csv")
    export.write_contact_report(rows, report)
    summary = {
        "date": date, "country": country, "register": len(contacts), "items": len(isils_of),
        "register_counts": {"P1329": sum(bool(c.phone_local) for c in contacts.values()),
                            "P968": sum(bool(c.email) for c in contacts.values()),
                            "oeffnungszeiten": sum(bool(c.opening_hours) for c in contacts.values())},
        "item_status": {s: item_status[s] for s in K.ITEM_STATUSES if item_status[s]},
        "props": {prop: dict(Counter(p.status for p in proposals if p.prop == prop)) for prop in K.PROPS},
        "shared": shared, "hours_items": sum(bool(r["oeffnungszeiten_register"]) for r in rows
                                             if r["status"] == K.BEARBEITET),
        "files": [f.name for f in files], "report": report.name,
    }
    export.write_contact_summary(summary, export.out_path(date, tag, ".md"))
    return summary


DUPLICATE_PREFIX = {"Q183": "DE-", "Q40": "AT-", "Q39": "CH-"}


def duplicates_compare(client: CachedClient, country: str = "Q183") -> dict:
    """Dubletten-Verdacht je Item-Paar aus dem neuesten compare-Bericht und aus Werten (ISIL, DDB-ID,
    GND), die live an mehreren Items stehen – eingeschätzt (siehe glamsync/duplicates.py). Schreibt nur
    Dateien: Bericht und auskommentierte MERGE-Prüfdatei."""
    from . import duplicates as D

    wd = Wikidata(client, patient=True)
    date = export.today()
    prefix = DUPLICATE_PREFIX[country]

    # 1. Hinweise aus dem compare-Bericht
    reports = export.find(f"????-??-??_report_{country}.csv")
    rows = []
    if reports:
        with reports[-1].open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh, delimiter=";"))
        log.info("compare-Bericht: %s (%d Zeilen)", reports[-1].name, len(rows))
    else:
        log.warning("kein compare-Bericht für %s – nur Werte-Hinweise", country)
    hints: dict = {k: list(v) for k, v in D.report_hints(rows).items()}

    # 2. Werte an mehreren Items (live): ISIL des Landes, DDB-ID, GND der Items im Bestand
    statements: dict[str, list[tuple[str, str]]] = {
        "P791": [(r["qid"], r["value"]) for r in wd.all_statements("P791", prefix=prefix)]}
    if country == "Q183":
        statements["P13081"] = [(r["qid"], r["value"]) for r in wd.all_statements("P13081")]
    pool = {q for q, _ in statements["P791"]} | {r["qid"] for r in rows if r.get("qid")}
    gnd = {v for e in wd.entity_claims(pool, ["P227"]).values() for v in
           (s["value"] for s in e["claims"]["P227"] if s["rank"] != "deprecated") if isinstance(v, str)}
    statements["P227"] = [(q, v) for v, qs in wd.lookup("P227", gnd).items() for q in qs]
    for k, v in D.value_hints(statements).items():
        hints.setdefault(k, []).extend(v)
    log.info("Paare mit Hinweisen: %d", len(hints))

    # 3. Items laden (Aussagen, Namen, Sitelinks); Weiterleitungen = schon zusammengeführt
    qids = sorted({q for p in hints for q in p}, key=lambda x: int(x[1:]))
    ents: dict[str, dict] = {}
    redirected: set[str] = set()
    for i in range(0, len(qids), 50):
        d = client.get_json(config.WIKIDATA_API, params={
            "action": "wbgetentities", "ids": "|".join(qids[i:i + 50]),
            "props": "claims|labels|aliases|sitelinks", "format": "json"}) or {}
        for k, e in d.get("entities", {}).items():
            if "missing" in e:
                continue
            if "redirects" in e:
                redirected.add(e["redirects"]["from"])
            else:
                ents[k] = e
    classes = {v for e in ents.values() for v in D.values(e, "P31") if isinstance(v, str)}
    buildings = set().union(*(wd.subclasses_of(classes, r) for r in D.BUILDING_ROOTS))
    orgs = wd.subclasses_of(classes, D.ORG_ROOT)

    # 4. Einschätzen
    out_rows, merges = [], []
    skipped = Counter()
    for (qa, qb), hs in hints.items():
        if qa in redirected or qb in redirected:
            skipped["weiterleitung"] += 1
            continue
        if qa not in ents or qb not in ents:
            skipped["fehlt"] += 1
            continue
        a, b = ents[qa], ents[qb]
        res = D.assess(qa, a, qb, b, buildings, orgs)
        hs = list(dict.fromkeys(hs))
        kinds = sorted({h.split(":")[0] for h in hs})
        out_rows.append({
            "qid_a": qa, "label_a": D.label(a), "qid_b": qb, "label_b": D.label(b),
            "einschaetzung": res.status, "hinweisarten": "+".join(kinds), "hinweise": " | ".join(hs),
            "name_gleich": "ja" if res.same_name else "", "aehnlichkeit": f"{res.similarity:.2f}",
            "abstand_km": "" if res.km is None else f"{res.km:.3f}",
            "p31_a": ", ".join(map(str, D.values(a, "P31"))), "p31_b": ", ".join(map(str, D.values(b, "P31"))),
            "p131_a": ", ".join(map(str, D.values(a, "P131"))), "p131_b": ", ".join(map(str, D.values(b, "P131"))),
            "artikel_a": len(D.wikis(a)), "artikel_b": len(D.wikis(b)),
            "gemeinsame_wikis": ", ".join(res.common_wikis), "beziehung": res.relation, "hinweis": res.note,
        })
        if res.status == D.DUBLETTE:
            merges.append((len(kinds), res.similarity, D.merge_lines(qa, a, qb, b, hs, res)))
    order = {s: i for i, s in enumerate(D.STATUSES)}
    out_rows.sort(key=lambda r: (order[r["einschaetzung"]], -len(r["hinweisarten"].split("+")), int(r["qid_a"][1:])))
    merges.sort(key=lambda m: (-m[0], -m[1]))

    files = export.write_qs_groups([m[2] for m in merges], "MERGE", country, "pruefen", date)
    report = export.out_path(date, f"dubletten_{country}", ".csv")
    with report.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out_rows[0]) if out_rows else ["qid_a"], delimiter=";")
        w.writeheader()
        w.writerows(out_rows)
    summary = {
        "date": date, "country": country, "report_source": reports[-1].name if reports else "",
        "pairs": len(hints), "status": dict(Counter(r["einschaetzung"] for r in out_rows)),
        "kinds": dict(Counter(r["hinweisarten"] for r in out_rows)), "skipped": dict(skipped),
        "files": [f.name for f in files], "report": report.name,
    }
    L = [f"# Dubletten-Verdacht: {country} ({date})", "",
         f"Hinweise aus `{summary['report_source'] or '–'}` (compare) und aus Werten an mehreren Items "
         f"(P791 {prefix}…, P227{', P13081' if country == 'Q183' else ''}, live). Paare: {len(hints)}"
         + (f", übersprungen: {', '.join(f'{k} {v}' for k, v in skipped.items())}" if skipped else "") + ".", "",
         "| Einschätzung | Paare |", "|---|---:|"]
    L += [f"| {s} | {summary['status'].get(s, 0)} |" for s in D.STATUSES]
    L += ["", "| Hinweisarten | Paare |", "|---|---:|"]
    L += [f"| {k} | {v} |" for k, v in sorted(summary["kinds"].items(), key=lambda x: -x[1])]
    L += ["", "Nur `dublette` steht in der MERGE-Prüfdatei (auskommentiert). Vor dem Einspielen jedes Paar "
          "prüfen; verwandte Items nicht zusammenführen, sondern verknüpfen (P749/P355, P361, P1365/P1366) "
          "und P1889 setzen.", "", "## Dateien", ""] + [f"- `{f}`" for f in summary["files"]] + [f"- `{report.name}` (Bericht)"]
    export.out_path(date, f"dubletten_{country}", ".md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return summary
