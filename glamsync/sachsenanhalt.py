"""Kulturdenkmale in Sachsen-Anhalt: Ergänzungen und Neuanlagen mit Kulturdenkmal-ID Sachsen-Anhalt (P9148).

Quelle sind die Wikipedia-Listen mit der Vorlage „Denkmalliste Sachsen-Anhalt Tabellenzeile“ (Stand 25.12.2026:
371 Listen, rund 37.000 Zeilen). Sie beruhen auf dem Denkmalverzeichnis des Landes, das nur als Antwort auf Kleine
Anfragen im Landtag veröffentlicht ist (Drs. 6/3905 von 2015, Nachträge Drs. 7/5874 von 2020); das
Denkmalinformationssystem des Landesamts ist kein offener Datensatz. Wikidata kennt rund 5.400 Nummern.

Felder wie in Sachsen (ID, Name, Adresse, NS/EW, Bild, Artikel, Wikidata, Commonscat, Ortsteil, Datierung), dazu
`Ausweisungsart`. IDs stehen mit Leerzeichen („094 06227“) und haben 8 Stellen; 11 oder 14 Stellen sind
Teilobjekte (gruppe = die ersten 8). Ablauf über `sachsen.run`/`sachsen.create` mit dem Profil ST:
  Ergänzungen  P18, P625, P6375, P571 wie in Sachsen (Beleg Wikipedia-Liste), dazu P9148 für Items, die das
               Wikidata-Feld einer Zeile nennt (`liste_wikidata`)
  Neuanlagen   nur Ausweisungsart Baudenkmal oder Kleindenkmal mit achtstelliger Nummer; keine Denkmalbereiche,
               Teilobjekte, beweglichen Kulturdenkmale"""

from __future__ import annotations

import logging
import re
from collections import Counter, defaultdict

from . import export, geo, sachsen
from .http import CachedClient
from .sachsen import Row
from .sources import wplisten
from .sources.wikidata import Wikidata

log = logging.getLogger(__name__)

SACHSEN_ANHALT = "Q1206"
PROP = "P9148"
TEMPLATE = "Denkmalliste Sachsen-Anhalt Tabellenzeile"
MAX_M = 300.0
_TMPL = re.compile(r"\{\{\s*" + re.escape(TEMPLATE) + r"\s*(.*?)\n?\s*\}\}", re.S)
CREATE_ART = {"baudenkmal", "kleindenkmal"}


def norm_id(v: str) -> str:
    """„094 06227“, „094&nbsp;06227“ → „09406227“; sonst ''."""
    v = re.sub(r"&nbsp;|\s|<br\s*/?>", "", v or "")
    return v if re.fullmatch(r"\d{8}(?:\d{3}|\d{6})?", v) else ""


_HEADING = re.compile(r"^(={2,4})\s*(.+?)\s*\1\s*$", re.M)
NOT_PLACE = re.compile(r"Legende|Einzelnachweis|Literatur|Weblinks|Anmerkung|Quellen|Siehe auch|Ehemalige|Bodendenkmal"
                       r"|Denkmalbereich|Kulturdenkmal", re.I)
SAMMEL = re.compile(r"(?:Denkmale|Grabmale|Grabdenkmale|Grabsteine|Gedenksteine|Kreuzsteine|Grenzsteine|Meilensteine)")


