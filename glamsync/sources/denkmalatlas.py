"""Denkmalatlas Niedersachsen (NLD, Goobi viewer): Einzeldatensätze im DenkXweb-Format.

- ADABweb-ID (Wikidata P7900) → UUID: /viewer/metadata/{ID}/ antwortet mit 301 auf /viewer/metadata/{uuid}/,
  unbekannte IDs mit 302 auf /viewer/error/.
- Datensatz: /viewer/metsresolver?id={uuid} (XML, Namensraum http://denkxweb.de/).
- Gruppen („Gruppe baulicher Anlagen“) sind eigene Datensätze; Einzeldatensätze verweisen über
  groups/group/linkDda auf die UUID ihrer Gruppe, Gruppen über groupMembers/member/linkDda auf ihre Teile.
- Koordinaten in EPSG:25832 (UTM 32N) → glamsync/geo.py.

Lizenz (Nutzungsbedingungen, geprüft 25.11.2026): Metadaten CC0 1.0, Texte (Beschreibung, Begründung) und
Bilder CC BY-SA 4.0. Deshalb liest der Parser weder <description> noch <reason>.
"""

from __future__ import annotations

import json
import logging
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .. import geo
from ..http import CachedClient

log = logging.getLogger(__name__)

BASE = "https://denkmalatlas.niedersachsen.de/viewer"
ITEM = "Q82981060"  # Denkmalatlas Niedersachsen (Quelle in Referenzen, so an 1.932 P1435-Aussagen)
NS = {"d": "http://denkxweb.de/", "gml": "http://www.opengis.net/gml/3.2"}
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


@dataclass
class Monument:
    adabweb_id: str
    uuid: str
    name: str = ""
    addresses: list[str] = field(default_factory=list)
    district: str = ""
    joint_community: str = ""  # Gemeinde, z. B. „Wolfenbüttel, Stadt“
    municipality: str = ""  # oft Altgemeinde/Ortsteil
    area: str = ""  # Ortsteil
    building_type: str = ""
    category: str = ""  # bukCategory: Bauliche Anlage, Gruppe baulicher Anlagen, Grünanlage …
    legal_state: str = ""
    relevance: list[str] = field(default_factory=list)
    dating: str = ""  # datingFrom, oft Spanne „1608 - 1624“
    fylr_id: str = ""
    group_uuids: list[str] = field(default_factory=list)  # Gruppen, zu denen das Objekt gehört
    member_uuids: list[str] = field(default_factory=list)  # nur Gruppen: ihre Teile
    point: tuple[float, float] | None = None  # (lat, lon) WGS84
    surface: list[list[tuple[float, float]]] = field(default_factory=list)  # Ringe in (lat, lon)
    link: str = ""  # Länderlisten ohne Atlas: Wikipedia-Seite der Zeile

    @property
    def is_group(self) -> bool:
        return self.legal_state.startswith("Gruppe") or self.category == "Gruppe baulicher Anlagen"

    @property
    def is_former(self) -> bool:
        """„Ehemaliges Denkmal“: kein P1435, keine Neuanlage, keine ID-Zuordnung (Stade 23.12.)."""
        return self.legal_state.lower().startswith("ehemalig")

    @property
    def url(self) -> str:
        return self.link or f"{BASE}/metadata/{self.adabweb_id}/"


def _text(el, path: str) -> str:
    x = el.find(path, NS)
    return (x.text or "").strip() if x is not None and x.text else ""


def _pairs(text: str) -> list[tuple[float, float]]:
    v = [float(x) for x in text.split()]
    return [geo.utm32_to_wgs84(v[i], v[i + 1]) for i in range(0, len(v) - 1, 2)]


