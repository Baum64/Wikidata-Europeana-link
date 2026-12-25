"""Amtliche Denkmalliste des Landes Brandenburg (BLDAM): eine PDF je Landkreis bzw. kreisfreier Stadt.

https://bldam-brandenburg.de/denkmalinformationen/denkmalliste/ verlinkt 18 PDFs („01_BRB_Internet-25.pdf“ …,
Stand 01.01.2026). Gebraucht wird Teil D „Denkmale übriger Gattungen (Bau- und Kunstdenkmale)“: Tabelle mit
Ort, (in der Lausitz) sorbischem Ortsnamen, Gemeinde, Adresse, Bezeichnung und ID-Nummer (MIDAS-Objektnummer
= BLDAM-Objekt-ID, Wikidata P2081). Die Spalten kommen aus dem Layout-Text von pypdf (Spaltenanfänge aus der
Kopfzeile); eine Zeile mit ID beginnt einen Eintrag, Folgezeilen ohne ID setzen dessen Spalten fort.
Bodendenkmale (Teil A), Grabungsschutzgebiete (B) und Denkmalbereiche (C) bleiben draußen.

Die Listen sind amtliche Bekanntmachungen (Denkmalliste nach § 3 BbgDSchG); übernommen werden nur
Sachangaben (Nummer, Ort, Gemeinde, Anschrift, Bezeichnung)."""

from __future__ import annotations

import io
import json
import logging
import re
import time
from dataclasses import asdict, dataclass

from .. import config
from ..http import CachedClient

log = logging.getLogger(__name__)

INDEX = "https://bldam-brandenburg.de/denkmalinformationen/denkmalliste/"
CACHE = config.CACHE_DIR / "bldam"
MAX_AGE_DAYS = 30
_PDF = re.compile(r"https://bldam-brandenburg\.de/wp-content/uploads/[^\"'\s]+?/(\d{2})_([A-Z]+)_Internet-\d+\.pdf")
_ID = re.compile(r"\b(09\d{6})\b\s*$")
_HEADER = re.compile(r"\s*Ort\s+(?:Sorbischer\s+)?Gemeinde\s+Adresse\s+Bezeichnung\s+ID-Nummer")
_SKIP = re.compile(r"\s*(?:Denkmalliste des Landes|Landkreis|Kreisfreie|Stand:|Seite \d|\(MIDAS|Ortsname\s*$)")
_CITY_HEAD = re.compile(r"\s*Stadt (?:Potsdam|Cottbus|Brandenburg an der Havel|Frankfurt \(Oder\))\s*$")  # Kopf
_STAND = re.compile(r"Stand:\s*(\d{2})\.(\d{2})\.(\d{4})")
FIELDS = ("ort", "sorbisch", "gemeinde", "adresse", "bezeichnung")


@dataclass
class Entry:
    id: str
    kreis: str  # Kürzel aus dem Dateinamen (BRB, CB, … UM)
    ort: str = ""
    sorbisch: str = ""
    gemeinde: str = ""
    adresse: str = ""
    bezeichnung: str = ""
    url: str = ""  # PDF des Kreises
    stand: str = ""  # JJJJ-MM-TT


def _join(a: str, b: str) -> str:
    """Folgezeile anhängen: Trennstrich am Zeilenende vor Kleinbuchstaben ist eine Silbentrennung
    („Gedenk-“ + „stätte“), vor Großbuchstaben ein Bindestrich („Rudolf-Breitscheid-“ + „Straße“)."""
    if not a:
        return b
    if a.endswith("-") and not re.search(r"\b(?:und|oder|bzw\.)-$|\s-$", a):
        return a[:-1] + b if b[:1].islower() else a + b
    return f"{a} {b}"


def _once(v: str) -> str:
    """„Lübben (Spreewald) Lübben (Spreewald)“ (Ort je Anschriftzeile wiederholt) → „Lübben (Spreewald)“."""
    m = re.fullmatch(r"(.+?)(?: \1)+", v)
    return m.group(1) if m else v


