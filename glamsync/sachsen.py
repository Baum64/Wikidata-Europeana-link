"""Sächsische Kulturdenkmale: Ergänzungen für vorhandene Items mit Objekt-ID des LfD Sachsen (P1708).

Rund 91.000 Items mit P1708 gibt es schon (Massenimport). Es fehlen vor allem Bild (P18), Baujahr (P571),
Anschrift (P6375) und Koordinate (P625). Quelle: die Wikipedia-Listen mit der Vorlage
„Denkmalliste Sachsen Tabellenzeile“ (ID, Name, Adresse, NS/EW, Datierung, Datierung-sort, Bild, Ortsteil,
Wikidata).

Gegenprobe wie in Berlin (`glamsync/berlin.py`): nur über die Nummer, nicht bei Nummern an mehreren Items
oder Items mit mehreren Nummern; Prüfdatei, wenn die Listenkoordinate mehr als MAX_M vom Item liegt oder
das Wikidata-Feld der Zeile ein anderes Item nennt.
  P18    nur fehlendes Bild, Datei existiert auf Commons, nur in einer Zeile verwendet
  P625   Koordinate der Liste, wenn das Item keine hat
  P6375  Adresse mit Hausnummer, ohne Klammer („(Flurstück 2062/II)“) + „, <Gemeinde>“ (Gemeinde aus P131)
  P571   Datierung-sort „1876 - 1876“ und Datierung beginnt mit dem Jahr („1876 (Brücke)“); „bezeichnet 1876“,
         „um 1900“, Zeiträume → Prüfdatei
Beleg: Wikipedia-Liste (S143 Q48183, S4656 URL, S813)."""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Callable

from . import denkmale, export, geo
from .http import CachedClient
from .sources import wplisten
from .sources.wikidata import Wikidata

log = logging.getLogger(__name__)

SACHSEN = "Q1202"
TEMPLATE = "Denkmalliste Sachsen Tabellenzeile"
MAX_M = 300.0
_TMPL = re.compile(r"\{\{\s*" + re.escape(TEMPLATE) + r"\s*(.*?)\n\s*\}\}", re.S)


@dataclass
class Row:
    id: str
    page: str
    name: str = ""
    adresse: str = ""
    datierung: str = ""
    sort: str = ""
    bild: str = ""
    wikidata: str = ""
    lat: float | None = None
    lon: float | None = None
    commonscat: str = ""
    ortsteil: str = ""
    artikel: str = ""  # Feld „Artikel“ oder Link am Anfang des Namens („[[Villa Wollner|Wollner-Villa]]“)
    ehemalig: bool = False
    gruppe: str = ""  # „Einzeldenkmal der Sachgesamtheit [[…#09306181|09306181]]“ → 09306181
    art: str = ""  # Ausweisungsart (Sachsen-Anhalt: Baudenkmal, Denkmalbereich, Teilobjekt …)


def _tidy(v: str) -> str:
    v = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", v, flags=re.S)
    v = re.sub(r"\{\{\s*(?:nowrap|0|nobr)\s*\|([^{}]*)\}\}", r"\1", v)
    v = re.sub(r"<br\s*/?>", "; ", v)
    return wplisten._addr(wplisten._plain(v))


_LEAD_LINK = re.compile(r"\s*\[\[([^\]|#]+)(?:\|[^\]]*)?\]\]")


def _article(d: dict[str, str]) -> str:
    """Artikel zur Zeile: Feld „Artikel“, sonst ein Link, mit dem der Name beginnt (keine Liste, kein Abschnitt)."""
    a = d.get("Artikel", "").replace("_", " ").strip()
    if not a and (m := _LEAD_LINK.match(d.get("Name", ""))):
        a = m.group(1).strip()
    return "" if not a or "#" in a or a.startswith("Liste ") or "[" in a else a[:1].upper() + a[1:]


def parse_rows(text: str, page: str) -> list[Row]:
    rows = []
    for m in _TMPL.finditer(text):
        d = wplisten._fields(m.group(1))
        i = d.get("ID", "").strip()
        if not re.fullmatch(r"\d{8}", i):
            continue
        q = d.get("Wikidata", "").strip()
        g = re.search(r"Sachgesamtheit[^\]]*?#(\d{8})", d.get("Name", "")) \
            or re.search(r"(?:Sachgesamtheit|ID-Nr\.?)\s*(\d{7,8})\b", _tidy(d.get("Name", "")))
        rows.append(Row(id=i, page=page, name=_tidy(d.get("Name", "")), adresse=_tidy(d.get("Adresse", "")),
                        commonscat=d.get("Commonscat", "").replace("_", " ").strip(),
                        ortsteil=_tidy(d.get("Ortsteil", "")), artikel=_article(d),
                        ehemalig=bool(d.get("ehemalig", "").strip()), gruppe=g.group(1).zfill(8) if g else "",
                        datierung=_tidy(d.get("Datierung", "")), sort=d.get("Datierung-sort", "").strip(),
                        bild=d.get("Bild", "").replace("_", " ").strip(),
                        wikidata=q if re.fullmatch(r"Q\d+", q) else "",
                        lat=wplisten._float(d.get("NS", "").strip()) if d.get("NS", "").strip() else None,
                        lon=wplisten._float(d.get("EW", "").strip()) if d.get("EW", "").strip() else None))
    return rows


