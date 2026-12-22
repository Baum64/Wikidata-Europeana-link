"""Vorhandene Items aus einem Register ergänzen (`register-ergaenzen --source iccu|libris`): Stufe 2 des Konzepts
docs/konzept_eu_glam_register.md. Schreibt nur Dateien.

Quellen:
  iccu    Anagrafe delle biblioteche italiane (CC0), Zuordnung über die ISIL (P791, IT-…), Gemeinde über ISTAT (P635)
  libris  LIBRIS Biblioteksdatabasen (Kungliga biblioteket), Zuordnung über das Sigel (P13421), nur Sätze aus
          Schweden; Gemeinde über den Kommunkod (P525); PLZ in der Form „123 45“
Zuordnung nur über die Kennung am Item, nie über Namen. Ergänzt wird nur, was am Item ganz fehlt: P856, P281,
P625, P6375, P131. Telefon und E-Mail werden nicht übernommen; vorhandene Werte werden nicht geändert.

Item-Status (ohne Vorschläge):
  isil_mehrdeutig    die Kennung steht an mehreren Items
  mehrere_isil       das Item hat mehrere Kennungen dieses Registers
  nicht_im_register  Kennung fehlt im Register (LIBRIS: im Gesamtabzug stehen nur aktive Sätze)
  nicht_aktiv        laut Anagrafe geschlossen, zusammengelegt, nicht erfasst … (neuanlage.ICCU_ACTIVE)
  anderes_land       LIBRIS-Satz außerhalb Schwedens
  aufgeloest         P576 am Item
  nicht_physisch / sitz_p159   wie in locations.py

Nur auskommentiert (`pruefen`), wenn
  - der Name kaum passt oder ein Teil der Klassen nicht physisch ist,
  - das Item einen Sitz (P159) hat (Ort gehört dann eher als Qualifikator dorthin),
  - vorhandene Ortsangaben (P131, P625, P281) dem Register widersprechen,
  - der Registerpunkt > 25 km vom Comune (> 50 km vom Kommun-Punkt) liegt oder für ≥ 3 verschiedene Adressen
    steht (Ortsmitte geokodiert),
  - die PLZ eine Sammel-PLZ ist (90100 Palermo, obwohl die Stadt Zonen-PLZ hat; nur ICCU).
Eine PLZ, deren Anfang nicht zur Provinz bzw. Kommun passt („00017 Palermo“ – Platzhalter der Anagrafe), wird
verworfen, ebenso die Adresse mit dieser PLZ.

P856 läuft über die Linkprüfung aus websites.py. Zusätzlich: Adressen, die im Register bei mehreren Bibliotheken
stehen, sind `geteilt`; ohne Bibliothekswort in Adresse oder Seitentitel (oft die Seite der Gemeinde, der Schule
oder des Trägers) und bei Einträgen in Verzeichnissen und Verbundkatalogen (BeWeB, Sardegna Biblioteche, OPAC)
kommt der Vorschlag nur in die Prüfdatei.
"""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import export
from . import locations as L
from . import neuanlage as N
from . import websites as W
from .registry import norm_url

log = logging.getLogger(__name__)

PROPS = ("P856", "P281", "P625", "P6375", "P131")
CLAIMS = (*PROPS, "P159", "P31", "P576", "P791")
NICHT_AKTIV, AUFGELOEST, ANDERES_LAND = "nicht_aktiv", "aufgeloest", "anderes_land"
CAP_MIN_SHARE = 0.05  # Anteil eines PLZ-Anfangs in der Provinz, ab dem er als echt gilt
POINT_SHARED = 3  # so viele verschiedene Adressen am selben Punkt → Ortsmitte statt Gebäude
LIBRARY_WORD = re.compile(r"bibl|bücherei|buecherei|library|mediate|emerote|mediatek", re.I)
# Eintrag in einem Verzeichnis oder Verbundkatalog, Meldung oder Anmeldeseite – keine offizielle Website der Bibliothek
DIRECTORY_URL = re.compile(r"beweb\.chiesacattolica\.it|sardegnabiblioteche\.it|//opac|opac/|/library/|"
                           r"/(?:novita|avvisi|news|notizie)/|[?&](?:error|iss)=", re.I)


