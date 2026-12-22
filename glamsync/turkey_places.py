"""Deutsche Beschreibungen und mul-Labels für Kreise (ilçe) und Dörfer (köy) in der Türkei
(`tuerkei --teile kreise,doerfer,mahalle [--orte-teile dde,lmul]`).

Pool: Items mit P31 = Bezirk in der Türkei (Q1147395) bzw. Köy (Q1529096), direkt. Die Logik oben ist ohne
Netzzugriff (testbar); `run` liest live und schreibt nur Dateien.

  Kreis  „Landkreis in der Provinz X, Türkei“, ist das Item zugleich Stadt (Kleinstadt, Stadt …):
         „Stadt und Landkreis in der Provinz X, Türkei“ (wie die deutschsprachige Wikipedia: „… ist eine
         Stadt und ein Landkreis der türkischen Provinz X“). Provinz über P131, auch über die
         Großstadtgemeinde (Istanbul, Ankara …).
  Dorf   „Dorf im Landkreis Y, Provinz X, Türkei“; Kreis ist der nächste Bezirk über P131 (Name ohne
         „ilçesi“ und Klammerzusatz: „Merkez İlçesi (Çorum)“ → „Merkez“). Ohne Kreis, mit genau einer
         Provinz: „Dorf in der Provinz X, Türkei“.
  Mahalle wie Dorf: „Mahalle im Landkreis Y, Provinz X, Türkei“ (Q17051044; „Stadtteil“ passte nicht, viele
         Mahalle sind ehemalige Dörfer).

Status:
  neu              keine deutsche Beschreibung
  schaerfen        nur die Art, höchstens mit „in der Türkei“ („Ein Dorf in der Türkei“, „Siedlung in der Türkei“)
  vereinheitlichen nur Kreise: die Provinz steht schon da, aber ohne Land oder in anderer Form
                   („Distrikt von Kayseri“) – eigene Datei, Übernahme ist eine Stilfrage
  provinz          nur Dörfer: kein Kreis bekannt, genau eine Provinz
  pruefen          mehrere Kreise oder Provinzen, aufgelöst (P576), zugleich Kreis und Dorf, Label +
                   Beschreibung doppelt (meist gleichnamige Dörfer im selben Kreis – mögliche Dubletten)
  kein_ort         keine Provinz über P131
Alle anderen deutschen Beschreibungen („Ort in Araban, Provinz Gaziantep, Türkei“) bleiben unverändert.

  Lmul   wie bei den Museen (turkey.label_proposals): das türkische Label, wenn das Item weder ein mul-Label
         noch schon ein de- und ein fr-Label hat. Prüfdatei: Klammer im Namen („Ardahan (ilçe)“), Name mit
         „ilçesi“ („Doğanyol ilçesi“ – oft ein zweites Item neben dem der Stadt), Komma („Tarlacık, Afşin“),
         mehrteiliger Name in
         Großbuchstaben.
"""

from __future__ import annotations

import logging
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import descriptions as D
from . import export
from . import turkey as T

log = logging.getLogger(__name__)

DISTRICT = "Q1147395"  # Bezirk in der Türkei (ilçe)
VILLAGE = "Q1529096"  # Köy
MAHALLE = "Q17051044"
KINDS = {"kreise": (DISTRICT, "Q43-kreise"), "doerfer": (VILLAGE, "Q43-doerfer"), "mahalle": (MAHALLE, "Q43-mahalle")}
DDE_KINDS = ("kreise", "doerfer", "mahalle")
WORD = {"doerfer": "Dorf", "mahalle": "Mahalle"}
# Klassen, mit denen ein Kreis-Item zugleich die gleichnamige Stadt ist
TOWN = {"Q3957", "Q515", "Q1549591", "Q174844", "Q1637706", "Q2264924", "Q902814", "Q200250"}
ITEM_PROPS = ("P31", "P131", "P576")

_GENERIC = re.compile(r"^(?:eine?\s+)?(?:türkische[srn]?\s+)?"
                      r"(?:dorf|ort|ortschaft|siedlung|landkreis|kreis|bezirk|stadtbezirk|distrikt|gemeinde|"
                      r"verwaltungseinheit|köy|ilçe|mahalle|stadtteil|ortsteil|viertel)"
                      r"(?:\s+(?:in|der)\s+(?:der\s+)?türkei)?\.?$", re.IGNORECASE)
