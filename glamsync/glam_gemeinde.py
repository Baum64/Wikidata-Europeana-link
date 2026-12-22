"""GLAM-Einrichtungen einer Gemeinde: ISIL-Verzeichnis ↔ Wikidata (`denkmale --teile glam`).

Prüfungen (Konzept docs/konzept_wolfenbuettel.md, 1.3):
  fehlt         ISIL nicht in Wikidata und kein Item mit passendem Namen → auskommentierter CREATE-Block
  name          ISIL nicht in Wikidata, Item der Gemeinde mit (fast) gleichem Namen → P791 (+ Lde, wenn das Item
                kein de-/mul-Label hat) zur Prüfung
  zweite_isil   Museums-ISIL (DE-MUS-…), Namenstreffer auf ein Item, das bisher nur eine Bibliotheks-/Archiv-ISIL
                hat → zweite P791 ohne Prüfung (Nutzer 20.12.2026, Fall Herzog August Bibliothek)
  teil          Teileinrichtung (029R) einer verknüpften Haupteinrichtung → nur Bericht
  p131_fehlt    Einrichtung mit P276/P159 = Gemeinde, aber ohne P131 → P131 Gemeinde
  p131_fremd    P131 = Gemeinde/Ortsteil, ISIL-Standort liegt in einer anderen Gemeinde → Prüfdatei (Löschzeile)
  gebaeude      Einrichtung liegt in der Fläche eines Baudenkmals mit Item, ohne P276 dorthin → P276 zur Prüfung
"""

from __future__ import annotations

import csv
import logging
import re
from difflib import SequenceMatcher
from pathlib import Path

from . import export, geo
from .denkmale import norm
from .locations import norm_address
from .sources.wikidata import SOURCE_ITEMS

log = logging.getLogger(__name__)

GLAM_ROOTS = {"Q33506": "Museum", "Q7075": "Bibliothek", "Q166118": "Archiv"}
ISIL_ITEM = SOURCE_ITEMS["isil"]


def _s(v: str) -> str:
    return '"' + v.replace('"', '\\"') + '"'


def ref(date: str) -> str:
    return f"|S248|{ISIL_ITEM}|S813|+{date}T00:00:00Z/11"


def guess_type(rec) -> tuple[str, str]:
    """(P31, Wort für die Beschreibung) aus ISIL und Name."""
    n = rec.name.lower()
    if rec.value.upper().startswith("DE-MUS-") or "museum" in n:
        return "Q33506", "Museum"
    if "bücherei" in n or "stadtbibliothek" in n:
        return "Q28564", "öffentliche Bibliothek"
    if "bibliothek" in n:
        return "Q7075", "Bibliothek"
    if "archiv" in n:
        return "Q166118", "Archiv"
    return "", ""


def is_museum_isil(v: str) -> bool:
    return v.upper().startswith("DE-MUS-")


def same_name(a: str, labels: list[str]) -> bool:
    a = norm(a)
    return any(a and b and (a == norm(b) or SequenceMatcher(None, a, norm(b)).ratio() >= 0.85) for b in labels)


def create_block(rec, place_q: str, gemeinde: str, date: str) -> list[str]:
    p31, word = guess_type(rec)
    lines = ["CREATE"]
    if export.qs_safe(rec.name):
        lines.append(f"LAST|Lde|{_s(rec.name)}")
    if word:
        lines.append(f"LAST|Dde|{_s(f'{word} in {gemeinde}, Deutschland')}")
        lines.append(f"LAST|P31|{p31}")
    lines += ["LAST|P17|Q183", f"LAST|P131|{place_q}{ref(date)}", f"LAST|P791|{_s(rec.value)}{ref(date)}"]
    if rec.lat is not None and rec.lon is not None:
        lines.append(f"LAST|P625|@{rec.lat:.5f}/{rec.lon:.5f}{ref(date)}")
    if rec.street and export.qs_safe(rec.street):
        lines.append(f"LAST|P6375|de:{_s(norm_address(rec.street) + ', ' + gemeinde)}{ref(date)}")
    if len(rec.websites) == 1 and export.qs_safe(rec.websites[0]):
        lines.append(f"LAST|P856|{_s(rec.websites[0])}{ref(date)}")
    head = f"## {rec.value} {rec.name}, {rec.street} – kein Item" + ("" if word else " – Typ unklar, P31 fehlt")
    return [head] + ["#" + x for x in lines]