# --- Quellen -------------------------------------------------------------------------------
def _cap_it(cap: str) -> str | None:
    return cap if re.fullmatch(r"\d{5}", cap) else None


def _cap_se(cap: str) -> str | None:
    """„12345“, „123 45“, „123\xa045“ → „123 45“ (Schreibweise der Post und der meisten Items)."""
    m = re.fullmatch(r"(\d{3})\s?(\d{2})", cap.replace("\xa0", " ").strip())
    return f"{m.group(1)} {m.group(2)}" if m else None


@dataclass(frozen=True)
class Source:
    key: str  # iccu | libris
    name: str  # für Bericht und Zusammenfassung
    country: str  # Land-QID
    id_prop: str  # Kennung am Item
    id_prefix: str  # Wertanfang der Kennung im Land ("" = alle)
    ref_item: str  # S248
    lang: str  # Sprache der Anschrift (P6375) und bevorzugtes Label
    admin_prop: str  # Gemeindekennung (P635 ISTAT, P525 Kommunkod)
    admin_class: str
    admin_word: str  # „Comune“, „Kommun“
    region_key: str  # extra-Feld für den PLZ-Abgleich (Provinz, Kommun)
    admin_key: str  # extra-Feld mit der Gemeindekennung
    plausible_km: float
    cap_norm: Callable[[str], str | None]
    zoned_caps: bool  # Sammel-PLZ großer Städte (nur Italien)
    street_needs_number: bool = False  # Anschrift ohne Hausnummer = meist Name statt Straße (Schweden)

    def norm_id(self, v: str) -> str:
        """Groß-/Kleinschreibung zählt nicht (wie im Kommando registry)."""
        return v.strip().upper()


ICCU = Source("iccu", "Anagrafe delle biblioteche italiane (ICCU)", N.ITALY, "P791", "IT-", N.ICCU_ITEM, "it",
              "P635", "Q747074", "Comune", "provincia", "istat", L.PLAUSIBLE_KM, _cap_it, True)
# Schwedische Kommuner sind groß (Kiruna ~ 20 000 km²): weitere Ortsprobe, PLZ-Abgleich je Kommun
LIBRIS = Source("libris", "LIBRIS Biblioteksdatabasen (Kungliga biblioteket)", N.SWEDEN, "P13421", "",
                N.LIBRIS_ITEM, "sv", "P525", "Q127448", "Kommun", "kommun", "kommun", 50.0, _cap_se, False, True)
SOURCES = {s.key: s for s in (ICCU, LIBRIS)}


# --- Register-Kennwerte -------------------------------------------------------------------
@dataclass
class Facts:
    """Kennwerte aus dem ganzen Register, gegen die der einzelne Satz geprüft wird."""

    cap_prefixes: dict[str, set[str]] = field(default_factory=dict)  # Provinz → übliche PLZ-Anfänge
    zoned: set[str] = field(default_factory=set)  # ISTAT-Codes der Städte mit Zonen-PLZ
    points: dict[tuple, set[str]] = field(default_factory=dict)  # Punkt → verschiedene Adressen
    urls: Counter = field(default_factory=Counter)  # norm_url → Zahl der Bibliotheken


def urls_of(record) -> list[str]:
    """Adressen eines Satzes; mehrere stehen teils in einem Feld („a; b“)."""
    out = []
    for u in record.websites:
        out += [x.strip() for x in re.split(r"\s*;\s+|\s+(?=https?://|www\.)", u) if x.strip()]
    return list(dict.fromkeys(out))


def point(record) -> tuple[float, float] | None:
    if record.lat is None or record.lon is None:
        return None
    return round(float(record.lat), 6), round(float(record.lon), 6)