_KREIS_PROVINCE = re.compile(r"^(?:Distrikt|Bezirk|Landkreis|Kreis|Stadtbezirk)\s+(?:von|in|der)\s+"
                             r"(?:der\s+)?(?:türkischen\s+)?(?:Provinz\s+)?(?P<p>[^,]+?)(?:,\s*Türkei)?$")


def label_proposals(items: dict[str, dict]) -> list:
    """Lmul-Vorschläge (labels.LabelProposal); Namen mit „ilçesi“ kommen in die Prüfdatei."""
    out = T.label_proposals({q: {"labels": t["labels"]} for q, t in items.items()}, {"tr"})
    for p in out:
        if p.mul and re.search(r"\s[iİI]lçesi$", p.mul):
            p.held, p.held_reason, p.mul = p.mul, "Name mit „ilçesi“ – Kreis neben gleichnamiger Stadt?", ""
        elif p.mul and "," in p.mul:
            p.held, p.held_reason, p.mul = p.mul, "Komma im Namen – Ort als Zusatz, von Hand", ""
    return out


def is_generic(desc: str) -> bool:
    return bool(_GENERIC.match(desc.strip()))


def district_name(q: str, places: dict[str, dict]) -> str:
    """Kreisname ohne „ilçesi“ und Klammerzusatz („Doğanyol ilçesi“ → „Doğanyol“)."""
    return re.sub(r"\s+[iİI]lçesi$", "", T.place_name(q, places)).strip()


def districts(q: str, places: dict[str, dict], seen: frozenset = frozenset()) -> set[str]:
    """Nächste(r) Kreis(e) über P131 ab q (q selbst eingeschlossen); leer, wenn zuerst die Provinz kommt."""
    p = places.get(q)
    if p is None or q in seen or len(seen) > T.PLACE_DEPTH:
        return set()
    cls = T._classes(p)
    if T.PROVINCE in cls:
        return set()
    if DISTRICT in cls:
        return {q}
    return {x for par in p["claims"].get("P131", []) for x in districts(par, places, seen | {q})}


def _label(t: dict) -> str:
    lb = t["labels"]
    return lb.get("de") or lb.get("mul") or lb.get("tr") or ""


