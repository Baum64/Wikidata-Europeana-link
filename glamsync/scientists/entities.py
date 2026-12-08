"""Vollständiger Bestand von Items über die Wikidata-API, kompakt und mit Referenzen.

`wbgetentities` liefert je Aussage Rang, Qualifikatoren und Referenzen. Gecacht wird nur eine kompakte
Form (Cache verfällt wie alle Wikidata-Antworten nach GLAMSYNC_WIKIDATA_CACHE_HOURS):

    {qid: {"labels": {lang: text}, "descriptions": {…}, "aliases": {lang: [text]}, "sitelinks": [site],
           "claims": {P: [{"v": wert, "rank": …, "q": {P: [wert]}, "refs": [{P: [wert]}]}]}}}

Werte: Item → QID, Zeit → {"time", "precision", "calendar"}, Text → Zeichenkette, Mehrsprachig → "sprache:text".
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable

from .. import config
from ..http import CachedClient, SkippedRequest

log = logging.getLogger(__name__)

# Referenzen, die nur den Import aus einem Wiki belegen, zählen nicht als Beleg
WIKI_IMPORT_PROPS = frozenset({"P143", "P4656", "P3452"})   # imported from Wikimedia project, Wikimedia import URL, inferred from


def snak_value(snak: dict):
    if snak.get("snaktype") != "value":
        return snak.get("snaktype")             # novalue / somevalue
    dv = snak.get("datavalue", {})
    v = dv.get("value")
    t = dv.get("type")
    if t == "wikibase-entityid":
        return v.get("id")
    if t == "time":
        return {"time": v["time"], "precision": v["precision"], "calendar": v["calendarmodel"].rsplit("/", 1)[-1]}
    if t == "monolingualtext":
        return f"{v['language']}:{v['text']}"
    if t == "quantity":
        return v.get("amount")
    if t == "globecoordinate":
        return f"{v.get('latitude')},{v.get('longitude')}"
    return v


def _slim(d: dict) -> dict:
    if "error" in d:
        raise ValueError(f"Wikidata-API: {d['error'].get('code')}")
    out = {}
    for q, e in d.get("entities", {}).items():
        if "missing" in e:
            out[q] = {"missing": True}
            continue
        claims = {}
        for p, sts in e.get("claims", {}).items():
            claims[p] = [{
                "v": snak_value(s["mainsnak"]), "rank": s.get("rank"),
                "q": {qp: [snak_value(x) for x in xs] for qp, xs in (s.get("qualifiers") or {}).items()},
                "refs": [{rp: [snak_value(x) for x in xs] for rp, xs in r.get("snaks", {}).items()}
                         for r in s.get("references", [])],
            } for s in sts]
        out[q] = {"id": e.get("id", q),
                  "labels": {k: x["value"] for k, x in e.get("labels", {}).items()},
                  "descriptions": {k: x["value"] for k, x in e.get("descriptions", {}).items()},
                  "aliases": {k: [x["value"] for x in xs] for k, xs in e.get("aliases", {}).items()},
                  "sitelinks": sorted(e.get("sitelinks", {})),
                  "claims": claims}
    return out


def fetch(client: CachedClient, qids: Iterable[str], batch: int = 50) -> dict[str, dict]:
    qids = sorted(set(qids), key=lambda q: int(q[1:]))
    out: dict[str, dict] = {}
    for i in range(0, len(qids), batch):
        chunk = qids[i:i + batch]
        params = {"action": "wbgetentities", "ids": "|".join(chunk), "format": "json",
                  "props": "labels|descriptions|aliases|sitelinks|claims"}
        for attempt in range(3):
            try:
                out.update(client.get_json(config.WIKIDATA_API, params=params, transform=_slim, cache_tag="full1"))
                break
            except SkippedRequest as exc:
                if attempt == 2:
                    raise
                time.sleep(min(max(exc.delay, 30.0), 300))
        if (i // batch + 1) % 20 == 0:
            log.info("Items über die API: %d/%d", min(i + batch, len(qids)), len(qids))
    return out


# --- Auswertung (ohne Netz) -----------------------------------------------------------------------
def statements(entity: dict, prop: str, deprecated: bool = False) -> list[dict]:
    sts = (entity.get("claims") or {}).get(prop, [])
    return sts if deprecated else [s for s in sts if s.get("rank") != "deprecated"]


def values(entity: dict, prop: str) -> list:
    return [s["v"] for s in statements(entity, prop) if s["v"] not in ("novalue", "somevalue")]


def has_real_reference(st: dict) -> bool:
    """Referenz, die mehr belegt als den Import aus einem Wiki (P143 u. Ä.)."""
    return any(set(r) - WIKI_IMPORT_PROPS - {"P813"} for r in st.get("refs", []))


def reference_share(entity: dict, skip: Iterable[str] = ()) -> tuple[int, int]:
    """(Aussagen mit echter Referenz, Aussagen gesamt) über alle Nicht-Kennungs-Properties.

    Kennungen (external-id) brauchen laut Wikidata keine Referenz; sie werden über `skip` ausgeschlossen."""
    skip = set(skip)
    total = good = 0
    for p, sts in (entity.get("claims") or {}).items():
        if p in skip:
            continue
        for s in sts:
            if s.get("rank") == "deprecated":
                continue
            total += 1
            good += has_real_reference(s)
    return good, total
