"""Baudenkmale einer niedersächsischen Gemeinde: Denkmalatlas ↔ Wikidata (`denkmale --gemeinde Q4122`).

Konzept: docs/konzept_wolfenbuettel.md. Die Logik oben ist ohne Netzzugriff (testbar); `run` liest live und
schreibt nur Dateien nach out/<datum>/.

IDs: Wikipedia-Listen der Gemeinde (sources/wplisten.py) + Gruppen, auf die die Datensätze verweisen.
Sachangaben: Denkmalatlas (sources/denkmalatlas.py, nur CC0-Metadaten).

Zuordnung (ein Item gehört höchstens zu einer ID, eine ID höchstens zu einem Item):
  vorhanden  P7900 steht schon in Wikidata
  sicher     Liste nennt das Item (Wikidata= oder Artikel), Ensembleseite ↔ Gruppe (Mehrheit der Zeilen),
             OSM heritage:ref + wikidata, oder Item-Punkt in der Denkmalfläche und Name/Adresse passt
  pruefen    ≤ 30 m und Name/Adresse passt, oder ein sicherer Fall mit Haken (Einrichtung, mehrere Items,
             Item schon mit anderer ADABweb-ID, Gruppe ↔ Einzelobjekt)
  kein_item  sonst
Ausgeschlossen als Kandidat: Einrichtungen (P31 unter Organisation – P7900 gehört an das Gebäude), Items ohne
Bauwerks-/Denkmalklasse (Ortsteile, Orgeln, Ausstattung …); Ensembles nur für Gruppen, Einzelobjekte nie für
Gruppen.

Ergänzungen für zugeordnete Items (nur wo die Eigenschaft fehlt): P7900, P1435 (Q126050321 mit P2868, P1013,
P1810; Quelle S248 Q82981060 + S7900 + S813), P625, P6375 („Straße Nr., Gemeinde“, ohne PLZ – Nutzer 20.12.),
P131 (Ortsteil-Item, sonst Gemeinde – Nutzer 20.12.), P361 (Gruppen-Item), P571 (nur ein einzelnes Jahr),
P18 und P373 (aus der Liste, nur wenn auf Commons vorhanden). P131 = Gemeinde, obwohl ein Ortsteil bekannt
ist → Korrekturpaar in einer Prüfdatei.
Neuanlage (auskommentiert): nur Einzeldenkmale ohne Item mit Bild oder Artikel (Nutzer 20.12.).
"""

from __future__ import annotations

import csv
import logging
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

import requests
import yaml

from . import config, export, geo
from .locations import norm_address
from .sources.denkmalatlas import ITEM as ATLAS_ITEM
from .sources.denkmalatlas import Monument

log = logging.getLogger(__name__)

RELEVANCE = {"geschichtliche bedeutung": "Q126052742", "städtebauliche bedeutung": "Q126052766",
             "künstlerische bedeutung": "Q126055546", "wissenschaftliche bedeutung": "Q126086163"}
ENSEMBLE = {"Q1497375", "Q1516079"}  # Bauensemble, Denkmalensemble
# Klassen, deren Items Baudenkmal sein können: Bauwerk, Denkmal, Friedhof, Park, Ensembles, Grabmal
ALLOWED_ROOTS = ("Q811979", "Q4989906", "Q39614", "Q22698", "Q1497375", "Q1516079", "Q173387")
ORG_ROOT = "Q43229"
SETTLEMENT_ROOTS = ("Q486972", "Q253019")  # menschliche Siedlung, Ortsteil
ITEM_PROPS = ("P31", "P131", "P6375", "P1435", "P7900", "P6102", "P18", "P373", "P361", "P276", "P571", "P17",
              "P402", "P10689", "P11693")
OSM_PROPS = ("P11693", "P10689", "P402")  # OSM-Node, -Way, -Relation
TYPES_FILE = config.PROJECT_ROOT / "config" / "denkmal_typen.yaml"
DIST_SURE = 0.0  # „sicher“ nur in der Fläche
DIST_CHECK = 30.0  # „pruefen“ bis 30 m
DIST_GENERIC = 15.0  # Name nur Bautyp („Wohnhaus“): höchstens 15 m und nur „pruefen“
DIST_GROUP = 1500.0  # Gruppe ↔ Ensemble-Item: nur über den Namen, Ensemble-Punkte liegen oft beliebig


@dataclass
class Land:
    """Landesprofil: Niedersachsen mit Denkmalatlas (P7900); Schleswig-Holstein und Saarland nur über die
    Wikipedia-Listen (Sachangaben Name, Anschrift, Koordinate, Jahr; kein Beschreibungstext)."""
    key: str
    qid: str
    id_prop: str  # Denkmal-ID in Wikidata; "" = keine (Saarland)
    heritage: str  # P1435-Wert
    source: str  # S248 der Denkmalliste; "" = nur Wikipedia (S143)


LAENDER = {
    "Q1197": Land("ni", "Q1197", "P7900", "Q126050321", ATLAS_ITEM),
    # Kulturdenkmal in Schleswig-Holstein; Quelle „Liste der Kulturdenkmale in Schleswig-Holstein“ (Q58361547)
    "Q1194": Land("sh", "Q1194", "P6102", "Q85192696", "Q58361547"),
    # Kulturdenkmal des Saarlandes (rund 260 Items; „Baudenkmal im Saarland“ Q136439310 erst 13)
    "Q1201": Land("sl", "Q1201", "", "Q85192690", ""),
    # Kulturdenkmal in Hamburg; Quelle nur die Wikipedia-Listen (Stadtteillisten mit Nummer P1822)
    "Q1055": Land("hh", "Q1055", "P1822", "Q28661501", ""),
    # Kulturdenkmal in Sachsen; Objekt-ID des LfD (P1708), Quelle nur die Wikipedia-Listen (glamsync/sachsen.py)
    "Q1202": Land("sn", "Q1202", "P1708", "Q19413851", ""),
    # Baudenkmal in Brandenburg; BLDAM-Objekt-ID (P2081), amtliche Denkmalliste (Q1188463, PDF je Kreis),
    # Koordinaten und Bilder aus den Wikipedia-Listen (glamsync/brandenburg.py)
    "Q1208": Land("bb", "Q1208", "P2081", "Q85101354", "Q1188463"),
    # Kulturdenkmal in Sachsen-Anhalt; Kulturdenkmal-ID (P9148), Quelle nur die Wikipedia-Listen
    # (glamsync/sachsenanhalt.py)
    "Q1206": Land("st", "Q1206", "P9148", "Q85102127", ""),
    # Baudenkmal in Bayern (Q17297633); BLfD-Aktennummer P4244, Bayerische Denkmalliste Q812203 (PDF je Gemeinde)
    "Q980": Land("by", "Q980", "P4244", "Q17297633", "Q812203"),
}
LAND = LAENDER["Q1197"]  # gesetzt von run()
WIKI_URL: dict[str, str] = {}  # Denkmal-ID → Wikipedia-Liste (Referenz außerhalb Niedersachsens)

CREATE_FIRST = ("kirche", "kapelle", "schloss", "schule", "rathaus", "bahnhof", "mühle", "turm", "denkmal",
                "friedhof", "theater", "museum", "bibliothek", "palais", "kanzlei", "zeughaus")