def heading_place(h: str) -> str:
    """„[[Osternienburg]]“, „[[Dedeleben (Huy)|Dedeleben]]“, „Ortsteil Chörau“ → Ortsname; sonst ''."""
    m = re.fullmatch(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", h.strip())
    name = (m.group(2) or re.sub(r"\s*\(.*\)$", "", m.group(1))) if m else wplisten._plain(h)
    name = re.sub(r"^(?:Ortsteil|Ortschaft|Stadtteil|Gemarkung)\s+", "", name.strip())
    return "" if not name or NOT_PLACE.search(name) or len(name) > 40 else name


def parse_rows(text: str, page: str) -> list[Row]:
    rows = []
    heads = [(h.start(), heading_place(h.group(2))) for h in _HEADING.finditer(text)]
    for m in _TMPL.finditer(text):
        d = wplisten._fields(m.group(1))
        full = norm_id(d.get("ID", ""))
        if not full:
            continue
        q = d.get("Wikidata", "").strip()
        ns, ew = d.get("NS", "").strip(), d.get("EW", "").strip()
        bild = d.get("Bild", "").replace("_", " ").strip()
        rows.append(Row(id=full, page=page, name=sachsen._tidy(d.get("Name", "")),
                        adresse=sachsen._tidy(d.get("Adresse", "")),
                        commonscat=d.get("Commonscat", "").replace("_", " ").strip(),
                        ortsteil=sachsen._tidy(d.get("Ortsteil", ""))
                        or next((n for pos, n in reversed(heads) if pos < m.start()), ""),
                        artikel=sachsen._article(d),
                        gruppe=full[:8] if len(full) > 8 else "",
                        datierung=sachsen._tidy(d.get("Datierung", "")), sort=d.get("Datierung-sort", "").strip(),
                        bild="" if bild in ("n", "u", "b") else bild,
                        wikidata=q if re.fullmatch(r"Q\d+", q) else "",
                        art=sachsen._tidy(d.get("Ausweisungsart", "")),
                        lat=wplisten._float(ns) if ns else None, lon=wplisten._float(ew) if ew else None))
    return rows


def skip(r: Row) -> str:
    """Grund gegen eine Neuanlage (Profil ST)."""
    if r.gruppe or len(r.id) != 8:
        return "teilobjekt"
    if r.art.lower() not in CREATE_ART:
        return "ausweisungsart"
    if SAMMEL.fullmatch(r.name.strip()):
        return "sammeleintrag"
    return ""


ST = sachsen.Profil(SACHSEN_ANHALT, PROP, TEMPLATE, "15", parse_rows, skip)


def run(client: CachedClient, date: str | None = None) -> dict:
    s = sachsen.run(client, date, prof=ST)
    lw = liste_wikidata(client, date)
    s["stats"].update(lw["stats"])
    s["files"] += lw["files"]
    return s


def liste_wikidata(client: CachedClient, date: str | None = None, prof: sachsen.Profil | None = None) -> dict:
    """Zeile nennt im Feld „Wikidata“ ein Item, ihre Nummer hat noch kein Item → P9148 dort nachtragen.
    Prüffall: Item hat schon eine P9148, ist > MAX_M entfernt oder ohne Koordinate, steht in mehreren Zeilen oder
    ist ein Ort, eine Organisation o. ä."""
    prof = prof or ST
    PROP = prof.prop  # noqa: N806 – Name wie die Modulkonstante
    date = date or export.today()
    wd = Wikidata(client, patient=True)
    texts = wplisten._wikitexts(client, sachsen.list_pages(client, prof.template))
    rows = [r for t, x in texts.items() for r in prof.parse(x, t)]
    numbers = sachsen._all_numbers(wd, PROP)
    named_use = Counter(r.wikidata for r in rows if r.wikidata)
    cand = {}
    for r in rows:
        if r.wikidata and not r.gruppe and r.id not in numbers:
            cand.setdefault(r.id, r)
    ent = wd.entity_claims({r.wikidata for r in cand.values()}, (PROP, "P625", "P31")) if cand else {}
    cls = wd.labels_of({c["value"] for x in ent.values() for c in x.get("claims", {}).get("P31", [])
                        if isinstance(c["value"], str)}) if ent else {}
    groups: dict[str, list[list[str]]] = defaultdict(list)
    for i, r in sorted(cand.items()):
        c = ent.get(r.wikidata, {}).get("claims", {})
        pts = [x["value"] for x in c.get("P625", []) if isinstance(x["value"], dict)]
        d = min(geo.distance_m((r.lat, r.lon), (p["latitude"], p["longitude"])) for p in pts) if pts and r.lat and r.lon else None
        p31 = ", ".join(cls.get(x["value"], x["value"]) for x in c.get("P31", []) if isinstance(x["value"], str))
        notes = ([f"Item hat schon {PROP} {', '.join(x['value'] for x in c[PROP])}"] if c.get(PROP) else []) \
            + ([f"{round(d)} m entfernt"] if d is not None and d > MAX_M else []) \
            + (["Item ohne Koordinate"] if d is None else []) \
            + ([f"Item in {named_use[r.wikidata]} Zeilen"] if named_use[r.wikidata] > 1 else []) \
            + ([f"Klasse {p31}"] if sachsen.NOT_SAME_CLASS.search(p31) else [])
        st = "pruefen" if notes else "frei"
        line = f'{r.wikidata}\t{PROP}\t"{i}"' + sachsen._ref(r.page, date)
        hdr = (f"## {i} {r.name[:100]} – {r.adresse} → {r.wikidata} ({p31 or 'ohne P31'})"
               + (" – " + "; ".join(notes) if notes else "")).replace("|", "/")
        groups[st].append([hdr, "#" + line] if notes else [line])  # freie Dateien ohne Kommentarzeilen
    files, stats = [], {}
    for st, gs in sorted(groups.items()):
        files += export.write_qs_groups(gs, PROP, prof.qid, f"liste_wikidata_{st}", date)
        stats[f"{PROP} liste_wikidata_{st}"] = len(gs)
    return {"stats": stats, "files": [str(f) for f in files]}


def create(client: CachedClient, limit: int = 100, per_place: int = 3, date: str | None = None,
           tag: str = "denkmale_pilot") -> dict:
    return sachsen.create(client, limit, per_place, date, tag, prof=ST)
