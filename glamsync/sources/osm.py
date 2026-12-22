"""OpenStreetMap (Overpass) – keine Sachangaben übernehmen (ODbL, siehe docs/konzept_eu_glam_register.md).

Genutzt werden nur Verknüpfungen und die OSM-Kennung selbst:
- Objekte mit Denkmal-ID (`heritage:ref` oder `ref:nld`) und `wikidata=*` → {ADABweb-ID: QID}
- OSM-Kennung (Node P11693, Way P10689, Relation P402) für Wikidata-Items und Denkmale: über `wikidata=*`,
  über `heritage:ref`/`ref:nld` oder über Denkmalfläche + gleiche Anschrift (Abgleich in glamsync/denkmale.py).

Der öffentliche Overpass-Server ist oft ausgelastet (20.12.2026: „at capacity“, HTTP 502/504); der Client
versucht es mit Pausen erneut und bricht nach MAX_WAIT ab – dann fehlt nur die OSM-Stufe.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from ..http import CachedClient

log = logging.getLogger(__name__)

OVERPASS = "https://overpass-api.de/api/interpreter"
PROP = {"node": "P11693", "way": "P10689", "relation": "P402"}  # OSM-Kennung je Objektart
PROPS = tuple(PROP.values())


@dataclass
class OsmObject:
    type: str  # node, way, relation
    id: str
    tags: dict = field(default_factory=dict)
    center: tuple[float, float] | None = None  # (lat, lon)

    @property
    def prop(self) -> str:
        return PROP[self.type]

    @property
    def heritage_ids(self) -> list[str]:
        out = []
        for k in ("heritage:ref", "ref:nld"):
            out += [v for v in re.split(r"[;,]\s*", self.tags.get(k, "")) if v.isdigit()]
        return out

    @property
    def wikidata(self) -> str:
        q = self.tags.get("wikidata", "")
        return q if re.fullmatch(r"Q\d+", q) else ""

    @property
    def address(self) -> str:
        street, number = self.tags.get("addr:street", ""), self.tags.get("addr:housenumber", "")
        return f"{street} {number}".strip() if street and number else ""


def query_objects(gemeinde_qid: str) -> str:
    return (f'[out:json][timeout:120];area["wikidata"="{gemeinde_qid}"]["boundary"="administrative"]->.a;'
            '(nwr(area.a)["heritage"];nwr(area.a)["heritage:ref"];nwr(area.a)["ref:nld"];nwr(area.a)["wikidata"];);'
            'out tags center;')


def parse_objects(d: dict) -> list[OsmObject]:
    out = []
    for e in (d or {}).get("elements", []):
        if e.get("type") not in PROP:
            continue
        c = e.get("center") or ({"lat": e["lat"], "lon": e["lon"]} if "lat" in e else None)
        out.append(OsmObject(e["type"], str(e["id"]), e.get("tags", {}),
                             (c["lat"], c["lon"]) if c else None))
    return out


def parse_links(objects: list[OsmObject]) -> dict[str, str]:
    """{ADABweb-ID: QID} aus Objekten, die beides tragen."""
    out: dict[str, str] = {}
    for o in objects:
        if o.wikidata:
            for v in o.heritage_ids:
                out.setdefault(v, o.wikidata)
    return out


def fetch_objects(client: CachedClient, gemeinde_qid: str) -> list[OsmObject]:
    try:
        d = client.post_json(OVERPASS, data={"data": query_objects(gemeinde_qid)}, timeout=180)
    except Exception as exc:  # Overpass ausgelastet → OSM-Stufe entfällt
        log.warning("Overpass nicht erreichbar (%s) – OSM-Stufe entfällt", exc)
        return []
    objs = parse_objects(d)
    log.info("OSM: %d Objekte (Denkmal oder wikidata), %d mit Denkmal-ID und wikidata",
             len(objs), len(parse_links(objs)))
    return objs