# --- Normalisierung ------------------------------------------------------------------------
def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower().replace("ß", "ss")
    s = re.sub(r"\bsankt\b|\bst\.\s*|\bst\b", "st ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_addr(s: str) -> str:
    return norm(norm_address(s))


def has_number(s: str) -> bool:
    return bool(re.search(r"\d", s or ""))


def gemeinde_name(joint_community: str) -> str:
    """„Wolfenbüttel, Stadt“, „Stadt Braunschweig (kreisfrei)“ → Ortsname."""
    from .sources.denkmalatlas import _place

    return _place(joint_community)


def place_key(name: str) -> str:
    from .sources.denkmalatlas import place_key as key

    return key(name)


def single_year(dating: str) -> str:
    """'1742' → '1742'; Spannen ('1608 - 1624'), 'um 1700', Jahrhunderte → ''."""
    d = dating.strip()
    return d if re.fullmatch(r"1\d{3}|20\d{2}", d) else ""


def load_types(path: Path = TYPES_FILE) -> dict[str, dict]:
    """Bautyp des Denkmalatlas → {qid, de}; Schlüssel normalisiert."""
    if not path.is_file():
        return {}
    d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = {}
    for k, v in (d.get("typen") or {}).items():
        v = v if isinstance(v, dict) else {"qid": v}
        out[norm(str(k))] = {"qid": v.get("qid") or "", "de": v.get("de") or str(k), "name": str(k),
                             "zurueckstellen": bool(v.get("zurueckstellen"))}
    return out


# --- Wikidata-Seite ---------------------------------------------------------------------------
@dataclass
class Item:
    qid: str
    labels: dict[str, str] = field(default_factory=dict)
    claims: dict[str, list] = field(default_factory=dict)
    point: tuple[float, float] | None = None
    org: bool = False  # Einrichtung
    allowed: bool = False  # Bauwerk/Denkmal …
    ensemble: bool = False

    @property
    def label(self) -> str:
        return self.labels.get("de") or self.labels.get("mul") or self.labels.get("en") or ""

    def has(self, prop: str) -> bool:
        return bool(self.claims.get(prop))


@dataclass
class Match:
    id: str
    status: str  # vorhanden, sicher, pruefen, kein_item, andere_gemeinde
    qid: str = ""
    stage: str = ""  # p7900, liste, artikel, ensembleseite, osm, flaeche, naehe
    distance: float | None = None
    reasons: list[str] = field(default_factory=list)
    alternatives: list[str] = field(default_factory=list)


def _drop(s: str, words: set[str]) -> str:
    return " ".join(w for w in s.split() if w not in words)


def name_hit(mon_name: str, item: Item, types: dict, places: set[str] = frozenset()) -> tuple[bool, bool]:
    """(passt, nur_gattung): Name des Denkmals ↔ Labels des Items. Ortsnamen (`places`, normalisierte Wörter
    von Gemeinde und Ortsteilen) zählen nicht: „Pächterwohnhaus Dom. Salzdahlum“ ≠ „Schloss Salzdahlum“."""
    a = _drop(norm(mon_name), places)
    if not a:
        return False, False
    labels = [_drop(norm(x), places) for x in item.labels.values() if x]
    generic = a in types or a in {"wohnhaus", "wohn wirtschaftsgebäude", "wohn geschäftshaus", "gebäude",
                                  "kirche", "villa", "stall", "scheune", "denkmal"}
    for b in labels:
        if not b:
            continue
        if generic:
            if re.search(rf"\b{re.escape(a)}\b", b) or a in b.replace(" ", ""):
                return True, True
            continue
        if SequenceMatcher(None, a, b).ratio() >= 0.6:
            return True, False
        if len(a) >= 6 and (a in b or b in a):
            return True, False
        # Kernwörter: „Kirche St. Stephani“ ↔ „St. Stephani“ – die Wörter des einen sind alle im anderen,
        # und darunter ist mindestens eines, das keine Gattung ist
        ta, tb = set(a.split()) - STOP, set(b.split()) - STOP
        if ta and tb and (ta <= tb or tb <= ta) and (ta & tb) - GENERIC_WORDS:
            return True, False
    return False, False


# Freiflächen und Ausstattung: liegt ein Gebäude-Item in ihrer Fläche, ist es selten dasselbe Objekt
OPEN_SPACE = {"park", "garten", "teich", "einfriedung", "mauer", "torpfeiler", "tor", "pflasterung", "straße",
              "platz", "platzanlage", "hügel", "pumpe", "tür", "grabstein", "grabmal", "kirchhof", "wallanlage",
              "gewölbekeller", "erbbegräbnis", "grabstätte", "grabhügel"}
STOP = {"st", "der", "die", "das", "und", "in", "im", "am", "an", "zu", "zum", "zur", "von", "ev", "luth"}
GENERIC_WORDS = {"kirche", "wohnhaus", "haus", "gebäude", "villa", "schule", "denkmal", "friedhof", "kapelle",
                 "hof", "mühle", "stall", "scheune", "ehemaliges", "ehemalige", "alte", "alter"}


_ADDR = re.compile(r"([^\d]+?)\s+(\d+\s?[a-z]?)\b")


def _street_numbers(s: str) -> list[tuple[str, str]]:
    """'haus reichsstrasse 3' → [('haus reichsstrasse', '3')]"""
    return [(m.group(1).strip(), m.group(2).replace(" ", "")) for m in _ADDR.finditer(s)]


def address_hit(mon: Monument, item: Item) -> bool:
    """Adresse mit Hausnummer gleich P6375 (Teil vor dem ersten Komma) oder im Label enthalten; gleiche
    Hausnummer und Straßenname bis auf kleine Schreibunterschiede („Reichstraße 3“ ↔ „Reichsstraße 3“)."""
    addrs = [norm_addr(a) for a in mon.addresses if has_number(a)]
    if not addrs:
        return False
    cands = [norm_addr(str(v).split(",")[0]) for v in item.claims.get("P6375", [])]
    cands += [norm(x) for x in item.labels.values() if x]
    for a in addrs:
        for c in cands:
            if c == a or re.search(rf"(^|\s){re.escape(a)}($|\s)", c):
                return True
            for sa, na in _street_numbers(a):
                for sc, nc in _street_numbers(c):
                    if na == nc and (SequenceMatcher(None, sa, sc[-len(sa) - 2:]).ratio() >= 0.9):
                        return True
    return False


def doubt_reasons(mon: Monument, it: Item, places: set[str] = frozenset(), article: bool = False) -> list[str]:
    """Warum ein sonst sicherer Treffer nur zur Prüfung taugt (Fehler im Braunschweig-Lauf 21.12.2026):
    - Stolperstein liegt in der Fläche des Hauses und hat dessen Anschrift
    - der Atlasname nennt nur einen Teil des Items („Sportheim Franzsches Feld“, „Okerwehr der Ölper Mühle“)
    - Artikel-Link (`article`), aber der Atlasname ist ein anderer („Botanisches Institut“ ↔ „Botanischer Garten“)"""
    labels = [_drop(norm(x), places) for x in it.labels.values() if x]
    if any(b.startswith(("stolperstein", "stadttafel", "gedenktafel")) for b in labels) \
            and not norm(mon.building_type).startswith("gedenk"):
        return ["Stolperstein/Tafel – nicht das Bauwerk"]
    if any(_street_numbers(x) for x in it.labels.values()) and any(has_number(a) for a in mon.addresses) \
            and not address_hit(mon, it) and not (mon.name and _drop(norm(mon.name), places) in labels):
        return ["Hausnummer im Label passt nicht zur Anschrift"]  # „Osterstraße 65“ ↔ Osterstraße 42
    a = _drop(norm(mon.name), places)
    if not a or mon.is_group or not labels or a in labels:
        return []
    filler = STOP | GENERIC_WORDS | {"ehem", "sog"}
    for b in labels:
        if b and re.search(rf"\b{re.escape(b)}\b", a) and set(a.split(b, 1)[0].split()) - filler:
            return [f"Atlasname nennt vielleicht nur einen Teil: {mon.name}"]
    if article and not any(b and (b in a or a in b or SequenceMatcher(None, a, b).ratio() >= 0.75) for b in labels):
        return [f"Artikel-Link, Atlasname anders: {mon.name}"]
    return []


def _sure_checks(mon: Monument, it: Item, p7900_of: dict[str, list[str]]) -> list[str]:
    """Gründe, einen direkten Treffer nur zur Prüfung vorzuschlagen."""
    r = []
    if it.org:
        r.append(f"Einrichtung – {LAND.id_prop or 'Denkmal-ID'} gehört an das Gebäude")
    if mon.is_group and not it.ensemble:
        r.append("Gruppe ↔ Item ohne Ensembleklasse")
    if not mon.is_group and it.ensemble:
        r.append("Einzelobjekt ↔ Ensemble-Item")
    other = [x for x in it.claims.get(LAND.id_prop, []) if x != mon.adabweb_id] if LAND.id_prop else []
    if other:
        r.append(f"Item hat schon {LAND.id_prop} {', '.join(other)}")
    return r


def match(monuments: dict[str, Monument], rows: dict[str, list], items: dict[str, Item],
          p7900_of: dict[str, list[str]], direct: dict[str, dict[str, str]], types: dict,
          gemeinde: str) -> list[Match]:
    """monuments: ID → Monument (nur diese Gemeinde); rows: ID → Listenzeilen; items: Kandidaten;
    p7900_of: ID → QIDs mit dieser P7900; direct: ID → {QID: Stufe} (Liste, Artikel, Ensembleseite, OSM)."""
    out: dict[str, Match] = {}
    used: dict[str, str] = {}
    places = {w for mon in monuments.values() for x in (mon.area, mon.municipality, gemeinde_name(mon.joint_community))
              for w in norm(x).split()} | set(norm(gemeinde).split())
    for mid, mon in monuments.items():
        if gemeinde and place_key(mon.joint_community) != place_key(gemeinde):
            out[mid] = Match(mid, "andere_gemeinde", reasons=[mon.joint_community])
        elif mid in p7900_of:
            q = p7900_of[mid]
            out[mid] = Match(mid, "vorhanden", q[0], "p7900", alternatives=q[1:],
                             reasons=["P7900 an mehreren Items"] if len(q) > 1 else [])
            for x in q:
                used[x] = mid
    # direkte Verknüpfungen
    claims: dict[str, list[str]] = defaultdict(list)
    for mid, links in direct.items():
        if mid in out or mid not in monuments:
            continue
        mon = monuments[mid]
        qs = [q for q in links if q in items]
        if not qs:
            continue
        q = qs[0]
        it = items[q]
        reasons = _sure_checks(mon, it, p7900_of) + doubt_reasons(mon, it, places, links[q] == "artikel")
        if links[q] == "osm_adresse":
            reasons.append("nur über OSM: Objekt in der Fläche mit gleicher Anschrift trägt wikidata")
        if q in used:
            reasons.append(f"Item gehört schon zu {used[q]}")
        if len(qs) > 1:
            reasons.append("mehrere Items: " + ", ".join(qs))
        dist = geo.distance_m(mon.point, it.point) if mon.point and it.point else None
        if dist is not None and dist > 500:
            reasons.append(f"{dist:.0f} m entfernt")
        elif links[q] == "artikel" and not mon.is_group and dist is not None and dist > 50 \
                and not geo.in_surface(it.point, mon.surface) and not name_hit(mon.name, it, types, places)[0]:
            # Listen verlinken teils den Artikel eines größeren oder verschwundenen Baus (Pächterhaus → Schloss)
            reasons.append(f"Artikel-Link, Name passt nicht, {dist:.0f} m")
        out[mid] = Match(mid, "pruefen" if reasons else "sicher", q, links[q], dist, reasons, qs[1:])
        claims[q].append(mid)
    for q, mids in claims.items():
        if len(mids) > 1:
            for mid in mids:
                out[mid].status = "pruefen"
                out[mid].reasons.append("Item von mehreren IDs verlinkt: " + ", ".join(mids))
    for mid, m in out.items():
        if m.status in ("sicher", "pruefen", "vorhanden") and m.qid:
            used.setdefault(m.qid, mid)
    # räumlich
    pool = [it for it in items.values() if it.point and it.allowed and not it.org and it.qid not in used
            and not norm(it.label).startswith("stolperstein")]
    best_for_item: dict[str, list[tuple[int, float, str]]] = defaultdict(list)
    spatial: dict[str, Match] = {}
    for mid, mon in monuments.items():
        if mid in out or not mon.point:
            continue
        cands = []
        for it in pool:
            if it.ensemble != mon.is_group:
                continue
            d = geo.distance_m(mon.point, it.point)
            inside = geo.in_surface(it.point, mon.surface)
            if not inside and d > (DIST_GROUP if mon.is_group else DIST_CHECK):
                continue
            nh, generic = name_hit(mon.name, it, types, places)
            ah = address_hit(mon, it)
            if mon.is_group:
                if nh and not generic:  # eindeutiger Name auf ein Ensemble-Item genügt
                    cands.append((0, d, it.qid, "ensemble_name", []))
                continue
            if not (nh or ah):
                continue
            if generic and not ah:
                if d > DIST_GENERIC and not inside:
                    continue
                cands.append((2, d, it.qid, "naehe", ["Name nur Gattung"]))
            elif inside:
                cands.append((0, d, it.qid, "flaeche", []))
            elif not mon.surface and nh and ah and d <= DIST_CHECK:
                # Länderlisten haben nur einen Punkt: eigener Name und Anschrift passen, höchstens 30 m
                cands.append((0, d, it.qid, "name_adresse", []))
            else:
                cands.append((1, d, it.qid, "naehe", []))
        if not cands:
            continue
        cands.sort()
        rank, d, q, stage, reasons = cands[0]
        if norm(type_word(mon)) in OPEN_SPACE and rank == 0 and not mon.is_group:
            rank, reasons = 1, reasons + [f"Bautyp {mon.building_type} – Item ist vielleicht das Gebäude daneben"]
        if rank == 0 and not mon.is_group and (doubt := doubt_reasons(mon, items[q], places)):
            rank, reasons = 1, reasons + doubt
        status = "sicher" if rank == 0 else "pruefen"
        alts = [c[2] for c in cands[1:] if c[0] == rank]
        if alts:
            status = "pruefen"
            reasons = reasons + ["weitere Kandidaten: " + ", ".join(alts)]
        spatial[mid] = Match(mid, status, q, stage, round(d, 1), list(reasons), alts)
        best_for_item[q].append((rank, d, mid))
    for q, lst in best_for_item.items():
        if len(lst) > 1:
            lst.sort()
            for _, _, mid in lst:
                spatial[mid].status = "pruefen"
                spatial[mid].reasons.append("Item passt zu mehreren IDs: " + ", ".join(x[2] for x in lst))
    out.update(spatial)
    for mid in monuments:
        out.setdefault(mid, Match(mid, "kein_item"))
    return [out[k] for k in sorted(out)]


def ensemble_links(monuments: dict[str, Monument], rows: list, page_qids: dict[str, str]) -> dict[str, str]:
    """Ensembleseite (Item über Sitelink) ↔ Gruppe: die Gruppe, auf die die Mehrheit (≥ 60 %) der Zeilen
    der Seite verweist. → {Gruppen-ID: QID}"""
    by_uuid = {m.uuid: m.adabweb_id for m in monuments.values()}
    per_page: dict[str, Counter] = defaultdict(Counter)
    total: Counter = Counter()
    for r in rows:
        if not r.page.startswith("Baudenkmalensemble") or r.id not in monuments:
            continue
        total[r.page] += 1
        for u in set(monuments[r.id].group_uuids):
            if u in by_uuid:
                per_page[r.page][by_uuid[u]] += 1
    out = {}
    for page, cnt in per_page.items():
        if page not in page_qids or not cnt:
            continue
        gid, n = cnt.most_common(1)[0]
        if n >= 0.6 * total[page]:
            out[gid] = page_qids[page]
    return out


# --- Vorschläge -------------------------------------------------------------------------------
def _s(v: str) -> str:
    return '"' + v.replace('"', '\\"') + '"'


def reference(mid: str, date: str, prop: str = "") -> str:
    """Niedersachsen: Denkmalatlas mit ID. Schleswig-Holstein, Brandenburg: Denkmalliste mit Objektnummer,
    Koordinaten aber aus der Wikipedia-Liste (die amtliche Liste hat keine). Saarland, Hamburg: Wikipedia-Liste."""
    when = f"|S813|+{date}T00:00:00Z/11"
    if LAND.key == "ni":
        return f"|S248|{ATLAS_ITEM}|S7900|{_s(mid)}{when}"
    if LAND.key == "sh" and prop != "P625" and not mid.startswith("wp-"):  # Lübeck: eigene Nummern, kein P6102
        return f"|S248|{LAND.source}|S6102|{_s(mid)}{when}"
    if LAND.key == "bb" and prop not in ("P625", "P18", "P373"):  # amtliche Liste hat keine Koordinaten
        return f"|S248|{LAND.source}|S2081|{_s(mid)}{when}"
    url = WIKI_URL.get(mid, "")
    return f"|S143|Q48183" + (f"|S4656|{_s(url)}" if url else "") + when


def heritage_line(subject: str, mon: Monument, types: dict, date: str) -> str:
    q = [f"{subject}|P1435|{LAND.heritage}"]
    t = types.get(norm(mon.building_type), {})
    if t.get("qid") and not mon.is_group:
        q.append(f"P2868|{t['qid']}")
    for r in mon.relevance:
        if crit := RELEVANCE.get(norm(r)):
            q.append(f"P1013|{crit}")
    if mon.name and export.qs_safe(mon.name):
        q.append(f"P1810|{_s(mon.name)}")
    return "|".join(q) + reference(mon.adabweb_id, date)


def coord(p: tuple[float, float]) -> str:
    return f"@{p[0]:.5f}/{p[1]:.5f}"


def address_value(mon: Monument, gemeinde: str) -> str:
    """Genau eine Adresse → „Straße Nr., Gemeinde“ (ohne PLZ); sonst ''."""
    if len(mon.addresses) != 1 or mon.is_group:
        return ""
    a = clean_address(mon.addresses[0])
    # nur „Straße Hausnummer“: ohne Nummer („Harztorwall“) oder Straßennummer („B 4“) ist es keine Anschrift
    # Klammerzusätze („Schlossplatz 1 (ehemals Burgstraße 3)“) und Hinweise („Das Denkmal befindet sich …“)
    if "(" in a or ";" in a or len(a) > 60:
        return ""
    if not a or not export.qs_safe(a) or not re.search(r"[a-zäöüß]{3}.*\s\d", a) or re.fullmatch(r"[ABLKS]\s?\d+", a):
        return ""
    return f"{a}, {gemeinde}"


def place_of(mon: Monument, ortsteile: dict[str, str], gemeinde_qid: str, gemeinde: str) -> tuple[str, str]:
    """(QID, Name) des Ortsteils, sonst der Gemeinde."""
    for key in (mon.area, mon.municipality):
        k = norm(key)
        if k and k != norm(gemeinde) and k in ortsteile:
            return ortsteile[k], key
    return gemeinde_qid, gemeinde


def osm_matches(objects: list, monuments: dict[str, Monument], qids: set[str]) -> tuple[dict, dict]:
    """OSM-Objekte zuordnen → ({QID: Objekt}, {ADABweb-ID: Objekt}).
    Item: Objekt mit wikidata=QID (genau eines). Denkmal: Objekt mit heritage:ref/ref:nld = ID, sonst Objekt mit
    Mittelpunkt in der Denkmalfläche und gleicher Anschrift (Straße + Hausnummer); jeweils nur eindeutige Fälle."""
    by_q: dict[str, list] = defaultdict(list)
    for o in objects:
        if o.wikidata in qids:
            by_q[o.wikidata].append(o)
    item_osm = {q: os_[0] for q, os_ in by_q.items() if len(os_) == 1}
    by_ref: dict[str, list] = defaultdict(list)
    for o in objects:
        for v in o.heritage_ids:
            by_ref[v].append(o)
    mon_osm: dict[str, object] = {}
    used: Counter = Counter()
    spatial: dict[str, object] = {}
    for mid, mon in monuments.items():
        if len(by_ref.get(mid, [])) == 1:
            mon_osm[mid] = by_ref[mid][0]
            continue
        addrs = {norm_addr(a) for a in mon.addresses if has_number(a)}
        if not addrs or not mon.surface or mon.is_group:
            continue
        hits = [o for o in objects if o.center and o.address and norm_addr(o.address) in addrs
                and geo.in_surface(o.center, mon.surface)]
        if len(hits) == 1:
            spatial[mid] = hits[0]
            used[(hits[0].type, hits[0].id)] += 1
    for mid, o in spatial.items():  # ein OSM-Objekt für mehrere Denkmale (Haus mit Anbau) → keines
        if used[(o.type, o.id)] == 1:
            mon_osm[mid] = o
    return item_osm, mon_osm


def osm_for_items(items: dict[str, Item], item_osm: dict, skip: set[str], max_m: float = 300.0) -> list[str]:
    """OSM-Kennung für übrige Items der Gemeinde, auf die genau ein OSM-Objekt mit wikidata=QID verweist (auch
    Einrichtungen, Schulen, Straßen); nur ohne vorhandene OSM-Kennung und nicht weiter als `max_m` vom Item-Punkt."""
    out = []
    for q, o in sorted(item_osm.items()):
        it = items.get(q)
        if not it or q in skip or any(it.has(x) for x in OSM_PROPS):
            continue
        if it.point and o.center and geo.distance_m(it.point, o.center) > max_m:
            continue
        out.append(osm_line(q, o))
    return out


def osm_line(subject: str, o) -> str:
    return f"{subject}|{o.prop}|{_s(o.id)}"


@dataclass
class Proposal:
    id: str
    qid: str
    status: str
    lines: dict[str, list[str]] = field(default_factory=dict)  # Property → Zeilen
    notes: list[str] = field(default_factory=list)


def proposals(matches: list[Match], monuments: dict[str, Monument], items: dict[str, Item], rows: dict[str, list],
              types: dict, ortsteile: dict[str, str], gemeinde_qid: str, gemeinde: str, commons: dict[str, str],
              date: str, item_osm: dict | None = None, mon_osm: dict | None = None) -> list[Proposal]:
    group_item = {m.id: m.qid for m in matches if monuments.get(m.id) and monuments[m.id].is_group
                  and m.status in ("vorhanden", "sicher") and m.qid}
    by_uuid = {mon.uuid: mid for mid, mon in monuments.items()}
    ids_of: dict[str, set] = defaultdict(set)  # Item → Denkmal-IDs dieses Laufs
    for m in matches:
        if m.status in ("vorhanden", "sicher", "pruefen") and m.qid:
            ids_of[m.qid].add(m.id)
    out = []
    for m in matches:
        if m.status not in ("vorhanden", "sicher", "pruefen") or m.qid not in items:
            continue
        mon, it, q = monuments[m.id], items[m.qid], m.qid
        p = Proposal(m.id, q, m.status)
        if m.status != "vorhanden" and LAND.id_prop and not m.id.startswith("wp-"):  # „wp-…“ nur intern
            p.lines[LAND.id_prop] = [f"{q}|{LAND.id_prop}|{_s(m.id)}"]
        if not it.has("P1435"):
            p.lines["P1435"] = [heritage_line(q, mon, types, date)]
        elif LAND.heritage not in it.claims["P1435"]:
            p.notes.append("P1435 vorhanden: " + ", ".join(it.claims["P1435"]))
        # ein Item mit mehreren Denkmal-IDs (Q1739123: Holstenstraße und Andreas-Gayk-Straße; Celle Q142387872 mit
        # zwei Datierungen, Lüneburg Q123141757 mit vier Bildern) bekommt keine Anschrift, Lage, Datierung, kein Bild
        multi = len(set(it.claims.get(LAND.id_prop, []) if LAND.id_prop else []) | ids_of[q]) > 1
        if not it.point and mon.point and not multi:
            p.lines["P625"] = [f"{q}|P625|{coord(mon.point)}{reference(m.id, date, 'P625')}"]
        elif it.point and mon.point and geo.distance_m(it.point, mon.point) > 50 and not geo.in_surface(it.point, mon.surface):
            p.notes.append(f"P625 weicht {geo.distance_m(it.point, mon.point):.0f} m ab")
        if not it.has("P6375") and not multi and (a := address_value(mon, gemeinde)):
            p.lines["P6375"] = [f"{q}|P6375|de:{_s(a)}{reference(m.id, date)}"]
        place, _ = place_of(mon, ortsteile, gemeinde_qid, gemeinde)
        if not it.has("P131"):
            p.lines["P131"] = [f"{q}|P131|{place}{reference(m.id, date)}"]
        elif place != gemeinde_qid and it.claims["P131"] == [gemeinde_qid]:
            p.lines["P131-ortsteil"] = [f"-{q}|P131|{gemeinde_qid}", f"{q}|P131|{place}{reference(m.id, date)}"]
        elif place not in it.claims["P131"] and gemeinde_qid not in it.claims["P131"]:
            p.notes.append("P131 abweichend: " + ", ".join(it.claims["P131"]))
        for gu in mon.group_uuids:
            g = group_item.get(by_uuid.get(gu, ""))
            if g and g != q and g not in it.claims.get("P361", []):
                p.lines.setdefault("P361", []).append(f"{q}|P361|{g}{reference(m.id, date)}")
        if not it.has("P571") and not multi and (y := single_year(mon.dating)):
            p.lines["P571"] = [f"{q}|P571|+{y}-00-00T00:00:00Z/9{reference(m.id, date)}"]
        elif mon.dating and not it.has("P571"):
            p.notes.append(f"Datierung {mon.dating} (kein P571{', mehrere Denkmale' if multi else ''})")
        row = next((r for r in rows.get(m.id, []) if r.bild), None)
        if not it.has("P18") and not multi and row and (f := commons.get("File:" + row.bild)):
            if export.qs_safe(f):
                p.lines["P18"] = [f"{q}|P18|{_s(f)}"]
        row = next((r for r in rows.get(m.id, []) if r.commonscat), None)
        if not it.has("P373") and row and (c := commons.get("Category:" + row.commonscat)):
            if export.qs_safe(c):
                p.lines["P373"] = [f"{q}|P373|{_s(c)}"]
        # OSM-Kennung: die Verknüpfung aus OSM (wikidata=Q…) geht vor; ein Objekt des Denkmals nur, wenn es nicht
        # auf ein anderes Item zeigt. Nur Items ohne jede OSM-Kennung.
        o_item, o_mon = (item_osm or {}).get(q), (mon_osm or {}).get(m.id)
        o = o_item or (o_mon if o_mon and o_mon.wikidata in ("", q) else None)
        if o and not any(it.has(x) for x in OSM_PROPS):
            p.lines[o.prop] = [osm_line(q, o)]
        if o_item and o_mon and (o_item.type, o_item.id) != (o_mon.type, o_mon.id):
            p.notes.append(f"OSM: wikidata-Tag an {o_item.type}/{o_item.id}, Denkmal passt zu {o_mon.type}/{o_mon.id}")
        out.append(p)
    return out


GENERIC_LABEL = {"wohnhaus", "wohn wirtschaftsgebäude", "wohn geschäftshaus", "wohn und geschäftshaus", "gebäude",
                 "villa", "stall", "scheune", "nebengebäude", "wirtschaftsgebäude", "hofanlage", "bürohaus",
                 "geschäftshaus", "fachwerkhaus", "mehrfamilienwohnhaus", "doppelwohnhaus", "kirche", "denkmal",
                 "grabmal", "friedhof", "kirchhof", "brücke", "mauer", "einfriedung", "torpfeiler", "speicher"}


def clean_address(a: str) -> str:
    """norm_address, „2 /3“ → „2/3“, „35 - 37“ und „3 -5“ → „35–37“, „3–5“ (Halbgeviertstrich ohne Abstand)."""
    a = re.sub(r"(?<=\d)\s*/\s*(?=\d)", "/", norm_address(a))
    # auch einseitig („3 -5“, Lüneburg Salzstraße am Wasser)
    a = re.sub(r"(\d[a-z]?)\s*[-–]\s*(\d)", r"\1–\2", a) if re.search(r"\d(\s+[-–]\s*|\s*[-–]\s+)\d", a) else a
    return re.sub(r"\s+,\s*", ", ", a)


# Wohn- und Geschäftshäuser heißen wie die vorhandenen niedersächsischen Denkmal-Items „Straße Nr., Ort“
HOUSE_LABEL = {"wohnhaus", "wohn wirtschaftsgebäude", "wohn geschäftshaus", "wohn und geschäftshaus", "gebäude",
               "geschäftshaus", "bürohaus", "fachwerkhaus", "mehrfamilienwohnhaus", "doppelwohnhaus"}


def type_word(mon: Monument, types: dict | None = None) -> str:
    """Bautyp als Wort: aus der Tabelle (de), sonst ohne Klammerzusatz („Kapelle (Bauwerk)“ → „Kapelle“)."""
    t = (types or {}).get(norm(mon.building_type), {}).get("de")
    return t or raw_type(mon)


def raw_type(mon: Monument) -> str:
    """Bautyp des Atlas ohne Klammerzusatz – für Labels genauer als der Tabellenbegriff
    („Erweiterungsbau“ statt „Gebäude“)."""
    return re.sub(r"\s*\(.*\)$", "", mon.building_type).strip()


ABBREV = [(r"\bDom\.\s*", "Domäne "), (r"\bd\.\s+", "der "), (r"^\s*sog\.\s*", "")]
KEEP_ABBREV = {"st.", "hl.", "dr.", "nr."}
# Namen, die eine Anlage meinen („Gut Groß Stöckheim“ für das Herrenhaus) → Label mit Bautyp
COMPLEX_SUFFIXES = ("schule", "gymnasium", "kloster", "friedhof", "bahnhof", "kaserne", "krankenhaus")
COMPLEX_WORDS = {"gut", "rittergut", "domäne", "kloster", "friedhof", "bahnhof", "hof", "schloss", "burg"}


def clean_name(name: str) -> str:
    """Atlasname für ein Label: ohne Anführungszeichen und spitze Klammern, eindeutige Abkürzungen
    ausgeschrieben („Dom.“ → „Domäne“, „sog.“ entfällt)."""
    n = re.sub(r'[<>"\u201c\u201d\u201e]', "", name or "")
    for pat, rep in ABBREV:
        n = re.sub(pat, rep, n)
    return " ".join(n.split())


def abbreviated(name: str) -> bool:
    """Noch abgekürzte Wörter („ehem.“, „Heinrichst.“) oder Kürzel aus Großbuchstaben („WL Mühlengraben“)
    → als Label ungeeignet."""
    return any((w.endswith(".") and len(w) > 2 and w.lower() not in KEEP_ABBREV)
               or re.fullmatch(r"[A-ZÄÖÜ]{2,3}", w) for w in name.split())


def _addr(mon: Monument) -> str:
    return clean_address(mon.addresses[0]) if len(mon.addresses) == 1 else ""


def complex_name(mon: Monument, types: dict | None = None) -> bool:
    """Der Atlasname meint die Anlage, nicht dieses Objekt: „Friedhof Wolfenbüttel“ für das Torhaus,
    „Gut Groß Stöckheim“ für das Herrenhaus, „Pächterwohnhaus Domäne Salzdahlum“ für die Einfriedung."""
    name, word = clean_name(mon.name), raw_type(mon)
    if LAND.key != "ni":  # Länderlisten: jede Zeile benennt das Objekt selbst
        return False
    if not name or not word or norm(word) in norm(name):
        return False
    first = norm(name).split()[0]
    kinds = {k for k in (types or {}) if " " not in k} | set(HOUSE_LABEL) | set(GENERIC_LABEL)
    return first in COMPLEX_WORDS or first.endswith(COMPLEX_SUFFIXES) \
        or any(first.endswith(k) for k in kinds if len(k) >= 4)


PART_WORDS = {"linker", "rechter", "mittlerer", "hinterer", "vorderer", "westlicher", "östlicher", "nördlicher",
              "südlicher", "bauteil", "teil", "flügel", "seitenflügel", "anbau", "nebengebäude", "hintergebäude"}


def part_name(name: str) -> bool:
    """„linker Bauteil“, „Seitenflügel“: Teilbezeichnung, kein Name."""
    return norm(name).split()[0] in PART_WORDS


def address_like(name: str, mon: Monument) -> bool:
    """Atlasname ist nur eine Anschrift („Krumme Straße 20“)."""
    n = norm(name)
    return any(n == norm(a) or n == norm(clean_address(a)) for a in mon.addresses) \
        or bool(re.fullmatch(r"[A-ZÄÖÜ][\w .-]*(straße|str\.|weg|platz|markt|gasse|ring|wall|allee|tor|tore)"
                             r"\s+\d+\s*[a-z]?(\s*[-/]\s*\d+\s*[a-z]?)?", name, re.I))


def own_name(mon: Monument, types: dict | None = None) -> str:
    """Eigenname des Objekts (bereinigt) oder leer: nicht abgekürzt, nicht nur Bautyp/Gattung, nicht der
    Name der Anlage."""
    name = re.sub(r"^ehemalige[nrs]?\s+", "", clean_name(mon.name))  # „ehemaliges Städtisches Armenhaus“
    if LAND.key != "ni":  # Länderlisten: „ehem. Pädagogische Hochschule“ (Niedersachsen: Atlasnamen mit „ehem.“ bleiben aus)
        name = re.sub(r"^ehem\.\s*", "", name)
    name = name[:1].upper() + name[1:]
    if not name or abbreviated(name) or complex_name(mon, types) or part_name(name) or address_like(name, mon):
        return ""
    if norm(name) in GENERIC_LABEL or norm(name) in HOUSE_LABEL \
            or norm(name) in (norm(mon.building_type), norm(raw_type(mon)), norm(type_word(mon, types))):
        return ""
    return name


def label_word(mon: Monument, types: dict | None = None) -> str:
    """Bautyp fürs Label: Atlasbegriff ohne Klammer („Erweiterungsbau“), Schrägstrichformen aus der Tabelle
    („Wohn-/Geschäftshaus“ → „Wohn- und Geschäftshaus“)."""
    word = raw_type(mon)
    return type_word(mon, types) if not word or "/" in word else word


def new_label(mon: Monument, place: str, cat: str = "", types: dict | None = None,
              peers: Counter | None = None, taken: set[str] = frozenset()) -> str:
    """Label einer Neuanlage (Konvention 20.12.2026, Beschreibung „<Bautyp> in <Ortsteil, Gemeinde>, Deutschland“):
    1. Eigenname des Objekts („St. Petrus und Paulus“); ein einzelnes Wort mit Anschrift
       („Landratsamt Bahnhofstraße 11“, „Beamtenwohnhaus Harzstraße 27“), der Name allein wird Alias
    2. sonst die Commons-Kategorie der Listenzeile (`cat`, Ortsklammer entfernt)
    2a. Name meint die Anlage: „<Bautyp> <Anlagenname>“ („Torhaus Friedhof Wolfenbüttel“)
    3. sonst „<Bautyp> <Ort>“ („Kirche Leinde“) – nur wenn spezifisch: kein weiteres Denkmal desselben Bautyps
       im Ort (`peers`: (Bautyp, Ort) → Zahl aller Atlas-Datensätze) und kein Item der Gemeinde heißt so (`taken`)
    4. sonst „<Bautyp> <Anschrift>“ („Torhaus Am Herzogtore 5“, „Wohnhaus Kornmarkt 5“)"""
    if name := own_name(mon, types):  # Ein-Wort-Namen („Landratsamt“, „Beamtenwohnhaus“) mit Anschrift
        return f"{name} {_addr(mon)}" if " " not in name and _addr(mon) else name
    cat = re.sub(rf"\s*\({re.escape(place)}\)$", "", cat) if cat else ""
    # Kategorie eines Ortsteils („Moorsee“, „Gaarden-Süd und Kronsburg“) ist kein Objektname
    if cat and not address_like(cat, mon) and norm(cat) not in {norm(place), norm(mon.area)} \
            and not norm(cat).startswith(norm(place) + " "):
        return cat
    word = label_word(mon, types)
    if not word and mon.name.strip():  # ohne Bautyp (Länderlisten): Bezeichnung mit Anschrift, nie nur der Ort
        return " ".join(x for x in (clean_name(mon.name), _addr(mon)) if x)
    if complex_name(mon, types) and word:  # „Torhaus Friedhof Wolfenbüttel“, „Herrenhaus Gut Groß Stöckheim“
        return f"{word} {clean_name(mon.name)}"
    short = f"{word} {place}" if word else place
    if (peers or Counter()).get((norm(raw_type(mon)), place), 1) <= 1 and norm(short) not in taken:
        return short
    addr = _addr(mon)
    return f"{word} {addr}" if word and addr else short


def type_peers(monuments, place_fn, gemeinde: str = "") -> Counter:
    """(Bautyp, Ort) → Zahl der Einzeldenkmale im Atlas; place_fn(Monument) → Ortsname. Mit `gemeinde` zählen
    unter (Bautyp, Gemeinde) alle Denkmale der Gemeinde, auch die in Ortsteilen: „Kopfsteinpflaster
    Braunschweig“ ist nicht spezifisch, wenn es in Ortsteilen weitere gibt."""
    c = Counter((norm(raw_type(m)), place_fn(m)) for m in monuments if not m.is_group)
    if gemeinde:
        for m in monuments:
            if not m.is_group and place_fn(m) != gemeinde:
                c[(norm(raw_type(m)), gemeinde)] += 1
    return c


def unique_labels(entries: list[tuple[Monument, str]], types: dict, taken: set[str] = frozenset(),
                  cats: dict[str, str] | None = None, peers: Counter | None = None) -> dict[str, str]:
    """Labels für Neuanlagen (siehe new_label). Eindeutig muss Label + Beschreibung sein; bleibt bei gleichem
    Label, Bautyp und Ort ein Doppel, kommt die Anschrift dazu, sonst der Atlasname bzw. die ADABweb-ID in Klammern.
    `cats` (ADABweb-ID → Commons-Kategorie) dient Objekten ohne Eigennamen als Label, wenn die Kategorie
    nur zu diesem Vorschlag gehört oder den Bautyp nennt. `taken`: normalisierte Labels vorhandener Items.
    entries: [(Monument, Ortsname)] → {ADABweb-ID: Label}"""
    cats = cats or {}
    n_cat = Counter(cats.values())
    mons = {m.adabweb_id: m for m, _ in entries}
    use_cat = {mid: c for mid, c in cats.items() if c and export.qs_safe(c) and mid in mons
               and (n_cat[c] == 1 or norm(raw_type(mons[mid])) in norm(c))}
    peers = peers if peers is not None else type_peers(mons.values(), lambda m: dict(
        (x.adabweb_id, p) for x, p in entries)[m.adabweb_id])
    base = {m.adabweb_id: new_label(m, place, use_cat.get(m.adabweb_id, ""), types, peers, taken)
            for m, place in entries}
    key = {m.adabweb_id: (norm(base[m.adabweb_id]), norm(type_word(m, types)), place) for m, place in entries}
    count = Counter(key.values())
    out = {}
    for m, _ in entries:
        lab = base[m.adabweb_id]
        if count[key[m.adabweb_id]] > 1:
            addr, extra = _addr(m), clean_name(m.name)
            if addr and norm(addr) not in norm(lab):  # „Hofbeamtenhaus Kanzleistraße 3“
                lab = f"{lab} {addr}"
            elif extra and norm(extra) not in norm(lab):
                lab = f"{lab} ({extra})"
            else:
                lab = f"{lab} ({m.adabweb_id})"
        out[m.adabweb_id] = lab
    return out


def create_block(mon: Monument, row, types: dict, place_qid: str, place: str, gemeinde: str,
                 commons: dict[str, str], group_q: str, date: str, sitelink_ok: bool, label: str = "",
                 osm_obj=None, cat_ok: bool = True) -> list[str]:
    """cat_ok=False: die Commons-Kategorie der Listenzeile meint die ganze Anlage (mehrere Vorschläge teilen
    sie, Bautyp nicht im Namen) → kein P373."""
    t = types.get(norm(mon.building_type), {})
    ort = place if place == gemeinde else f"{place}, {gemeinde}"
    label = label or new_label(mon, place, types=types)
    desc = f"{t.get('de') or mon.building_type or 'Baudenkmal'} in {ort}, Deutschland"
    info = (f"## {mon.adabweb_id} {mon.name or '(ohne Name)'} – {', '.join(mon.addresses) or 'ohne Adresse'} – "
            f"{mon.building_type}")
    if not t.get("qid"):
        info += " – Bautyp ohne QID (config/denkmal_typen.yaml), P31 fehlt"
    lines = ["CREATE"]
    if export.qs_safe(label):
        lines.append(f"LAST|Lde|{_s(label)}")
    if export.qs_safe(desc):
        lines.append(f"LAST|Dde|{_s(desc)}")
    # Alias: Atlasname, wenn er dieses Objekt meint (nicht die Anlage) und mehr als der Bautyp ist
    # Alias in Atlasschreibweise (Abkürzungen bleiben), nur Klammern/Anführungszeichen und „sog.“ entfernt
    alias = " ".join(re.sub(r'^sog\.\s*', "", re.sub(r'[<>"\u201c\u201d\u201e]', "", mon.name or "").strip()).split())
    if alias and not complex_name(mon, types) and norm(clean_name(alias)) != norm(label) \
            and (own_name(mon, types) or abbreviated(clean_name(alias))) and export.qs_safe(alias):
        lines.append(f"LAST|Ade|{_s(alias)}")
    if t.get("qid"):
        lines.append(f"LAST|P31|{t['qid']}")
    lines += ["LAST|P17|Q183", f"LAST|P131|{place_qid}{reference(mon.adabweb_id, date)}"]
    if mon.point:
        lines.append(f"LAST|P625|{coord(mon.point)}{reference(mon.adabweb_id, date, 'P625')}")
    if a := address_value(mon, gemeinde):
        lines.append(f"LAST|P6375|de:{_s(a)}{reference(mon.adabweb_id, date)}")
    if LAND.id_prop and not mon.adabweb_id.startswith("wp-"):
        lines.append(f"LAST|{LAND.id_prop}|{_s(mon.adabweb_id)}")
    lines.append(heritage_line("LAST", mon, types, date))
    if group_q:
        lines.append(f"LAST|P361|{group_q}{reference(mon.adabweb_id, date)}")
    if y := single_year(mon.dating):
        lines.append(f"LAST|P571|+{y}-00-00T00:00:00Z/9{reference(mon.adabweb_id, date)}")
    if row and row.bild and (f := commons.get("File:" + row.bild)) and export.qs_safe(f):
        lines.append(f"LAST|P18|{_s(f)}")
    if row and row.commonscat and (c := commons.get("Category:" + row.commonscat)) and export.qs_safe(c) \
            and cat_ok:
        lines.append(f"LAST|P373|{_s(c)}")
    if row and row.artikel and sitelink_ok and export.qs_safe(row.artikel):
        lines.append(f"LAST|Sdewiki|{_s(row.artikel)}")
    if osm_obj is not None:
        if osm_obj.wikidata:  # OSM kennt schon ein Item → vermutlich Dublette, keine OSM-Zeile
            info += f" – OSM {osm_obj.type}/{osm_obj.id} verweist auf {osm_obj.wikidata}"
        else:
            lines.append(osm_line("LAST", osm_obj))
    return [info] + ["#" + x for x in lines]


def deferred(mon: Monument, types: dict, has_article: bool) -> bool:
    """Zurückgestellt (eigene Datei): Bautyp mit `zurueckstellen: true` (Wohnhäuser, Gastronomie), außer es gibt
    einen Wikipedia-Artikel."""
    return not has_article and types.get(norm(mon.building_type), {}).get("zurueckstellen", False)


def create_dupe(mon: Monument, cat: str, taken_q: dict[str, str], cat_q: dict[str, str], items: dict) -> str:
    """Hinweis, wenn ein Neuanlage-Vorschlag vermutlich schon ein Item hat – oft eins ohne Koordinate, das räumlich
    nicht gefunden wird: gleicher Name in der Gemeinde oder dieselbe Commons-Kategorie (Celle Q106693480
    „Garnison-Kirche“, Kategorie „Garnison-Kirche (Celle)“, Denkmal „Garnisonskirche“)."""
    if mon.name.strip() and (dq := taken_q.get(norm(clean_name(mon.name)))):
        return f" – Item gleichen Namens: {dq} {items[dq].label}, vermutlich Dublette"
    if cat and (dq := cat_q.get(cat)):
        return f" – Commons-Kategorie {cat} an {dq} {items[dq].label}, vermutlich Dublette"
    return ""


def create_candidates(matches: list[Match], monuments: dict[str, Monument], rows: dict[str, list],
                      commons: dict[str, str], article_items: dict[str, str]) -> list[tuple[str, object, bool]]:
    """Einzeldenkmale ohne Item mit Bild (auf Commons vorhanden) oder Artikel ohne Item → (ID, Zeile, Sitelink)."""
    out = []
    for m in matches:
        mon = monuments.get(m.id)
        if m.status != "kein_item" or not mon or mon.is_group:
            continue
        rs = rows.get(m.id, [])
        # Abschnittslinks („Salzdahlum#Kloster …“) sind kein eigener Artikel
        art = next((r for r in rs if r.artikel and "#" not in r.artikel and r.artikel not in article_items), None)
        img = next((r for r in rs if r.bild and ("File:" + r.bild) in commons), None)
        if art or img:
            out.append((m.id, art or img, bool(art)))

    def prio(x):
        t = norm(monuments[x[0]].building_type + " " + monuments[x[0]].name)
        return (0 if any(w in t for w in CREATE_FIRST) else 1, x[0])

    return sorted(out, key=prio)


# --- Ausgabe ------------------------------------------------------------------------------------
REPORT_COLS = ["id", "status", "stufe", "qid", "label_wikidata", "abstand_m", "gruende", "name_atlas", "adresse",
               "ortsteil", "bautyp", "rechtsstatus", "datierung", "gruppe", "vorschlaege", "hinweise", "atlas_url"]


def write_report(matches, monuments, items, props_by_id, path: Path) -> None:
    by_uuid = {m.uuid: k for k, m in monuments.items()}
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=REPORT_COLS, delimiter=";")
        w.writeheader()
        for m in matches:
            mon = monuments[m.id]
            p = props_by_id.get(m.id)
            w.writerow({"id": m.id, "status": m.status, "stufe": m.stage, "qid": m.qid,
                        "label_wikidata": items[m.qid].label if m.qid in items else "",
                        "abstand_m": "" if m.distance is None else f"{m.distance:.0f}",
                        "gruende": "; ".join(m.reasons), "name_atlas": mon.name, "adresse": " | ".join(mon.addresses),
                        "ortsteil": mon.area, "bautyp": mon.building_type, "rechtsstatus": mon.legal_state,
                        "datierung": mon.dating, "gruppe": ", ".join(by_uuid.get(u, u) for u in mon.group_uuids),
                        "vorschlaege": ", ".join(p.lines) if p else "", "hinweise": "; ".join(p.notes) if p else "",
                        "atlas_url": mon.url})


