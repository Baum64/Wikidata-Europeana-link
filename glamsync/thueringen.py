"""Thüringer Kulturdenkmale: Ergänzungen für vorhandene Items aus den Wikipedia-Listen.

Thüringen hat keine Denkmal-ID auf Wikidata, und das TLDA veröffentlicht keine landesweite Liste (nur einzelne
Städte, etwa Erfurt als PDF). Die 700 Wikipedia-Listen mit „Denkmalliste Thüringen Tabellenzeile“ (rund 31.000
Zeilen; Felder Name, Adresse, NS/EW, Bild, Artikel, Wikidata, Commonscat, Ortsteil, Datierung) nennen fast nie eine
Nummer. Die Zuordnung Zeile → Item geht deshalb nur über
  - das Wikidata-Feld der Zeile (frei, wenn die Gegenprobe passt), oder
  - den Artikel der Zeile (Feld „Artikel“ oder Link am Namensanfang) mit Item (immer Prüfdatei).
Gegenprobe: Item nur in einer Zeile, Item liegt in Thüringen (P131, bis vier Stufen; ohne P131: Item-Koordinate
höchstens MAX_M von der Liste), ist kein Ort/Mensch/Organisation (P31),
Listenkoordinate höchstens MAX_M vom Item; Wikidata-Feld und Artikel nennen nicht verschiedene Items.
  P1435  Q85192701 „Kulturdenkmal in Thüringen“, wenn das Item diesen Wert noch nicht hat
  P18    nur fehlendes Bild, Datei existiert auf Commons, nur in einer Zeile verwendet
  P625   Koordinate der Liste, wenn das Item keine hat
  P6375  Adresse mit Hausnummer (erste Zeile, ohne Flurstück) + „, <Gemeinde>“ (Gemeinde aus P131)
  P571   wie Sachsen (Datierung-sort mit einem Jahr und Datierung beginnt damit; sonst Prüfdatei); Jahre ab LATE
         immer Prüfdatei (das Feld ist nicht definiert und nennt oft Sanierungen)
Beleg: Wikipedia-Liste (S143 Q48183, S4656 URL, S813). Neuanlagen gibt es hier (noch) nicht: ohne Nummer fehlt der
Schlüssel für die Dublettenprüfung."""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter, defaultdict

from . import export, geo, sachsen
from .http import CachedClient
from .sachsen import Row
from .sources import wplisten
from .sources.wikidata import Wikidata

log = logging.getLogger(__name__)

THUERINGEN = "Q1205"
STATUS = "Q85192701"  # Kulturdenkmal in Thüringen
TEMPLATE = "Denkmalliste Thüringen Tabellenzeile"
MAX_M = 300.0
# Klassen, die nicht das Denkmal selbst sind (Wortgrenzen: „Stadttor“ ist kein „Stadt“, „Ortsteil“ schon ein Ort)
NOT_SAME_CLASS = re.compile(r"\b(?:Ort|Ortsteil|Ortschaft|Dorf|Gemeinde|Siedlung|Stadt|Kleinstadt|Mensch|Organisation"
                            r"|Verein|Unternehmen|Behörde|Gericht|Bibliothek|Baum|Naturdenkmal|Orgel)\b"
                            r"|Betriebsstelle|[Bb]ahnhof|Haltepunkt")
LATE = 1990  # „Datierung“ ab 1990 ist meist Sanierung/Umbau („Ernestiner Hof“: 1767 erbaut, Datierung 2011)
_TMPL = re.compile(r"\{\{\s*" + re.escape(TEMPLATE) + r"\s*(.*?)\n?\s*\}\}", re.S)


def first_line(v: str) -> str:
    """Adresse ohne Flurangaben: „Friedensstraße 53\\nFlur 2 / Flurstück(e) 55“ → „Friedensstraße 53“."""
    v = re.split(r"\n|<br\s*/?>", v or "")[0]
    return sachsen._tidy(v).strip(" ;,")


