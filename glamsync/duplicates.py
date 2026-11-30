"""Dubletten-Verdacht: Hinweise aus mehreren Quellen je Item-Paar zusammenführen und einschätzen.
Ohne Netz und getestet; die Abfragen macht pipeline.duplicates_compare.

Hinweise (je Paar gesammelt, die Anzahl verschiedener Arten ist ein grobes Gewicht):
  bericht   compare-Bericht: die Schlüssel einer Quell-Einrichtung zeigen auf verschiedene Items
            („ISIL zeigt auf Q2“), ein Quellwert steht schon an einem anderen Item („Wert bereits an Q2“),
            „Dubletten-Verdacht“ bei P7704
  wert      derselbe Wert (ISIL P791, DDB-ID P13081, GND P227) steht an mehreren Items (live)

Einschätzung (in dieser Reihenfolge; nur `dublette` kommt in die MERGE-Prüfdatei):
  verschieden   P1889 „verschieden von“ verbindet die Items schon
  verknuepft    Beziehung zwischen den Items (übergeordnet/Teil von/Vorgänger/Träger/Ort …)
  gebaeude      ein Item ist ein Bauwerk, das andere eine Organisation
  zwei_artikel  beide haben einen Artikel in derselben Wikipedia – so nicht zusammenführbar
  anderer_ort   Koordinaten mehr als FAR_KM auseinander
  vorgaenger    nur eines ist aufgelöst (P576) – eher Vorgänger/Nachfolger
  dublette      ein Name gleich – wahrscheinlich dieselbe Einrichtung
  teileinrichtung  sonst: ein Name steckt im anderen (z. B. „Universität X“ / „Universität X, Archiv“)
  dublette      sonst: Namen sehr ähnlich (≥ NAME_SAME) und mindestens eine gemeinsame Klasse (P31)
  unklar        sonst
"""

from __future__ import annotations

import itertools
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field

from .orgs import name_set, names_match

NAME_SAME = 0.9
FAR_KM = 5.0

VERSCHIEDEN, VERKNUEPFT, GEBAEUDE, ZWEI_ARTIKEL = "verschieden", "verknuepft", "gebaeude", "zwei_artikel"
ANDERER_ORT, VORGAENGER, DUBLETTE, TEIL, UNKLAR = "anderer_ort", "vorgaenger", "dublette", "teileinrichtung", "unklar"
STATUSES = [DUBLETTE, TEIL, VORGAENGER, GEBAEUDE, ANDERER_ORT, ZWEI_ARTIKEL, VERKNUEPFT, VERSCHIEDEN, UNKLAR]

# Beziehungen zwischen zwei Items, die für „verwandt, nicht gleich“ sprechen
RELATIONS = {
    "P749": "übergeordnete Organisation", "P355": "Tochterorganisation", "P361": "Teil von", "P527": "besteht aus",
    "P1365": "ersetzt", "P1366": "ersetzt durch", "P155": "Vorgänger", "P156": "Nachfolger",
    "P127": "Eigentümer", "P1830": "Eigentümer von", "P137": "Betreiber", "P276": "Ort", "P466": "Nutzer",
    "P159": "Sitz", "P1037": "Leitung", "P488": "Vorsitz", "P2541": "Tätigkeitsgebiet",
}
BUILDING_ROOTS = ("Q41176", "Q811979")  # Gebäude, Bauwerk
ORG_ROOT = "Q43229"  # Organisation
REF_PROPS = ("P791", "P13081", "P227")  # Werte, die an genau einem Item stehen sollten

_Q = re.compile(r"Q\d+")
_KEY_NOTE = re.compile(r"(ISIL|GND|DDB-ID|sameAs) (?:zeigt auf|passt auf mehrere QIDs:) ((?:Q\d+[ ,]*)+)")


def pair(a: str, b: str) -> tuple[str, str]:
    return tuple(sorted((a, b), key=lambda q: int(q[1:])))  # type: ignore[return-value]


def report_hints(rows: list[dict]) -> dict[tuple[str, str], list[str]]:
    """Hinweise aus dem compare-Bericht (report_<Land>.csv) je Paar."""
    out: dict[tuple[str, str], list[str]] = defaultdict(list)
    for r in rows:
        src = f"{r['source']} {r['source_id'][:12]}"
        own = r.get("qid", "")
        for m in _KEY_NOTE.finditer(r.get("note", "")):
            others = _Q.findall(m.group(2))
            group = sorted({own, *others} - {""})
            via = r.get("match_via", "")
            for a, b in itertools.combinations(group, 2):
                text = (f"{src}: {via} → {own}, {m.group(1)} → {', '.join(others)}" if own
                        else f"{src}: {m.group(1)} passt auf {', '.join(others)}")
                out[pair(a, b)].append("bericht: " + text)
        for col, v in r.items():
            if not col.endswith("_hinweis") or not v:
                continue
            prop = col.split("_")[0]
            m = re.search(r"(?:Wert bereits an|Dubletten-Verdacht: \S+ an) ((?:Q\d+[ ,]*)+)", v)
            if not m:
                continue
            group = sorted({own, *_Q.findall(m.group(1))} - {""})
            for a, b in itertools.combinations(group, 2):
                out[pair(a, b)].append(f"bericht: {src} {prop} {r.get(prop + '_quelle', '')} steht schon an beiden")
    return out