def facts(records, src: Source = ICCU) -> Facts:
    f = Facts()
    per_prov: dict[str, Counter] = defaultdict(Counter)
    zones: dict[str, set[str]] = defaultdict(set)
    pts: dict[tuple, set[str]] = defaultdict(set)
    for r in records:
        cap, istat = src.cap_norm(r.postal_code), r.extra.get(src.admin_key, "")
        if cap:
            per_prov[r.extra.get(src.region_key, "")][cap[:2]] += 1
            if src.zoned_caps and re.fullmatch(r"\d\d1(?:[2-9]\d|1[1-9])", cap):
                zones[istat].add(cap)
        if point(r):
            pts[point(r)].add(L.norm_street(r.street))
        for u in {norm_url(u) for u in urls_of(r)} - {""}:
            f.urls[u] += 1
    f.cap_prefixes = {p: {k for k, n in c.items() if n >= CAP_MIN_SHARE * sum(c.values())} for p, c in per_prov.items()}
    f.zoned = {i for i, z in zones.items() if i and len(z) >= 2}
    f.points = dict(pts)
    return f


def cap_check(record, f: Facts, src: Source = ICCU) -> tuple[str, str]:
    """(PLZ oder '', Hinweis). Leer = nicht verwertbar; Hinweis bei Wert = nur prüfen."""
    raw = record.postal_code
    if not raw:
        return "", ""
    cap = src.cap_norm(raw)
    if not cap:
        return "", f"PLZ „{raw}“ ungültig"
    prov = record.extra.get(src.region_key, "")
    if cap[:2] not in f.cap_prefixes.get(prov, set()):
        return "", f"PLZ {cap} passt nicht zur {'Provinz' if src is ICCU else src.admin_word} {prov or '?'}"
    if src.zoned_caps and cap.endswith("100") and record.extra.get("istat") in f.zoned:
        return cap, f"Sammel-PLZ {cap}, die Stadt hat Zonen-PLZ"
    return cap, ""


POSTBOX = re.compile(r"(?:^|[\s,])(?:box|pl|postbox|fack|postfach|casella postale|c\.\s?p\.)\s*\d", re.I)
NOT_SITE = re.compile(r"kommun\b|leveransadress|fakturaadress|\bAB\b", re.I)


# schwedische Straßenwörter (Endung oder eigenes Wort: „Skolgatan“, „Blomstrands väg“, „Östra Esplanaden“)
SE_STREET = re.compile(r"(?:gatan|gata|vägen|väg|gränd|gränden|allé|alléen|torg|torget|plan|planen|stråket|stigen|"
                       r"stig|backe|backen|esplanaden|leden|platsen|kajen|slingan|promenaden)\b", re.I)


def street_problem(record, src: Source = ICCU) -> str:
    """Hinweis, wenn die Anschrift kein Gebäude bezeichnet; '' = brauchbar. Postfach oder (Schweden) Name statt
    Straße: Adresse und PLZ unbrauchbar. Straße ohne Hausnummer: siehe street_imprecise."""
    st = record.street
    if POSTBOX.search(st):
        return f"Postfach statt Anschrift („{st}“)"
    if src.street_needs_number and st and (NOT_SITE.search(st) or not re.search(r"[^\W\d]{3}", st)
                                           or (not re.search(r"\d", st) and not SE_STREET.search(st))):
        return f"keine Straße („{st}“)"
    return ""


def street_imprecise(record, src: Source = ICCU) -> str:
    if src.street_needs_number and record.street and not re.search(r"\d", record.street):
        return f"Anschrift ohne Hausnummer („{record.street}“)"
    return ""


def address(record, cap: str) -> str:
    """„Via Omero 4, 00197 Roma“, „Vasagatan 39, 411 37 Göteborg“ wie bei den vorhandenen P6375.
    Ort ist der Postort der Anschrift (LIBRIS), sonst die Gemeinde."""
    street = re.sub(r"\s+", " ", record.street).strip(" ,")
    city = record.site_city or record.city
    if not (street and cap and city):
        return ""
    return f"{street}, {cap} {city}"


