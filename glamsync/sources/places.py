"""Europeana-Orte (Entity API, Typ „place“) für den Abgleich von Städten mit Wikidata.

Statt alle ~170.000 Orte zu laden, wird jede Wikidata-Stadt einzeln über
`/entity/resolve?uri=<Wikidata-URI>` aufgelöst. Europeana antwortet mit
  301 + Location           → genau ein Ort,
  300 + Liste von Orten    → mehrere Orte mit demselben sameAs (Dubletten in Europeana),
  404                      → kein Ort.
"""

from __future__ import annotations

import logging
import time

from .. import config
from ..http import CachedClient, SkippedRequest
from ..models import SourceRecord
from ..normalize import normalize_p7704, qid_from_uri
from .europeana import _require_key

log = logging.getLogger(__name__)
E = config.EUROPEANA_ENTITY


def _place_num(uri: str) -> str | None:
    v = normalize_p7704(uri or "")
    return v.rsplit("/", 1)[-1] if v and v.startswith("place/") else None


def resolve_qid(client: CachedClient, qid: str) -> list[str]:
    """Nummern der Europeana-Orte, deren sameAs auf die QID zeigt (leer = keiner)."""
    r = client.resolve(f"{E}/resolve", params={"uri": f"http://www.wikidata.org/entity/{qid}", "wskey": _require_key()})
    if r["status"] == 404:
        return []
    uris = r["body"] if isinstance(r["body"], list) else []
    if not uris and r["location"]:
        uris = [r["location"]]
    nums = [n for n in (_place_num(u) for u in uris) if n]
    if len(nums) != len(uris):
        log.debug("%s: Nicht-Orte in der Auflösung ignoriert: %s", qid, uris)
    return sorted(set(nums), key=int)


def fetch_place(client: CachedClient, num: str) -> dict | None:
    return client.get_json(f"{E}/place/{num}.json", params={"wskey": _require_key()}, allow_404=True)


def place_record(num: str, place: dict | None) -> SourceRecord:
    place = place or {}
    pl = place.get("prefLabel") or {}
    same = place.get("sameAs") or []
    return SourceRecord(
        source="europeana",
        source_id=num,
        label=pl.get("de") or pl.get("en") or next(iter(pl.values()), ""),
        url=f"https://www.europeana.eu/de/collections/place/{num}",
        qids=sorted({q for q in (qid_from_uri(s) for s in same if "wikidata.org" in s) if q}),
        # aktuelle Europeana-Form place/<n> (place/base/<n> wird nur umgeleitet), s. normalize.WITH_BASE
        ids={"P7704": [normalize_p7704(f"place/{num}")]},
    )


def search_count(client: CachedClient, num: str) -> int:
    """Anzahl der Objekte, die die Europeana-Suche unter dem Ort tatsächlich findet.

    isAggregatedBy.recordCount der Entity API weicht davon ab (meist zu niedrig).
    """
    d = client.get_json(config.EUROPEANA_SEARCH,
                        params={"query": f'edm_place:"http://data.europeana.eu/place/{num}"', "rows": 0,
                                "wskey": _require_key()})
    return int(d["totalResults"])


PLACE_URI = "http://data.europeana.eu/place/"
FACET_LIMIT = 300_000
PARTITIONS = ("COUNTRY", "TYPE", "RIGHTS")  # jedes Objekt hat je genau einen Wert → Teilzahlen addierbar


def _facet(client: CachedClient, field: str, filters: list[str], limit: int, retries: int = 4) -> list[dict]:
    params = {"query": "edm_place:*data.europeana.eu*", "rows": 0, "profile": "facets", "facet": field,
              f"f.{field}.facet.limit": limit, "wskey": _require_key()}
    if filters:
        params["qf"] = filters
    for attempt in range(retries + 1):
        try:
            d = client.get_json(config.EUROPEANA_SEARCH, params=params, timeout=300)
            break
        except SkippedRequest as exc:
            if attempt == retries:
                raise
            log.warning("%s – neuer Versuch in 60 s", exc)
            time.sleep(60)
    return d["facets"][0]["fields"] if d.get("facets") else []


def places_with_objects(client: CachedClient, filters: list[str] | None = None,
                        partitions: tuple[str, ...] = PARTITIONS) -> dict[str, int]:
    """Alle Europeana-Orte mit mindestens einem Objekt → {Nummer: Objektzahl} (Facette edm_place).

    Die Facette liefert höchstens FACET_LIMIT Werte (die seltensten fallen weg), Blättern endet in
    HTTP 504. Deshalb wird nach Lieferland aufgeteilt, ein volles Teilstück weiter nach Typ und Rechten.
    """
    filters = filters or []
    if filters:
        fields = _facet(client, "edm_place", filters, FACET_LIMIT)
        if len(fields) < FACET_LIMIT or not partitions:
            if len(fields) >= FACET_LIMIT:
                log.warning("Ortsfacette voll (%s) – Orte mit wenigen Objekten können fehlen", filters)
            return {f["label"][len(PLACE_URI):]: int(f["count"]) for f in fields
                    if f["label"].startswith(PLACE_URI) and f["label"][len(PLACE_URI):].isdigit()}
    out: dict[str, int] = {}
    for v in _facet(client, partitions[0], filters, 1000):
        quoted = v["label"].replace("\\", "\\\\").replace('"', '\\"')
        part = places_with_objects(client, [*filters, f'{partitions[0]}:"{quoted}"'], partitions[1:])
        for num, count in part.items():
            out[num] = out.get(num, 0) + count
        if not filters:
            log.info("Ortsfacette %s: %d Orte bisher", v["label"], len(out))
    return out


def _compact(page: dict) -> dict:
    keep = ("id", "prefLabel", "sameAs")
    items = [{k: v for k, v in o.items() if k in keep} for o in page.get("items") or []]
    for o in items:
        o["prefLabel"] = {k: v for k, v in (o.get("prefLabel") or {}).items() if k in ("de", "en")} or o.get("prefLabel")
    return {"items": items, "next": bool(page.get("next"))}


def fetch_all(client: CachedClient) -> dict[str, dict]:
    """Alle Europeana-Orte (nur id, prefLabel, sameAs) → {Nummer: Datensatz}."""
    key = _require_key()
    out: dict[str, dict] = {}
    page = 1
    while True:
        d = client.get_json(f"{E}/search", params={"query": "*", "type": "place", "page": page, "pageSize": 100,
                                                   "sort": "id asc", "wskey": key},
                            transform=_compact, cache_tag=":compact")
        for o in d["items"]:
            out[o["id"].rsplit("/", 1)[-1]] = o
        if page % 100 == 0:
            log.info("Europeana-Orte: Seite %d, %d geladen", page, len(out))
        if not d["items"] or not d["next"]:
            break
        page += 1
    log.info("Europeana: %d Orte geladen", len(out))
    return out


def record_count(place: dict | None) -> int:
    """Anzahl der Europeana-Objekte, die mit dem Ort verknüpft sind (isAggregatedBy.recordCount)."""
    return int(((place or {}).get("isAggregatedBy") or {}).get("recordCount") or 0)
