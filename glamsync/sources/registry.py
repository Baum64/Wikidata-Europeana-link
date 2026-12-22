"""Register ohne Wikidata-Verknüpfung: Deutsche ISIL-Agentur (P791) und Museen in Österreich (P7917),
dazu das französische Museumsregister Muséofile (P539, nur Gegenprobe des Orts).

Beide Quellen enthalten weder QID noch GND. Die Zuordnung zu Wikidata erfolgt daher
über Name und Website (siehe glamsync/registry.py).

- ISIL: JSON-API https://isil.staatsbibliothek-berlin.de/api/org.jsonld?q=isil=<Präfix>-*
  (max. 100 Datensätze je Seite, CC0). Enthält nur aktive Sätze.
- Museen in Österreich: WordPress-API https://museen-in-oesterreich.at/wp-json/wp/v2/museum
  (ACF-Felder murenr, institution, ort, website, lat, long).
- Muséofile: CSV des französischen Kulturministeriums (Licence Ouverte 2.0), „Musées de France“.
- Anagrafe delle biblioteche italiane (ICCU): biblioteche.zip (JSON, täglich, CC0), ISIL in jedem Satz.
- Archives Portal Europe: API /institute/getInstitutes (API-Schlüssel APE_API_KEY), nur Archive, deren
  Land die Daten als CC0 freigegeben hat; je Archiv Name, Land und repositoryCode (= P7764, meist ISIL).
- LIBRIS Biblioteksdatabasen (Kungliga biblioteket): JSON-API /api?dump=true (nur aktive Sätze,
  200 je Seite), Sigel = P13421; Typ, Kommunkod, Koordinaten, Adressen. Keine ISIL im Satz.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field

import requests

from ..http import CachedClient
from ..normalize import normalize_isil

log = logging.getLogger(__name__)

ISIL_API = "https://isil.staatsbibliothek-berlin.de/api/org.jsonld"
MURE_API = "https://museen-in-oesterreich.at/wp-json/wp/v2/museum"
# Schweizer ISIL-Verzeichnis (Nationalbibliothek, opendata.swiss, täglich aktualisiert)
ISIL_CH_CSV = "https://www.isil.nb.admin.ch/opendata/latest.csv"
ISIL_CH_DATASET = "https://opendata.swiss/de/dataset/schweizer-isil-verzeichnis"
# Datei laut https://www.data.gouv.fr/datasets/musees-de-france-base-museofile
MUSEOFILE_CSV = "https://ministere-culture.s3.sbg.io.cloud.ovh.net/POP/museofile.csv"
MUSEOFILE_DATASET = "https://www.data.gouv.fr/datasets/musees-de-france-base-museofile"


@dataclass
class RegistryRecord:
    source: str  # "isil" | "mure" | "museofile"
    prop: str  # P791 | P7917 | P539
    value: str  # ISIL bzw. M-Nummer
    name: str
    alt_names: list[str] = field(default_factory=list)
    city: str = ""
    country: str = ""
    websites: list[str] = field(default_factory=list)
    lat: float | None = None
    lon: float | None = None
    url: str = ""
    # Standortadresse (ISIL DE: Feld 032P mit $2 = S), für den Ortsabgleich (glamsync/locations.py)
    street: str = ""
    postal_code: str = ""
    site_city: str = ""
    state: str = ""
    ags: str = ""  # amtlicher Gemeindeschlüssel (8 Ziffern) → Wikidata P439
    parent: str = ""  # ISIL der Haupteinrichtung (Feld 029R $e)
    # Kontakt der Standortanschrift (ISIL DE: Feld 035B mit $a = S), für glamsync/contacts.py
    phone_country: str = ""  # $d Landesvorwahl ohne + (49)
    phone_area: str = ""  # $e Ortsvorwahl ohne 0
    phone_local: str = ""  # $f Rufnummer, ggf. mit Durchwahl nach '-'
    email: str = ""  # $k
    opening_hours: str = ""  # 032P $i (Standort), Freitext
    # Weitere Angaben einzelner Register (ICCU: Status, Typ, ISTAT-Code, Nebenkennungen) für
    # Neuanlage-Vorschläge und Bericht
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


# --- Muséofile (Frankreich) -----------------------------------------------------
def parse_museofile(text: str) -> list[RegistryRecord]:
    """CSV mit Trennzeichen „|“; je Museum Nummer, Name, Ort und Postleitzahl."""
    import csv
    import io

    records = []
    for r in csv.DictReader(io.StringIO(text), delimiter="|"):
        key = (r.get("Identifiant") or "").strip()
        if not key:
            continue
        records.append(RegistryRecord(
            source="museofile", prop="P539", value=key, name=(r.get("Nom_officiel") or "").strip(),
            city=(r.get("Ville") or "").strip(), postal_code=(r.get("Code_postal") or "").strip(),
            country="FR", url=MUSEOFILE_DATASET))
    return records


def fetch_museofile(client: CachedClient) -> list[RegistryRecord]:
    resp = client.session.get(MUSEOFILE_CSV, timeout=120)
    resp.raise_for_status()
    records = parse_museofile(resp.content.decode("utf-8-sig"))
    log.info("Muséofile: %d Museen", len(records))
    return records


# --- Deutsche ISIL-Agentur ------------------------------------------------------
def _subfields(fields: list) -> list[dict[str, str]]:
    """PICA-JSON: Liste von Feldwiederholungen → Liste von {Unterfeld: Wert}."""
    out = []
    for occ in fields or []:
        d: dict[str, str] = {}
        for sf in occ:
            if isinstance(sf, dict):
                for k, v in sf.items():
                    d.setdefault(k, v)
        out.append(d)
    return out


def _isil_record(m: dict) -> RegistryRecord | None:
    isil = normalize_isil(m.get("identifier"))
    if not isil:
        return None
    data = m.get("data") or {}
    names = [d.get("a", "") for d in _subfields(data.get("029@"))]
    websites = [d["u"] for d in _subfields(data.get("009Q")) if d.get("u") and d.get("z", "A") == "A"]
    lat = lon = None
    country = ""
    addresses = _subfields(data.get("032P"))
    # Standortadresse ($2 = S) zuerst; daneben gibt es Post- (P), Fernleih- (F) und weitere Anschriften
    site = next((d for d in addresses if d.get("2") == "S"), None)
    for d in ([site] if site else []) + addresses:
        country = country or d.get("d", "")
        if "k" in d and "l" in d:
            try:
                lon, lat = float(d["k"]), float(d["l"])
                break
            except ValueError:
                pass
    site = site or {}
    parent = next((d["e"] for d in _subfields(data.get("029R")) if d.get("e")), "")
    # Kontakt: Standort (S); daneben Post- (P), Rechnungs- (R) und weitere Angaben (W, z. B. Sekretariat)
    contact = next((d for d in _subfields(data.get("035B")) if d.get("a") == "S"), {})
    return RegistryRecord(
        source="isil", prop="P791", value=isil, name=m.get("name", "").strip(),
        alt_names=[n for n in names if n], city=m.get("location", ""), country=country,
        websites=websites, lat=lat, lon=lon, url=f"https://w3id.org/isil/{isil}",
        street=site.get("a", "").strip(), postal_code=site.get("e", "").strip(), site_city=site.get("b", "").strip(),
        state=site.get("f", "").strip(), ags=site.get("n", "").strip(), parent=normalize_isil(parent) or "",
        phone_country=contact.get("d", "").strip(), phone_area=contact.get("e", "").strip(),
        phone_local=contact.get("f", "").strip(), email=contact.get("k", "").strip(),
        opening_hours=site.get("i", "").strip(),
    )


def fetch_isil(client: CachedClient, prefix: str) -> list[RegistryRecord]:
    """Alle aktiven ISIL mit Präfix (z. B. 'DE', 'AT')."""
    records: list[RegistryRecord] = []
    page = 1
    while True:
        d = client.get_json(ISIL_API, params={"q": f"isil={prefix}-*", "size": 100, "page": page})
        members = d.get("member") or []
        records += [r for r in (_isil_record(m) for m in members) if r]
        pages = (d.get("view") or {}).get("numberOfPages") or 1
        if page % 20 == 0:
            log.info("ISIL %s: Seite %d/%d", prefix, page, pages)
        if not members or page >= pages:
            break
        page += 1
    log.info("ISIL %s: %d Datensätze", prefix, len(records))
    return records


def fetch_isil_ch(client: CachedClient, include_inactive: bool = False) -> list[RegistryRecord]:
    """Aktive Einträge des Schweizer ISIL-Verzeichnisses (CSV, ~2.500 Zeilen, davon ~1.900 aktiv).

    Die Berliner ISIL-Datenbank führt nur wenige CH-ISIL; die Schweizer Liste ist vollständig und
    enthält Namen in allen Landessprachen, Ort und Website (keine Koordinaten)."""
    import csv
    import io

    resp = client.session.get(ISIL_CH_CSV, timeout=120)
    resp.raise_for_status()
    rows = csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig")))
    records = []
    for r in rows:
        isil = normalize_isil(r.get("ISIL"))
        if not isil or (r.get("Status") != "aktiv" and not include_inactive):
            continue
        names = [r.get(k, "").strip() for k in ("Name-DE", "Name-FR", "Name-IT", "Name-RM", "Name-EN")]
        main = (r.get("Name-Original") or "").strip() or next((n for n in names if n), "")
        records.append(RegistryRecord(
            source="isil_ch", prop="P791", value=isil, name=main,
            alt_names=sorted({n for n in names if n and n != main}), city=(r.get("Ortschaft") or "").strip(),
            country="CH", websites=[w for w in [(r.get("Webseite") or "").strip()] if w], url=ISIL_CH_DATASET))
    log.info("ISIL CH (Nationalbibliothek): %d %s", len(records), "Einträge" if include_inactive else "aktive Einträge")
    return records


# --- Museen in Österreich -------------------------------------------------------
def _coord(v) -> float | None:
    try:
        return float(str(v).replace(",", ".")) if v not in (None, "") else None
    except ValueError:
        return None


def fetch_mure(client: CachedClient) -> list[RegistryRecord]:
    records: list[RegistryRecord] = []
    page = 1
    while True:
        batch = client.get_json(MURE_API, params={"per_page": 100, "page": page}, allow_404=True)
        # WordPress liefert hinter der letzten Seite HTTP 400
        if not batch or not isinstance(batch, list):
            break
        for m in batch:
            acf = m.get("acf") or {}
            nr = (acf.get("murenr") or "").strip().upper()
            if not nr:
                continue
            records.append(RegistryRecord(
                source="mure", prop="P7917", value=nr, name=(acf.get("institution") or "").strip(),
                city=acf.get("ort") or "", country="AT",
                websites=[acf["website"]] if acf.get("website") else [],
                lat=_coord(acf.get("lat")), lon=_coord(acf.get("long")), url=m.get("link", ""),
            ))
        if len(batch) < 100:
            break
        page += 1
    log.info("Museen in Österreich: %d Datensätze", len(records))
    return records


# --- Anagrafe delle biblioteche italiane (ICCU) --------------------------------------
ICCU_ZIP = "https://opendata.anagrafe.iccu.sbn.it/biblioteche.zip"
ICCU_RECORD = "https://anagrafe.iccu.sbn.it/isil/{}"
ICCU_MAX_AGE = 86400  # Datei wird täglich erneuert


def _iccu_record(b: dict) -> RegistryRecord | None:
    ids = b.get("codici-identificativi") or {}
    isil = normalize_isil(ids.get("isil"))
    if not isil:
        return None
    names = b.get("denominazioni") or {}
    addr = b.get("indirizzo") or {}
    comune = addr.get("comune") or {}
    provincia = addr.get("provincia") or {}
    coords = addr.get("coordinate") or []
    contacts = b.get("contatti") or []

    def contact(kind: str) -> list[str]:
        return [(c.get("valore") or "").strip() for c in contacts if c.get("tipo") == kind and (c.get("valore") or "").strip()]

    alt = [*(names.get("alternative") or []), *(names.get("precedenti") or [])]
    phones = contact("Telefono")
    return RegistryRecord(
        source="iccu", prop="P791", value=isil, name=(names.get("ufficiale") or "").strip(),
        alt_names=[n.strip() for n in alt if n and n.strip()], city=(comune.get("nome") or "").strip(),
        country="IT", websites=contact("Url"),
        lat=coords[0] if len(coords) == 2 else None, lon=coords[1] if len(coords) == 2 else None,
        url=ICCU_RECORD.format(isil), street=(addr.get("via-piazza") or "").strip(),
        postal_code=(addr.get("cap") or "").strip(), site_city=(comune.get("nome") or "").strip(),
        state=(addr.get("regione") or "").strip(),
        email=next(iter(contact("E-mail")), ""), phone_local=phones[0] if phones else "",
        extra={
            "stato": (b.get("stato-registrazione") or "").strip(),
            "tipologia_funzionale": (b.get("tipologia-funzionale") or "").strip(),
            "tipologia_amministrativa": (b.get("tipologia-amministrativa") or "").strip(),
            "ente": (b.get("ente") or "").strip(),
            "istat": (comune.get("istat") or "").strip(),
            "provincia": (provincia.get("sigla") or "").strip(),
            "frazione": (addr.get("frazione") or "").strip(),
            **{k: (ids.get(k) or "").strip() for k in ("acnp", "rism", "sbn", "cei")},
        },
    )


def parse_iccu(data: dict) -> list[RegistryRecord]:
    """biblioteche.json: {"metadati": {...}, "biblioteche": [...]} → ein Datensatz je Bibliothek."""
    return [r for r in (_iccu_record(b) for b in data.get("biblioteche") or []) if r]


def iccu_date() -> str:
    """Abrufdatum des lokalen Abzugs (JJJJ-MM-TT), für S813."""
    import datetime

    from ..config import DATA_DIR

    return datetime.date.fromtimestamp((DATA_DIR / "iccu_biblioteche.zip").stat().st_mtime).isoformat()


def fetch_iccu(client: CachedClient) -> list[RegistryRecord]:
    """Alle Bibliotheken der Anagrafe, auch geschlossene (Status in extra["stato"]).

    Das ZIP (~2,5 MB) liegt unter data/; es wird höchstens einmal täglich neu geladen
    (bei --no-cache immer). Ist der Server nicht erreichbar, gilt der vorhandene Abzug."""
    import io
    import json
    import time
    import zipfile

    from ..config import DATA_DIR

    path = DATA_DIR / "iccu_biblioteche.zip"
    if not (client.use_cache and path.is_file() and time.time() - path.stat().st_mtime < ICCU_MAX_AGE):
        try:
            resp = client.session.get(ICCU_ZIP, timeout=(20, 300))
            resp.raise_for_status()
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resp.content)
        except requests.RequestException as exc:
            if not (client.use_cache and path.is_file()):
                raise
            log.warning("ICCU nicht erreichbar (%s) – nutze den lokalen Abzug vom %s", type(exc).__name__, iccu_date())
    with zipfile.ZipFile(io.BytesIO(path.read_bytes())) as z:
        name = next(n for n in z.namelist() if n.endswith(".json"))
        data = json.loads(z.read(name).decode("utf-8"))
    records = parse_iccu(data)
    log.info("ICCU: %d Bibliotheken (Stand %s)", len(records), (data.get("metadati") or {}).get("data-estrazione"))
    return records


# --- LIBRIS Biblioteksdatabasen (Schweden) -------------------------------------------
LIBRIS_API = "https://biblioteksdatabasen.libris.kb.se/api"
LIBRIS_RECORD = "https://biblioteksdatabasen.libris.kb.se/library/{}/"
LIBRIS_PAGE = 200  # feste Seitengröße der API
# Adressarten in der Reihenfolge, in der sie für Ort und Anschrift gelten: Besuch, Statistik, allgemein
LIBRIS_ADDRESS = ("vis", "stat", "gen")


def _libris_record(lib: dict) -> RegistryRecord | None:
    from urllib.parse import quote

    sigel = (lib.get("sigel") or "").strip()
    if not sigel:
        return None
    by_type: dict[str, list[dict]] = {}
    for a in lib.get("address") or []:
        by_type.setdefault(a.get("address_type") or "", []).append(a)
    addrs = [a for t in LIBRIS_ADDRESS for a in by_type.get(t, [])]

    def s(a: dict, k: str) -> str:
        return (a.get(k) or "").strip()

    city = next((s(a, "city") for a in addrs if s(a, "city")), "")
    full = next((a for a in addrs if s(a, "street") and s(a, "zip_code") and s(a, "city")), None)
    name = (lib.get("name") or "").strip()
    alt = (lib.get("alt_name") or "").strip()
    lat, lon = lib.get("latitude"), lib.get("longitude")
    coords = isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and bool(lat) and bool(lon)
    kommun = (lib.get("municipality_code") or "").strip()
    url = (lib.get("url") or "").strip()
    org = lib.get("organisation") or {}
    return RegistryRecord(
        source="libris", prop="P13421", value=sigel, name=name,
        alt_names=[alt] if alt and alt != name else [], city=city,
        country=(lib.get("country_code") or "").upper(), websites=[url] if url else [],
        lat=float(lat) if coords else None, lon=float(lon) if coords else None,
        url=LIBRIS_RECORD.format(quote(sigel)),
        street=s(full, "street") if full else "", postal_code=s(full, "zip_code") if full else "",
        site_city=s(full, "city") if full else city,
        email=next((s(a, "email") for a in by_type.get("gen", []) if s(a, "email")), ""),
        extra={
            "alive": bool(lib.get("alive")),
            "typ": (lib.get("type") or "").strip(),
            "bibliotekstyp": (lib.get("library_type") or "").strip(),
            "undertyp": (lib.get("library_subtype") or "").strip(),
            "kommun": kommun if len(kommun) == 4 and kommun.isdigit() else "",
            "lan": (lib.get("county") or "").strip(),
            "organisation": (org.get("name") or "").strip(),
            "sigel_alt": (lib.get("sigel_old") or "").strip(),
            "sigel_neu": (lib.get("sigel_new") or "").strip(),
        },
    )


def parse_libris(libraries: list[dict]) -> list[RegistryRecord]:
    seen: set[str] = set()
    out = []
    for lib in libraries:
        r = _libris_record(lib)
        if r and r.value not in seen:
            seen.add(r.value)
            out.append(r)
    return out


def fetch_libris(client: CachedClient) -> list[RegistryRecord]:
    """Alle aktiven Bibliotheken der Biblioteksdatabasen (Gesamtabzug, alle Länder), seitenweise à 200.

    Der Abzug enthält nur aktive Sätze; geschlossene liefert fetch_libris_sigel einzeln."""
    libraries: list[dict] = []
    start = 0
    while True:
        page = client.get_json(LIBRIS_API, params={"dump": "true", "start": start})
        batch = page.get("libraries") or []
        if not batch:
            break
        libraries += batch
        start += len(batch)
        if (start // LIBRIS_PAGE) % 5 == 0:
            log.info("LIBRIS: %d Bibliotheken geladen", start)
    records = parse_libris(libraries)
    log.info("LIBRIS: %d aktive Bibliotheken", len(records))
    return records


def libris_date(client: CachedClient) -> str:
    """Abrufdatum des Gesamtabzugs (JJJJ-MM-TT, Cache der ersten Seite), für S813; ohne Cache heute."""
    import datetime

    path = client._cache_path("GET", LIBRIS_API, {"dump": "true", "start": 0}, None)
    stamp = path.stat().st_mtime if path.is_file() else None
    return (datetime.date.fromtimestamp(stamp) if stamp else datetime.date.today()).isoformat()


def fetch_libris_sigel(client: CachedClient, sigels: list[str]) -> dict[str, RegistryRecord]:
    """Einzelabfrage je Sigel (auch geschlossene Bibliotheken) → {Sigel: Satz}; unbekannte fehlen."""
    out = {}
    for sigel in sigels:
        page = client.get_json(LIBRIS_API, params={"sigel": sigel})
        for r in parse_libris(page.get("libraries") or []):
            if r.value.upper() == sigel.upper():
                out[sigel] = r
    return out


# --- Archives Portal Europe ----------------------------------------------------------
APE_API ="https://api.archivesportaleurope.net/ApeApi/services/institute/getInstitutes"
APE_MEDIA = "application/vnd.ape-v5+json"
APE_RECORD = "https://www.archivesportaleurope.net/directory/-/dir/ai/code/{}"
APE_PAGE = 50  # Höchstwert der API


def _ape_record(inst: dict) -> RegistryRecord | None:
    code = (inst.get("repositoryCode") or "").strip()
    if not code:
        return None
    isil = normalize_isil(code)  # meist eine ISIL; sonst ein Code des Portals
    return RegistryRecord(
        source="ape", prop="P7764", value=code, name=(inst.get("name") or "").strip(),
        country=(inst.get("country") or "").strip(), url=APE_RECORD.format(code),
        extra={"ape_id": inst.get("id"), "country_id": inst.get("countryId"), "isil": isil or "",
               "dokumente": inst.get("totalDocs")},
    )


def parse_ape(pages: list[dict]) -> list[RegistryRecord]:
    seen: set[str] = set()
    out = []
    for page in pages:
        for inst in page.get("institutes") or []:
            r = _ape_record(inst)
            if r and r.value not in seen:
                seen.add(r.value)
                out.append(r)
    return out


def fetch_ape(client: CachedClient, api_key: str | None) -> list[RegistryRecord]:
    """Alle Archive mit offenen Daten (CC0) aus dem Archives Portal Europe, seitenweise à 50."""
    import json

    if not api_key:
        raise SystemExit("Archives Portal Europe: kein API-Schlüssel. Bitte APE_API_KEY in .env eintragen "
                         "(Registrierung: https://www.archivesportaleurope.net/get-api-key).")
    headers = {"APIkey": api_key, "Content-Type": APE_MEDIA, "Accept": APE_MEDIA}
    pages, start = [], 0
    while True:
        page = client.post_json(APE_API, data=json.dumps({"count": APE_PAGE, "startIndex": start}),
                                headers=headers, cache_tag="ape")
        pages.append(page)
        total = int(page.get("totalResults") or 0)
        start += APE_PAGE
        if not page.get("institutes") or start >= total:
            break
        if (start // APE_PAGE) % 20 == 0:
            log.info("Archives Portal Europe: %d/%d", start, total)
    records = parse_ape(pages)
    log.info("Archives Portal Europe: %d Archive mit Code", len(records))
    return records