def check(records, items: dict, isil_of: dict[str, list[str]], site_city: dict[str, str], gemeinde_qid: str,
          gemeinde: str, ortsteile: dict[str, str], buildings: list[tuple], date: str) -> tuple[list[dict], dict]:
    """records: ISIL-Datensätze der Gemeinde; items: GLAM-Items {qid: denkmale.Item}; isil_of: ISIL → QIDs;
    site_city: QID → Ort des ISIL-Standorts (für Items mit P791); buildings: [(Monument, QID)] mit Item.
    → (Berichtszeilen, {Dateischlüssel: Befehlsgruppen})"""
    rows: list[dict] = []
    out: dict[str, list[list[str]]] = {"P791_neu": [], "P791_pruefen": [], "CREATE_glam": [], "P131_neu": [],
                                       "P131_pruefen": [],
                                       "P276_pruefen": []}
    places = {norm(gemeinde)} | set(ortsteile)
    linked = {q for qs in isil_of.values() for q in qs}
    for rec in records:
        if rec.value.upper().startswith("ZDB-"):
            continue
        if rec.value in isil_of:
            rows.append({"isil": rec.value, "name": rec.name, "status": "verknuepft", "qid": ", ".join(isil_of[rec.value])})
            continue
        if rec.parent and rec.parent in isil_of:
            rows.append({"isil": rec.value, "name": rec.name, "status": "teil", "qid": ", ".join(isil_of[rec.parent]),
                         "hinweis": f"Teil von {rec.parent}"})
            continue
        hits = [q for q, it in items.items() if same_name(rec.name, list(it.labels.values()) + [it.label])]
        if len(hits) == 1:
            q, it = hits[0], items[hits[0]]
            lines = [f"{q}|P791|{_s(rec.value)}{ref(date)}"]
            if not it.labels.get("de") and not it.labels.get("mul") and export.qs_safe(rec.name):
                lines.append(f"{q}|Lde|{_s(rec.name)}")
            have = it.claims.get("P791", [])
            if have and is_museum_isil(rec.value) and not any(is_museum_isil(x) for x in have):
                out["P791_neu"].append(lines)
                rows.append({"isil": rec.value, "name": rec.name, "status": "zweite_isil", "qid": q,
                             "hinweis": "neben " + ", ".join(have)})
                continue
            extra = f", hat schon P791 {', '.join(have)}" if q in linked or have else ""
            out["P791_pruefen"].append([f"## {rec.value} {rec.name} ↔ {q} {it.label}{extra}"] + ["#" + x for x in lines])
            rows.append({"isil": rec.value, "name": rec.name, "status": "name", "qid": q})
            continue
        place_q = ortsteile.get(norm(rec.site_city or rec.city), gemeinde_qid)
        out["CREATE_glam"].append(create_block(rec, place_q, gemeinde, date))
        rows.append({"isil": rec.value, "name": rec.name, "status": "fehlt",
                     "hinweis": "mehrere Namenstreffer: " + ", ".join(hits) if hits else ""})
    allowed = {gemeinde_qid} | set(ortsteile.values())
    for q, it in sorted(items.items()):
        p131 = it.claims.get("P131", [])
        if not p131:
            out["P131_neu"].append([f"{q}|P131|{gemeinde_qid}"])
            rows.append({"qid": q, "name": it.label, "status": "p131_fehlt"})
        elif set(p131) & allowed and q in site_city and norm(site_city[q]) not in places:
            out["P131_pruefen"].append([f"## {q} {it.label}: ISIL-Standort {site_city[q]}, P131 {', '.join(p131)}"]
                                       + [f"#-{q}|P131|{x}" for x in p131 if x in allowed])
            rows.append({"qid": q, "name": it.label, "status": "p131_fremd", "hinweis": f"ISIL-Standort {site_city[q]}"})
        if it.point:
            for mon, bq in buildings:
                if bq != q and geo.in_surface(it.point, mon.surface) and bq not in it.claims.get("P276", []):
                    out["P276_pruefen"].append([f"## {q} {it.label} liegt in Denkmal {mon.adabweb_id} {mon.name} ({bq})",
                                                f"#{q}|P276|{bq}"])
                    rows.append({"qid": q, "name": it.label, "status": "gebaeude", "hinweis": f"{bq} ({mon.adabweb_id})"})
                    break
    return rows, out