def parse_rows(text: str, page: str) -> list[Row]:
    rows = []
    for n, m in enumerate(_TMPL.finditer(text)):
        d = wplisten._fields(m.group(1))
        q = d.get("Wikidata", "").strip()
        ns, ew = d.get("NS", "").strip(), d.get("EW", "").strip()
        bild = d.get("Bild", "").replace("_", " ").strip()
        rows.append(Row(id=d.get("ID", "").strip() or f"{page}#{n}", page=page,
                        name=sachsen._tidy(d.get("Name", "")), adresse=first_line(d.get("Adresse", "")),
                        commonscat=d.get("Commonscat", "").replace("_", " ").strip(),
                        ortsteil=first_line(d.get("Ortsteil", "")), artikel=sachsen._article(d),
                        datierung=sachsen._tidy(d.get("Datierung", "")), sort=d.get("Datierung-sort", "").strip(),
                        bild=bild, wikidata=q if re.fullmatch(r"Q\d+", q) else "",
                        lat=wplisten._float(ns) if ns else None, lon=wplisten._float(ew) if ew else None))
    return rows


def _facts(wd: Wikidata, qids: list[str]) -> dict[str, dict]:
    """Item → {in_th, classes, coords, has: {P18, P625, P6375, P571}, status}."""
    out: dict[str, dict] = {q: {"in_th": False, "classes": set(), "coords": [], "has": set(), "status": False}
                            for q in qids}
    for i in range(0, len(qids), 200):
        vals = " ".join("wd:" + q for q in qids[i:i + 200])
        # Gemeinde/Kreis/Land höchstens vier Stufen über dem Item (P131+ läuft bei 200 Items in den Timeout)
        for b in wd.query(f"""SELECT DISTINCT ?i WHERE {{ VALUES ?i {{ {vals} }}
            ?i wdt:P131/wdt:P131?/wdt:P131?/wdt:P131? wd:{THUERINGEN} }}"""):
            out[b["i"].rsplit("/", 1)[-1]]["in_th"] = True
        for b in wd.query(f"""SELECT ?i ?l WHERE {{ VALUES ?i {{ {vals} }} ?i wdt:P31 ?c .
            ?c rdfs:label ?l FILTER(lang(?l)="de") }}"""):
            out[b["i"].rsplit("/", 1)[-1]]["classes"].add(b["l"])
        for b in wd.query(f"SELECT ?i ?c WHERE {{ VALUES ?i {{ {vals} }} ?i wdt:P625 ?c }}"):
            m = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", b["c"])
            if m:
                out[b["i"].rsplit("/", 1)[-1]]["coords"].append((float(m.group(2)), float(m.group(1))))
        for p in ("P18", "P625", "P6375", "P571"):
            for b in wd.query(f"SELECT DISTINCT ?i WHERE {{ VALUES ?i {{ {vals} }} ?i wdt:{p} [] }}"):
                out[b["i"].rsplit("/", 1)[-1]]["has"].add(p)
        for b in wd.query(f"SELECT DISTINCT ?i WHERE {{ VALUES ?i {{ {vals} }} ?i p:P1435/ps:P1435 wd:{STATUS} }}"):
            out[b["i"].rsplit("/", 1)[-1]]["status"] = True
    return out