def qs_groups(props: list[Proposal], status: set[str], prop: str) -> list[list[str]]:
    return [p.lines[prop] for p in props if p.status in status and prop in p.lines]


def check_blocks(props: list[Proposal], matches: dict[str, Match], monuments, items) -> list[list[str]]:
    out = []
    for p in props:
        if p.status != "pruefen":
            continue
        m, mon = matches[p.id], monuments[p.id]
        info = (f"## {p.id} {mon.name} ({', '.join(mon.addresses) or 'ohne Adresse'}) ↔ {p.qid} "
                f"{items[p.qid].label} – {m.stage}"
                + (f", {m.distance:.0f} m" if m.distance is not None else "")
                + (f" – {'; '.join(m.reasons)}" if m.reasons else ""))
        lines = [x for k, v in p.lines.items() if k != "P131-ortsteil" for x in v]
        out.append([info] + ["#" + x for x in lines])
    return out


def write_summary(s: dict, path: Path) -> None:
    L = [f"# Baudenkmale {s['gemeinde']} ({s['gemeinde_qid']}) – {s['date']}", "",
         f"Quelle der IDs: {s['seiten']} Wikipedia-Seiten, {s['zeilen']} Zeilen; Denkmalatlas: {s['datensaetze']} "
         f"Datensätze (davon {s['gruppen']} Gruppen), ohne Datensatz {len(s['fehlend'])}.", "",
         "| Status | IDs |", "|---|---:|"]
    L += [f"| {k} | {v} |" for k, v in sorted(s["status"].items())]
    L += ["", "Stufen der Zuordnung:", ""] + [f"- {k}: {v}" for k, v in sorted(s["stufen"].items())]
    L += ["", "| Vorschlag | sicher/vorhanden | pruefen |", "|---|---:|---:|"]
    L += [f"| {k} | {v.get('sicher', 0)} | {v.get('pruefen', 0)} |" for k, v in sorted(s["vorschlaege"].items())]
    L += ["", f"Neuanlage-Vorschläge (nur mit Bild oder Artikel): {s['neuanlage']}, dazu zurückgestellt "
          f"(Wohnhäuser, Gastronomie – config/denkmal_typen.yaml `zurueckstellen`): {s['zurueckgestellt']}",
          f"OSM: {s['osm']['objekte']} Objekte; Kennung zugeordnet zu {s['osm']['items']} Items (wikidata-Tag) "
          f"und {s['osm']['denkmale']} Denkmalen (heritage:ref oder Fläche + Anschrift)",
          f"Bautypen ohne QID (config/denkmal_typen.yaml): {s['typen_ohne_qid']}", ""]
    if s["fehlend"]:
        L += ["IDs ohne Datensatz im Denkmalatlas: " + ", ".join(s["fehlend"]), ""]
    L += ["Dateien:", ""] + [f"- `{f}`" for f in s["files"]]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