def year_of(datierung: str, sort: str) -> tuple[str, str]:
    """(Jahr, frei|pruefen) oder ("", "")."""
    m = re.fullmatch(r"\s*(\d{4})\s*[-–]\s*(\d{4})\s*", sort or "") or re.fullmatch(r"\s*(\d{4})()\s*", sort or "")
    single = m and m.group(1) == (m.group(2) or m.group(1))
    if single and re.match(rf"\s*{m.group(1)}(?![\d–\-/])(?!\s*[–\-/]\s*\d)", datierung) \
            and not re.search(r"älter|Kern|Teil|;", datierung):  # „1887 (ältere Gebäude)“: nur ein Teil
        return m.group(1), "frei"
    if m:
        return m.group(1), "pruefen"
    y = re.search(r"\b(1\d{3}|20[0-2]\d)\b", datierung)
    return (y.group(1), "pruefen") if y else ("", "")


def address_ok(a: str) -> bool:
    return bool(a) and not a.startswith("(") and bool(re.search(r"\d", a)) and export.qs_safe(a) \
        and not re.search(r"[|{}<>\[\]=]", a) and "Flurstück" not in a


@dataclass(frozen=True)
class Profil:
    """Land mit Wikipedia-Listen im Format der sächsischen Vorlage (ID, Name, Adresse, NS/EW, Bild, Artikel,
    Wikidata, Commonscat, Ortsteil, Datierung): Sachsen, Sachsen-Anhalt (glamsync/sachsenanhalt.py)."""
    qid: str  # Land, auch Schlüssel in denkmale.LAENDER und Dateinamen
    prop: str  # Denkmal-ID
    template: str
    ags: str  # Gemeindeschlüssel-Präfix
    parse: Callable[[str, str], list["Row"]]
    skip: Callable[["Row"], str] = lambda r: ""  # Grund, keine Neuanlage vorzuschlagen ("" = Kandidat)


def list_pages(client: CachedClient, template: str = TEMPLATE) -> list[str]:
    titles, cont = [], {}
    while True:
        d = client.get_json(wplisten.API, params={"action": "query", "list": "embeddedin",
                                                  "eititle": "Vorlage:" + template, "einamespace": 0,
                                                  "eilimit": 500, "format": "json", **cont})
        titles += [p["title"] for p in d["query"]["embeddedin"]]
        if "continue" not in d:
            return titles
        cont = {"eicontinue": d["continue"]["eicontinue"]}


def _ref(page: str, date: str) -> str:
    return f'\tS143\tQ48183\tS4656\t"https://de.wikipedia.org/wiki/{page.replace(" ", "_")}"\tS813\t+{date}T00:00:00Z/11'


def _missing(wd: Wikidata, prop: str, id_prop: str = "P1708") -> set[str]:
    return {b["i"].rsplit("/", 1)[-1] for b in wd.query(
        f"SELECT ?i WHERE {{ ?i wdt:{id_prop} [] . FILTER NOT EXISTS {{ ?i wdt:{prop} [] }} }}")}


def _municipalities(wd: Wikidata, qids: list[str]) -> dict[str, str]:
    """Item → deutsches Label der Gemeinde (P131 oder eine Stufe darüber, mit Gemeindeschlüssel P439)."""
    out = {}
    for i in range(0, len(qids), 150):
        vals = " ".join("wd:" + q for q in qids[i:i + 150])
        # Gemeinde = erste oder zweite P131-Stufe mit Gemeindeschlüssel (P439); Ortsteile haben keinen
        for b in wd.query(f"""SELECT ?i ?l WHERE {{ VALUES ?i {{ {vals} }} ?i wdt:P131/wdt:P131? ?g .
            ?g wdt:P439 [] ; rdfs:label ?l FILTER(lang(?l)="de") }}"""):
            out.setdefault(b["i"].rsplit("/", 1)[-1], b["l"])
    return out