# --- Ortsangaben je Item ------------------------------------------------------------------
@dataclass
class Row:
    qid: str
    isil: str
    prop: str
    status: str  # neu | pruefen | bericht
    value: str = ""  # QuickStatements-Wert
    note: str = ""


def live(claims: dict, prop: str) -> list:
    return [s["value"] for s in claims.get(prop, []) if s.get("rank") != "deprecated"]


def fill(qid: str, claims: dict, record, comune: str | None, f: Facts, ancestors: dict[str, set[str]],
         points: dict[str, tuple[float, float]], hold: str = "", src: Source = ICCU) -> list[Row]:
    """Vorschläge für fehlende P131, P625, P6375, P281. `ancestors`: P131-Wert → übergeordnete Einheiten."""
    rows: list[Row] = []
    reg = point(record)
    cap, cap_note = cap_check(record, f, src)
    bad_street = street_problem(record, src)
    if bad_street:
        cap, cap_note = "", bad_street
    wd131 = [v for v in live(claims, "P131") if isinstance(v, str)]
    pts = [c for c in map(L._coords, live(claims, "P625")) if c]
    caps = [src.cap_norm(str(v)) or str(v).strip() for v in live(claims, "P281")]
    ref = points.get(comune) if comune else None
    gap = L.distance_km(reg, ref) if reg and ref else None

    clash = []
    if comune and wd131 and not any(v == comune or comune in ancestors.get(v, set())
                                    or v in ancestors.get(comune, set()) for v in wd131):
        clash.append(f"P131 in Wikidata ({', '.join(wd131)}) ist nicht die Gemeinde des Registers ({comune})")
    if reg and pts and min(L.distance_km(reg, c) for c in pts) > L.FAR_KM:
        clash.append(f"P625 in Wikidata {min(L.distance_km(reg, c) for c in pts):.0f} km vom Registerpunkt entfernt")
    if cap and caps and cap not in caps:
        clash.append(f"P281 in Wikidata {', '.join(caps)}, Register {cap}")

    def add(prop: str, value: str, *notes: str, dep: bool = False) -> None:
        if dep:
            rows.append(Row(qid, record.value, prop, "bericht", value, "Wert steht mit Rang „veraltet“"))
            return
        why = "; ".join(x for x in (hold, *clash, *notes) if x)
        rows.append(Row(qid, record.value, prop, "pruefen" if why else "neu", value, why))

    def deprecated(prop: str) -> list:
        return [s["value"] for s in claims.get(prop, []) if s.get("rank") == "deprecated"]

    if not wd131:
        if comune:
            add("P131", comune, dep=comune in deprecated("P131"))
        else:
            rows.append(Row(qid, record.value, "P131", "bericht", "",
                            f"{src.admin_prop}-Wert ohne eindeutiges {src.admin_word}-Item"))
    if not live(claims, "P625") and reg:
        far = (f"Registerpunkt {gap:.0f} km vom {src.admin_word} entfernt"
               if gap is not None and gap > src.plausible_km else "")
        unknown = f"ohne Ortsprobe ({src.admin_word} unbekannt)" if gap is None else ""
        same = len(f.points.get(reg, ()))
        centre = f"derselbe Punkt für {same} verschiedene Adressen" if same >= POINT_SHARED else ""
        add("P625", f"@{reg[0]}/{reg[1]}", far, unknown, centre,
            dep=any(L.distance_km(reg, c) < L.SAME_SITE_KM for c in map(L._coords, deprecated("P625")) if c))
    if not live(claims, "P6375"):
        text = address(record, cap) if not bad_street else ""
        if text and export.qs_safe(text):
            add("P6375", f'{src.lang}:"{text}"', cap_note, street_imprecise(record, src),
                dep=any(L.norm_street(L._text(v)) == L.norm_street(text) for v in deprecated("P6375")))
        elif record.street:
            rows.append(Row(qid, record.value, "P6375", "bericht", "", cap_note or "Adresse unvollständig oder mit Anführungszeichen"))
    if not caps:
        if cap:
            add("P281", f'"{cap}"', cap_note, dep=cap in [src.cap_norm(str(v)) or str(v).strip() for v in deprecated("P281")])
        elif cap_note:
            rows.append(Row(qid, record.value, "P281", "bericht", "", cap_note))
    return rows


