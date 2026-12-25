"""Berliner Kulturdenkmale: Ergänzungen für vorhandene Items mit Berliner Denkmalnummer (P2424).

Fast jedes Berliner Denkmal hat schon ein Item (Stand 25.12.2026: 8.290 der 8.319 Objekte im WFS
„Denkmale“ des Landes, Lizenz dl-de/zero-2.0). Es fehlen vor allem Anschrift (P6375), Baujahr (P571)
und Bild (P18). Quelle dafür sind die Wikipedia-Listen „Liste der Kulturdenkmale in Berlin-…“
(Tabellen mit Zeilen `| id="LDL09066256" | {{LDLBerlin|09066256|…}}`, danach Lage, Bezeichnung,
Beschreibung, Bild).

Zuordnung nur über die Nummer, mit Gegenprobe (Lehre aus Lübeck 25.12.2026): Liegt die Koordinate der
Listenzeile mehr als MAX_M vom Item entfernt oder hat das Item bzw. die Nummer mehrere Partner, kommt nichts
in die freien Dateien.
  P6375  nur Baudenkmale mit Hausnummer, erste Zeile der Lage + „, Berlin“; Klammerzusatz → Prüfdatei
  P18    nur vorhandene Commons-Dateien (nach Weiterleitung)
  Zeilen mit Bestandteilen (rowspan): Beschreibung und Bild der ersten Unterzeile gehören zu einem Teil →
         weder P571 noch P18
  P571   nur ein einzelnes Jahr am Anfang der Beschreibung („1885 von Max Nagel …“); „um 1910“,
         „1888–1890“ → Prüfdatei
  P18    nur Bau- und Gartendenkmale, Bild nur in einer Zeile der Listen verwendet
  P625   Koordinate der Liste, wenn das Item keine hat
Beleg: Wikipedia-Liste (S143 Q48183, S4656 URL, S813)."""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from . import export, geo
from .http import CachedClient
from .sources import wplisten
from .sources.wikidata import Wikidata

log = logging.getLogger(__name__)

BERLIN = "Q64"
PREFIX = "Liste der Kulturdenkmale in Berlin"
MAX_M = 300.0
_ROW = re.compile(r'^\|[^\n]*?id="LDL(\d{8})"', re.M)
_COORD = re.compile(r"NS=([\d.]+)\|EW=([\d.]+)")
_IMG = re.compile(r"\[\[(?:Datei|File|Bild):([^|\]]+)")
_YEAR = re.compile(r"^\s*(\d{4})(?![\d–\-/])(?!\s*[–\-/]\s*\d)(?:\s|,|;|$)")


@dataclass
class Row:
    id: str
    section: str
    page: str
    lage: str = ""
    name: str = ""
    beschreibung: str = ""
    bild: str = ""
    lat: float | None = None
    lon: float | None = None
    teile: bool = False  # rowspan: Beschreibung und Bild gehören zu einem Bestandteil


def _clean_cell(c: str) -> str:
    c = re.sub(r'^\s*(?:(?:rowspan|colspan|style|class)="[^"]*"\s*)+\|', "", c)  # Zellattribute
    return c.strip()


def _tidy(v: str) -> str:
    """Wikitext einer Zelle ohne Einzelnachweise, Anker und nowrap, Links aufgelöst."""
    v = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", v, flags=re.S)
    v = re.sub(r"\{\{\s*Anker\s*\|[^{}]*\}\}", "", v)
    v = re.sub(r"\{\{\s*(?:nowrap|0|nobr)\s*\|([^{}]*)\}\}", r"\1", v)
    return wplisten._WIKILINK.sub(r"\1", v)


def kind(section: str) -> str:
    s = section.lower()
    if "ensemble" in s:
        return "Ensemble"
    if "gesamtanlage" in s:
        return "Gesamtanlage"
    if "garten" in s:
        return "Gartendenkmal"
    if "boden" in s:
        return "Bodendenkmal"
    if "baudenkmal" in s:
        return "Baudenkmal"
    return ""