def run(client: CachedClient, date: str | None = None, prof: Profil | None = None) -> dict:
    prof = prof or SN
    date = date or export.today()
    wd = Wikidata(client, patient=True)
    pages = list_pages(client, prof.template)
    texts = wplisten._wikitexts(client, pages)
    rows: list[Row] = []
    for t, x in texts.items():
        rows += prof.parse(x, t)
    log.info("%s: %d Listen, %d Zeilen", prof.qid, len(texts), len(rows))
    by_id: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        by_id[r.id].append(r)
    items_of: dict[str, set[str]] = defaultdict(set)
    ids_of: dict[str, set[str]] = defaultdict(set)
    for q, v in wd.all_values(prof.prop):
        items_of[v].add(q)
        ids_of[q].add(v)
    lack = {p: _missing(wd, p, prof.prop) for p in ("P18", "P625", "P6375", "P571")}
    coords: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for b in wd.query(f"SELECT ?i ?c WHERE {{ ?i wdt:{prof.prop} [] ; wdt:P625 ?c }}"):
        m = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", b["c"])
        if m:
            coords[b["i"].rsplit("/", 1)[-1]].append((float(m.group(2)), float(m.group(1))))
    img_use = Counter(r.bild for r in rows if r.bild)
    want_img = [r for r in rows if r.bild and img_use[r.bild] == 1
                and any(q in lack["P18"] for q in items_of.get(r.id, ()))]
    files_ok = wplisten.commons_existing(client, ["File:" + r.bild for r in want_img])
    addr_q = sorted({q for r in rows if address_ok(r.adresse) for q in items_of.get(r.id, ()) if q in lack["P6375"]})
    gem = _municipalities(wd, addr_q)
    out: dict[str, list[list[str]]] = defaultdict(list)
    report, stats = [], Counter()
    for i, rs in sorted(by_id.items()):
        r = rs[0]
        qs = items_of.get(i, set())
        if not qs:
            stats["kein_item"] += 1
            report.append({"id": i, "qid": r.wikidata, "status": "kein_item", "name": r.name, "adresse": r.adresse,
                           "hinweis": "", "seite": r.page})
            continue
        if len(qs) > 1 or any(len(ids_of[q]) > 1 for q in qs) or len(rs) > 1 and len({x.adresse for x in rs}) > 1:
            stats["mehrdeutig"] += 1
            report.append({"id": i, "qid": ",".join(sorted(qs)), "status": "mehrdeutig", "name": r.name,
                           "adresse": r.adresse, "hinweis": "", "seite": r.page})
            continue
        q = next(iter(qs))
        notes = []
        dist = (min(geo.distance_m((r.lat, r.lon), p) for p in coords[q]) if coords.get(q) and r.lat and r.lon
                else None)
        if dist is not None and dist > MAX_M:
            notes.append(f"Item {round(dist)} m entfernt")
        if r.wikidata and r.wikidata != q:
            notes.append(f"Liste nennt {r.wikidata}")
        st = "pruefen" if notes else "frei"
        hdr = f"## {i} {r.name} – {r.adresse}" + (" – " + "; ".join(notes) if notes else "")
        props = []
        bild = files_ok.get("File:" + r.bild, "") if r.bild else ""
        if q in lack["P18"] and bild and img_use[r.bild] == 1 and export.qs_safe(bild):
            out[f"P18|{st}"].append([hdr, f'{q}\tP18\t"{bild}"'])
            props.append("P18")
        if q in lack["P625"] and r.lat and r.lon:
            out[f"P625|{st}"].append([hdr, f"{q}\tP625\t@{r.lat:.6f}/{r.lon:.6f}" + _ref(r.page, date)])
            props.append("P625")
        if q in lack["P6375"] and address_ok(r.adresse) and gem.get(q):
            s6 = "pruefen" if notes or ";" in r.adresse else "frei"
            out[f"P6375|{s6}"].append([hdr, f'{q}\tP6375\tde:"{r.adresse}, {gem[q]}"' + _ref(r.page, date)])
            props.append("P6375")
        if q in lack["P571"]:
            y, ys = year_of(r.datierung, r.sort)
            if y:
                s5 = "pruefen" if notes or ys == "pruefen" else "frei"
                out[f"P571|{s5}"].append([f"{hdr} – „{r.datierung[:60]}“",
                                          f"{q}\tP571\t+{y}-00-00T00:00:00Z/9" + _ref(r.page, date)])
                props.append("P571")
        stats["pruefen" if notes else "zugeordnet"] += 1
        report.append({"id": i, "qid": q, "status": "pruefen" if notes else "zugeordnet", "name": r.name,
                       "adresse": r.adresse, "hinweis": "; ".join(notes + props), "seite": r.page})
    files = []
    for key, groups in sorted(out.items()):
        prop, st = key.split("|")
        if st == "pruefen":
            groups = [[g[0].replace("|", "/")] + ["#" + x for x in g[1:]] for g in groups]
        else:  # freie Dateien ohne Kommentarzeilen (Nutzerwunsch 25.12.2026)
            groups = [g[1:] for g in groups]
        files += export.write_qs_groups(groups, prop, prof.qid, f"denkmale_{st}", date)
        stats[f"{prop} {st}"] = len(groups)
    p = export.out_path(date, f"denkmale_bericht_{prof.qid}", ".csv")
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "qid", "status", "name", "adresse", "hinweis", "seite"], delimiter=";")
        w.writeheader()
        w.writerows(report)
    stats["listen"], stats["zeilen"], stats["nummern"] = len(texts), len(rows), len(by_id)
    return {"stats": dict(stats), "files": [str(f) for f in files], "bericht": str(p)}


# --- Neuanlagen ---------------------------------------------------------------------------------------------
# LfD-Nummern ohne Item (auch ohne veraltete P1708): Vorschläge wie in Niedersachsen/Schleswig-Holstein
# (denkmale.create_block, Label-Konvention denkmale.new_label), nur mit Bild auf Commons oder eigenem Artikel.
# Nicht: Zeilen historischer Listenfassungen („… in Radebeul 2017“), „ehemalig“, Sachgesamtheiten, ohne
# Koordinate, Bautyp ohne QID, Wohnhäuser/Gastronomie (zurueckstellen) ohne Artikel.
# Artikel der Zeile (Feld „Artikel“ oder Link am Namensanfang) mit Item → kein CREATE, sondern P1708 für dieses
# Item (Prüfdatei). Gegenprobe vor dem Vorschlag: Items im Umkreis (NEAR_M) ohne P1708, Items der Gemeinde mit
# gleichem Label, Wikipedia-Artikel mit dem Label oder „<Name> (<Gemeinde>)“ als Titel → Prüfdatei.
HIST = re.compile(r"\b(1[89]|20)\d{2}\b")
NEAR_M = 50.0
CLOSE_M = 15.0


