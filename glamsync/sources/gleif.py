"""GLEIF: LEI-Datensätze (P1278) für Unternehmen – CC0, ohne API-Schlüssel.

- API (api.gleif.org, höchstens 60 Anfragen/Minute): Level 1 – rechtlicher Name samt früherem Namen und Stichtag
  der Namensänderung, Rechtsform (ELF-Code), Registernummer, Sitz, Status, Nachfolger. Bis zu 100 LEIs je Anfrage.
- Golden Copy „RR“ (Level 2, Beziehungen, ~25 MB): direkte Mutter (IS_DIRECTLY_CONSOLIDATED_BY) für alle LEIs auf
  einmal; die API kennt die Mutter nur je LEI. Wird höchstens alle RR_MAX_AGE Tage neu geladen.
- Zuordnungsdateien ISIN ↔ LEI (mit ANNA, ~35 MB) und BIC ↔ LEI (mit SWIFT, < 1 MB) von mapping.gleif.org,
  ebenfalls höchstens alle RR_MAX_AGE Tage neu geladen.
Fundstelle in Wikidata: S248 Q55259097 (Global LEI Index) + S1278 <LEI> + S813.

Zeitpunkte gibt GLEIF als UTC an, gemeint ist Mitternacht Ortszeit: „2026-12-17T23:00:00Z“ ist in Dänemark
der 18.12. → local_date rundet ab 12 Uhr UTC auf den Folgetag.
"""

from __future__ import annotations

import csv
import io
import logging
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

from .. import config
from ..http import CachedClient

log = logging.getLogger(__name__)

API = "https://api.gleif.org/api/v1"
RR_LATEST = "https://goldencopy.gleif.org/api/v2/golden-copies/publishes/rr/latest"
GLEIF_DB = "Q55259097"  # Global LEI Index (P9073 an P1278)
GLEIF_DIR = config.DATA_DIR / "gleif"
RR_MAX_AGE = 7  # Tage
MAPPING_URL = "https://mapping.gleif.org/api/v2/{kind}-lei/latest/download"  # kind: isin | bic
BATCH = 100
LEI_RE = re.compile(r"^[0-9A-Z]{18}[0-9]{2}$")


@dataclass
class LeiRecord:
    lei: str
    legal_name: str
    language: str = ""
    previous_names: list[str] = field(default_factory=list)
    name_changes: list[str] = field(default_factory=list)  # Stichtage (YYYY-MM-DD) abgeschlossener Änderungen
    legal_form: str = ""  # ELF-Code, z. B. ZRPO (dänische A/S)
    status: str = ""  # Unternehmen: ACTIVE / INACTIVE
    registration_status: str = ""  # LEI: ISSUED, LAPSED, RETIRED, MERGED, DUPLICATE, ANNULLED …
    registered_as: str = ""
    created: str = ""
    city: str = ""
    country: str = ""
    hq_city: str = ""
    category: str = ""  # GENERAL, FUND, BRANCH, SOLE_PROPRIETOR …
    expiration_date: str = ""
    expiration_reason: str = ""  # DISSOLVED, CORPORATE_ACTION, OTHER
    successors: list[str] = field(default_factory=list)  # Nachfolge-LEIs
    parent_lei: str = ""
    parent_name: str = ""


def local_date(ts: str | None) -> str:
    """GLEIF-Zeitpunkt (UTC, Mitternacht Ortszeit gemeint) → Datum YYYY-MM-DD."""
    if not ts:
        return ""
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    d: date = dt.date() + timedelta(days=1) if dt.hour >= 12 else dt.date()
    return d.isoformat()


