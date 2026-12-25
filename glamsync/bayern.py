"""Baudenkmäler in Bayern: Ergänzungen mit BLfD-Aktennummer (P4244).

Wikidata kennt rund 165.000 Aktennummern (Stand 25.12.2026; fast alle mit P625 und P131, aber nur 66.000 mit Bild
und 4.300 mit Baujahr). Quellen:
  Wikipedia  Listen mit „Denkmalliste Bayern Tabellenzeile“ bzw. „Tabellenzeile Baudenkmal Bayern“ (2.301 Listen):
             Nummer (D-…/E-…), Bezeichnung, Adresse, NS/EW, Bild, Artikel, Wikidata, Commonscat, Ortsteil
  amtlich    Denkmalliste des BLfD als PDF je Gemeinde (`sources/blfd.py`, Schritt `--amtlich`)

`run` = `sachsen.run` mit dem Profil BY (P18, P625, P6375 aus der Wikipedia-Zeile, Gegenprobe Abstand/Wikidata-Feld)
und P4244 für Items, die das Wikidata-Feld einer Zeile nennt. Ensembles (E-…) bekommen keine Bilder/Koordinaten aus
den Listen (eine Zeile, viele Gebäude); in `parse_rows` deshalb nur D-Nummern."""

from __future__ import annotations

import logging
import re

from . import sachsen, sachsenanhalt
from .http import CachedClient
from .sachsen import Row
from .sources import wplisten

log = logging.getLogger(__name__)

BAYERN = "Q980"
PROP = "P4244"
TEMPLATES = ("Tabellenzeile Baudenkmal Bayern", "Denkmalliste Bayern Tabellenzeile")
_TMPL = re.compile(r"\{\{\s*(?:" + "|".join(re.escape(t) for t in TEMPLATES) + r")\s*(.*?)\n?\s*\}\}", re.S)
ID = re.compile(r"D-\d-\d{2,3}-\d{3}-\d+")


def norm_id(v: str) -> str:
    v = re.sub(r"&nbsp;|\s", "", v or "").replace("–", "-")
    return v if ID.fullmatch(v) else ""


def parse_rows(text: str, page: str) -> list[Row]:
    rows = []
    for m in _TMPL.finditer(text):
        d = wplisten._fields(m.group(1))
        i = norm_id(d.get("Nummer", ""))
        if not i:
            continue
        q = d.get("Wikidata", "").strip()
        ns, ew = d.get("NS", "").strip(), d.get("EW", "").strip()
        rows.append(Row(id=i, page=page, name=sachsen._tidy(d.get("Bezeichnung", "")),
                        adresse=sachsen._tidy(d.get("Adresse", "")),
                        commonscat=d.get("Commonscat", "").replace("_", " ").strip(),
                        ortsteil=sachsen._tidy(d.get("Ortsteil", "")),
                        artikel=sachsen._article({"Artikel": d.get("Artikel", ""), "Name": d.get("Bezeichnung", "")}),
                        bild=d.get("Bild", "").replace("_", " ").strip(),
                        wikidata=q if re.fullmatch(r"Q\d+", q) else "",
                        lat=wplisten._float(ns) if ns and ns != "x" else None,
                        lon=wplisten._float(ew) if ew and ns != "x" else None))
    return rows


BY = sachsen.Profil(BAYERN, PROP, TEMPLATES[0], "09", parse_rows, lambda r: "")


def run(client: CachedClient, date: str | None = None) -> dict:
    s = sachsen.run(client, date, prof=BY)
    lw = sachsenanhalt.liste_wikidata(client, date, prof=BY)
    s["stats"].update(lw["stats"])
    s["files"] += lw["files"]
    return s


# --- amtliche Denkmalliste: Baujahr (P571) und Abgleich ---------------------------------------------------

_YEAR = re.compile(r"(?<![\d/.\-])(1\d{3}|20[0-2]\d)(?![\d])")
# Hinweise, dass der Hauptabschnitt mehrere Bauphasen nennt oder das Jahr nicht den Bau meint
_PHASES = re.compile(r"Jh\.|Jahrhundert|im Kern|älter|Umbau|umgebaut|verändert|erneuert|erweitert|Erweiterung"
                     r"|Wiederaufbau|wiederaufgebaut|Anbau|aufgestockt|Aufstockung|renoviert|restauriert"
                     r"|mittelalterlich|Vorgänger|\bnach\b|\bvor\b|\bseit\b|\bbis\b|\(\s*\d{4}", re.I)
_SOFT = re.compile(r"(?:wohl|um|bez\.|bezeichnet|dat\.|datiert|erbaut|errichtet)?\s*(\d{4})(?:\s*[/\-–]\s*\d{2,4})?")