def parse_rows(text: str, page: str) -> list[Row]:
    """Hauptzeilen der Tabellen (Zeilen mit eigener Lage-Zelle). Bestandteile, die als Fließtext in der
    Nummernzelle stehen („… – Hähnelstraße 9, Mietshaus, um 1910“), entfallen."""
    heads = [(m.start(), wplisten._plain(m.group(2))) for m in wplisten._HEAD.finditer(text)]
    rows = []
    for m in _ROW.finditer(text):
        end = text.find("\n|-", m.end())
        end = text.find("\n|}", m.end()) if end < 0 else end
        block = text[m.start():end if end > 0 else len(text)]
        first = block.split("\n", 1)[0]
        if "–" in first.split("}}", 1)[-1]:  # Bestandteil inline
            continue
        cells = [_clean_cell(c) for c in re.split(r"\n\|(?![-}])", "\n" + block)[2:]]
        if len(cells) < 3:
            continue
        section = next((h for pos, h in reversed(heads) if pos < m.start()), "")
        lage_raw = cells[0]
        lage = re.split(r"<br\s*/?>|<small>|\(\{\{", _tidy(lage_raw), maxsplit=1)[0].strip().lstrip("|").strip().rstrip(",;").strip()
        c = _COORD.search(lage_raw)
        img = _IMG.search(cells[-1]) if cells else None
        rows.append(Row(id=m.group(1), section=section, page=page,
                        lage=wplisten._addr(wplisten._plain(lage)),
                        name=wplisten._plain(re.split(r"''Baudenkmale siehe|''Bestandteil|<br", _tidy(cells[1]))[0]),
                        beschreibung=wplisten._plain(cells[2]) if len(cells) > 3 else "",
                        bild=img.group(1).replace("_", " ").strip() if img else "",
                        lat=float(c.group(1)) if c else None, lon=float(c.group(2)) if c else None,
                        teile="rowspan" in first))
    return rows


def list_titles(client: CachedClient) -> list[str]:
    titles, cont = [], {}
    while True:
        d = client.get_json(wplisten.API, params={"action": "query", "list": "allpages", "apprefix": PREFIX,
                                                  "apnamespace": 0, "aplimit": 500, "apfilterredir": "nonredirects",
                                                  "format": "json", **cont})
        titles += [p["title"] for p in d["query"]["allpages"]]
        if "continue" not in d:
            return titles
        cont = {"apcontinue": d["continue"]["apcontinue"]}


def year_of(text: str) -> tuple[str, str]:
    """(Jahr, Status): „1885 von …“ → (1885, frei); „um 1910“, „1888–1890“ → (Jahr, pruefen); sonst leer."""
    m = _YEAR.match(text)
    if m:
        return m.group(1), "frei"
    m = re.match(r"^\s*(?:um|ca\.)?\s*(\d{4})", text)
    return (m.group(1), "pruefen") if m else ("", "")


def _url(page: str) -> str:
    return "https://de.wikipedia.org/wiki/" + page.replace(" ", "_")


def _ref(page: str, date: str) -> str:
    return f'\tS143\tQ48183\tS4656\t"{_url(page)}"\tS813\t+{date}T00:00:00Z/11'


