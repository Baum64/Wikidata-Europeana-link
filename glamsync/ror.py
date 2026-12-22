"""ROR-Dump ↔ Wikidata (`ror`): Kennungen, Website, Gründung und Beziehungen aus dem ROR-Dump. Schreibt nur Dateien.

Grundlage ist der Dump der Research Organization Registry von Zenodo (CC0, Konzept-DOI 10.5281/zenodo.6347574),
nicht die API von ror.org. `fetch --source ror` lädt ihn nur, wenn auf Zenodo eine neuere Version liegt.

Zuordnung nur über Kennungen, nie über Namen:
  - Items mit genau einer ROR-ID (P6782) bekommen Vorschläge aus ihrem ROR-Satz.
  - P6782 neu nur, wenn der ROR-Satz genau dieses Item nennt (institutions.ror_check). Diese Wikidata-Verweise
    hat ROR teils aus Wikidata übernommen: Sie ordnen zu, belegen aber nichts anderes.

Felder (Aktion neu | pruefen | bericht | vorhanden):
  P213  ISNI, P3153 Crossref-Funder-ID (nur `preferred` oder eine einzige), P2427 GRID – nur wenn das Item keinen
        Wert hat und kein anderes Item den Wert trägt; Abweichungen nur im Bericht. Nennen mehrere ROR-Sätze
        denselben Wert (ROR hängt ISNIs oft auch an Nachfolger, Träger oder Teilinstitut) oder fiele derselbe
        Wert im Lauf an mehrere Items, kommt er nur in die Prüfdatei.
  P856  Website mit Linkprüfung wie `websites`; abweichende Websites nur im Bericht
  P571  Gründungsjahr, nur für Items ohne P571; hat die GND des Items ein Gründungsjahr, gilt `gnd-daten` (Bericht)
  P749  übergeordnete Organisation (ROR `parent`) am Kind-Item – nur Prüfdatei, kein P355
  P1366/P1365  Nachfolger/Vorgänger – nur Prüfdatei
Orte (GeoNames, CC BY) werden nicht übernommen: Die Koordinate ist die der Stadt, nicht der Einrichtung.
Fundstelle: S248 Q110235640 (Research Organisation Registry) + S6782 <ROR-ID> + S813.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import re
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from . import config, export

log = logging.getLogger(__name__)

ROR_ITEM = "Q110235640"  # Research Organisation Registry (P9073 an P6782)
ROR_DIR = config.DATA_DIR / "scientists" / "quellen" / "ror"
ROR_PREFIX = "https://ror.org/"
ZENODO_LATEST = "https://zenodo.org/api/records/6347574/versions/latest"
INDEX_SUFFIX = "_index3.json"

FIELDS = ("P6782", "P213", "P3153", "P2427", "P856", "P571", "P749", "P1366")
NEU, PRUEFEN, BERICHT, VORHANDEN = "neu", "pruefen", "bericht", "vorhanden"
DACH = ("Q183", "Q40", "Q39")
GDR = "Q16957"

ISNI_RE = re.compile(r"^0{7}\d{8}[\dX]$")  # Format von P213 (ohne Leerzeichen)
FUNDREF_RE = re.compile(r"^[1-9]\d{3,}$")  # P3153 ohne „10.13039/“
GRID_RE = re.compile(r"^grid\.\d+\.[0-9a-f]+$")
# P571 direkt nur für diese ROR-Typen; Kliniken (Gründungsjahr oft das der Universität), Unternehmen, Behörden
# und Gebietskörperschaften (z. B. Bundesländer) nur zur Prüfung
P571_TYPES = frozenset({"education", "facility", "archive", "nonprofit", "funder"})


# --- Dump -----------------------------------------------------------------------------------------------------
def ror_dump() -> Path | None:
    hits = sorted(ROR_DIR.glob("*/v*-ror-data.json"))
    return hits[-1] if hits else None


def fetch_dump(client) -> tuple[Path, bool]:
    """Neuesten Dump von Zenodo laden, wenn er neuer als der lokale ist: (JSON-Pfad, neu geladen?)."""
    import requests

    meta = client.get_json(ZENODO_LATEST, cache_tag=f"zenodo-ror-{export.today()}")  # einmal am Tag neu
    f = next(x for x in meta["files"] if x["key"].endswith("-ror-data.zip"))
    stem = f["key"].removesuffix(".zip")
    date = meta["metadata"]["publication_date"]
    target = ROR_DIR / date / f"{stem}.json"
    if target.is_file():
        return target, False
    target.parent.mkdir(parents=True, exist_ok=True)
    zpath = target.with_suffix(".zip")
    log.info("ROR-Dump %s laden (%.1f MB)", f["key"], f["size"] / 1e6)
    with requests.get(f["links"]["self"], headers={"User-Agent": config.user_agent()}, stream=True,
                      timeout=120) as r:
        r.raise_for_status()
        md5 = hashlib.md5()
        with zpath.open("wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
                md5.update(chunk)
    want = f["checksum"].removeprefix("md5:")
    if md5.hexdigest() != want:
        zpath.unlink()
        raise SystemExit(f"ROR-Dump: MD5 {md5.hexdigest()} ≠ {want}")
    with zipfile.ZipFile(zpath) as z:
        member = next(n for n in z.namelist() if n.endswith("-ror-data.json"))
        target.write_bytes(z.read(member))
    zpath.unlink()
    return target, True


def parse(r: dict) -> dict:
    """Ein ROR-Satz in kompakter Form (Schlüssel wie institutions.ror_index, dazu weitere Felder)."""
    def ext(t: str) -> tuple[list[str], str | None]:
        for e in r.get("external_ids") or []:
            if e.get("type") == t:
                return list(e.get("all") or []), e.get("preferred")
        return [], None

    rels: dict[str, list[str]] = defaultdict(list)
    for x in r.get("relationships") or []:
        rels[x["type"]].append(x["id"].removeprefix(ROR_PREFIX))
    names = r.get("names") or []
    isni, _ = ext("isni")
    fundref, fundref_pref = ext("fundref")
    grid, _ = ext("grid")
    wd, _ = ext("wikidata")
    return {
        "status": r.get("status", ""), "established": r.get("established"), "wikidata": wd,
        "name": next((n["value"] for n in names if "ror_display" in (n.get("types") or [])), ""),
        "websites": [x["value"] for x in r.get("links") or [] if x.get("type") == "website"],
        "successors": rels.get("successor", []), "predecessors": rels.get("predecessor", []),
        "parents": rels.get("parent", []), "children": rels.get("child", []),
        "types": list(r.get("types") or []),
        "countries": sorted({(loc.get("geonames_details") or {}).get("country_code") or ""
                             for loc in r.get("locations") or []} - {""}),
        "isni": [x.replace(" ", "") for x in isni], "fundref": fundref, "fundref_pref": fundref_pref, "grid": grid,
    }


def index(dump: Path) -> dict[str, dict]:
    """ROR-ID → kompakter Satz; als JSON neben dem Dump gespeichert."""
    idx_path = dump.with_name(dump.stem + INDEX_SUFFIX)
    if idx_path.is_file() and idx_path.stat().st_mtime >= dump.stat().st_mtime:
        return json.loads(idx_path.read_text(encoding="utf-8"))
    out = {r["id"].removeprefix(ROR_PREFIX): parse(r) for r in json.loads(dump.read_text(encoding="utf-8"))}
    idx_path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


# --- Prüfungen (ohne Netz) ------------------------------------------------------------------------------------
@dataclass
class Row:
    qid: str
    prop: str
    value: str  # Vorschlag (ROR-Seite); bei Beziehungen das Ziel-Item
    action: str
    note: str = ""
    ror: str = ""
    current: str = ""  # Wert(e) am Item


def _strings(e: dict, prop: str) -> list[str]:
    from .scientists import entities as E

    return [v for v in E.values(e, prop) if isinstance(v, str)]


ID_KEYS = {"P213": "isni", "P3153": "fundref", "P2427": "grid"}


def shared_values(idx: dict, prop: str) -> dict[str, list[tuple[str, str]]]:
    """Wert → [(ROR-ID, Name)] für Werte, die mehr als ein nicht zurückgezogener ROR-Satz nennt."""
    by: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for rid, r in idx.items():
        if r.get("status") == "withdrawn":
            continue
        for v in dict.fromkeys(r.get(ID_KEYS[prop]) or []):
            if v:
                by[v].append((rid, r.get("name") or ""))
    return {v: rs for v, rs in by.items() if len(rs) > 1}


def check_id(qid: str, e: dict, rid: str, rec: dict, prop: str, holders: dict[str, list[str]],
             shared: dict[str, list[tuple[str, str]]] | None = None,
             item_of: dict[str, str] | None = None) -> list[Row]:
    """P213 / P3153 / P2427 aus dem ROR-Satz."""
    have = _strings(e, prop)
    values = rec[ID_KEYS[prop]]
    pattern = {"P213": ISNI_RE, "P3153": FUNDREF_RE, "P2427": GRID_RE}[prop]
    values = [v for v in values if v]
    if not values:
        return []
    cur = ", ".join(have)
    if have:
        if set(values) & set(have):
            return [Row(qid, prop, next(v for v in values if v in have), VORHANDEN, "", rid, cur)]
        return [Row(qid, prop, ", ".join(values), BERICHT, "Wikidata und ROR verschieden", rid, cur)]
    if prop == "P3153" and len(values) > 1:
        pref = rec.get("fundref_pref")
        if not pref:
            return [Row(qid, prop, v, PRUEFEN, f"ROR nennt {len(values)} Funder-IDs ohne bevorzugte", rid)
                    for v in values]
        values = [pref]
    if len(values) > 1:
        return [Row(qid, prop, v, PRUEFEN, f"ROR nennt {len(values)} Werte", rid) for v in values]
    v = values[0]
    if not pattern.match(v):
        return [Row(qid, prop, v, BERICHT, "Format passt nicht zur Eigenschaft", rid)]
    other = [q for q in holders.get(v, []) if q != qid]
    if other:
        return [Row(qid, prop, v, PRUEFEN, f"Wert schon an {', '.join(other)}", rid)]
    also = [(r, n) for r, n in (shared or {}).get(v, []) if r != rid]
    if also:
        names = ", ".join(f"„{n}“ ({r}" + (f", {(item_of or {})[r]}" if r in (item_of or {}) else "") + ")"
                          for r, n in also)
        return [Row(qid, prop, v, PRUEFEN, f"ROR nennt den Wert auch für {names}", rid)]
    return [Row(qid, prop, v, NEU, "", rid)]


def mark_repeated_new(rows: list[Row], prop: str) -> None:
    """Derselbe neue Wert für mehrere Items (z. B. zwei Items mit derselben ROR-ID): alle nur zur Prüfung."""
    by: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        if r.prop == prop and r.action == NEU:
            by[r.value].append(r)
    for rs in by.values():
        qids = sorted({r.qid for r in rs}, key=lambda q: int(q[1:]))
        if len(qids) < 2:
            continue
        for r in rs:
            r.action = PRUEFEN
            r.note = f"derselbe Wert auch für {', '.join(q for q in qids if q != r.qid)} vorgeschlagen (Dublette?)"


def check_p571(qid: str, e: dict, rid: str, rec: dict, gnd_years: dict[str, int]) -> list[Row]:
    from .scientists.institutions import item_years

    est = rec.get("established")
    if not est:
        return []
    est = int(est)
    inc, dis = item_years(e)
    if inc is not None:
        if inc == est:
            return [Row(qid, "P571", str(est), VORHANDEN, "", rid, str(inc))]
        return [Row(qid, "P571", str(est), BERICHT, f"Abweichung {est - inc:+d} Jahre", rid, str(inc))]
    gnd = sorted({gnd_years[x] for x in _strings(e, "P227") if x in gnd_years})
    if gnd:
        return [Row(qid, "P571", str(est), BERICHT,
                    f"GND nennt Gründung {', '.join(map(str, gnd))} – gnd-daten zuständig", rid)]
    if est > config_year():
        return [Row(qid, "P571", str(est), BERICHT, "Jahr in der Zukunft", rid)]
    if dis is not None and est > dis:
        return [Row(qid, "P571", str(est), PRUEFEN, f"nach der Auflösung {dis} – Nachfolger-Satz?", rid)]
    odd = [t for t in rec.get("types") or [] if t not in P571_TYPES]
    if odd or not rec.get("types"):
        return [Row(qid, "P571", str(est), PRUEFEN, f"ROR-Typ {', '.join(odd) or 'leer'} – Gründungsjahr prüfen", rid)]
    return [Row(qid, "P571", str(est), NEU, "", rid)]


def config_year() -> int:
    return int(export.today()[:4])


def check_parent(qid: str, e: dict, rid: str, rec: dict, item_of: dict[str, str], index: dict[str, dict]) -> list[Row]:
    """ROR `parent` → P749 am Kind-Item (nur Prüfdatei)."""
    have749, have361 = set(_strings(e, "P749")), set(_strings(e, "P361"))
    out = []
    for p in rec["parents"]:
        name = (index.get(p) or {}).get("name", "")
        target = item_of.get(p)
        if not target:
            out.append(Row(qid, "P749", "", BERICHT, f"übergeordnet „{name}“ ({p}) ohne Item", rid))
        elif target in have749:
            out.append(Row(qid, "P749", target, VORHANDEN, "", rid))
        elif target == qid:
            continue
        else:
            note = f"ROR: übergeordnet „{name}“ ({p})"
            if target in have361:
                note += "; P361 (Teil von) mit diesem Ziel schon vorhanden"
            out.append(Row(qid, "P749", target, PRUEFEN, note, rid, ", ".join(sorted(have749))))
    return out


def check_succession(qid: str, e: dict, rid: str, rec: dict, item_of: dict[str, str],
                     index: dict[str, dict]) -> list[Row]:
    """ROR `successor`/`predecessor` → P1366/P1365 (nur Prüfdatei)."""
    out = []
    for key, prop in (("successors", "P1366"), ("predecessors", "P1365")):
        have = set(_strings(e, prop))
        for x in rec[key]:
            name = (index.get(x) or {}).get("name", "")
            target = item_of.get(x)
            if not target:
                out.append(Row(qid, prop, "", BERICHT, f"„{name}“ ({x}) ohne Item", rid))
            elif target in have:
                out.append(Row(qid, prop, target, VORHANDEN, "", rid))
            elif target != qid:
                out.append(Row(qid, prop, target, PRUEFEN, f"ROR: „{name}“ ({x}), Satz {rec['status']}", rid))
    return out


def check_website(qid: str, e: dict, rid: str, rec: dict) -> list[Row]:
    """Nur der Vergleich; Vorschläge für Items ohne P856 laufen über die Linkprüfung (websites.propose)."""
    from .websites import host_of, registrable

    have = _strings(e, "P856")
    if not have or not rec["websites"]:
        return []
    dom = lambda u: registrable(host_of(u))  # noqa: E731
    if {dom(u) for u in have} & {dom(u) for u in rec["websites"]}:
        return [Row(qid, "P856", rec["websites"][0], VORHANDEN, "", rid, ", ".join(have))]
    return [Row(qid, "P856", ", ".join(rec["websites"]), BERICHT, "andere Domain als Wikidata", rid, ", ".join(have))]


# --- QuickStatements --------------------------------------------------------------------------------------------
def reference(rid: str, date: str) -> str:
    return f'\tS248\t{ROR_ITEM}\tS6782\t"{rid}"\tS813\t+{date}T00:00:00Z/11'


def command(r: Row, date: str) -> str:
    if r.prop == "P6782":
        return f'{r.qid}\tP6782\t"{r.value}"\tS248\t{ROR_ITEM}\tS813\t+{date}T00:00:00Z/11'
    if r.prop == "P571":
        value = f"+{int(r.value):04d}-00-00T00:00:00Z/9"
    elif r.prop in ("P749", "P1366", "P1365"):
        value = r.value
    else:
        value = f'"{r.value}"'
    return f"{r.qid}\t{r.prop}\t{value}{reference(r.ror, date)}"


def groups(rows: list[Row], action: str, date: str, labels: dict[str, str]) -> list[list[str]]:
    out = []
    for r in rows:
        if r.action != action:
            continue
        cmd = command(r, date)
        if action == NEU:
            out.append([cmd])
        else:
            target = f" → {r.value} „{labels.get(r.value, '')}“" if r.value.startswith("Q") else ""
            out.append([f"## {r.qid} „{labels.get(r.qid, '')}“ (ROR {r.ror}){target} – {r.note}".replace("\n", " "),
                        "#" + cmd])
    return out


# --- Lauf --------------------------------------------------------------------------------------------------------
ISO_FALLBACK = {"Q55": "NL"}


def iso_codes(wd, countries: list[str]) -> dict[str, str]:
    """Land-QID → ISO-3166-Code (P297)."""
    vals = " ".join(f"wd:{c}" for c in countries)
    rows = wd.query(f"SELECT ?c ?iso WHERE {{ VALUES ?c {{ {vals} }} ?c wdt:P297 ?iso }}")
    out = {r["c"].rsplit("/", 1)[-1]: r["iso"] for r in rows}
    for c in countries:  # Q55 trägt P297 nicht selbst (nur das Königreich Q29999)
        if c not in out and c in ISO_FALLBACK:
            out[c] = ISO_FALLBACK[c]
    return out


def resolve_redirects(ents: dict[str, dict], idx: dict[str, dict]) -> dict[str, dict]:
    """Weiterleitungen auflösen: Die API liefert für eine umgeleitete QID das Zielitem (``id``) unter der alten
    QID. Ergebnis nach Ziel-QID; die Wikidata-Verweise der ROR-Sätze werden auf das Ziel umgeschrieben, sonst
    gingen Vorschläge an die Weiterleitung, und QuickStatements verwirft sie."""
    canon = {q: e.get("id", q) for q, e in ents.items()}
    moved = {q: t for q, t in canon.items() if q != t}
    if moved:
        log.info("Weiterleitungen aufgelöst: %s", ", ".join(f"{q}→{t}" for q, t in sorted(moved.items())))
        for r in idx.values():
            if any(q in moved for q in r["wikidata"]):
                r["wikidata"] = list(dict.fromkeys(moved.get(q, q) for q in r["wikidata"]))
    return {canon[q]: e for q, e in ents.items()}


def items_with_ror(wd, country: str) -> set[str]:
    out: set[str] = set()
    for c in [country] + ([GDR] if country == "Q183" else []):
        rows = wd.query(f"SELECT DISTINCT ?item WHERE {{ ?item wdt:P6782 ?r ; wdt:P17 wd:{c} . }}")
        out |= {r["item"].rsplit("/", 1)[-1] for r in rows}
    return out


def gnd_start_years() -> dict[str, int]:
    """GND-ID → Gründungsjahr aus den lokalen GND-Tabellen (GLAM und Forschung), sofern vorhanden."""
    from .scientists import institutions as I
    from .sources import gnd as gnd_src

    out: dict[str, int] = {}
    for db in (config.GND_TABLE, I.TABLE):
        if Path(db).is_file():
            for b in gnd_src.load_table(db):
                if b.start_year:
                    out[b.gnd] = b.start_year
    return out


def run(client, country: str = "Q183", fields: tuple[str, ...] = FIELDS) -> dict:
    from . import websites as W
    from .scientists import entities as E
    from .scientists import institutions as I
    from .sources.wikidata import Wikidata

    dump = ror_dump()
    if not dump:
        raise SystemExit("ROR-Dump fehlt: zuerst `fetch --source ror`.")
    unknown = set(fields) - set(FIELDS)
    if unknown:
        raise SystemExit(f"ror: unbekannte Felder {', '.join(sorted(unknown))}; möglich: {', '.join(FIELDS)}")
    date, tag = export.today(), f"ror_{country}"
    wd = Wikidata(client, patient=True)
    iso = iso_codes(wd, [country]).get(country)
    if not iso:
        raise SystemExit(f"ror: kein ISO-Code (P297) für {country}")
    idx = index(dump)
    log.info("ROR-Dump %s: %d Sätze", dump.name, len(idx))
    mine = {rid: r for rid, r in idx.items() if iso in r["countries"]}

    # Pool: Items mit P6782 im Land + Items, die ein ROR-Satz des Landes nennt
    pool = items_with_ror(wd, country) | {q for r in mine.values() for q in r["wikidata"]}
    ents = resolve_redirects({q: e for q, e in E.fetch(client, pool).items() if not e.get("missing")}, idx)
    log.info("Pool %s: %d Items (%d ROR-Sätze im Land)", country, len(ents), len(mine))
    labels = {q: (e.get("labels") or {}).get("de") or (e.get("labels") or {}).get("mul")
              or (e.get("labels") or {}).get("en") or "" for q, e in ents.items()}

    # ROR-ID → Item (nur eindeutige Träger) über ganz Wikidata, für Beziehungen
    related = {x for rid in {v for e in ents.values() for v in _strings(e, "P6782")} if rid in idx
               for x in (*idx[rid]["parents"], *idx[rid]["successors"], *idx[rid]["predecessors"])}
    by_qid: dict[str, list[str]] = defaultdict(list)
    for rid, r in idx.items():
        for q in r["wikidata"]:
            by_qid[q].append(rid)
    cands = {rid for q in ents for rid in by_qid.get(q, [])}
    holders_ror = wd.lookup("P6782", related | cands | set(mine))
    item_of = {rid: qs[0] for rid, qs in holders_ror.items() if len(qs) == 1}

    rows: list[Row] = []
    # 1. P6782
    linked: dict[str, str] = {}
    for q, e in ents.items():
        for act, rid, note in I.ror_check(q, e, idx, by_qid, holders_ror):
            if act == VORHANDEN:
                linked.setdefault(q, rid)
            if "P6782" in fields or act == VORHANDEN:
                rows.append(Row(q, "P6782", rid, act, note, rid, ", ".join(_strings(e, "P6782"))))
        if len(_strings(e, "P6782")) > 1:
            linked.pop(q, None)
            rows.append(Row(q, "P6782", "", BERICHT, "mehrere ROR-IDs – keine Feldvorschläge", "",
                            ", ".join(_strings(e, "P6782"))))
    usable = {q: rid for q, rid in linked.items() if idx[rid]["status"] != "withdrawn"}
    log.info("Items mit genau einer gültigen ROR-ID: %d", len(usable))

    # 2. Kennungen
    for prop in ("P213", "P3153", "P2427"):
        if prop not in fields:
            continue
        cand = {v for q, rid in usable.items() if not _strings(ents[q], prop)
                for v in (idx[rid]["isni"] if prop == "P213" else idx[rid]["fundref"] if prop == "P3153"
                          else idx[rid]["grid"])}
        holders = wd.lookup(prop, cand) if cand else {}
        shared = shared_values(idx, prop)
        for q, rid in usable.items():
            rows += check_id(q, ents[q], rid, idx[rid], prop, holders, shared, item_of)
        mark_repeated_new(rows, prop)

    # 3. Gründung
    if "P571" in fields:
        gy = gnd_start_years()
        for q, rid in usable.items():
            rows += check_p571(q, ents[q], rid, idx[rid], gy)

    # 4. Beziehungen
    for q, rid in usable.items():
        if "P749" in fields:
            rows += check_parent(q, ents[q], rid, idx[rid], item_of, idx)
        if "P1366" in fields:
            rows += check_succession(q, ents[q], rid, idx[rid], item_of, idx)

    files: list[Path] = []
    # 5. Websites
    web_props = []
    if "P856" in fields:
        infos = []
        for q, rid in usable.items():
            e, r = ents[q], idx[rid]
            rows += check_website(q, e, rid, r)
            if _strings(e, "P856") or not r["websites"]:
                continue
            info = W.ItemInfo(q, labels.get(q, ""), names=list((e.get("labels") or {}).values()) + [r["name"]],
                              sources=[W.SourceUrl("ror", rid, u, f"{ROR_PREFIX}{rid}", r["name"])
                                       for u in r["websites"]])
            if r["status"] != "active":
                info.dissolved = f"ROR-Satz {r['status']}"
            elif E.values(e, "P576"):
                info.dissolved = "P576 (aufgelöst) am Item"
            infos.append(info)
        web_props = W.propose(client, wd, infos, country)
        for status in (W.NEU, W.PRUEFEN):
            files += export.write_qs_groups([W.commands(p, date) for p in web_props if p.status == status],
                                            "P856", tag, status, date)
        export.write_website_report(web_props, export.out_path(date, f"{tag}_webseiten", ".csv"))

    # 6. Dateien
    if any(r.value.startswith("Q") and r.value not in labels for r in rows):
        extra = {r.value for r in rows if r.value.startswith("Q") and r.value not in labels}
        for q, e in E.fetch(client, extra).items():
            labels[q] = (e.get("labels") or {}).get("de") or (e.get("labels") or {}).get("mul") \
                or (e.get("labels") or {}).get("en") or ""
    by_prop: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        by_prop[r.prop].append(r)
    for prop, rs in sorted(by_prop.items()):
        if prop == "P856":
            continue
        for action in (NEU, PRUEFEN):
            g = groups(rs, action, date, labels)
            if prop in ("P749", "P1366", "P1365") and action == NEU:
                continue
            files += export.write_qs_groups(g, prop, tag, action, date)
    report = export.out_path(date, f"{tag}_bericht", ".csv")
    with report.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["qid", "label", "ror", "property", "wert_wikidata", "wert_ror", "aktion", "hinweis"])
        for r in sorted(rows, key=lambda r: (r.prop, r.action, int(r.qid[1:]))):
            if r.action != VORHANDEN:
                w.writerow([r.qid, labels.get(r.qid, ""), r.ror, r.prop, r.current, r.value, r.action, r.note])

    stats = Counter((r.prop, r.action) for r in rows)
    for p in web_props:
        stats[("P856", "website_" + p.status)] += 1
    summary = {"date": date, "country": country, "dump": dump.name, "pool": len(ents), "ror_im_land": len(mine),
               "mit_ror": len(usable), "stats": stats, "files": [p.name for p in files] + [report.name]}
    write_summary(summary, export.out_path(date, tag, ".md"))
    return summary


def write_summary(s: dict, path: Path) -> None:
    props = sorted({p for p, _ in s["stats"]})
    actions = [NEU, PRUEFEN, BERICHT, VORHANDEN]
    out = [f"# ROR-Abgleich {s['country']} ({s['date']})", "",
           f"Dump `{s['dump']}` (CC0). ROR-Sätze im Land: {s['ror_im_land']}; Pool: {s['pool']} Items, "
           f"davon {s['mit_ror']} mit genau einer gültigen ROR-ID.", "",
           "| Eigenschaft | " + " | ".join(actions) + " |", "|---|" + "---:|" * len(actions)]
    for p in props:
        out.append(f"| {p} | " + " | ".join(str(s["stats"].get((p, a), 0)) for a in actions) + " |")
    web = {a.removeprefix("website_"): n for (p, a), n in s["stats"].items() if a.startswith("website_")}
    if web:
        out += ["", "Websites ohne P856 nach Linkprüfung: " + ", ".join(f"{k} {v}" for k, v in sorted(web.items()))]
    out += ["", "Dateien:", ""] + [f"- `{n}`" for n in s["files"]]
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