# --- Lauf ----------------------------------------------------------------------------------------
def _coords(wd, qids, batch: int = 300) -> dict[str, tuple[float, float]]:
    from .sources.wikidata import _chunks, _strip

    out = {}
    for chunk in _chunks(sorted(set(qids)), batch):
        rows = wd.query(f"SELECT ?item ?loc WHERE {{ VALUES ?item {{ {' '.join('wd:' + q for q in chunk)} }} "
                        f"?item wdt:P625 ?loc . }}")
        for r in rows:
            p = geo.parse_wkt_point(r["loc"])
            if p:
                out.setdefault(_strip(r["item"]), p)
    return out


def load_items(wd, gemeinde_qid: str, center: tuple[float, float], radius_km: float, extra: set[str]) -> dict[str, Item]:
    from .sources.wikidata import _strip

    rows = wd.query(f"""SELECT ?item ?loc WHERE {{ SERVICE wikibase:around {{ ?item wdt:P625 ?loc .
  bd:serviceParam wikibase:center "Point({center[1]} {center[0]})"^^geo:wktLiteral ; wikibase:radius "{radius_km:.1f}" }} }}""")
    pts = {}
    for r in rows:
        p = geo.parse_wkt_point(r["loc"])
        if p:
            pts.setdefault(_strip(r["item"]), p)
    rows = wd.query(f"SELECT DISTINCT ?item WHERE {{ {{ ?item wdt:P131 wd:{gemeinde_qid} }} UNION "
                    f"{{ ?item wdt:P131/wdt:P131 wd:{gemeinde_qid} }} }}")
    qids = set(pts) | {_strip(r["item"]) for r in rows} | set(extra)
    missing = qids - set(pts)
    pts.update(_coords(wd, missing))
    ent = wd.entities(qids, ITEM_PROPS, languages="de|mul|en")
    items = {q: Item(q, e["labels"], e["claims"], pts.get(q)) for q, e in ent.items()}
    classes = {c for it in items.values() for c in it.claims.get("P31", [])}
    allowed = set()
    for root in ALLOWED_ROOTS:
        allowed |= wd.subclasses_of(classes, root)
    org = wd.subclasses_of(classes, ORG_ROOT)
    for it in items.values():
        p31 = set(it.claims.get("P31", []))
        it.allowed = bool(p31 & allowed)
        # Einrichtung nur bei einer Klasse, die Organisation und nicht zugleich Bauwerk ist
        # („Zeughaus“ ist in Wikidata beides, „Forschungsbibliothek“ nur Organisation)
        it.org = bool(p31 & (org - allowed))
        it.ensemble = bool(p31 & ENSEMBLE)
    log.info("Wikidata: %d Kandidaten (%d Bauwerk/Denkmal, %d Einrichtungen)", len(items),
             sum(i.allowed for i in items.values()), sum(i.org for i in items.values()))
    return items