def parse_text(pages: list[str], kreis: str, url: str = "") -> list[Entry]:
    """Layout-Text der Seiten → Einträge aus Teil D.

    Ein Eintrag beginnt mit einer ID-Zeile (wenn der laufende schon eine ID hat), nach einer Leerzeile (nicht am
    Seitenanfang: dort geht der Eintrag der Vorseite weiter) oder am Seitenanfang mit gefüllter Ortsspalte;
    sonst setzt die Zeile alle Spalten fort („Königs“ + „Wusterhausen“). Die ID steht meist in der ersten Zeile,
    bei langen Bezeichnungen auch weiter unten („Königlich-Preußische-Militäreisenbahn …“); Einträge ohne ID
    („-------- (siehe Landkreis Spree-Neiße)“) fallen weg."""
    out: list[Entry] = []
    cols = None
    cur: Entry | None = None
    stand = ""
    for page in pages:
        if not stand and (m := _STAND.search(page)):
            stand = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
        top, blank = True, False
        for line in page.splitlines():
            if _HEADER.match(line):
                s = line.find("Sorbischer")
                cols = [line.index("Ort"), s if s > 0 else None, line.index("Gemeinde"), line.index("Adresse"),
                        line.index("Bezeichnung"), line.index("ID-Nummer")]
                continue
            if re.match(r"\s*[A-D]\) ", line):  # Teilüberschrift
                cols, cur = None, None
                continue
            if cols is None or _SKIP.match(line) or _CITY_HEAD.match(line):
                continue
            if not line.strip():
                blank = cur is not None
                continue
            o, so, g, a, b, d = cols

            def cell(x: int, y: int | None) -> str:
                return line[max(x - 2, 0):(y - 1 if y else None)].strip()

            idm = _ID.search(line)
            vals = {"ort": cell(o, so or g), "sorbisch": cell(so, g) if so else "", "gemeinde": cell(g, a),
                    "adresse": cell(a, b), "bezeichnung": line[max(b - 2, 0):idm.start() if idm else d - 2].strip()}
            start = cur is None or bool(idm and cur.id) or (blank and not top) or (top and bool(vals["ort"]))
            top, blank = False, False
            if start:
                cur = Entry(idm.group(1) if idm else "", kreis, url=url, **vals)
                out.append(cur)
                continue
            if idm and not cur.id:
                cur.id = idm.group(1)
            for k in FIELDS:
                if vals[k]:
                    setattr(cur, k, _join(getattr(cur, k), vals[k]))
    out = [e for e in out if e.id]
    for e in out:
        e.stand = stand
        e.adresse = re.sub(r"\s+,", ",", e.adresse)
        e.sorbisch = re.sub(r"\s*Ortsname$", "", e.sorbisch)
        e.ort, e.gemeinde, e.sorbisch = (_once(re.sub(r"/ ", "/", re.sub(r",$", "", x)))
                                         for x in (e.ort, e.gemeinde, e.sorbisch))
    return out


def pdf_urls(client: CachedClient) -> dict[str, str]:
    """Kreiskürzel → PDF-URL (neueste Fassung je Kreis auf der Übersichtsseite)."""
    html = client.get_text(INDEX) or ""
    out: dict[str, str] = {}
    for m in _PDF.finditer(html):
        out[m.group(2)] = m.group(0)
    return out


def _download(client: CachedClient, url: str) -> bytes:
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / url.rsplit("/", 1)[-1]
    if p.exists() and time.time() - p.stat().st_mtime < MAX_AGE_DAYS * 86400:
        return p.read_bytes()
    r = client.session.get(url, timeout=120)
    r.raise_for_status()
    p.write_bytes(r.content)
    return r.content


def entries(client: CachedClient) -> list[Entry]:
    """Alle Bau- und Kunstdenkmale (Teil D) der 18 Kreislisten; Zerlegung je PDF zwischengespeichert."""
    import pypdf

    urls = pdf_urls(client)
    if len(urls) < 18:
        log.warning("BLDAM: nur %d Kreislisten gefunden", len(urls))
    out: list[Entry] = []
    for kreis, url in sorted(urls.items()):
        data = _download(client, url)
        js = CACHE / (url.rsplit("/", 1)[-1] + f".{len(data)}.json")
        if js.exists():
            out += [Entry(**e) for e in json.loads(js.read_text(encoding="utf-8"))]
            continue
        pages = [p.extract_text(extraction_mode="layout") for p in pypdf.PdfReader(io.BytesIO(data)).pages]
        es = parse_text(pages, kreis, url)
        js.write_text(json.dumps([asdict(e) for e in es], ensure_ascii=False), encoding="utf-8")
        log.info("BLDAM %s: %d Bau- und Kunstdenkmale", kreis, len(es))
        out += es
    return out