def parse_denkxweb(xml: str) -> Monument | None:
    """DenkXweb-XML → Monument (nur CC0-Metadaten); None, wenn kein Datensatz."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return None
    if not root.tag.endswith("monument"):
        return None
    m = Monument(adabweb_id=_text(root, "d:adabwebId"), uuid=_text(root, "d:uuid") or _text(root, "d:recId"))
    m.name = _text(root, "d:name")
    m.addresses = [(a.text or "").strip() for a in root.findall("d:addresses/d:address", NS) if (a.text or "").strip()]
    m.district = _text(root, "d:district")
    m.joint_community = _text(root, "d:jointCommunity")
    m.municipality = _text(root, "d:municipality")
    m.area = _text(root, "d:area")
    m.building_type = _text(root, "d:buildingType")
    m.category = _text(root, "d:bukCategory")
    m.legal_state = _text(root, "d:legalState")
    m.relevance = [x.strip() for x in _text(root, "d:relevance").split(",") if x.strip()]
    m.dating = _text(root, "d:datingFrom")
    m.fylr_id = _text(root, "d:fylrId")
    m.group_uuids = [u for g in root.findall("d:groups/d:group/d:linkDda", NS) if (u := g.get("url", "").strip())]
    m.member_uuids = [u for g in root.findall("d:groupMembers/d:member/d:linkDda", NS) if (u := g.get("url", "").strip())]
    pos = root.find("d:geoReference/d:position//gml:pos", NS)
    if pos is not None and pos.text:
        pts = _pairs(pos.text)
        m.point = pts[0] if pts else None
    for ring in root.findall("d:geoReference/d:surface//gml:exterior//gml:posList", NS):
        if ring.text:
            m.surface.append(_pairs(ring.text))
    if m.point is None and m.surface:
        m.point = geo.centroid(m.surface[0])
    return m


def resolve_uuid(client: CachedClient, adabweb_id: str) -> str | None:
    """ADABweb-ID → UUID über die Weiterleitung von /viewer/metadata/{ID}/."""
    r = client.resolve(f"{BASE}/metadata/{adabweb_id}/")
    loc = r.get("location") or ""
    if r.get("status") in (301, 302, 303, 307, 308) and "/error" not in loc:
        hit = _UUID.search(loc)
        return hit.group(0) if hit else None
    return None


def fetch(client: CachedClient, uuid: str) -> Monument | None:
    xml = client.get_text(f"{BASE}/metsresolver", params={"id": uuid})
    return parse_denkxweb(xml) if xml else None


def fetch_by_id(client: CachedClient, adabweb_id: str) -> Monument | None:
    uuid = resolve_uuid(client, adabweb_id)
    return fetch(client, uuid) if uuid else None


def load(client: CachedClient, ids: list[str], with_groups: bool = True) -> tuple[dict[str, Monument], list[str]]:
    """Datensätze zu ADABweb-IDs, dazu (with_groups) alle Gruppen, auf die sie verweisen.
    Liefert ({ADABweb-ID: Monument}, [IDs ohne Datensatz])."""
    out: dict[str, Monument] = {}
    missing: list[str] = []
    for i, x in enumerate(sorted(set(ids)), 1):
        try:
            m = fetch_by_id(client, x)
        except Exception as exc:  # einzelne Fehler nicht den Lauf abbrechen lassen
            log.warning("Denkmalatlas %s: %s", x, exc)
            m = None
        if m and m.adabweb_id:
            out[m.adabweb_id] = m
        else:
            missing.append(x)
        if i % 100 == 0:
            log.info("Denkmalatlas: %d/%d Datensätze", i, len(set(ids)))
    if with_groups:
        known = {m.uuid for m in out.values()}
        todo = sorted({u for m in out.values() for u in m.group_uuids} - known)
        for u in todo:
            try:
                g = fetch(client, u)
            except Exception as exc:
                log.warning("Denkmalatlas Gruppe %s: %s", u, exc)
                continue
            if g and g.adabweb_id:
                out[g.adabweb_id] = g
        log.info("Denkmalatlas: %d Gruppen über Verweise nachgeladen", len(todo))
    return out, missing


# --- OAI-PMH-Vollabzug (Startliste, wo die Wikipedia-Listen keine IDs tragen, z. B. Braunschweig) ---

OAI = f"{BASE}/oai"
OAI_NS = {"oai": "http://www.openarchives.org/OAI/2.0/", "dc": "http://purl.org/dc/elements/1.1/"}
OAI_FIELDS = ("district", "municipality", "area", "address", "name", "buildingType", "legalState")
OAI_MAX_AGE_DAYS = 30


def parse_oai_page(xml: str | bytes) -> tuple[list[dict], str]:
    """Eine ListRecords-Seite (oai_dc) → ([{uuid, district, municipality, area, address, name, …}], Token)."""
    root = ET.fromstring(xml)
    out = []
    for rec in root.iter(f"{{{OAI_NS['oai']}}}record"):
        ident = rec.findtext("oai:header/oai:identifier", "", OAI_NS).strip()
        if not ident or rec.find("oai:header", OAI_NS).get("status") == "deleted":
            continue
        d = {"uuid": ident}
        for f in OAI_FIELDS:
            vals = [(e.text or "").strip() for e in rec.iter(f"{{{OAI_NS['dc']}}}{f}") if (e.text or "").strip()]
            if vals:
                d[f] = vals if f == "address" else vals[0]
        out.append(d)
    tok = root.find(".//oai:resumptionToken", OAI_NS)
    return out, (tok.text or "").strip() if tok is not None else ""


def harvest_oai(client: CachedClient, path: Path, max_age_days: int = OAI_MAX_AGE_DAYS) -> list[dict]:
    """Kurzfassung aller ~123.000 OAI-Datensätze (UUID, Kreis, Gemeinde, Ortsteil, Anschrift, Name, Bautyp,
    Rechtsstatus) in `path` (JSON); vorhandene Datei bis `max_age_days` Tage wiederverwenden. Ohne HTTP-Cache
    (die Seiten wären zusammen ~330 MB), Drosselung wie beim übrigen Denkmalatlas."""
    if path.is_file():
        d = json.loads(path.read_text(encoding="utf-8"))
        if (date.today() - date.fromisoformat(d["date"])).days <= max_age_days:
            return d["records"]
    host = "denkmalatlas.niedersachsen.de"
    records: list[dict] = []
    params: dict = {"verb": "ListRecords", "metadataPrefix": "oai_dc"}
    page = 0
    while True:
        for attempt in range(6):
            client._throttle(host)
            try:
                r = client.session.get(OAI, params=params, timeout=120)
                if r.status_code == 200:
                    break
            except Exception as exc:  # Netzwerkfehler: erneut versuchen
                log.warning("OAI Seite %d: %s", page + 1, exc)
            time.sleep(2 ** attempt)
        else:
            raise RuntimeError(f"OAI-Abzug abgebrochen bei Seite {page + 1}")
        recs, token = parse_oai_page(r.content)  # Bytes: XML-Kopf bestimmt die Kodierung (UTF-8)
        records += recs
        page += 1
        if page % 100 == 0:
            log.info("OAI: %d Seiten, %d Datensätze", page, len(records))
        if not token:
            break
        params = {"verb": "ListRecords", "resumptionToken": token}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"date": date.today().isoformat(), "records": records}, ensure_ascii=False),
                    encoding="utf-8")
    log.info("OAI: %d Datensätze → %s", len(records), path)
    return records


def _place(v: str) -> str:
    """„Wolfenbüttel, Stadt“, „Stadt Braunschweig (kreisfrei)“, „Oldenburg (Oldb), Stadt“ → Ortsname."""
    v = re.sub(r"\s*\(kreisfrei\)$", "", (v or "").strip())
    v = re.sub(r"^(Stadt|Gemeinde|Hansestadt|Landeshauptstadt)\s+", "", v)
    v = re.sub(r",\s*(Landeshauptstadt|Hansestadt|Stadt|St\.?|Gemeinde|Gem\.?|Flecken|Samtgemeinde)$", "", v)
    return re.sub(r"\s*\([^()]*\)$", "", v)  # „Oldenburg (Oldb)“ → „Oldenburg“


_ALIAS = {"buchholz i.d.n.": "buchholz in der nordheide"}


def place_key(v: str) -> str:
    """Vergleichsschlüssel für Ortsnamen: „Nienburg (Weser)“ = „Nienburg/Weser“, „Neustadt a. Rbge.,St.“-Schreibweisen,
    „Buchholz i.d.N.“ (Atlas) = „Buchholz in der Nordheide“ (Wikidata)."""
    k = _place(v).lower().strip()
    k = _ALIAS.get(k, k)
    k = re.sub(r"\s*[/(].*$", "", k)
    return re.sub(r"\s+", " ", k)


def oai_uuids(records: list[dict], gemeinde: str, ortsteile: set[str] = frozenset(), district: str = "") -> list[str]:
    """UUIDs der Datensätze der Gemeinde: municipality ist die Gemeinde oder einer der `ortsteile`
    (Altgemeinden, nur im Kreis `district`); bei kreisfreien Städten steht die Stadt im Kreis („Stadt
    Braunschweig (kreisfrei)“) und municipality ist der Stadtteil. Ein Landkreis zählt nicht. Endgültig
    gefiltert wird nach dem Laden über jointCommunity."""
    return [r["uuid"] for r in records if place_key(r.get("municipality", "")) == place_key(gemeinde)
            or (r.get("municipality") in ortsteile and (not district or r.get("district") == district))
            or ("(kreisfrei)" in r.get("district", "") and place_key(r["district"]) == place_key(gemeinde))]


def altgemeinden(client: CachedClient, records: list[dict], gemeinde: str) -> tuple[set[str], str]:
    """Altgemeinden der Gemeinde (Hannover: Linden, Döhren, List …), die der Atlas als eigene municipality führt:
    je municipality desselben Kreises einen Datensatz laden und dessen jointCommunity vergleichen.
    → (Namen, Kreis); leer bei kreisfreien Städten."""
    kreise = [r.get("district", "") for r in records if place_key(r.get("municipality", "")) == place_key(gemeinde)]
    if not kreise:
        return set(), ""
    district = max(set(kreise), key=kreise.count)
    probe: dict[str, str] = {}
    for r in records:
        if r.get("district") == district and r.get("municipality"):
            probe.setdefault(r["municipality"], r["uuid"])
    out = set()
    for name, uuid in sorted(probe.items()):
        m = fetch(client, uuid)
        if m and place_key(m.joint_community) == place_key(gemeinde) and place_key(name) != place_key(gemeinde):
            out.add(name)
    log.info("Denkmalatlas: %d Altgemeinden von %s: %s", len(out), gemeinde, ", ".join(sorted(out)))
    return out, district


def load_uuids(client: CachedClient, uuids: list[str]) -> dict[str, Monument]:
    """Datensätze zu UUIDs (ohne Gruppen nachzuladen) → {ADABweb-ID: Monument}; Sätze ohne ADABweb-ID fehlen."""
    out: dict[str, Monument] = {}
    todo = sorted(set(uuids))
    for i, u in enumerate(todo, 1):
        try:
            m = fetch(client, u)
        except Exception as exc:
            log.warning("Denkmalatlas %s: %s", u, exc)
            continue
        if m and m.adabweb_id:
            out[m.adabweb_id] = m
        if i % 200 == 0:
            log.info("Denkmalatlas: %d/%d Datensätze (UUID)", i, len(todo))
    return out