def load_ortsteile(wd, gemeinde_qid: str, names: set[str] | None = None, gemeinde_label: str = "") -> dict[str, str]:
    """Normalisierter Ortsteilname → QID (Items mit P131 = Gemeinde und Siedlungs-/Ortsteilklasse); names:
    nur diese Namen (z. B. die Ortsteile der Denkmaldatensätze), None = alle."""
    from .sources.wikidata import _strip

    # erst direkt unter der Gemeinde, dann unter ihren Stadtbezirken (Hannover: Stadtteil → Stadtbezirk → Stadt)
    out: dict[str, str] = {}
    wanted = None if names is None else {norm(n) for n in names}
    for path in ("wdt:P131", "wdt:P131/wdt:P131"):
        rows = wd.query(f"""SELECT ?item ?l ?c WHERE {{ ?item {path} wd:{gemeinde_qid} ; wdt:P31 ?c ; rdfs:label ?l .
  FILTER(LANG(?l) IN ("de", "mul")) }}""")
        classes = {_strip(r["c"]) for r in rows}
        ok = set()
        for root in SETTLEMENT_ROOTS:
            ok |= wd.subclasses_of(classes, root)
        found: dict[str, set[str]] = defaultdict(set)
        for r in rows:
            if _strip(r["c"]) in ok:
                key = norm(re.sub(r"\s*\(.*\)$", "", r["l"]))
                for k in {key, key.removeprefix(norm(gemeinde_label) + " ")} if gemeinde_label else {key}:
                    if wanted is None or k in wanted:  # Hamburg: „Hamburg-Altstadt“ ↔ Liste „Altstadt“
                        found[k].add(_strip(r["item"]))
        for k, v in found.items():
            if len(v) == 1:
                out.setdefault(k, next(iter(v)))
    return out