def parse(data: dict) -> LeiRecord:
    """Ein Satz aus /lei-records (Element von „data“)."""
    a = data["attributes"]
    e = a["entity"]
    changes = [local_date(ev.get("effectiveDate"))
               for g in e.get("eventGroups") or [] for ev in g.get("events") or []
               if ev.get("type") == "CHANGE_LEGAL_NAME" and ev.get("status") == "COMPLETED"]
    addr = e.get("legalAddress") or {}
    exp = e.get("expiration") or {}
    succ = [s.get("lei") for s in e.get("successorEntities") or [] if s.get("lei")]
    if (e.get("successorEntity") or {}).get("lei"):
        succ.append(e["successorEntity"]["lei"])
    return LeiRecord(
        lei=a["lei"],
        legal_name=(e.get("legalName") or {}).get("name", ""),
        language=(e.get("legalName") or {}).get("language") or "",
        previous_names=[o["name"] for o in e.get("otherNames") or [] if o.get("type") == "PREVIOUS_LEGAL_NAME"],
        name_changes=sorted(c for c in changes if c),
        legal_form=(e.get("legalForm") or {}).get("id") or "",
        status=e.get("status") or "",
        registration_status=(a.get("registration") or {}).get("status") or "",
        registered_as=e.get("registeredAs") or "",
        created=local_date(e.get("creationDate")),
        city=addr.get("city") or "",
        country=addr.get("country") or "",
        hq_city=(e.get("headquartersAddress") or {}).get("city") or "",
        category=e.get("category") or "",
        expiration_date=local_date(exp.get("date")),
        expiration_reason=exp.get("reason") or "",
        successors=list(dict.fromkeys(succ)),
    )


def fetch(client: CachedClient, lei: str, parent: bool = True) -> LeiRecord | None:
    """Ein Satz samt direkter Mutter über die API (für Einzelfälle; Massenabgleich: fetch_many + direct_parents)."""
    try:
        rec = parse(client.get_json(f"{API}/lei-records/{lei}")["data"])
    except Exception as ex:  # unbekannte LEI, Netzfehler
        log.warning("GLEIF %s: %s", lei, ex)
        return None
    if parent:
        d = (client.get_json(f"{API}/lei-records/{lei}/direct-parent", allow_404=True) or {}).get("data")
        if d:
            rec.parent_lei = d["id"]
            rec.parent_name = d["attributes"]["entity"]["legalName"]["name"]
    return rec


def _pages(client: CachedClient, params: dict) -> Iterable[dict]:
    page = 1
    while True:
        d = client.get_json(f"{API}/lei-records", params={**params, "page[size]": 200, "page[number]": page})
        yield from d.get("data") or []
        pag = (d.get("meta") or {}).get("pagination") or {}
        if page >= int(pag.get("lastPage") or 1):
            return
        page += 1


def search_name(client: CachedClient, country: str, name: str, size: int = 20) -> list[LeiRecord]:
    """Volltextsuche (Name) unter den Sätzen mit Sitz in `country` (ISO); höchstens `size` Treffer."""
    d = client.get_json(f"{API}/lei-records", params={"filter[fulltext]": name,
                                                       "filter[entity.legalAddress.country]": country,
                                                       "page[size]": size, "page[number]": 1})
    return [parse(x) for x in d.get("data") or []]