def proposals(items: dict[str, dict], kind_of: dict[str, str], places: dict[str, dict]) -> list[D.DescProposal]:
    """Vorschläge für Kreise und Dörfer (kind_of: QID → kreise | doerfer)."""
    out: list[D.DescProposal] = []
    by_name: dict[tuple[str, str], set[str]] = defaultdict(set)  # (Kreisname, Provinz) → Kreise
    for x, pl in places.items():
        if DISTRICT in T._classes(pl):
            for prov in T.provinces(x, places):
                by_name[(T.norm(district_name(x, places)), prov)].add(x)
    for q in sorted(items, key=lambda x: int(x[1:])):
        t, kind = items[q], kind_of[q]
        now = t["descriptions"].get("de", "")
        cls = set(t["claims"].get("P31", []))
        parents = t["claims"].get("P131", [])
        provs = {x for v in parents for x in T.provinces(v, places)}
        p = D.DescProposal(q, _label(t), now, place_prop="P131")
        if kind == "kreise":
            if len(provs) == 1:
                prov = next(iter(provs))
                name = T.province_name(prov, places)
                p.new = f"{'Stadt und Landkreis' if cls & TOWN else 'Landkreis'} in der Provinz {name}, Türkei"
                p.place_qid, p.place = prov, name
                m = _KREIS_PROVINCE.match(now)
                if not now:
                    p.kind = "neu"
                elif is_generic(now):
                    p.kind = "schaerfen"
                elif m and T.norm(m.group("p")) in {T.norm(name), T.norm(T.place_name(prov, places))}:
                    p.kind = "vereinheitlichen"
                else:
                    continue
            if VILLAGE in cls:
                p.notes.append("zugleich Dorf (Köy)")
        else:
            dists = {x for v in parents for x in districts(v, places)}
            via_town = ""
            if not dists and len(provs) == 1:  # P131 = Stadt des Kreissitzes: Kreis gleichen Namens
                prov = next(iter(provs))
                towns = {x for v in parents for x in T.settlements(v, places)}
                found = {d for x in towns for d in by_name.get((T.norm(T.place_name(x, places)), prov), ())}
                if len(towns) == 1 and len(found) == 1:
                    dists, via_town = found, T.place_name(next(iter(towns)), places)
            provs |= {x for d in dists for x in T.provinces(d, places)}
            if now and not is_generic(now):
                continue
            if len(dists) == 1 and len(provs) == 1:
                d, prov = next(iter(dists)), next(iter(provs))
                p.new = (f"{WORD[kind]} im Landkreis {district_name(d, places)}, "
                         f"Provinz {T.province_name(prov, places)}, "
                         "Türkei")
                p.place_qid, p.place, p.kind = d, district_name(d, places), "schaerfen" if now else "neu"
                if via_town:
                    p.place_prop = f"P131 (Stadt {via_town} → Kreis)"
            elif not dists and len(provs) == 1:
                prov = next(iter(provs))
                p.new = f"{WORD[kind]} in der Provinz {T.province_name(prov, places)}, Türkei"
                p.place_qid, p.place, p.kind = prov, T.province_name(prov, places), "provinz"
            elif len(dists) > 1:
                p.notes.append("mehrere Kreise: " + ", ".join(district_name(d, places) for d in sorted(dists)))
            if DISTRICT in cls:
                p.notes.append("zugleich Kreis")
        if not p.kind and not p.notes:
            p.kind = p.status = "kein_ort"
            if len(provs) > 1:
                p.kind, p.status = "", "pruefen"
                p.notes.append("mehrere Provinzen: " + ", ".join(T.province_name(x, places) for x in sorted(provs)))
            out.append(p)
            continue
        if not p.kind:
            p.kind = "neu"
        if t["claims"].get("P576"):
            p.notes.append("aufgelöst (P576)")
        if not p.new:
            p.status = "pruefen"
            out.append(p)
            continue
        p.status = "pruefen" if p.notes else p.kind
        out.append(p)
    _check_unique(out, items)
    return out


def _check_unique(out: list[D.DescProposal], items: dict[str, dict]) -> None:
    """Label + Beschreibung müssen eindeutig bleiben (auch gegenüber unveränderten Items des Pools)."""
    final = {q: t["descriptions"].get("de", "") for q, t in items.items()}
    final.update({p.qid: p.new for p in out if p.new})
    seen: dict[tuple[str, str], list[str]] = defaultdict(list)
    for q, desc in final.items():
        if desc and _label(items[q]):  # ohne Label gibt es keine Kollision
            seen[(T.norm(_label(items[q])), desc)].append(q)
    for p in out:
        if not p.new or not p.label:
            continue
        others = [x for x in seen[(T.norm(p.label), p.new)] if x != p.qid]
        if others:
            p.notes.append(f"Label + Beschreibung auch an {', '.join(others[:3])} – gleichnamig im selben Ort, "
                           "mögliche Dublette")
            p.status = "pruefen"


def load_places(wd, items: dict[str, dict], kind_of: dict[str, str]) -> dict[str, dict]:
    """Orte über P131 bis zur Provinz; Kreis-Items des Pools zählen selbst als Orte."""
    places: dict[str, dict] = {}
    for _ in range(T.PLACE_DEPTH):
        todo = T.missing_places(items, places) - set(items)
        if not todo:
            break
        got = wd.entities(todo, T.PLACE_PROPS, languages="de|mul|tr")
        places.update({q: got.get(q, {"labels": {}, "descriptions": {}, "claims": {}}) for q in todo})
    # Kreise selbst sind Orte der Dörfer
    places.update({q: {"labels": t["labels"], "descriptions": {}, "claims": {
        "P31": t["claims"].get("P31", []), "P131": t["claims"].get("P131", [])}}
        for q, t in items.items() if kind_of[q] == "kreise"})
    for _ in range(T.PLACE_DEPTH):  # Provinzen über den Kreisen nachladen
        todo = {v for p in places.values() for v in p["claims"].get("P131", [])} - set(places)
        if not todo:
            break
        got = wd.entities(todo, T.PLACE_PROPS, languages="de|mul|tr")
        places.update({q: got.get(q, {"labels": {}, "descriptions": {}, "claims": {}}) for q in todo})

    return places