def fetch_records(client, gemeinde: str) -> list:
    from .sources.registry import ISIL_API, _isil_record

    recs, page = [], 1
    while True:
        d = client.get_json(ISIL_API, params={"q": f"ort={gemeinde}", "size": 100, "page": page})
        members = d.get("member") or []
        recs += [r for r in (_isil_record(m) for m in members) if r]
        if not members or page >= ((d.get("view") or {}).get("numberOfPages") or 1):
            break
        page += 1
    return recs


def fetch_by_isil(client, isils: list[str]) -> dict[str, object]:
    from .sources.registry import ISIL_API, _isil_record

    out = {}
    for v in sorted(set(isils)):
        d = client.get_json(ISIL_API, params={"q": f"isil={v}", "size": 10})
        for m in d.get("member") or []:
            r = _isil_record(m)
            if r and r.value == v:
                out[v] = r
    return out


def load_glam_items(wd, gemeinde_qid: str, ortsteile: dict[str, str]) -> dict:
    from .denkmale import ITEM_PROPS, Item, _coords
    from .sources.wikidata import _strip

    places = " ".join(f"wd:{q}" for q in {gemeinde_qid, *ortsteile.values()})
    roots = " ".join(f"wd:{q}" for q in GLAM_ROOTS)
    rows = wd.query(f"""SELECT DISTINCT ?item WHERE {{ VALUES ?place {{ {places} }} VALUES ?root {{ {roots} }}
  {{ ?item wdt:P131 ?place }} UNION {{ ?item wdt:P276 ?place }} UNION {{ ?item wdt:P159 ?place }}
  ?item wdt:P31/wdt:P279* ?root . }}""")
    qids = {_strip(r["item"]) for r in rows}
    ent = wd.entities(qids, (*ITEM_PROPS, "P791", "P159"), languages="de|mul|en")
    pts = _coords(wd, qids)
    return {q: Item(q, e["labels"], e["claims"], pts.get(q), org=True) for q, e in ent.items()}


def write_report(rows: list[dict], path: Path) -> None:
    cols = ["status", "isil", "qid", "name", "hinweis"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def run(client, wd, gemeinde_qid: str, gemeinde: str, ortsteile: dict[str, str], buildings: list[tuple],
        date: str) -> tuple[list[Path], dict]:
    records = fetch_records(client, gemeinde)
    items = load_glam_items(wd, gemeinde_qid, ortsteile)
    isil_of = wd.lookup("P791", [r.value for r in records]) if records else {}
    own = {v: q for q, it in items.items() for v in it.claims.get("P791", [])}
    by_isil = fetch_by_isil(client, list(own))
    site_city = {own[v]: (r.site_city or r.city) for v, r in by_isil.items() if (r.site_city or r.city)}
    rows, groups = check(records, items, isil_of, site_city, gemeinde_qid, gemeinde, ortsteile, buildings, date)
    files: list[Path] = []
    tag = gemeinde_qid
    files += export.write_qs_groups(groups["P791_neu"], "P791", tag, "glam_neu", date)
    files += export.write_qs_groups(groups["P791_pruefen"], "P791", tag, "glam_pruefen", date)
    files += export.write_qs_groups(groups["CREATE_glam"], "CREATE", tag, "glam", date)
    files += export.write_qs_groups(groups["P131_neu"], "P131", tag, "glam_neu", date)
    files += export.write_qs_groups(groups["P131_pruefen"], "P131", tag, "glam_pruefen", date)
    files += export.write_qs_groups(groups["P276_pruefen"], "P276", tag, "glam_pruefen", date)
    report = export.out_path(date, f"glam_bericht_{tag}", ".csv")
    write_report(rows, report)
    files.append(report)
    from collections import Counter

    return files, {"isil": len(records), "glam_items": len(items), "status": Counter(r["status"] for r in rows)}
