"""Amtliche Bayerische Denkmalliste (BLfD, Q812203): eine PDF je Gemeinde.

https://geodaten.bayern.de/denkmal_static_data/externe_denkmalliste/pdf/denkmalliste_merge_<AGS ohne 09>.pdf
(z. B. 273111 = Abensberg), Fußzeile „Baudenkmäler - Stand 10.11.2026 © Bayerisches Landesamt für Denkmalpflege“.
Inhalt: Ensembles (E-…), Baudenkmäler (D-<Bezirk>-<Kreis>-<Gemeinde>-<Nr>) und Bodendenkmäler (D-<Bezirk>-<Blatt>-<Nr>),
je Eintrag Aktennummer, Anschrift(en) und Beschreibung; danach „nachqualifiziert“ o. ä.

Zerlegung aus dem einfachen Textmodus von pypdf: eine Zeile, die mit einer Aktennummer beginnt, eröffnet einen
Eintrag. Bei Baudenkmälern steht vor dem ersten „. “ hinter einer Hausnummer die Anschrift („Babostraße 11. Wohn- und
Geschäftshaus, …“). Übernommen werden nur Sachangaben (Nummer, Anschrift, Datierung)."""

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

URL = "https://geodaten.bayern.de/denkmal_static_data/externe_denkmalliste/pdf/denkmalliste_merge_{}.pdf"
CACHE = config.CACHE_DIR / "blfd"
MAX_AGE_DAYS = 60
PAUSE_S = 0.5
_START = re.compile(r"^(E-\d-\d{2,3}-\d{3}-\d+|D-\d-\d{2,3}-\d{3}-\d+|D-\d-\d{4}-\d{4})\b\s*(.*)$")
_NOISE = re.compile(r"^\s*(?:nachqualifiziert|nicht nachqualifiziert|Anzahl (?:Bau|Boden)denkmäler.*|Seite \d+/\d+.*"
                    r"|.*Stand \d{2}\.\d{2}\.\d{4}.*|© Bayerisches Landesamt.*|Regierungsbezirk .*|Landkreis .*"
                    r"|Baudenkmäler|Bodendenkmäler|Ensembles?)\s*$")
_STAND = re.compile(r"Stand (\d{2})\.(\d{2})\.(\d{4})")
_ABBR = {"st", "hl", "nr", "dr", "ehem", "kath", "evang", "ev", "sog", "bzw", "fl", "jh", "str"}


@dataclass
class Entry:
    id: str
    ags: str  # Gemeindeschlüssel ohne „09“
    adresse: str = ""
    text: str = ""
    stand: str = ""

    @property
    def kind(self) -> str:
        return "ensemble" if self.id.startswith("E-") else "boden" if re.fullmatch(r"D-\d-\d{4}-\d{4}", self.id) \
            else "bau"


def split_address(body: str) -> tuple[str, str]:
    """„Babostraße 11. Wohnhaus, …“ → („Babostraße 11“, „Wohnhaus, …“); Anschrift nur, wenn vor dem Punkt eine
    Hausnummer steht („Nähe Babostraße. Wegkreuz“ → ('', ganzer Text)). Abkürzungen („St. Georg“) trennen nicht."""
    for m in re.finditer(r"\.\s+(?=[A-ZÄÖÜ„\"])", body[:600]):
        head = body[:m.start()]
        last = re.findall(r"[\wäöüß]+$", head)
        if last and last[0].lower() in _ABBR:
            continue
        if re.search(r"\d+(?:\s?[a-z])?$", head):
            return head.strip(), body[m.end():].strip()
        return "", body.strip()
    return "", body.strip()


def parse_text(pages: list[str], ags: str) -> list[Entry]:
    out: list[Entry] = []
    cur: list[str] | None = None
    cid, stand = "", ""
    for page in pages:
        if not stand and (m := _STAND.search(page)):
            stand = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
        for line in page.splitlines():
            if (m := _START.match(line.strip())):
                if cur is not None:
                    out.append(_entry(cid, ags, cur))
                cid, cur = m.group(1), [m.group(2)]
                continue
            if cur is None or _NOISE.match(line):
                continue
            cur.append(line.strip())
    if cur is not None:
        out.append(_entry(cid, ags, cur))
    for e in out:
        e.stand = stand
    return out


def _entry(i: str, ags: str, lines: list[str]) -> Entry:
    body = ""
    for x in lines:
        if not x:
            continue
        if body.endswith("-") and x[:1].islower() and not re.search(r"\b(?:und|oder|bzw\.)-$", body):
            body = body[:-1] + x  # Silbentrennung
        else:
            body = f"{body} {x}" if body else x
    e = Entry(i, ags)
    if e.kind == "bau":
        e.adresse, e.text = split_address(body)
    else:
        e.text = body
    return e


def _download(client: CachedClient, ags: str) -> bytes | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"{ags}.pdf"
    if p.exists() and time.time() - p.stat().st_mtime < MAX_AGE_DAYS * 86400:
        return p.read_bytes() or None
    time.sleep(PAUSE_S)
    try:
        r = client.session.get(URL.format(ags), timeout=120)
    except Exception as ex:  # noqa: BLE001 – Netzfehler: Gemeinde auslassen, nächster Lauf versucht es erneut
        log.warning("BLfD %s: %s", ags, ex)
        return None
    data = r.content if r.status_code == 200 and r.content[:4] == b"%PDF" else b""
    p.write_bytes(data)  # leere Datei = keine Liste (404), wird nicht erneut geladen
    return data or None


def entries(client: CachedClient, gemeinden: list[str]) -> list[Entry]:
    """Einträge aller Gemeinden (Schlüssel ohne „09“); Zerlegung je PDF zwischengespeichert."""
    import pypdf

    out: list[Entry] = []
    for k, ags in enumerate(sorted(gemeinden), 1):
        data = _download(client, ags)
        if not data:
            continue
        js = CACHE / f"{ags}.{len(data)}.json"
        if js.exists():
            out += [Entry(**e) for e in json.loads(js.read_text(encoding="utf-8"))]
            continue
        try:
            pages = [p.extract_text() for p in pypdf.PdfReader(io.BytesIO(data)).pages]
        except Exception as ex:  # noqa: BLE001 – kaputte PDF: Gemeinde auslassen
            log.warning("BLfD %s nicht lesbar: %s", ags, ex)
            continue
        es = parse_text(pages, ags)
        js.write_text(json.dumps([asdict(e) for e in es], ensure_ascii=False), encoding="utf-8")
        out += es
        if k % 100 == 0:
            log.info("BLfD: %d/%d Gemeinden, %d Einträge", k, len(gemeinden), len(out))
    return out