def without_core(ortsteile: dict[str, str], gemeinde: str) -> dict[str, str]:
    """Ein Ortsteil-Item mit dem Namen der Gemeinde (Kernstadt) zählt nicht: dort gilt P131 = Gemeinde."""
    return {k: v for k, v in ortsteile.items() if k != norm(gemeinde)}


def land_of(wd, gemeinde_qid: str) -> Land:
    """Bundesland der Gemeinde (P131-Kette); unterstützt: Niedersachsen, Schleswig-Holstein, Saarland."""
    from .sources.wikidata import _strip

    if gemeinde_qid in LAENDER:  # Stadtstaat (Hamburg)
        return LAENDER[gemeinde_qid]
    vals = " ".join("wd:" + q for q in LAENDER)
    rows = wd.query(f"SELECT ?l WHERE {{ wd:{gemeinde_qid} wdt:P131+ ?l . VALUES ?l {{ {vals} }} }}")
    found = {_strip(r["l"]) for r in rows}
    if len(found) != 1:
        raise SystemExit(f"{gemeinde_qid}: Bundesland nicht unterstützt (nur Niedersachsen, Schleswig-Holstein, Saarland, Hamburg)")
    return LAENDER[found.pop()]


def set_land(land: Land) -> None:
    global LAND
    LAND = land
    WIKI_URL.clear()


def run(client, gemeinde_qid: str = "Q4122", teile: tuple[str, ...] = ("denkmale", "glam"), osm: bool = True,
        neuanlage: bool = True, ids_from: str = "auto") -> dict:
    """teile: denkmale, glam. Schreibt QuickStatements und Berichte nach out/<datum>/."""
    from .sources.wikidata import Wikidata

    wd = Wikidata(client, patient=True)
    date = export.today()
    g = wd.entities([gemeinde_qid], ["P625"], languages="de")[gemeinde_qid]
    gemeinde = g["labels"]["de"]
    set_land(land_of(wd, gemeinde_qid))
    s: dict = {"gemeinde": gemeinde, "date": date, "files": [], "land": LAND.key}
    ortsteile, buildings = None, []
    if "denkmale" in teile:
        s.update(run_denkmale(client, wd, gemeinde_qid, gemeinde, date, osm, neuanlage, ids_from))
        ortsteile, buildings = s.pop("_ortsteile"), s.pop("_buildings")
    if "glam" in teile:
        from . import glam_gemeinde

        if ortsteile is None:
            ortsteile = without_core(load_ortsteile(wd, gemeinde_qid, gemeinde_label=gemeinde), gemeinde)
        try:
            files, gs = glam_gemeinde.run(client, wd, gemeinde_qid, gemeinde, ortsteile, buildings, date)
        except requests.RequestException as exc:  # ISIL-Server ausgelastet: Denkmal-Teil nicht verwerfen
            log.warning("GLAM-Teil für %s übersprungen: %s (später mit --teile glam nachholen)", gemeinde_qid, exc)
            s["glam"] = {"fehler": str(exc)}
        else:
            s["glam"] = gs
            s["files"] = s["files"] + [p.name for p in files]
    return s


# --- Länderlisten ohne Denkmalatlas ------------------------------------------------------------------
SH_CRITERIA = {"geschichtlich": "Geschichtliche Bedeutung", "künstlerisch": "Künstlerische Bedeutung",
               "städtebaulich": "Städtebauliche Bedeutung", "wissenschaftlich": "Wissenschaftliche Bedeutung"}


# Typen, die als Wortende den Bautyp tragen („Lutherkirche“, „Wasserturm“); nicht „Garten“ (Kindergarten) oder
# „Torhaus“ (Kontorhaus)
SUFFIX_TYPES = {"kirche", "kapelle", "denkmal", "brücke", "turm", "mühle", "bahnhof", "friedhof", "schule", "brunnen",
                "wasserturm", "kriegerdenkmal", "ehrenmal", "villa", "speicher", "gehöft", "halle", "hof"} - {"hof", "halle"}


def head_phrase(name: str) -> str:
    """Kopf der Bezeichnung, der das Objekt benennt: nach einem Doppelpunkt („Marineschule: Maschinenhalle I“),
    ohne „ehem.“ und ohne Zusätze ab „mit“, „der“, „des“, „für“, „und“, Klammer oder Komma
    („ehem. Pastorat der Petrus-Kirche“ → „Pastorat“, „Fahrzeughalle mit Wasserturm“ → „Fahrzeughalle“)."""
    n = name.split(":", 1)[1] if ":" in name else name
    n = re.sub(r"^\s*(ehem\.|ehemalige[nrs]?)\s*", "", n, flags=re.I)
    # „Wohn- und Geschäftshaus“: „und“ nach Bindestrich trennt nicht
    return re.split(r"(?<!-)\s+(?:mit|der|des|für|und|am|an|im|in|zum|zur|vom)\s+|[(,;]", n, maxsplit=1)[0].strip()


def type_from_name(name: str, types: dict) -> str:
    """Bautyp aus dem Kopf der Bezeichnung (head_phrase): längster Typname aus denkmal_typen.yaml, der als Wort
    vorkommt oder – ab 6 Buchstaben – ein Wort beendet („Lutherkirche“ → Kirche). Beschreibungswörter („Gebäude“
    für Werkhalle) zählen nicht. → Typname wie in der Datei; ohne Treffer leer (dann kein P31)."""
    n = norm(head_phrase(name))
    best, out = "", ""
    for k, v in types.items():
        if n and n == norm(v.get("de", "")) and len(n) > len(best):  # „Wohn- und Geschäftshaus“ ↔ Wohn-/Geschäftshaus
            best, out = n, v.get("name") or k
            continue
        if len(k) <= len(best):
            continue
        if re.search(rf"(^| ){re.escape(k)}( |$)", n) or (k in SUFFIX_TYPES and re.search(rf"\w{re.escape(k)}( |$)", n)):
            best, out = k, v.get("name") or k
    return out


