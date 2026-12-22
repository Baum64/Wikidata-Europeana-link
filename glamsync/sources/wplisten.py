"""Wikipedia-Listen der Baudenkmale in Niedersachsen als Startliste der ADABweb-IDs.

Seiten: „Liste der Baudenkmale in <Gemeinde>“ bzw. „Liste der Kulturdenkmale in <Gemeinde>“ (Braunschweig)
und alle Listen/Ensembleseiten, die die Navigationsleiste „Vorlage:Navigationsleiste Baudenkmale der
Stadt|Gemeinde <Gemeinde>“ oder diese Übersichtsseiten verlinken. Zeilen stehen in der Vorlage
{{Denkmalliste Niedersachsen Tabellenzeile | ID = … | Name = … | Artikel = … | Adresse = … | NS = … | EW = …
| Bild = … | Commonscat = … | Wikidata = …}}; Gruppen stehen als „* ID 33862455 [https://denkmalatlas…]“ über
der Tabelle.

Übernommen werden nur ID, vorhandene Verknüpfungen (Artikel, Wikidata) sowie Bild und Commons-Kategorie –
die Sachangaben selbst kommen aus dem Denkmalatlas (CC0), nicht aus der Liste (CC BY-SA).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from ..http import CachedClient

log = logging.getLogger(__name__)

API = "https://de.wikipedia.org/w/api.php"
NAVBOX = ("Vorlage:Navigationsleiste Baudenkmale der Stadt {}", "Vorlage:Navigationsleiste Baudenkmale der Gemeinde {}")
_ROW = re.compile(r"\{\{\s*Denkmalliste Niedersachsen Tabellenzeile(.*?)\n\s*\}\}", re.S)
# Braunschweig: {{Denkmalliste1 Tabellenzeile | Bezeichnung = [[Artikel|Name]] | Adresse = … | Nummer = <ADABweb-ID>
# (oft leer) | Bild = … | Commonscat = …}}
_ROW1 = re.compile(r"\{\{\s*Denkmalliste1 Tabellenzeile(.*?)\n\s*\}\}", re.S)
_GROUP = re.compile(r"^\*\s*ID\s+(\d+)", re.M)
_LINK = re.compile(r"\[\[([^\]|#]+)")


@dataclass
class ListRow:
    id: str
    name: str = ""
    artikel: str = ""
    adresse: str = ""
    lat: float | None = None
    lon: float | None = None
    bild: str = ""
    commonscat: str = ""
    wikidata: str = ""
    page: str = ""
    # nur Länderlisten (Schleswig-Holstein, Saarland), siehe parse_land_rows
    section: str = ""
    beschreibung: str = ""
    datierung: str = ""
    ortsteil: str = ""


def _clean(v: str) -> str:
    v = re.sub(r"<!--.*?-->", "", v, flags=re.S)
    v = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", v, flags=re.S)
    return v.strip()


def _float(v: str) -> float | None:
    try:
        return float(v.replace(",", "."))
    except ValueError:
        return None


def _fields(body: str) -> dict[str, str]:
    d: dict[str, str] = {}
    for part in re.split(r"\n\s*\|", "\n" + body):
        if "=" in part:
            k, v = part.split("=", 1)
            d[k.strip()] = _clean(v)
    return d


def _addr(v: str) -> str:
    return " ".join(v.replace("&nbsp;", " ").replace("\u00a0", " ").split())


def parse_rows(wikitext: str, page: str = "") -> list[ListRow]:
    """Zeilen beider Vorlagen. Zeilen ohne ID/Nummer behalten id = "", damit sie über die Anschrift einem
    Atlas-Datensatz zugeordnet werden können (denkmale.assign_rows)."""
    rows = []
    for m in _ROW.finditer(wikitext):
        d = _fields(m.group(1))
        num = d.get("ID", "").strip()
        qid = d.get("Wikidata", "").strip()
        rows.append(ListRow(id=num if num.isdigit() else "", name=d.get("Name", ""), artikel=d.get("Artikel", "").replace("_", " "),
                            adresse=_addr(d.get("Adresse", "")), lat=_float(d.get("NS", "")), lon=_float(d.get("EW", "")),
                            bild=d.get("Bild", "").replace("_", " "), commonscat=d.get("Commonscat", "").replace("_", " "),
                            wikidata=qid if re.fullmatch(r"Q\d+", qid) else "", page=page))
    for m in _ROW1.finditer(wikitext):
        d = _fields(m.group(1))
        bez = d.get("Bezeichnung", "")
        link = re.match(r"\s*\[\[([^\]|]+)(?:\|([^\]]+))?\]\]\s*$", bez)
        artikel, name = (link.group(1).strip(), (link.group(2) or link.group(1)).strip()) if link else ("", bez)
        name = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", name).strip()
        num = d.get("Nummer", "").strip()
        rows.append(ListRow(id=num if num.isdigit() else "", name=name, artikel=artikel.replace("_", " "),
                            adresse=_addr(d.get("Adresse", "")), lat=_float(d.get("NS", "")), lon=_float(d.get("EW", "")),
                            bild=d.get("Bild", "").replace("_", " "), commonscat=d.get("Commonscat", "").replace("_", " "),
                            page=page))
    return rows


def parse_group_ids(wikitext: str) -> list[str]:
    return _GROUP.findall(wikitext)


LIST_PREFIXES = ("Liste der Baudenkmale", "Liste der Kulturdenkmale", "Baudenkmalensemble")


def start_pages(gemeinde: str) -> list[str]:
    """Übersichtsseiten der Gemeinde („Liste der Baudenkmale in Wolfenbüttel“; Braunschweig: „Liste der
    Kulturdenkmale in Braunschweig“ mit Teillisten je Stadtbezirk)."""
    return [f"Liste der Baudenkmale in {gemeinde}", f"Liste der Kulturdenkmale in {gemeinde}"]


def list_pages(navbox_text: str, gemeinde: str) -> list[str]:
    """Seitentitel aus Navigationsleiste bzw. Übersichtsseite: Listen der Bau-/Kulturdenkmale und
    Ensembleseiten (ohne bewegliche Denkmale und landesweite Listen)."""
    out = start_pages(gemeinde)
    for t in _LINK.findall(navbox_text):
        t = t.strip().replace("_", " ")
        if t.startswith(LIST_PREFIXES) and t not in out and "beweglich" not in t and "Niedersachsen" not in t:
            out.append(t)
    return out


def _wikitexts(client: CachedClient, titles: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for i in range(0, len(titles), 50):
        d = client.get_json(API, params={"action": "query", "prop": "revisions", "rvprop": "content",
                                         "rvslots": "main", "redirects": 1, "format": "json",
                                         "formatversion": 2, "titles": "|".join(titles[i:i + 50])})
        for p in (d.get("query") or {}).get("pages", []):
            revs = p.get("revisions") or []
            if revs:
                out[p["title"]] = revs[0]["slots"]["main"]["content"]
    return out


def fetch(client: CachedClient, gemeinde: str) -> tuple[list[ListRow], list[str], list[str]]:
    """Alle Listenzeilen und Gruppen-IDs der Gemeinde → (Zeilen, Gruppen-IDs, gelesene Seiten)."""
    nav = _wikitexts(client, [t.format(gemeinde) for t in NAVBOX] + start_pages(gemeinde))
    pages = list_pages("\n".join(nav.values()), gemeinde)
    texts = _wikitexts(client, pages)
    rows: list[ListRow] = []
    groups: list[str] = []
    for title, text in texts.items():
        rows += parse_rows(text, title)
        groups += [g for g in parse_group_ids(text) if g not in groups]
    log.info("Wikipedia-Listen %s: %d Seiten, %d Zeilen (%d ohne ID), %d Gruppen-IDs", gemeinde, len(texts), len(rows),
             sum(not r.id for r in rows), len(groups))
    return rows, groups, sorted(texts)


def sitelinks(client: CachedClient, titles: list[str], wiki: str = "dewiki") -> dict[str, str]:
    """Artikeltitel → QID (über Weiterleitungen)."""
    from .. import config

    out: dict[str, str] = {}
    titles = sorted({t for t in titles if t})
    # Weiterleitungen auf einen Abschnitt („Kniestedter Herrenhaus“ → „Kniestedt (Salzgitter)#…“) sind kein eigener
    # Artikel: Titel → "" (kein Item, aber auch kein Sdewiki – QuickStatements verwirft sonst die ganze Neuanlage)
    for t in section_redirects(client, titles, wiki):
        out[t] = ""
    for i in range(0, len(titles), 50):
        chunk = titles[i:i + 50]
        d = client.get_json(config.WIKIDATA_API, params={"action": "wbgetentities", "sites": wiki, "titles": "|".join(chunk),
                                                         "props": "sitelinks", "sitefilter": wiki, "redirects": "yes",
                                                         "format": "json"})
        for q, e in (d.get("entities") or {}).items():
            if q.startswith("Q"):
                t = (e.get("sitelinks") or {}).get(wiki, {}).get("title")
                if t:
                    out[t] = q
        # Titel der Anfrage, die über eine Weiterleitung aufgelöst wurden, zusätzlich unter ihrem Namen
        for t in chunk:
            if t not in out and t.replace("_", " ") in out:
                out[t] = out[t.replace("_", " ")]
    return out


def section_redirects(client: CachedClient, titles: list[str], wiki: str = "dewiki") -> set[str]:
    """Titel, die auf einen Abschnitt eines anderen Artikels weiterleiten."""
    if wiki != "dewiki":
        return set()
    out: set[str] = set()
    titles = sorted({t for t in titles if t})
    for i in range(0, len(titles), 50):
        d = client.get_json("https://de.wikipedia.org/w/api.php",
                            params={"action": "query", "titles": "|".join(titles[i:i + 50]), "redirects": "1",
                                    "format": "json"})
        q = d.get("query") or {}
        norm = {n["to"]: n["from"] for n in q.get("normalized", [])}
        for r in q.get("redirects", []):
            if r.get("tofragment"):
                out.add(norm.get(r["from"], r["from"]))
    return out


def commons_existing(client: CachedClient, titles: list[str]) -> dict[str, str]:
    """Welche Commons-Seiten („File:…“, „Category:…“) existieren? Eingabetitel → Titel des Ziels ohne
    Namensraum (nach Weiterleitung, z. B. umbenannte Datei); fehlende fehlen im Ergebnis."""
    found: dict[str, str] = {}
    titles = sorted(set(titles))
    for i in range(0, len(titles), 50):
        chunk = titles[i:i + 50]
        d = client.get_json("https://commons.wikimedia.org/w/api.php",
                            params={"action": "query", "titles": "|".join(chunk), "redirects": 1,
                                    "format": "json", "formatversion": 2})
        q = d.get("query") or {}
        norm = {n["from"]: n["to"] for n in q.get("normalized", [])}
        redir = {r["from"]: r["to"] for r in q.get("redirects", [])}
        ok = {p["title"] for p in q.get("pages", []) if not p.get("missing") and not p.get("invalid")}
        for t in chunk:
            final = norm.get(t, t)
            final = redir.get(final, final)
            if final in ok:
                found[t] = final.split(":", 1)[1]
    return found


# --- Länderlisten ohne Denkmalatlas (Schleswig-Holstein, Saarland) ----------------------------------------
# Schleswig-Holstein: {{Denkmalliste Schleswig-Holstein Tabellenzeile | Id = <P6102> | Bezeichnung | Artikel | Adresse
#   | NS | EW | Beschreibung (mit „* Begründung: …“, „* Denkmaltyp: …“) | Bild | Commonscat | Wikidata}}, Abschnitte
#   „Sachgesamtheiten“, „Mehrheit von baulichen Anlagen“, „Bauliche Anlagen (und Gründenkmale)“.
# Saarland: {{Denkmalliste Saarland Tabellenzeile | ID | Name | Artikel | Ortsteil | Adresse | NS | EW | Datierung
#   | Beschreibung | Bild | Commonscat | Wikidata}}; Abschnitte sind Ortsteile (Übersichtsseite) oder Straßen.
LAND_TEMPLATES = {"sh": "Denkmalliste Schleswig-Holstein Tabellenzeile", "sl": "Denkmalliste Saarland Tabellenzeile"}
LAND_START = {"sh": ("Liste der Kulturdenkmale in {}",), "sl": ("Liste der Baudenkmäler in {}",)}
LAND_NAVBOX = {"sh": ("Vorlage:Navigationsleiste Kulturdenkmale in {}",), "sl": ()}
SKIP_SECTIONS = ("ehemalige", "bewegliche", "anmerkungen", "weblinks", "quelle", "legende", "einzelnachweise",
                 "siehe auch", "teillisten")
_HEAD = re.compile(r"^(==+)\s*(.*?)\s*\1\s*$", re.M)
_WIKILINK = re.compile(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]")


def _plain(v: str) -> str:
    v = _WIKILINK.sub(r"\1", v)
    return " ".join(re.sub(r"'{2,}", "", v).split())


def parse_land_rows(wikitext: str, page: str, land: str) -> list[ListRow]:
    """Zeilen einer Länderliste mit Abschnitt; Zeilen in Abschnitten über ehemalige oder bewegliche Denkmale
    entfallen. id = Id (Schleswig-Holstein: Objektnummer, P6102) bzw. ID (Saarland, oft leer, ohne Eigenschaft)."""
    tmpl = re.compile(r"\{\{\s*" + re.escape(LAND_TEMPLATES[land]) + r"(.*?)\n\s*\}\}", re.S)
    heads = [(m.start(), _plain(m.group(2))) for m in _HEAD.finditer(wikitext)]
    rows = []
    for m in tmpl.finditer(wikitext):
        section = next((h for pos, h in reversed(heads) if pos < m.start()), "")
        if any(section.lower().startswith(x) for x in SKIP_SECTIONS):
            continue
        d = _fields(m.group(1))
        raw = d.get("Bezeichnung" if land == "sh" else "Name", "")
        artikel = d.get("Artikel", "").replace("_", " ").strip()
        if not artikel and (lk := re.fullmatch(r"\s*(?:Ensemble\s+)?\[\[([^\]|#]+)(?:\|[^\]]*)?\]\]\s*", raw)):
            artikel = lk.group(1).strip()
        num = (d.get("Id") or d.get("ID") or "").strip()
        qid = d.get("Wikidata", "").strip()
        rows.append(ListRow(id=num if num.isdigit() else "", name=_plain(raw), artikel=artikel,
                            adresse=_addr(_plain(d.get("Adresse", ""))), lat=_float(d.get("NS", "")),
                            lon=_float(d.get("EW", "")), bild=d.get("Bild", "").replace("_", " ").strip(),
                            commonscat=d.get("Commonscat", "").replace("_", " ").strip(),
                            wikidata=qid if re.fullmatch(r"Q\d+", qid) else "", page=page, section=section,
                            beschreibung=d.get("Beschreibung", ""), datierung=_plain(d.get("Datierung", "")),
                            ortsteil=_plain(d.get("Ortsteil", ""))))
    return rows


def fetch_land(client: CachedClient, gemeinde: str, land: str) -> tuple[list[ListRow], list[str]]:
    """Alle Zeilen der Gemeinde: Übersichtsseite, Navigationsleiste und von dort verlinkte Teillisten
    („Liste der Kulturdenkmale in Kiel-Altstadt“, „Liste der Baudenkmäler in Alt-Saarbrücken“)."""
    first = [t.format(gemeinde) for t in LAND_START[land] + LAND_NAVBOX[land]]
    nav = _wikitexts(client, first)
    prefix = LAND_START[land][0].split(" in ")[0] + " in "
    pages = [t.format(gemeinde) for t in LAND_START[land]]
    for t in _LINK.findall("\n".join(nav.values())):
        t = t.strip().replace("_", " ")
        if t.startswith(prefix) and t not in pages and (land == "sh" and t.startswith(prefix + gemeinde)
                                                        or land == "sl" and t in nav.get(pages[0], "")):
            pages.append(t)
    texts = _wikitexts(client, pages)
    rows: list[ListRow] = []
    for title, text in texts.items():
        rows += parse_land_rows(text, title, land)
    log.info("Wikipedia-Listen %s: %d Seiten, %d Zeilen (%d ohne ID)", gemeinde, len(texts), len(rows),
             sum(not r.id for r in rows))
    return rows, sorted(texts)