def fetch_many(client: CachedClient, leis: Iterable[str]) -> dict[str, LeiRecord]:
    """LEI → Satz (Level 1), bis zu BATCH LEIs je Anfrage. Unbekannte LEIs fehlen im Ergebnis."""
    leis = sorted({x for x in leis if LEI_RE.match(x)})
    out: dict[str, LeiRecord] = {}
    for i in range(0, len(leis), BATCH):
        for d in _pages(client, {"filter[lei]": ",".join(leis[i:i + BATCH])}):
            r = parse(d)
            out[r.lei] = r
        if (i // BATCH + 1) % 10 == 0:
            log.info("GLEIF: %d/%d LEIs", min(i + BATCH, len(leis)), len(leis))
    return out


def by_registration(client: CachedClient, country: str, numbers: Iterable[str], batch: int = 60) -> list[LeiRecord]:
    """Sätze mit Sitz in `country` (ISO) und einer der Registernummern (genaue Schreibweise wie bei GLEIF)."""
    numbers = sorted({n for n in numbers if n and "," not in n})
    out: list[LeiRecord] = []
    for i in range(0, len(numbers), batch):
        out += [parse(d) for d in _pages(client, {"filter[entity.legalAddress.country]": country,
                                                   "filter[entity.registeredAs]": ",".join(numbers[i:i + batch])})]
    return out


# --- Level 2: Golden Copy der Beziehungen --------------------------------------------------------------------
def rr_file(client: CachedClient) -> Path:
    """Neueste RR-Golden-Copy (CSV im ZIP); lädt nur, wenn die lokale älter als RR_MAX_AGE Tage ist."""
    have = sorted(GLEIF_DIR.glob("*-rr-golden-copy.csv.zip"))
    if have and (date.today() - date.fromisoformat(f"{have[-1].name[:4]}-{have[-1].name[4:6]}-{have[-1].name[6:8]}")
                 ).days < RR_MAX_AGE:
        return have[-1]
    meta = client.session.get(RR_LATEST, timeout=60).json()  # ohne Cache: immer der aktuelle Stand
    url = meta["data"]["full_file"]["csv"]["url"]
    GLEIF_DIR.mkdir(parents=True, exist_ok=True)
    path = GLEIF_DIR / url.rsplit("/", 1)[-1].replace("-gleif-goldencopy", "")
    log.info("GLEIF: lade %s", url)
    with client.session.get(url, stream=True, timeout=300) as resp:
        resp.raise_for_status()
        tmp = path.with_suffix(".part")
        with tmp.open("wb") as fh:
            for chunk in resp.iter_content(1 << 20):
                fh.write(chunk)
        tmp.rename(path)
    for old in have:
        old.unlink()
    return path


def direct_parents(path: Path) -> dict[str, tuple[str, str]]:
    """Kind-LEI → (Mutter-LEI, Registrierungsstatus der Beziehung) für aktive direkte Konsolidierung."""
    out: dict[str, tuple[str, str]] = {}
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        with z.open(name) as fh:
            for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8")):
                if (row["Relationship.RelationshipType"] == "IS_DIRECTLY_CONSOLIDATED_BY"
                        and row["Relationship.RelationshipStatus"] == "ACTIVE"):
                    out[row["Relationship.StartNode.NodeID"]] = (row["Relationship.EndNode.NodeID"],
                                                                 row["Registration.RegistrationStatus"])
    return out


# --- Zuordnungsdateien ISIN/BIC ↔ LEI ----------------------------------------------------------------------------
def norm_bic(v: str) -> str:
    """BIC einheitlich mit 11 Zeichen: 8-stellig = Hauptsitz = „XXX“."""
    v = re.sub(r"\s", "", v).upper()
    return v + "XXX" if len(v) == 8 else v


def norm_isin(v: str) -> str:
    return re.sub(r"\s", "", v).upper()


def mapping_file(client: CachedClient, kind: str) -> Path:
    """Neueste Zuordnungsdatei (ZIP) für kind = isin | bic; lädt nur, wenn die lokale älter als RR_MAX_AGE Tage ist."""
    have = sorted(GLEIF_DIR.glob(f"{kind}-lei-*.zip"))
    if have and (date.today() - date.fromtimestamp(have[-1].stat().st_mtime)).days < RR_MAX_AGE:
        return have[-1]
    url = MAPPING_URL.format(kind=kind)
    GLEIF_DIR.mkdir(parents=True, exist_ok=True)
    path = GLEIF_DIR / f"{kind}-lei-{date.today().isoformat()}.zip"
    log.info("GLEIF: lade %s", url)
    with client.session.get(url, stream=True, timeout=300) as resp:
        resp.raise_for_status()
        tmp = path.with_suffix(".part")
        with tmp.open("wb") as fh:
            for chunk in resp.iter_content(1 << 20):
                fh.write(chunk)
        tmp.rename(path)
    for old in have:
        if old != path:
            old.unlink()
    return path


def read_mapping(path: Path, kind: str, wanted: Iterable[str]) -> dict[str, set[str]]:
    """Kennung (normalisiert) → LEIs, nur für die gesuchten Kennungen."""
    norm = norm_bic if kind == "bic" else norm_isin
    want = {norm(v) for v in wanted if v}
    out: dict[str, set[str]] = {}
    if not want:
        return out
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        with z.open(name) as fh:
            for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8")):
                key = norm(row.get(kind.upper()) or "")
                if key in want:
                    out.setdefault(key, set()).add(row["LEI"].strip())
    return out