def hh_type(typ: str, types: dict) -> str:
    """Hamburg: Spalte „Typ“ ohne Zusätze („Etagenhaus (mit Laden)“, „Siedlungsbau, Reihenhaus“ → erster Teil);
    bekannter Typ oder Typ aus dem Wortende („Lutherkirche“), sonst der Typ selbst (erscheint dann in der
    Zusammenfassung unter „Bautypen ohne QID“)."""
    t = re.sub(r"\s*\(.*?\)", "", typ.replace("&nbsp;", " ")).split(",")[0].split(";")[0].strip()
    if not t:
        return ""
    return (types[norm(t)].get("name") or t) if norm(t) in types else (type_from_name(t, types) or t)


def _area(row, gemeinde: str) -> str:
    if row.ortsteil:
        return row.ortsteil
    rest = row.page.split(" in ", 1)[1] if " in " in row.page else ""
    if rest.startswith(gemeinde + "-"):  # „Liste der Kulturdenkmale in Kiel-Altstadt“, „… Hamburg-Eimsbüttel (Ost)“
        return re.sub(r"\s*\(.*\)$", "", rest[len(gemeinde) + 1:])
    if rest and rest != gemeinde:  # „Liste der Baudenkmäler in Burbach (Saarbrücken)“
        return re.sub(r"\s*\(.*\)$", "", rest)
    # Übersichtsseite: Abschnitte sind Ortsteile (Saarland); in Schleswig-Holstein Denkmalarten
    return "" if re.match(r"(Sachgesamt|Mehrheit|Bauliche|Gründenkmal)", row.section) else row.section


def _sh_info(text: str, key: str) -> str:
    m = re.search(rf"\*[ \t]*{key}:[ \t]*([^\n]*)", text)  # leerer Wert: nicht in die nächste Zeile lesen
    return m.group(1).strip() if m else ""


def monuments_from_rows(rows, land: str, gemeinde: str, types: dict) -> tuple[dict[str, Monument], list]:
    """Listenzeilen (Schleswig-Holstein, Saarland) → Denkmale ohne Fläche. ID: Objektnummer der Liste; ohne
    Nummer (Saarland) ein Schlüssel „wp-…“ aus Seite, Name und Anschrift, der nie in Wikidata geschrieben wird.
    Gruppen: Abschnitte „Sachgesamtheiten“/„Mehrheit von baulichen Anlagen“ bzw. Name „Ensemble …“; Teile über
    „Denkmaltyp: …, Sachgesamtheit: <Name>“ oder „Teil der Sachgesamtheit <Nummer>“."""
    import hashlib

    from .sources.wplisten import _plain

    mons: dict[str, Monument] = {}
    kept = []
    for r in rows:
        mid = r.id or "wp-" + hashlib.sha1(f"{r.page}|{r.name}|{r.adresse}".encode()).hexdigest()[:10]
        r.id = mid
        kept.append(r)
        if mid in mons:
            continue
        name = r.name
        group = bool(re.search(r"sachgesamtheit|mehrheit", r.section, re.I)) if land == "sh" else name.startswith("Ensemble")
        if land == "sl":
            name = re.sub(r"^Ensemble\s+", "", name)
        first = _plain(r.beschreibung.split("\n")[0])
        dating = r.datierung or (first.split(";")[1].split(",")[0].strip() if land == "sh" and ";" in first else "")
        rel = [SH_CRITERIA[x.strip().lower()] for x in _sh_info(r.beschreibung, "Begründung").split(",")
               if x.strip().lower() in SH_CRITERIA] if land == "sh" else []
        mons[mid] = Monument(mid, mid, name=name, addresses=[r.adresse] if r.adresse else [], joint_community=gemeinde,
                             area=_area(r, gemeinde),
                             building_type=hh_type(_sh_info(r.beschreibung, "Typ"), types) if land == "hh"
                             else type_from_name(name, types),
                             legal_state="Gruppe baulicher Anlagen" if group else "Einzeldenkmal", relevance=rel,
                             dating=dating, point=(r.lat, r.lon) if r.lat and r.lon else None,
                             link="https://de.wikipedia.org/wiki/" + r.page.replace(" ", "_"))
        WIKI_URL[mid] = mons[mid].link
    # Teile → Gruppen (Schleswig-Holstein; Hamburg über die Ensemble-Nummer)
    groups = {norm(m.name): mid for mid, m in mons.items() if m.is_group}
    for r in kept:
        if land == "hh":
            gid = _sh_info(r.beschreibung, "Ensemble")
            if gid in mons and gid != r.id and mons[gid].is_group and gid not in mons[r.id].group_uuids:
                mons[r.id].group_uuids.append(gid)
            continue
        info = _plain(_sh_info(r.beschreibung, "Denkmaltyp"))
        g = re.search(r"Teil der (?:Sachgesamtheit|Mehrheit von baulichen Anlagen)\s+(\d+)", info)
        gid = g.group(1) if g else groups.get(norm(re.sub(r"^.*?(?:Sachgesamtheit|Mehrheit von baulichen Anlagen):\s*",
                                                        "", info))) if ":" in info else None
        if gid and gid in mons and gid != r.id and gid not in mons[r.id].group_uuids and not mons[r.id].is_group:
            mons[r.id].group_uuids.append(gid)
    return mons, kept


# Beiwerk: eine Listenzeile mit Eigennamen („Diakonisches Werk“) meint nicht das unbenannte Portal an der Anschrift
MINOR_TYPES = OPEN_SPACE | {"portal", "portikus", "fassade", "vorgarten", "nebengebäude", "stall", "scheune",
                            "wirtschaftsgebäude", "garage", "toranlage", "gartenpavillon", "waschhaus", "keller",
                            "hinterhaus", "hintergebäude", "seitenflügel", "brunnen", "freitreppe", "innenhof", "uhr"}


def assign_rows(rows, mons: dict[str, Monument], types: dict | None = None, max_m: float = 60.0) -> int:
    """Listenzeilen ohne ADABweb-ID einem Atlas-Datensatz mit gleicher Anschrift zuordnen (setzt row.id,
    liefert die Zahl der Zuordnungen). Ohne Hausnummer nur bei verwandtem Namen (Braunschweig 21.12.2026: „Zaun am
    Inselwallpark“ war sonst der Brücke am Inselwall zugeordnet), mit Hausnummer nicht gegen einen anderen Namen. Nennt die Zeile nur einen Bautyp („Wohnhaus“, „Einfriedung“), muss er zum
    Datensatz passen. Bei mehreren Einzeldenkmalen entscheidet gleicher Name oder Bautyp, sonst das deutlich
    nächste innerhalb `max_m`. Gruppen nur ohne Einzeldenkmal an der Anschrift. Unabhängig von der Reihenfolge:
    beanspruchen mehrere Zeilen denselben Datensatz, gilt nur eine mit passendem Namen/Bautyp, sonst keine."""
    by_addr: dict[str, list[Monument]] = defaultdict(list)
    for m in mons.values():
        for a in m.addresses:
            by_addr[norm_addr(clean_address(a))].append(m)
    explicit = {r.id for r in rows if r.id}
    known = set(types or {}) | {norm(m.building_type) for m in mons.values()} - {""}

    def fits(r, m) -> bool:
        """gleicher Name oder Bautyp"""
        return bool(norm(r.name)) and norm(r.name) in (norm(clean_name(m.name)), norm(m.building_type), norm(raw_type(m)))

    def related(r, m, addr: str) -> bool:
        """Zeilenname und Atlas-Datensatz teilen ein kennzeichnendes Wort (nicht aus der Anschrift) oder die Zeile
        nennt den Bautyp: „Denkmal für Franz Abt“ ↔ „Denkmal Franz Abt“, „Grünanlage Hohetorwall“ ↔ Grünanlage."""
        a = set(norm(r.name).split())
        words = {w for w in a & set(norm(clean_name(m.name)).split()) if len(w) >= 4}
        flat = [norm(x).replace("st ", "").replace(" ", "") for x in (r.name, clean_name(m.name))]
        return fits(r, m) or norm(raw_type(m)) in a or bool(
            words - STOP - GENERIC_WORDS - set(norm_addr(addr).split())) or (
            all(flat) and SequenceMatcher(None, *flat).ratio() >= 0.75)  # „Leisewitz-Haus“ ↔ „Leisewitzhaus“

    claims: dict[str, list] = defaultdict(list)
    for r in rows:
        addr = re.sub(r"\s*\(.*?\)", "", r.adresse)
        if r.id or not addr:
            continue
        cands = [m for m in by_addr.get(norm_addr(clean_address(addr)), []) if m.adabweb_id not in explicit]
        cands = [m for m in cands if not m.is_group] or cands
        if norm(r.name) in known:
            cands = [m for m in cands if fits(r, m)]
        elif not has_number(addr):  # nur Straße/Platz: dort steht vieles, ohne passenden Namen keine Zuordnung
            cands = [m for m in cands if related(r, m, addr)]
        else:  # Hausnummer: der Datensatz darf keinen anderen Eigennamen tragen; Zeile heißt oft wie die Anschrift
            cands = [m for m in cands if related(r, m, addr) or address_like(r.name, m)
                     or (norm(clean_name(m.name)) in ("", norm(raw_type(m))) and norm(raw_type(m)) not in MINOR_TYPES)]
        same = [m for m in cands if fits(r, m)]
        pick = same[0] if len(same) == 1 else cands[0] if len(cands) == 1 else None
        if pick is None and cands and r.lat is not None and r.lon is not None:
            near = sorted((geo.distance_m((r.lat, r.lon), m.point), m.adabweb_id) for m in same or cands if m.point)
            if near and near[0][0] <= max_m and (len(near) == 1 or near[1][0] - near[0][0] > 10):
                pick = mons[near[0][1]]
        if pick:
            claims[pick.adabweb_id].append(r)
    n = 0
    for mid, rs in claims.items():
        good = rs if len(rs) == 1 else [r for r in rs if fits(r, mons[mid])]
        if len(good) == 1:
            good[0].id = mid
            n += 1
    return n


def run_denkmale(client, wd, gemeinde_qid: str, gemeinde: str, date: str, osm: bool, neuanlage: bool,
                 ids_from: str = "auto") -> dict:
    from .sources import wplisten

    center = _coords(wd, [gemeinde_qid]).get(gemeinde_qid)
    types = load_types()

    if LAND.key != "ni":
        rows, pages = wplisten.fetch_land(client, gemeinde, LAND.key)
        mons, rows = monuments_from_rows(rows, LAND.key, gemeinde, types)
        missing: list[str] = []
        from .sources import osm as osm_src

        osm_objs = osm_src.fetch_objects(client, gemeinde_qid) if osm else []
        osm_links: dict[str, str] = {}  # heritage:ref in OSM ist dort keine geprüfte Objektnummer
        rows_by_id: dict[str, list] = defaultdict(list)
        for r in rows:
            rows_by_id[r.id].append(r)
        log.info("Listen: %d Denkmale (%d Gruppen), %d mit Nummer", len(mons), sum(m.is_group for m in mons.values()),
                 sum(not k.startswith("wp-") for k in mons))
    else:
        rows, rows_by_id, mons, missing, osm_objs, osm_links, pages = _load_ni(client, gemeinde_qid, gemeinde, types,
                                                                              osm, ids_from)
    return _run_rest(client, wd, gemeinde_qid, gemeinde, date, osm, neuanlage, center, types, rows, rows_by_id, mons,
                     missing, osm_objs, osm_links, pages)