# --- Websites -----------------------------------------------------------------------------
def tighten(p: W.Proposal, f: Facts) -> None:
    """Zusatzregeln für Registeradressen: im Register geteilt; ohne Bibliothekswort nur prüfen."""
    if p.status not in (W.NEU, W.PRUEFEN):
        return
    n = max((f.urls.get(norm_url(u), 0) for u in (p.value, *(s.url for s in p.sources))), default=0)
    if n > 1:
        p.status, p.note = W.GETEILT, "; ".join(x for x in (f"Adresse im Register bei {n} Bibliotheken", p.note) if x)
    elif p.status == W.NEU and DIRECTORY_URL.search(p.value):
        p.status = W.PRUEFEN
        p.note = "; ".join(x for x in ("Eintrag in Verzeichnis/Verbundkatalog oder Meldung – offizielle Website?", p.note) if x)
    elif p.status == W.NEU and not LIBRARY_WORD.search(f"{p.value} {p.title}"):
        p.status = W.PRUEFEN
        p.note = "; ".join(x for x in ("kein Bibliothekswort in Adresse oder Titel – Seite des Trägers?", p.note) if x)


# --- Ausgabe --------------------------------------------------------------------------------
def command(r: Row, date: str, src: Source = ICCU) -> str:
    return (f'{r.qid}\t{r.prop}\t{r.value}\tS248\t{src.ref_item}\tS{src.id_prop[1:]}\t"{r.isil}"'
            f'\tS813\t+{date}T00:00:00Z/11')