def value_hints(statements: dict[str, list[tuple[str, str]]]) -> dict[tuple[str, str], list[str]]:
    """Gleicher Wert an mehreren Items. `statements`: Property → [(QID, Wert)]."""
    out: dict[tuple[str, str], list[str]] = defaultdict(list)
    for prop, rows in statements.items():
        by_value: dict[str, set[str]] = defaultdict(set)
        for q, v in rows:
            by_value[v.strip().upper()].add(q)
        for v, qs in by_value.items():
            for a, b in itertools.combinations(sorted(qs), 2):
                out[pair(a, b)].append(f"wert: {prop} {v} an beiden" + (f" (und {len(qs) - 2} weiteren)" if len(qs) > 2 else ""))
    return out


# --- Entitäten (wbgetentities-JSON) ------------------------------------------------------
def values(entity: dict, prop: str) -> list:
    out = []
    for st in entity.get("claims", {}).get(prop, []):
        if st.get("rank") == "deprecated":
            continue
        v = st.get("mainsnak", {}).get("datavalue", {}).get("value")
        out.append(v.get("id") or v.get("time") or v if isinstance(v, dict) else v)
    return out


def names(entity: dict) -> list[str]:
    return [x["value"] for x in entity.get("labels", {}).values()] + \
        [a["value"] for xs in entity.get("aliases", {}).values() for a in xs]


def label(entity: dict) -> str:
    ls = entity.get("labels", {})
    for lang in ("de", "mul", "en"):
        if lang in ls:
            return ls[lang]["value"]
    return next((x["value"] for x in ls.values()), "")


def wikis(entity: dict) -> set[str]:
    return {k for k in entity.get("sitelinks", {}) if k.endswith("wiki") and k not in ("commonswiki", "wikidatawiki", "specieswiki", "metawiki")}


def coords(entity: dict) -> list[tuple[float, float]]:
    return [(float(v["latitude"]), float(v["longitude"])) for v in values(entity, "P625") if isinstance(v, dict) and "latitude" in v]


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


@dataclass
class Assessment:
    status: str
    same_name: bool = False
    similarity: float = 0.0
    km: float | None = None
    relation: str = ""
    common_wikis: list[str] = field(default_factory=list)
    note: str = ""


def _contained(a: list[str], b: list[str]) -> bool:
    sa, sb = name_set(a), name_set(b)
    return any(x != y and (f" {x} " in f" {y} " or f" {y} " in f" {x} ") for x in sa for y in sb)


def assess(qa: str, a: dict, qb: str, b: dict, buildings: set[str], orgs: set[str]) -> Assessment:
    """Einschätzung eines Paars. `buildings`/`orgs`: Klassen, die Unterklasse von Bauwerk/Organisation sind."""
    same, ratio = names_match(names(a), names(b))
    pts_a, pts_b = coords(a), coords(b)
    km = min((distance_km(x, y) for x in pts_a for y in pts_b), default=None)
    res = Assessment(UNKLAR, same, round(ratio, 2), None if km is None else round(km, 3))
    res.common_wikis = sorted(wikis(a) & wikis(b))

    if qb in values(a, "P1889") or qa in values(b, "P1889"):
        res.status = VERSCHIEDEN
        return res
    rel = [f"{qa} {p} ({n}) {qb}" for p, n in RELATIONS.items() if qb in values(a, p)] + \
          [f"{qb} {p} ({n}) {qa}" for p, n in RELATIONS.items() if qa in values(b, p)]
    if rel:
        res.status, res.relation = VERKNUEPFT, "; ".join(rel)
        return res
    ca, cb = set(values(a, "P31")), set(values(b, "P31"))
    bld_a, bld_b = bool(ca & buildings) and not ca & orgs, bool(cb & buildings) and not cb & orgs
    if bld_a != bld_b and (ca | cb) & orgs:
        res.status, res.note = GEBAEUDE, f"Bauwerk: {qa if bld_a else qb}"
        return res
    if res.common_wikis:
        res.status, res.note = ZWEI_ARTIKEL, "Artikel in " + ", ".join(res.common_wikis)
        return res
    if km is not None and km > FAR_KM:
        res.status = ANDERER_ORT
        return res
    gone_a, gone_b = bool(values(a, "P576")), bool(values(b, "P576"))
    if gone_a != gone_b:
        res.status, res.note = VORGAENGER, f"aufgelöst: {qa if gone_a else qb}"
        return res
    if ca and cb and not ca & cb:
        res.note = "Klassen verschieden: " + ", ".join(sorted(ca)) + " / " + ", ".join(sorted(cb))
    if same:
        res.status = DUBLETTE
    elif _contained(names(a), names(b)):  # vor der Ähnlichkeit: „X“ / „X Archiv“ ist sehr ähnlich
        res.status = TEIL
    elif ratio >= NAME_SAME and not res.note:  # nur ähnlich: gleiche Klasse nötig (Bibliothek ≠ Archiv)
        res.status = DUBLETTE
    return res


def merge_lines(qa: str, a: dict, qb: str, b: dict, hints: list[str], res: Assessment) -> list[str]:
    """Auskommentierte Prüfzeilen: ## Beschreibung, #MERGE (QuickStatements führt ins niedrigere Item).
    Erwartet qa < qb (siehe pair)."""
    place = "" if res.km is None else f"; Abstand {res.km:.2f} km"
    sl = f"Artikel {len(wikis(a))}/{len(wikis(b))}"
    info = f"## {qa} „{label(a)}“ ↔ {qb} „{label(b)}“ – " + " | ".join(dict.fromkeys(hints)) + \
           f"; Name {'gleich' if res.same_name else f'Ähnlichkeit {res.similarity:.2f}'}{place}; {sl}" + \
           (f"; {res.note}" if res.note else "")
    return [info.replace("\n", " "), f"#MERGE|{qa}|{qb}"]