def _place_title(page: str) -> str:
    """„… in Leutzsch (L–Z)“ → „Leutzsch (L–Z)“; Straßenlisten „Breite Straße (Wernigerode)“ → „Wernigerode“."""
    m = re.search(r" (?:in|auf|am|im) (?:der |dem |den )?(.+)$", page)
    if m:
        return m.group(1).strip()
    m = re.search(r"\(([^()]+)\)$", page)
    return m.group(1).strip() if m else ""


def _ortsteile(wd: Wikidata, wanted: set[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """(Gemeinde-QID, Ortsteilname aus dem Feld „Ortsteil“) → Item mit P131 Gemeinde und diesem Label (Ortsteil oder
    Siedlung), nur wenn eindeutig."""
    found: dict[tuple[str, str], set[str]] = defaultdict(set)
    gs = sorted({g for g, _ in wanted})
    for k in range(0, len(gs), 50):
        vals = " ".join("wd:" + g for g in gs[k:k + 50])
        for b in wd.query(f"""SELECT ?o ?l ?g WHERE {{ VALUES ?g {{ {vals} }} ?o wdt:P131 ?g ;
            rdfs:label ?l FILTER(lang(?l) = "de") {{ ?o wdt:P31 wd:Q253019 }} UNION
            {{ ?o wdt:P31/wdt:P279* wd:Q486972 }} }}"""):
            key = (b["g"].rsplit("/", 1)[-1], b["l"])
            if key in wanted:
                found[key].add(b["o"].rsplit("/", 1)[-1])
    return {k: next(iter(v)) for k, v in found.items() if len(v) == 1}


def _title_variants(page: str) -> list[str]:
    """„… in der Altstadt (Meißen) (A–I)“ → Altstadt (Meißen) (A–I), Altstadt (Meißen), Altstadt;
    „… in Chemnitz-Zentrum, A–M“ → Chemnitz-Zentrum."""
    t = re.sub(r",\s*[A-ZÄÖÜ]\s*[–-]\s*[A-ZÄÖÜ]$", "", _place_title(page))
    t = re.sub(r"^Stadtteil ", "", t)  # „… im Stadtteil Werder“ (Magdeburg)
    out = [t]
    while re.search(r"\s*\([^()]*\)$", t):
        t = re.sub(r"\s*\([^()]*\)$", "", t)
        out.append(t)
    if "/" in out[0]:  # Unterseite „Halle (Saale)/Altstadt“ → Stadt (Ortsteil dann aus dem Feld „Ortsteil“)
        out.append(out[0].split("/")[0])
    if not re.search(r"[(/]", out[0]):
        out.append(f"{out[0]} (Gemeinde)")  # „Huy“ ist eine Begriffsklärung
    return [x for x in dict.fromkeys(out) if x]


def _places(client: CachedClient, wd: Wikidata, pages: list[str], ags: str = "14") -> dict[str, tuple[str, str, str, str]]:
    """Listenseite → (QID, Name, Gemeinde-QID, Gemeindename) des Orts im Titel („… in Leutzsch (L–Z)“ → Leutzsch,
    Leipzig). Nur Orte in Sachsen (Gemeindeschlüssel 14…); Gemeinde eine oder zwei P131-Stufen darüber
    (Ortsteil → Stadtbezirk → Stadt)."""
    want = {p: _title_variants(p) for p in pages}
    sl = wplisten.sitelinks(client, [t for ts in want.values() for t in ts])
    qids = sorted({q for q in sl.values() if q})
    info: dict[str, tuple[str, str, str, str]] = {}
    for i in range(0, len(qids), 100):
        vals = " ".join("wd:" + q for q in qids[i:i + 100])
        for b in wd.query(f"""SELECT ?p ?pl ?ags ?g ?gl ?gags ?h ?hl ?hags WHERE {{ VALUES ?p {{ {vals} }}
            ?p rdfs:label ?pl FILTER(lang(?pl)="de")
            OPTIONAL {{ ?p wdt:P439 ?ags }}
            OPTIONAL {{ ?p wdt:P131 ?g . ?g wdt:P439 ?gags ; rdfs:label ?gl FILTER(lang(?gl)="de") }}
            OPTIONAL {{ ?p wdt:P131/wdt:P131 ?h . ?h wdt:P439 ?hags ; rdfs:label ?hl FILTER(lang(?hl)="de") }} }}"""):
            p = b["p"].rsplit("/", 1)[-1]
            if b.get("ags", "").startswith(ags):
                info[p] = (p, b["pl"], p, b["pl"])
            elif b.get("gags", "").startswith(ags) and (p not in info or info[p][0] != info[p][2]):
                info[p] = (p, b["pl"], b["g"].rsplit("/", 1)[-1], b["gl"])
            elif b.get("hags", "").startswith(ags) and p not in info:
                info[p] = (p, b["pl"], b["h"].rsplit("/", 1)[-1], b["hl"])
    out = {}
    for p, ts in want.items():
        for t in ts:
            if (q := sl.get(t)) and q in info:
                out[p] = info[q]
                break
    return out


def _all_numbers(wd: Wikidata, id_prop: str = "P1708") -> dict[str, set[str]]:
    """P1708-Wert (bzw. id_prop) → Items, alle Ränge (veraltete Nummern abgerissener Denkmale zählen mit)."""
    out: dict[str, set[str]] = defaultdict(set)
    for b in wd.query(f"SELECT ?i ?v WHERE {{ ?i p:{id_prop}/ps:{id_prop} ?v }}"):
        out[b["v"]].add(b["i"].rsplit("/", 1)[-1])
    return out


def _near(wd: Wikidata, lat: float, lon: float, m: float = NEAR_M,
          id_prop: str = "P1708") -> list[tuple[float, str, str, bool]]:
    """Items im Umkreis: (Abstand m, QID, Label, hat P1708 bzw. id_prop)."""
    res = wd.query(f"""SELECT ?i ?l ?d ?n WHERE {{ SERVICE wikibase:around {{ ?i wdt:P625 ?c .
        bd:serviceParam wikibase:center "Point({lon} {lat})"^^geo:wktLiteral . bd:serviceParam wikibase:radius "{m / 1000}" .
        bd:serviceParam wikibase:distance ?d }} OPTIONAL {{ ?i rdfs:label ?l FILTER(lang(?l)="de") }}
        OPTIONAL {{ ?i wdt:{id_prop} ?n }} }}""")
    seen = {}
    for b in res:
        q = b["i"].rsplit("/", 1)[-1]
        seen.setdefault(q, (float(b["d"]) * 1000, q, b.get("l", ""), bool(b.get("n"))))
    return sorted(seen.values())


def _pages_without_item(client: CachedClient, titles: list[str]) -> set[str]:
    """Vorhandene Artikel (keine Weiterleitung, keine Begriffsklärung) ohne Wikidata-Item → Sdewiki möglich."""
    out: set[str] = set()
    titles = sorted(set(titles))
    for i in range(0, len(titles), 50):
        d = client.get_json(wplisten.API, params={"action": "query", "titles": "|".join(titles[i:i + 50]),
                                                  "prop": "pageprops|info", "format": "json", "formatversion": 2})
        q = d.get("query") or {}
        back = {n["to"]: n["from"] for n in q.get("normalized", [])}
        for pg in q.get("pages", []):
            pp = pg.get("pageprops") or {}
            if not pg.get("missing") and not pg.get("redirect") and "wikibase_item" not in pp \
                    and "disambiguation" not in pp:
                out.add(back.get(pg["title"], pg["title"]))
    return out


def short_name(name: str) -> str:
    """Bezeichnung der Liste → Namenskern fürs Label: Teil nach einem Doppelpunkt, ohne „(ehem.)“, ohne
    Zusätze ab Klammer, Komma, Semikolon, „mit“, „sowie“ („Kirche mit Ausstattung, Kirchhof …“ → „Kirche“)."""
    n = name.split(":", 1)[1] if ":" in name and name.split(":", 1)[1].strip() else name
    n = re.sub(r"\s*\((?:ehem\.?|ehemalig\w*)\)", "", n)
    quoted = re.findall(r"„[^“]*“", n)  # Werktitel („Stehender mit Kind“) nicht trennen
    for k, q in enumerate(quoted):
        n = n.replace(q, f"\x00{k}\x00", 1)
    n = re.split(r"\s*[(;,]\s*|\s+(?:mit|sowie|einschließlich|daneben|nebst|samt)\s+"
                 r"|\s+in (?:geschlossener|offener|halboffener) Bebauung|\s+in Ecklage", n.strip(), maxsplit=1)[0]
    for k, q in enumerate(quoted):
        n = n.replace(f"\x00{k}\x00", q)
    return n.strip()


def descriptive(short: str) -> bool:
    """Beschreibung statt Name: „Denkmal für die Gefallenen …“, „Zwei Seitengebäude …“, „Vierseitige Hofanlage“,
    sehr lange Bezeichnungen."""
    return len(short) > 60 or bool(re.search(r"für die (?:im \w+ \w+ )?Gefallen|Gefallene", short)) \
        or bool(re.search(r"\b(?:einem|einer|eines|zwischen)\b|\bim \w*stil\b", short)) \
        or bool(re.fullmatch(r"\S+ und \S+", short)) \
        or bool(re.match(r"(?:Zwei|Drei|Vier|Fünf|Sechs|Mehrere|Vierseitige|Dreiseitige|Zweiseitige)\b", short))


WAR = re.compile(r"Gefallenen|Krieger|Weltkrieg|Krieg 1870|Kriege?s? 1870")
SACHGESAMTHEIT = re.compile(r"^(?:Einzeldenkmale der )?Sachgesamtheit|\(Sachgesamtheit\)|Sachgesamtheit$"
                            r"|^Denkmalschutzgebiet")
# Items im Umkreis, die nicht das Denkmal selbst sind (Orgeln, Bahnhofs-/Betriebsstellen, Einrichtungen, Bäume)
NOT_SAME = re.compile(r"^(?:Orgel|Haltepunkt|Bahnhof|Bahnstrecke|Amt\b|Amtsgericht|Bezirksgericht|Gerichtsamt|"
                      r"Stadtbibliothek|Bibliothek|Kuratorium|Traditionswehr|Verein|Blutbuche|Linde|Eiche|Buche|Staatliche Schlösser)"
                      r"|e\.\s?V\.|GmbH|\bAG\b")
NOT_SAME_CLASS = re.compile(r"Ort|Dorf|Gemeinde|Siedlung|Stadt|Mensch|Organisation|Verein|Unternehmen|Behörde|"
                            r"Gericht|Bibliothek|Baum|Naturdenkmal|Orgel|Betriebsstelle|Bahnhof|Haltepunkt")


def _with_listed_name(block: list[str], full: str) -> list[str]:
    """P1810 an P1435 mit der vollen Listenbezeichnung (das Label nutzt nur den Namenskern)."""
    if not full or not export.qs_safe(full) or len(full) > 400:
        return block
    out = []
    for x in block:
        if "|P1435|" in x:
            x = re.sub(r'\|P1810\|"(?:[^"\\]|\\.)*"', "", x)
            x = re.sub(r"\|(?=S\d+\|)", lambda _: f"|P1810|{denkmale._s(full)}|", x, count=1)  # vor dem Beleg
        out.append(x)
    return out


def _cat_fits(cat: str, typ: str, types: dict) -> bool:
    """Commons-Kategorie meint dieses Objekt: nennt den Bautyp (auch als Wortende: „Oberschule …“), keine
    Sachgesamtheit („Rittergut Niedercunewalde“ für das Herrenhaus, „Landratsamt Mittweida“ für die Schule → nein)."""
    c = denkmale.norm(cat)
    if c.startswith("sachgesamtheit"):
        return False
    words = {denkmale.norm(typ), denkmale.norm(types.get(denkmale.norm(typ), {}).get("de", ""))} - {""}
    return any(w in c for w in words) or (denkmale.norm(typ).endswith("denkmal") and "denkmal" in c)


def _words(s: str) -> set[str]:
    stop = {"straße", "platz", "gasse", "weg", "kirche", "haus", "gebäude", "denkmal", "sachsen", "ehemalige",
            "ehemaliges", "ehemaliger", "einfriedung", "ausstattung"}
    return {w for w in re.findall(r"\w{5,}", s.lower()) if w not in stop}


def _title_guesses(label: str, name: str, place: str, gemeinde: str, typ: str) -> list[str]:
    head = denkmale.clean_name(denkmale.head_phrase(name))
    t = [label, f"{label} ({gemeinde})", f"{head} ({gemeinde})", f"{head} {place}", f"{head} ({place})"]
    if denkmale.norm(typ) in ("kirche", "kirchengebäude", "dorfkirche"):
        t += [f"Dorfkirche {place}", f"Kirche {place}", f"Stadtkirche {place}"]
    return [x for x in dict.fromkeys(t) if x and "[" not in x and "|" not in x and len(x) < 200]


def create(client: CachedClient, limit: int = 100, per_place: int = 3, date: str | None = None,
           tag: str = "denkmale_pilot", prof: Profil | None = None) -> dict:
    """Pilot: bis zu `limit` Neuanlage-Vorschläge (je Gemeinde höchstens `per_place`), wichtige Bautypen zuerst."""
    date = date or export.today()
    wd = Wikidata(client, patient=True)
    prof = prof or SN
    P = prof.prop
    denkmale.LAND = denkmale.LAENDER[prof.qid]
    types = denkmale.load_types()
    pages = [p for p in list_pages(client, prof.template) if not HIST.search(p)]
    texts = wplisten._wikitexts(client, pages)
    rows: list[Row] = []
    for t, x in texts.items():
        rows += prof.parse(x, t)
    numbers = _all_numbers(wd, P)
    by_id: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        by_id[r.id].append(r)
    places = _places(client, wd, sorted({r.page for r in rows}), prof.ags)
    cat_use = Counter(r.commonscat for r in rows if r.commonscat)
    name_use = Counter(denkmale.norm(short_name(r.name)) for r in rows)  # „Denkmal für die Gefallenen …“: kein Eigenname
    art_use = Counter(r.artikel for r in rows if r.artikel)
    stats: Counter = Counter()
    no_qid: Counter = Counter()
    pool = []
    for i, rs in sorted(by_id.items()):
        r = rs[0]
        if i in numbers:
            continue
        stats["ohne_item"] += 1
        typ = denkmale.type_from_name(short_name(r.name), types) or denkmale.type_from_name(r.name, types)
        if WAR.search(r.name) and denkmale.norm(typ) in ("", "denkmal", "gedenkstein"):
            typ = "Kriegerdenkmal"
        t = types.get(denkmale.norm(typ), {})
        why = (prof.skip(r) or ("ehemalig" if any(x.ehemalig for x in rs) else
               "sachgesamtheit" if SACHGESAMTHEIT.search(r.name) else
               "ohne_koordinate" if not (r.lat and r.lon) else
               "ohne_ort" if r.page not in places else
               "ohne_bild_artikel" if not (r.bild or r.artikel) else
               "zurueckgestellt" if t.get("zurueckstellen") and not r.artikel else
               "bautyp_ohne_qid" if not t.get("qid") else ""))
        if why:
            stats[why] += 1
            if why == "bautyp_ohne_qid":
                no_qid[(typ or short_name(r.name))[:40]] += 1
            continue
        stats["kandidat"] += 1
        low = denkmale.norm(typ + " " + r.name)
        pool.append((0 if any(w in low for w in denkmale.CREATE_FIRST) else 1, i, r, typ))
    pool.sort(key=lambda x: (x[0], x[1]))
    per: Counter = Counter()
    chosen = []
    for _, i, r, typ in pool:
        gem = places[r.page][2]
        if per[gem] >= per_place:
            continue
        per[gem] += 1
        chosen.append((i, r, typ))
        if len(chosen) >= limit * 2:  # Reserve für Artikel-Items und fehlende Bilder
            break
    commons = wplisten.commons_existing(client, [f"File:{r.bild}" for _, r, _ in chosen if r.bild]
                                        + [f"Category:{r.commonscat}" for _, r, _ in chosen if r.commonscat])
    arts = wplisten.sitelinks(client, [r.artikel for _, r, _ in chosen if r.artikel])
    free_pages = _pages_without_item(client, [r.artikel for _, r, _ in chosen if r.artikel and r.artikel not in arts])
    art_ent = wd.entity_claims({q for q in arts.values() if q}, (P, "P625", "P31"))
    # Labels vorhandener Items je Ort (für „Typ Ort“-Labels und die Dublettenprobe)
    # Liste einer ganzen Gemeinde: Ort genauer aus dem Feld „Ortsteil“ (Sachsen-Anhalt)
    ot = _ortsteile(wd, {(places[r.page][2], r.ortsteil) for _, r, _ in chosen
                         if r.ortsteil and places[r.page][0] == places[r.page][2] and r.ortsteil != places[r.page][1]})
    pq = sorted({places[r.page][0] for _, r, _ in chosen} | {places[r.page][2] for _, r, _ in chosen} | set(ot.values()))
    taken_q: dict[str, str] = {}
    for k in range(0, len(pq), 50):
        vals = " ".join("wd:" + q for q in pq[k:k + 50])
        for b in wd.query(f"""SELECT ?i ?l WHERE {{ VALUES ?p {{ {vals} }} ?i wdt:P131 ?p ;
            rdfs:label ?l FILTER(lang(?l)="de") }}"""):
            taken_q.setdefault(denkmale.norm(b["l"]), b["i"].rsplit("/", 1)[-1])
    # Gleichartige Denkmale je Ort (alle Zeilen der betroffenen Listen), damit „Kirche <Ort>“ eindeutig bleibt
    peers: Counter = Counter()
    chosen_pages = {r.page for _, r, _ in chosen}
    for r in rows:
        if r.page in chosen_pages:
            peers[(denkmale.norm(denkmale.type_from_name(r.name, types)), places[r.page][1])] += 1
    groups: dict[str, list[list[str]]] = defaultdict(list)
    report = []
    entries, info = [], {}
    for i, r, typ in chosen:
        pqid, place, gqid, gname = places[r.page]
        if (oq := ot.get((gqid, r.ortsteil))) and pqid == gqid:
            pqid, place = oq, r.ortsteil
        bild_ok = bool(r.bild and export.qs_safe(commons.get("File:" + r.bild, "")) and commons.get("File:" + r.bild))
        aq = arts.get(r.artikel) if r.artikel else None
        url = "https://de.wikipedia.org/wiki/" + r.page.replace(" ", "_")
        denkmale.WIKI_URL[i] = url
        if aq:  # Artikel hat ein Item: das ist (vermutlich) das Denkmal → P1708 nachtragen statt anlegen
            c = art_ent.get(aq, {}).get("claims", {})
            pts = [x["value"] for x in c.get("P625", []) if isinstance(x["value"], dict)]
            d = min(geo.distance_m((r.lat, r.lon), (p["latitude"], p["longitude"])) for p in pts) if pts else None
            notes = [f"Artikel {r.artikel}"] + ([f"Artikel in {art_use[r.artikel]} Zeilen"] if art_use[r.artikel] > 1 else []) \
                + ([f"Item hat schon {P} {', '.join(x['value'] for x in c[P])}"] if c.get(P) else []) \
                + ([f"{round(d)} m entfernt"] if d is not None else ["Item ohne Koordinate"])
            groups[f"{P}|artikel_item_pruefen"].append(
                [f"## {i} {r.name[:80]} – {r.adresse} → {aq} – " + "; ".join(notes),
                 f'#{aq}\t{P}\t"{i}"' + _ref(r.page, date)])
            stats["artikel_mit_item"] += 1
            continue
        sitelink = r.artikel in free_pages
        if not bild_ok and not sitelink:
            stats["bild_fehlt_auf_commons"] += 1
            continue
        if len(entries) >= limit:
            break
        y, ys = year_of(r.datierung, r.sort)
        short = short_name(r.name)
        adresse = re.sub(r"(?<=[\da-z]);\s*(?=\d)", "/", r.adresse)  # „Altstrehlen 3; 5“ → „Altstrehlen 3/5“
        clean_addr = address_ok(adresse) and not re.search(r"[,(;]", adresse)
        mon = denkmale.Monument(i, i, name="" if name_use[denkmale.norm(short)] >= 3 or descriptive(short) else short,
                                addresses=[adresse] if clean_addr else [],
                                joint_community=gname, area=place, building_type=typ, legal_state="Einzeldenkmal",
                                dating=y if ys == "frei" else "", point=(r.lat, r.lon), link=url)
        entries.append((mon, place))
        info[i] = (r, typ, pqid, place, gqid, gname, sitelink)
    cats = {m.adabweb_id: c for m, _ in entries
            if (c := commons.get("Category:" + info[m.adabweb_id][0].commonscat, "")) and _cat_fits(c, m.building_type, types)
            and cat_use[info[m.adabweb_id][0].commonscat] == 1}  # geteilte Kategorie („Denkmale (Rübeland)“) ist kein Name
    labels = denkmale.unique_labels(entries, types, set(taken_q), cats, peers)
    # bleibt Label + Ort doppelt (gleiche Anschrift, zwei Nummern), kommt die LfD-Nummer dazu
    twice = Counter((labels[m.adabweb_id], p) for m, p in entries)
    for m, p in entries:
        if twice[(labels[m.adabweb_id], p)] > 1:
            labels[m.adabweb_id] += f" ({m.adabweb_id})"
    guesses = {i: _title_guesses(labels[m.adabweb_id], info[i][0].name, info[i][3], info[i][5], info[i][1])
               for m, _ in entries for i in [m.adabweb_id]}
    found = wplisten.sitelinks(client, [t for ts in guesses.values() for t in ts])
    for mon, place in entries:
        i = mon.adabweb_id
        r, typ, pqid, place, gqid, gname, sitelink = info[i]
        lab = labels[i]
        notes, alt = [], []
        own = (_words(short_name(r.name)) | _words(lab)) - _words(place) - _words(gname)
        head = denkmale.norm(denkmale.raw_type(mon))[-6:]
        addr = denkmale.norm(r.adresse.split(";")[0]) if address_ok(r.adresse) else ""
        near = [x for x in _near(wd, r.lat, r.lon, id_prop=P) if not x[3]]
        cls = wd.entity_claims({q for _, q, _, _ in near}, ("P31",)) if near else {}
        cl = wd.labels_of({c["value"] for e in cls.values() for c in e["claims"].get("P31", [])
                           if isinstance(c["value"], str)}) if cls else {}
        for d, q, l, _ in near:
            shared = _words(l) & own
            if d <= CLOSE_M or shared:
                notes.append(f"Item {q} „{l}“ {round(d)} m entfernt")
            p31 = " ".join(cl.get(c["value"], "") for c in cls.get(q, {}).get("claims", {}).get("P31", [])
                           if isinstance(c["value"], str))
            # ein Wort, das nur im Label (Ortsname) steht: Ortsteil-Item („Hauptmannsgrün“)
            one_word = " " not in l.strip() and not (_words(l) & _words(short_name(r.name)))
            if d > 30 or one_word or NOT_SAME.search(l) or NOT_SAME_CLASS.search(p31) \
                    or re.search(r"(straße|weg|platz|gasse|ring|allee|markt)$", l.lower()):
                continue
            # gleiches Objekt: gemeinsames Namenswort, gleicher Bautyp im Label (≤ 25 m) oder gleiche Anschrift
            if shared or (head and head in denkmale.norm(l) and d <= 25) or (addr and denkmale.norm(l).startswith(addr)):
                alt.append((q, l, d))
                notes.append(f"Item {q} „{l}“ {round(d)} m entfernt")  # Alternative heißt immer Prüffall
        if (dq := taken_q.get(denkmale.norm(lab))):
            notes.append(f"Item gleichen Labels {dq} in {place}")
        for t in guesses[i]:
            if (q := found.get(t)) and q:
                notes.append(f"Artikel „{t}“ mit Item {q}")
        if r.gruppe and len(numbers.get(r.gruppe, ())) == 1:
            group_q = next(iter(numbers[r.gruppe]))
        else:
            group_q = ""
        cat_ok = bool(r.commonscat) and cat_use[r.commonscat] == 1 and _cat_fits(r.commonscat, typ, types)
        block = denkmale.create_block(mon, r, types, pqid, place, gname, commons, group_q, date, sitelink,
                                      label=lab, cat_ok=cat_ok)
        block = _with_listed_name(block, r.name)
        for q, l, d in alt[:1]:  # statt CREATE: Nummer am vorhandenen Item nachtragen
            block += [f"## Alternative: vermutlich dasselbe Objekt wie {q} „{l}“ ({round(d)} m) → {P} dort statt CREATE",
                      f'#{q}\t{P}\t"{i}"' + _ref(r.page, date)]
            stats[f"alternative_{P.lower()}"] += 1
        st = "pruefen" if notes else "frei"
        block[0] = (block[0] + (" – " + "; ".join(dict.fromkeys(notes)) if notes else "")).replace("|", "/")
        if st == "frei":  # ohne Kommentarzeilen (Nutzerwunsch 25.12.2026)
            block = [x[1:] for x in block[1:]]
        groups[f"CREATE|{tag}_{st}"].append(block)
        stats[f"create_{st}"] += 1
        stats["mit_sitelink"] += sitelink
        report.append({"id": i, "status": st, "label": lab, "bautyp": typ, "ort": place, "gemeinde": gname,
                       "artikel": r.artikel, "hinweise": "; ".join(notes), "seite": r.page})
    files = []
    for key, gs in sorted(groups.items()):
        prop, label = key.split("|")
        files += export.write_qs_groups(gs, prop, prof.qid, label, date)
    p = export.out_path(date, f"{tag}_bericht_{prof.qid}", ".csv")
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "status", "label", "bautyp", "ort", "gemeinde", "artikel", "hinweise",
                                           "seite"], delimiter=";")
        w.writeheader()
        w.writerows(report)
    stats["bautypen_ohne_qid (Top 40)"] = ", ".join(f"{k} {v}" for k, v in no_qid.most_common(40))
    return {"stats": dict(stats), "files": [str(f) for f in files], "bericht": str(p)}


SN = Profil(SACHSEN, "P1708", TEMPLATE, "14", parse_rows)