def dating(text: str) -> tuple[str, str]:
    """Baujahr aus der amtlichen Beschreibung: Hauptabschnitt (bis zum ersten „;“) endet auf ein einzelnes Jahr
    („Wohnhaus, zweigeschossiger Walmdachbau, 1904.“) und nennt sonst keine Datierung → (Jahr, "frei");
    „wohl 1907“, „bez. 1747“, „1904/05“ am Ende oder weitere Phasen → (Jahr, "pruefen"); sonst ("", "")."""
    main = text.split(";")[0].strip().rstrip(".")
    years = {y for y in _YEAR.findall(main) if 1000 <= int(y) <= 2026}
    if not years:
        return "", ""
    last = main.rsplit(",", 1)[-1].strip()
    if re.fullmatch(r"\d{4}", last) and last in years and len(years) == 1 and not _PHASES.search(main):
        return last, "frei"
    if (m := _SOFT.fullmatch(last)) and 1000 <= int(m.group(1)) <= 2026:
        return m.group(1), "pruefen"
    return "", ""


def _gemeinden(wd) -> list[str]:
    """Gemeindeschlüssel Bayerns ohne „09“ (aktuelle Gemeinden und gemeindefreie Gebiete mit Schlüssel)."""
    return sorted({b["ags"][2:] for b in wd.query("""SELECT DISTINCT ?ags WHERE { ?g wdt:P439 ?ags
        FILTER(STRSTARTS(?ags, "09") && STRLEN(?ags) = 8) FILTER NOT EXISTS { ?g wdt:P576 [] } }""")})


def amtlich(client: CachedClient, date: str | None = None) -> dict:
    """P571 aus der amtlichen Liste für Items ohne Baujahr; Bericht: Wikidata-/Wikipedia-Nummern, die in der
    geladenen Gemeindeliste fehlen (gestrichen?), amtliche Baudenkmäler ohne Item."""
    import csv
    from collections import Counter, defaultdict

    from . import export
    from .sources import blfd
    from .sources.wikidata import Wikidata

    date = date or export.today()
    wd = Wikidata(client, patient=True)
    gem = _gemeinden(wd)
    official = {e.id: e for e in blfd.entries(client, gem)}
    loaded = {e.ags for e in official.values()}
    items_of: dict[str, set[str]] = defaultdict(set)
    ids_of: dict[str, set[str]] = defaultdict(set)
    for q, v in wd.all_values(PROP):
        items_of[v].add(q)
        ids_of[q].add(v)
    lack = sachsen._missing(wd, "P571", PROP)
    ref = lambda i: f'\tS248\tQ812203\tS4244\t"{i}"\tS813\t+{date}T00:00:00Z/11'  # noqa: E731
    groups: dict[str, list[list[str]]] = defaultdict(list)
    stats: Counter = Counter()
    report = []
    for i, e in sorted(official.items()):
        stats[e.kind] += 1
        if e.kind != "bau":
            continue
        qs = items_of.get(i, set())
        if not qs:
            stats["bau_ohne_item"] += 1
            report.append({"id": i, "qid": "", "status": "ohne_item", "adresse": e.adresse, "text": e.text[:200]})
            continue
        if len(qs) > 1 or any(len(ids_of[q]) > 1 for q in qs):
            stats["mehrdeutig"] += 1
            continue
        q = next(iter(qs))
        if q not in lack:
            continue
        y, st = dating(e.text)
        if not y:
            continue
        main = e.text.split(";")[0][:150]
        line = f"{q}\tP571\t+{y}-00-00T00:00:00Z/9" + ref(i)
        groups[st].append([line] if st == "frei" else [f"## {i} {e.adresse} – „{main}“".replace("|", "/"), "#" + line])
    # Nummern auf Wikidata, die in der (geladenen) Gemeindeliste nicht mehr stehen
    for v, qs in sorted(items_of.items()):
        m = re.fullmatch(r"D-(\d)-(\d{2})-(\d{3})-\d+", v)  # D-2-73-111-89 → Gemeinde 273111
        if m and "".join(m.groups()) in loaded and v not in official:
            stats["wd_nicht_amtlich"] += 1
            report.append({"id": v, "qid": ",".join(sorted(qs)), "status": "nicht_amtlich", "adresse": "", "text": ""})
    files = []
    for st, gs in sorted(groups.items()):
        files += export.write_qs_groups(gs, "P571", BAYERN, f"denkmale_amtlich_{st}", date)
        stats[f"P571 {st}"] = len(gs)
    p = export.out_path(date, f"denkmale_amtlich_bericht_{BAYERN}", ".csv")
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "qid", "status", "adresse", "text"], delimiter=";")
        w.writeheader()
        w.writerows(report)
    stats["gemeinden"], stats["listen_geladen"] = len(gem), len(loaded)
    stats["stand"] = ",".join(sorted({e.stand for e in official.values()}))
    return {"stats": dict(stats), "files": [str(f) for f in files], "bericht": str(p)}