def run(client: CachedClient, date: str | None = None) -> dict:
    date = date or export.today()
    wd = Wikidata(client)
    titles = list_titles(client)
    texts = wplisten._wikitexts(client, titles)
    rows: list[Row] = []
    for t, x in texts.items():
        rows += parse_rows(x, t)
    log.info("Berlin: %d Listen, %d Zeilen", len(texts), len(rows))
    by_id: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        by_id[r.id].append(r)
    items_of: dict[str, set[str]] = defaultdict(set)
    ids_of: dict[str, set[str]] = defaultdict(set)
    for q, v in wd.all_values("P2424"):
        items_of[v].add(q)
        ids_of[q].add(v)
    cand = sorted({q for i in by_id for q in items_of.get(i, ())})
    ent = wd.entity_claims(cand, ("P625", "P6375", "P571", "P18", "P1435", "P31"))
    img_use = Counter(r.bild for r in rows if r.bild)
    files_ok = wplisten.commons_existing(client, ["File:" + r.bild for r in rows if r.bild and img_use[r.bild] == 1])
    out: dict[str, list[list[str]]] = defaultdict(list)
    report = []
    stats = Counter()
    for i, rs in sorted(by_id.items()):
        r = rs[0]
        k = kind(r.section)
        qs = items_of.get(i, set())
        status, note = "", ""
        if not qs:
            status = "kein_item"
        elif len(qs) > 1 or any(len(ids_of[q]) > 1 for q in qs):
            status, note = "mehrdeutig", "Nummer an mehreren Items oder Item mit mehreren Nummern"
        if status:
            stats[status] += 1
            report.append({"id": i, "qid": ",".join(sorted(qs)), "status": status, "art": k, "lage": r.lage,
                           "name": r.name, "hinweis": note, "seite": r.page})
            continue
        q = next(iter(qs))
        c = ent.get(q, {}).get("claims", {})
        pts = [x["value"] for x in c.get("P625", []) if isinstance(x["value"], dict)]
        dist = (min(geo.distance_m((r.lat, r.lon), (p["latitude"], p["longitude"])) for p in pts)
                if pts and r.lat else None)
        far = dist is not None and dist > MAX_M
        st = "pruefen" if far else "frei"
        props = []
        hdr = f"## {i} {r.name} – {r.lage}" + (f" – Item {round(dist)} m entfernt" if far else "")
        if (not c.get("P6375") and k == "Baudenkmal" and re.search(r"\d", r.lage) and export.qs_safe(r.lage)
                and not re.search(r"[|{}<>\[\]=]", r.lage)):
            s6 = "pruefen" if far or "(" in r.lage else "frei"  # „Andreasstraße (vor Nr. 21A)“
            out[f"P6375|{s6}"].append([hdr, f'{q}\tP6375\tde:"{r.lage}, Berlin"' + _ref(r.page, date)])
            props.append("P6375")
        if not c.get("P571") and k == "Baudenkmal" and not r.teile:
            y, ys = year_of(r.beschreibung)
            if y:
                s2 = "pruefen" if far or ys == "pruefen" else "frei"
                out[f"P571|{s2}"].append([f"{hdr} – „{r.beschreibung[:60]}“",
                                          f"{q}\tP571\t+{y}-00-00T00:00:00Z/9" + _ref(r.page, date)])
                props.append("P571")
        bild = files_ok.get("File:" + r.bild, "") if r.bild else ""
        if (not c.get("P18") and bild and not r.teile and img_use[r.bild] == 1 and k in ("Baudenkmal", "Gartendenkmal")
                and export.qs_safe(bild)):
            out[f"P18|{st}"].append([hdr, f'{q}\tP18\t"{bild}"'])
            props.append("P18")
        if not c.get("P625") and r.lat:
            out[f"P625|frei"].append([hdr, f"{q}\tP625\t@{r.lat:.6f}/{r.lon:.6f}" + _ref(r.page, date)])
            props.append("P625")
        stats["fern" if far else "zugeordnet"] += 1
        report.append({"id": i, "qid": q, "status": "fern" if far else "zugeordnet", "art": k, "lage": r.lage,
                       "name": r.name, "hinweis": (f"{round(dist)} m" if dist is not None else "")
                       + (" " + ",".join(props) if props else ""), "seite": r.page})
    files = []
    for key, groups in sorted(out.items()):
        prop, st = key.split("|")
        if st == "pruefen":
            groups = [[g[0]] + ["#" + x for x in g[1:]] for g in groups]
        files += export.write_qs_groups(groups, prop, BERLIN, f"denkmale_{st}", date)
        stats[f"{prop} {st}"] = len(groups)
    p = export.out_path(date, f"denkmale_bericht_{BERLIN}", ".csv")
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "qid", "status", "art", "lage", "name", "hinweis", "seite"],
                           delimiter=";")
        w.writeheader()
        w.writerows(report)
    stats["listen"], stats["zeilen"], stats["nummern"] = len(texts), len(rows), len(by_id)
    stats["wd_nummern_ohne_liste"] = sum(1 for v in items_of if v not in by_id and "," not in v)
    return {"stats": dict(stats), "files": [str(f) for f in files], "bericht": str(p)}