def run(client, kinds: list[str], parts: tuple[str, ...] = ("dde", "lmul")) -> dict:
    """kinds: kreise, doerfer; parts: dde, lmul. Schreibt QuickStatements und Berichte nach out/<datum>/."""
    from . import labels as L
    from .sources.wikidata import Wikidata

    wd = Wikidata(client, patient=True)
    date = export.today()
    summary: dict = {}
    files: list[Path] = []
    kind_of: dict[str, str] = {}
    for kind in [k for k in KINDS if k in kinds]:
        rows = wd.query(f"SELECT DISTINCT ?item WHERE {{ ?item wdt:P31 wd:{KINDS[kind][0]} . }}")
        got = {r["item"].rsplit("/", 1)[-1] for r in rows}
        new = got - set(kind_of)
        kind_of.update({q: kind for q in new})
        summary[f"pool {kind}"] = len(new)
        log.info("%s in der Türkei: %d Items", kind, len(new))
    items = wd.entities(kind_of, ITEM_PROPS, languages="de|mul|tr|fr")  # fr: Lmul-Regel de + fr
    kind_of = {q: k for q, k in kind_of.items() if q in items}
    if "lmul" in parts:
        lab = label_proposals(items)
        for kind in [k for k in KINDS if k in kinds]:
            tag, sel = KINDS[kind][1], [p for p in lab if kind_of[p.qid] == kind]
            report = export.out_path(date, f"bezeichnungen_{tag}", ".csv", prop="Lmul")
            export.write_label_report(sel, report, {T.COUNTRY: "Türkei"})
            files.append(report)
            files += export.write_qs_groups(L.label_commands(sel, "Lmul"), "Lmul", tag, "neu", date)
            files += export.write_qs_groups(L.held_commands(sel), "Lmul", tag, "pruefen", date)
            summary[f"Lmul {kind}"] = Counter("neu" if p.mul else "pruefen" if p.held else "nur Hinweis" for p in sel)
            summary[f"Lmul {kind} de+fr oder ≥3 europ. Sprachen"] = sum(
                1 for q, t in items.items() if kind_of[q] == kind and "mul" not in t["labels"]
                and L.skip_lmul(t["labels"]))
    dde_kinds = [k for k in DDE_KINDS if k in kinds]
    if "dde" not in parts or not dde_kinds:
        summary["files"] = [p.name for p in files]
        return summary

    items = {q: t for q, t in items.items() if kind_of[q] in dde_kinds}
    if "kreise" not in dde_kinds:  # Kreise als Orte (Kreisstadt → Kreis), ohne eigene Dateien
        rows = wd.query(f"SELECT DISTINCT ?item WHERE {{ ?item wdt:P31 wd:{DISTRICT} . }}")
        dist = wd.entities({r["item"].rsplit("/", 1)[-1] for r in rows}, ITEM_PROPS, languages="de|mul|tr|fr")
        dist_kind = {q: "kreise" for q in dist}
        places = load_places(wd, {**dist, **items}, {**dist_kind, **kind_of})
    else:
        places = load_places(wd, items, kind_of)
    out = proposals(items, kind_of, places)
    for kind in dde_kinds:
        tag, sel = KINDS[kind][1], [p for p in out if kind_of[p.qid] == kind]
        report = export.out_path(date, f"beschreibungen_{tag}", ".csv", prop="Dde")
        export.write_description_report(sel, report)
        files.append(report)
        with_new = [p for p in sel if p.new]  # Prüffälle ohne Vorschlag nur im Bericht
        for status in ("neu", "schaerfen", "vereinheitlichen", "provinz", "pruefen"):
            files += export.write_qs_groups(D.description_commands(with_new, status), "Dde", tag, status, date)
        summary[f"Dde {kind}"] = Counter(p.status for p in sel)
        summary[f"Dde {kind} unverändert"] = sum(1 for k in kind_of.values() if k == kind) - len(sel)
    summary["files"] = [p.name for p in files]
    return summary