def _flat(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def groups(rows: list[Row], status: str, date: str, info: dict[str, str], src: Source = ICCU) -> list[list[str]]:
    if status == "neu":
        return [[command(r, date, src)] for r in rows if r.status == status]
    return [[f"## {info[r.qid]} – {_flat(r.note)}", "#" + command(r, date, src)]
            for r in rows if r.status == status]


def load(client, src: Source) -> tuple[dict[str, object], str]:
    """{Kennung: Satz} und Abrufdatum (S813: Abruf des Abzugs, nicht der Lauf)."""
    from .sources import registry as reg_src

    if src is ICCU:
        return {src.norm_id(r.value): r for r in reg_src.fetch_iccu(client)}, reg_src.iccu_date()
    records = reg_src.fetch_libris(client)
    return {src.norm_id(r.value): r for r in records}, reg_src.libris_date(client)


def unusable(src: Source, r) -> str:
    """Status für Sätze, die nichts beitragen sollen ('' = verwertbar)."""
    if src is ICCU:
        return "" if N.iccu_is_active(r) else NICHT_AKTIV
    if r.country != "SE":
        return ANDERES_LAND
    return "" if r.extra.get("alive", True) else NICHT_AKTIV


def run(client, source: str = "iccu") -> dict:
    from .orgs import names_match
    from .pipeline import _virtual_classes
    from .sources.wikidata import Wikidata

    src = SOURCES.get(source)
    if not src:
        raise SystemExit(f"register-ergaenzen: unbekannte Quelle {source} (iccu, libris).")
    date, country = export.today(), src.country
    tag = f"{source}_{country}_ergaenzen"
    wd = Wikidata(client, patient=True)
    records, fetched = load(client, src)
    f = facts(records.values(), src)

    # 1. Items mit Kennung des Registers
    holders: dict[str, set[str]] = defaultdict(set)
    isils: dict[str, set[str]] = defaultdict(set)
    for q, v in wd.all_values(src.id_prop, src.id_prefix):
        holders[src.norm_id(v)].add(q)
        isils[q].add(src.norm_id(v))
    status: dict[str, str] = {}
    mine: dict[str, object] = {}
    for q, vs in isils.items():
        v = next(iter(vs))
        r = records.get(v)
        status[q] = (L.MEHRERE_ISIL if len(vs) > 1 else L.ISIL_MEHRDEUTIG if len(holders[v]) > 1
                     else L.NICHT_IM_REGISTER if r is None else unusable(src, r))
        if not status[q]:
            mine[q] = r

    # 2. nur Items laden, denen etwas fehlt und wozu das Register einen Wert hat
    has = {"P856": urls_of, "P281": lambda r: r.postal_code, "P625": point,
           "P6375": lambda r: r.street, "P131": lambda r: r.extra.get(src.admin_key)}
    where = (f'?item wdt:{src.id_prop} ?v . FILTER(STRSTARTS(UCASE(?v), "{src.id_prefix}"))' if src.id_prefix
             else f"?item wdt:{src.id_prop} ?v .")
    todo: set[str] = set()
    for prop, value in has.items():
        rows_ = wd.query(f"SELECT DISTINCT ?item WHERE {{ {where} FILTER NOT EXISTS {{ ?item wdt:{prop} ?x }} }}")
        lack = {r["item"].rsplit("/", 1)[-1] for r in rows_}
        todo |= {q for q in lack if q in mine and value(mine[q])}
    log.info("%s: %d Items mit Kennung, %d zuordenbar, %d mit Lücken", source, len(isils), len(mine), len(todo))
    ents = wd.entity_claims(todo, CLAIMS)
    virtual = _virtual_classes(wd, ents)
    comuni = wd.values_of_class(src.admin_prop, src.admin_class)

    # 3. Verwaltungseinheiten und Punkte für die Ortsprobe
    comune = {q: (h[0] if len(h := comuni.get(mine[q].extra.get(src.admin_key, ""), [])) == 1 else None)
              for q in ents}
    # nur nötig, wo P131 und Comune nicht schon gleich sind
    roots = {x for q, e in ents.items() if comune[q] and comune[q] not in live(e["claims"], "P131")
             for x in (comune[q], *live(e["claims"], "P131")) if isinstance(x, str)}
    ancestors: dict[str, set[str]] = defaultdict(set)
    roots_l = sorted(roots)
    for i in range(0, len(roots_l), 200):
        vals = " ".join(f"wd:{x}" for x in roots_l[i:i + 200])
        for r in wd.query(f"SELECT ?x ?a WHERE {{ VALUES ?x {{ {vals} }} ?x wdt:P131+ ?a . }}"):
            ancestors[r["x"].rsplit("/", 1)[-1]].add(r["a"].rsplit("/", 1)[-1])
    points: dict[str, tuple[float, float]] = {}
    need = sorted({comune[q] for q, e in ents.items() if comune[q] and not live(e["claims"], "P625")})
    for i in range(0, len(need), 300):
        vals = " ".join(f"wd:{x}" for x in need[i:i + 300])
        for r in wd.query(f"SELECT ?x ?c WHERE {{ VALUES ?x {{ {vals} }} ?x wdt:P625 ?c . }}"):
            m = re.match(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)", r["c"])
            if m:
                points.setdefault(r["x"].rsplit("/", 1)[-1], (float(m.group(2)), float(m.group(1))))

    # 4. Vorschläge
    rows: list[Row] = []
    infos: list[W.ItemInfo] = []
    held: dict[str, str] = {}
    info: dict[str, str] = {}
    for q in sorted(ents, key=lambda x: int(x[1:])):
        e, r = ents[q], mine[q]
        cl, labels = e["claims"], e["labels"]
        label = labels.get(src.lang) or labels.get("mul") or labels.get("de") or next(iter(labels.values()), "")
        info[q] = f"{r.value} „{_flat(r.name)}“, {r.city} ↔ {q} „{_flat(label)}“"
        phys, phys_note = L.physical_check(cl, virtual)
        if live(cl, "P576"):
            status[q] = AUFGELOEST
            continue
        same, ratio = names_match([r.name, *r.alt_names], list(labels.values()))
        name_note = "" if same or ratio >= L.NAME_MIN else f"Name passt kaum (Ähnlichkeit {ratio:.2f})"
        held[q] = "; ".join(x for x in (name_note, phys_note) if x)
        if phys or L.seat_with_location(cl):
            status[q] = phys or L.SITZ
        else:
            status[q] = L.BEARBEITET
            seat = "Item hat einen Sitz (P159)" if live(cl, "P159") else ""
            rows += fill(q, cl, r, comune[q], f, ancestors, points, "; ".join(x for x in (held[q], seat) if x), src)
        if not live(cl, "P856") and urls_of(r):
            infos.append(W.ItemInfo(
                q, label, names=[*labels.values(), r.name, *r.alt_names], places=[r.city],
                deprecated=[s["value"] for s in cl.get("P856", []) if s.get("rank") == "deprecated"],
                sources=[W.SourceUrl(source, r.value, u, r.url, r.name) for u in urls_of(r)]))
    web = W.propose(client, wd, infos, country)
    for p in web:
        tighten(p, f)
        if p.status == W.NEU and held.get(p.qid):
            p.status, p.note = W.PRUEFEN, "; ".join(x for x in (held[p.qid], p.note) if x)

    # 5. Dateien
    files: list[Path] = []
    for prop in PROPS[1:]:
        sel = [r for r in rows if r.prop == prop]
        for st in ("neu", "pruefen"):
            files += export.write_qs_groups(groups(sel, st, fetched, info, src), prop, tag, st, date)
    for st in (W.NEU, W.PRUEFEN):
        files += export.write_qs_groups([W.commands(p, fetched) for p in web if p.status == st], "P856", tag, st, date)
    export.write_website_report(web, export.out_path(date, f"{tag}_webseiten", ".csv"))
    report = export.out_path(date, f"{tag}_bericht", ".csv")
    with report.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["qid", "isil", "property", "status", "wert", "hinweis", "zuordnung"])
        for r in rows:
            w.writerow([r.qid, r.isil, r.prop, r.status, r.value, r.note, info[r.qid]])
    stats = Counter((r.prop, r.status) for r in rows)
    s = {"date": date, "fetched": fetched, "source": source, "country": country, "items": len(isils), "gaps": len(todo),
         "status": Counter(v or "ohne Lücke" for v in status.values()), "stats": stats,
         "web": Counter(p.status for p in web), "files": [p.name for p in files], "report": report.name,
         "summary": export.out_path(date, tag, ".md").name, "name": src.name, "id_prop": src.id_prop}
    write_summary(s, export.out_path(date, tag, ".md"))
    return s


def write_summary(s: dict, path: Path) -> None:
    name, prop = s.get("name", ICCU.name), s.get("id_prop", ICCU.id_prop)
    out = [f"# Ergänzungen aus {name}, {s['country']} ({s['date']})", "",
           f"Abzug vom {s['fetched']}. Items mit Kennung ({prop}): {s['items']}; mit Lücke, die das Register füllen "
           f"könnte: {s['gaps']}.", "",
           "| Item-Status | Anzahl |", "|---|---:|"]
    out += [f"| {k} | {v} |" for k, v in s["status"].most_common()]
    out += ["", "| Eigenschaft | neu | pruefen | bericht |", "|---|---:|---:|---:|"]
    out += [f"| {p} | " + " | ".join(str(s["stats"].get((p, a), 0)) for a in ("neu", "pruefen", "bericht")) + " |"
            for p in PROPS[1:]]
    out += ["", "P856 nach Linkprüfung: " + ", ".join(f"{k} {v}" for k, v in s["web"].most_common()),
            "", "Dateien:", ""] + [f"- `{n}`" for n in (*s["files"], s["report"])]
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