def _load_ni(client, gemeinde_qid, gemeinde, types, osm, ids_from):
    from .sources import denkmalatlas, wplisten

    rows, group_ids, pages = wplisten.fetch(client, gemeinde, wplisten.article_title(client, gemeinde_qid))
    if not rows and not group_ids:
        log.warning("Keine Wikipedia-Liste für %s gefunden", gemeinde)
    # Startliste: Wikipedia-Listen; fehlt mehr als 10 % der Zeilen die ID (Braunschweig 95 %, Hannover 25 %),
    # zusätzlich der OAI-Vollabzug des Denkmalatlas, gefiltert auf die Gemeinde
    use_oai = ids_from == "oai" or (ids_from == "auto" and sum(not r.id for r in rows) > len(rows) / 10)
    from .sources import osm as osm_src

    # vor dem Laden: OSM kennt auch IDs, die in den Listen fehlen (z. B. St. Trinitatis)
    osm_objs = osm_src.fetch_objects(client, gemeinde_qid) if osm else []
    osm_links = osm_src.parse_links(osm_objs)
    mons, missing = denkmalatlas.load(client, sorted({r.id for r in rows if r.id} | set(group_ids) | set(osm_links)))
    if use_oai:
        records = denkmalatlas.harvest_oai(client, config.DATA_DIR / "denkmalatlas" / "oai_dc.json")
        known = {m.uuid for m in mons.values()}
        alt, kreis = denkmalatlas.altgemeinden(client, records, gemeinde)
        more = denkmalatlas.load_uuids(client, [u for u in denkmalatlas.oai_uuids(records, gemeinde, alt, kreis)
                                                if u not in known])
        more = {k: m for k, m in more.items() if place_key(m.joint_community) == place_key(gemeinde)}
        mons.update(more)
        log.info("Denkmalatlas OAI: %d Datensätze der Gemeinde dazu", len(more))
        open_rows = sum(not r.id for r in rows)
        n = assign_rows(rows, mons, types)
        log.info("Listenzeilen ohne ID über die Anschrift zugeordnet: %d von %d", n, open_rows)
    former = {k for k, m in mons.items() if m.is_former}
    if former:
        log.info("Ehemalige Denkmale ausgelassen: %d", len(former))
        mons = {k: m for k, m in mons.items() if k not in former}
    rows = [r for r in rows if r.id]
    rows_by_id: dict[str, list] = defaultdict(list)
    for r in rows:
        rows_by_id[r.id].append(r)
    log.info("Denkmalatlas: %d Datensätze, %d ohne Datensatz", len(mons), len(missing))
    return rows, rows_by_id, mons, missing, osm_objs, osm_links, pages


def _run_rest(client, wd, gemeinde_qid, gemeinde, date, osm, neuanlage, center, types, rows, rows_by_id, mons,
              missing, osm_objs, osm_links, pages):
    from .sources import wplisten

    p7900_of: dict[str, list[str]] = defaultdict(list)  # ID → Items mit dieser Denkmal-ID (P7900, P6102)
    for q, v in (wd.all_values(LAND.id_prop) if LAND.id_prop else []):
        if v in mons:
            p7900_of[v].append(q)
    # Sitelinks: Artikel der Zeilen und Ensembleseiten
    arts = [r.artikel for r in rows if r.artikel] + [p for p in pages if p.startswith("Baudenkmalensemble")]
    art_q = wplisten.sitelinks(client, arts)
    direct: dict[str, dict[str, str]] = defaultdict(dict)
    for r in rows:
        if r.wikidata:
            direct[r.id].setdefault(r.wikidata, "liste")
        if r.artikel and art_q.get(r.artikel):
            direct[r.id].setdefault(art_q[r.artikel], "artikel")
    for gid, q in ensemble_links(mons, rows, {p: art_q[p] for p in pages if art_q.get(p)}).items():
        direct[gid].setdefault(q, "ensembleseite")
    for mid, q in osm_links.items():
        direct[mid].setdefault(q, "osm")

    dists = [geo.distance_m(center, m.point) for m in mons.values() if m.point] if center else []
    radius = min(15.0, max(dists, default=5000) / 1000 + 0.3)
    extra = {q for qs in p7900_of.values() for q in qs} | {q for d in direct.values() for q in d}
    items = load_items(wd, gemeinde_qid, center, radius, extra)
    ortsteile = without_core(load_ortsteile(wd, gemeinde_qid, {m.area for m in mons.values()}
                                            | {m.municipality for m in mons.values()}, gemeinde), gemeinde)
    log.info("Ortsteile erkannt: %s", ", ".join(sorted(ortsteile)))

    item_osm, mon_osm = osm_matches(osm_objs, mons, set(items))
    for mid, o in mon_osm.items():  # OSM-Objekt des Denkmals verweist auf ein Item → zur Prüfung, keine Neuanlage
        if o.wikidata in items and mid not in osm_links:
            direct[mid].setdefault(o.wikidata, "osm_adresse")
    matches = match(mons, rows_by_id, items, p7900_of, direct, types, gemeinde)
    mby = {m.id: m for m in matches}
    commons = wplisten.commons_existing(
        client, [f"File:{r.bild}" for r in rows if r.bild] + [f"Category:{r.commonscat}" for r in rows if r.commonscat])
    props = proposals(matches, mons, items, rows_by_id, types, ortsteile, gemeinde_qid, gemeinde, commons, date,
                      item_osm, mon_osm)
    pby = {p.id: p for p in props}

    files: list[Path] = []
    tag = gemeinde_qid
    idp = LAND.id_prop or "P1435"  # Saarland: keine ID, Prüfdatei unter P1435
    if LAND.id_prop:
        files += export.write_qs_groups(qs_groups(props, {"sicher"}, idp), idp, tag, "sicher", date)
    files += export.write_qs_groups(check_blocks(props, mby, mons, items), idp, tag, "pruefen", date)
    extra = osm_for_items(items, item_osm, {p.qid for p in props})
    for prop in ("P1435", "P625", "P6375", "P131", "P361", "P571", "P18", "P373", *OSM_PROPS):
        groups = qs_groups(props, {"sicher", "vorhanden"}, prop) + [[x] for x in extra if f"|{prop}|" in x]
        files += export.write_qs_groups(groups, prop, tag, "neu", date)
    ort = [[f"## {p.id} {mons[p.id].name or '(ohne Name)'} ↔ {p.qid} {items[p.qid].label} – Ortsteil "
            f"{mons[p.id].area or mons[p.id].municipality} statt Gemeinde"] + ["#" + x for x in p.lines["P131-ortsteil"]]
           for p in props if p.status in ("sicher", "vorhanden") and "P131-ortsteil" in p.lines]
    files += export.write_qs_groups(ort, "P131", tag, "ortsteil_pruefen", date)

    n_create = n_later = 0
    if neuanlage:
        group_item = {m.id: m.qid for m in matches if mons[m.id].is_group and m.status in ("vorhanden", "sicher")}
        by_uuid = {mon.uuid: mid for mid, mon in mons.items()}
        blocks, later, dupes = [], [], []
        cands = create_candidates(matches, mons, rows_by_id, commons, art_q)
        places = {mid: place_of(mons[mid], ortsteile, gemeinde_qid, gemeinde) for mid, _, _ in cands}
        taken_q = {norm(it.label): q for q, it in items.items() if it.label}
        taken = set(taken_q)
        cat_q = {c: q for q, it in items.items() for c in it.claims.get("P373", [])}
        cats = {mid: commons.get("Category:" + row.commonscat, "") for mid, row, _ in cands if row.commonscat}
        cats.update({mid: commons.get("Category:" + r.commonscat, "") for mid, _, _ in cands
                     for r in rows_by_id.get(mid, []) if r.commonscat and mid not in cats})
        peers = type_peers(mons.values(), lambda m: place_of(m, ortsteile, gemeinde_qid, gemeinde)[1], gemeinde)
        labels = unique_labels([(mons[mid], places[mid][1]) for mid, _, _ in cands], types, taken, cats, peers)
        n_cat = Counter(commons.get("Category:" + row.commonscat, "") for _, row, _ in cands if row.commonscat)
        for mid, row, sl in cands:
            mon = mons[mid]
            pq, pname = places[mid]
            gq = next((group_item[by_uuid[u]] for u in mon.group_uuids if by_uuid.get(u) in group_item), "")
            c = commons.get("Category:" + row.commonscat, "") if row.commonscat else ""
            cat_ok = not c or n_cat[c] == 1 or norm(raw_type(mon)) in norm(c)
            b = create_block(mon, row, types, pq, pname, gemeinde, commons, gq, date, sl, labels[mid],
                             mon_osm.get(mid), cat_ok)
            if note := create_dupe(mon, c, taken_q, cat_q, items):
                b[0] += note
                dupes.append(b)
                continue
            (later if deferred(mon, types, sl) else blocks).append(b)
        n_create, n_later = len(blocks), len(later)
        files += export.write_qs_groups(dupes, "CREATE", tag, "denkmale_dublette_pruefen", date)
        files += export.write_qs_groups(blocks, "CREATE", tag, "denkmale", date)
        files += export.write_qs_groups(later, "CREATE", tag, "denkmale_zurueckgestellt", date)

    report = export.out_path(date, f"denkmale_bericht_{tag}", ".csv")
    write_report(matches, mons, items, pby, report)
    files.append(report)
    vorschlaege: dict[str, Counter] = defaultdict(Counter)
    for p in props:
        for k in p.lines:
            vorschlaege[k]["pruefen" if p.status == "pruefen" else "sicher"] += 1
    s = {"gemeinde": gemeinde, "gemeinde_qid": gemeinde_qid, "date": date, "seiten": len(pages), "zeilen": len(rows),
         "datensaetze": len(mons), "gruppen": sum(m.is_group for m in mons.values()), "fehlend": missing,
         "status": Counter(m.status for m in matches), "stufen": Counter(m.stage for m in matches if m.stage),
         "vorschlaege": vorschlaege, "neuanlage": n_create, "zurueckgestellt": n_later,
         "osm": {"objekte": len(osm_objs), "items": len(item_osm), "denkmale": len(mon_osm)},
         "typen_ohne_qid": dict(Counter(m.building_type for m in mons.values()
                                        if not types.get(norm(m.building_type), {}).get("qid")).most_common(15))}
    summary = export.out_path(date, f"denkmale_summary_{tag}", ".md")
    s["files"] = [p.name for p in files] + [summary.name]
    write_summary(s, summary)
    s["_ortsteile"] = ortsteile
    s["_buildings"] = [(mons[m.id], m.qid) for m in matches if m.status in ("vorhanden", "sicher") and m.qid
                       and not mons[m.id].is_group and mons[m.id].surface]
    return s