def run(client: CachedClient, date: str | None = None) -> dict:
    date = date or export.today()
    wd = Wikidata(client, patient=True)
    pages = sachsen.list_pages(client, TEMPLATE)
    texts = wplisten._wikitexts(client, pages)
    rows: list[Row] = []
    for t, x in texts.items():
        rows += parse_rows(x, t)
    log.info("Thüringen: %d Listen, %d Zeilen", len(texts), len(rows))
    art_q = wplisten.sitelinks(client, [r.artikel for r in rows if r.artikel])
    # Zeile → (Item, Herkunft)
    cand: list[tuple[Row, str, str, str]] = []  # (Zeile, Item, Herkunft, Konflikt-Hinweis)
    stats = Counter()
    for r in rows:
        a = art_q.get(r.artikel, "") if r.artikel else ""
        if r.wikidata:
            cand.append((r, r.wikidata, "wikidata", f"Artikel nennt {a}" if a and a != r.wikidata else ""))
        elif a:
            cand.append((r, a, "artikel", ""))
        else:
            stats["ohne_item"] += 1
    use = Counter(q for _, q, _, _ in cand)
    facts = _facts(wd, sorted(use))
    img_use = Counter(r.bild for r in rows if r.bild)
    want_img = [r for r, q, _, _ in cand if r.bild and img_use[r.bild] == 1 and "P18" not in facts[q]["has"]]
    files_ok = wplisten.commons_existing(client, ["File:" + r.bild for r in want_img])
    gem = sachsen._municipalities(wd, sorted({q for r, q, _, _ in cand if sachsen.address_ok(r.adresse)
                                              and "P6375" not in facts[q]["has"]}))
    out: dict[str, list[list[str]]] = defaultdict(list)
    report = []
    for r, q, how, conflict in cand:
        f = facts[q]
        hard = []  # kein Vorschlag
        if use[q] > 1:
            hard.append(f"Item in {use[q]} Zeilen")
        dist = (min(geo.distance_m((r.lat, r.lon), p) for p in f["coords"]) if f["coords"] and r.lat and r.lon
                else None)
        if not f["in_th"] and (dist is None or dist > MAX_M):  # ohne P131 zählt die Nähe zur Listenkoordinate
            hard.append("Item nicht in Thüringen")
        if any(NOT_SAME_CLASS.search(c) for c in f["classes"]):
            hard.append("Klasse " + ", ".join(sorted(f["classes"]))[:80])
        if hard:
            stats["verworfen"] += 1
            report.append({"qid": q, "status": "verworfen", "herkunft": how, "name": r.name, "adresse": r.adresse,
                           "hinweis": "; ".join(hard), "seite": r.page})
            continue
        notes = [conflict] if conflict else []
        if how == "artikel":
            notes.append(f"nur über Artikel {r.artikel}")
        if dist is not None and dist > MAX_M:
            notes.append(f"Item {round(dist)} m entfernt")
        st = "pruefen" if notes else "frei"
        hdr = f"## {q} {r.name} – {r.adresse}" + (" – " + "; ".join(notes) if notes else "")
        ref = sachsen._ref(r.page, date)
        props = []
        if not f["status"]:
            out[f"P1435|{st}"].append([hdr, f"{q}\tP1435\t{STATUS}" + ref])
            props.append("P1435")
        bild = files_ok.get("File:" + r.bild, "") if r.bild else ""
        if "P18" not in f["has"] and bild and img_use[r.bild] == 1 and export.qs_safe(bild):
            out[f"P18|{st}"].append([hdr, f'{q}\tP18\t"{bild}"'])
            props.append("P18")
        if "P625" not in f["has"] and r.lat and r.lon:
            out[f"P625|{st}"].append([hdr, f"{q}\tP625\t@{r.lat:.6f}/{r.lon:.6f}" + ref])
            props.append("P625")
        if "P6375" not in f["has"] and sachsen.address_ok(r.adresse) and gem.get(q):
            s6 = "pruefen" if notes or ";" in r.adresse else "frei"
            out[f"P6375|{s6}"].append([hdr, f'{q}\tP6375\tde:"{r.adresse}, {gem[q]}"' + ref])
            props.append("P6375")
        if "P571" not in f["has"]:
            y, ys = sachsen.year_of(r.datierung, r.sort)
            if y:
                s5 = "pruefen" if notes or ys == "pruefen" or int(y) >= LATE else "frei"
                out[f"P571|{s5}"].append([f"{hdr} – „{r.datierung[:60]}“" + (f" – nach {LATE}" if int(y) >= LATE else ""),
                                          f"{q}\tP571\t+{y}-00-00T00:00:00Z/9" + ref])
                props.append("P571")
        stats[f"{how}_{st}"] += 1
        report.append({"qid": q, "status": st, "herkunft": how, "name": r.name, "adresse": r.adresse,
                       "hinweis": "; ".join(notes + props), "seite": r.page})
    files = []
    for key, groups in sorted(out.items()):
        prop, st = key.split("|")
        if st == "pruefen":
            groups = [[g[0].replace("|", "/")] + ["#" + x for x in g[1:]] for g in groups]
        else:  # freie Dateien ohne Kommentarzeilen (Nutzerwunsch 25.12.2026)
            groups = [g[1:] for g in groups]
        files += export.write_qs_groups(groups, prop, THUERINGEN, f"denkmale_{st}", date)
        stats[f"{prop} {st}"] = len(groups)
    p = export.out_path(date, f"denkmale_bericht_{THUERINGEN}", ".csv")
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["qid", "status", "herkunft", "name", "adresse", "hinweis", "seite"],
                           delimiter=";")
        w.writeheader()
        w.writerows(report)
    stats["listen"], stats["zeilen"] = len(texts), len(rows)
    return {"stats": dict(stats), "files": [str(f) for f in files], "bericht": str(p)}
