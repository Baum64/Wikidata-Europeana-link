"""Staatenliste „Europa“: heutige Staaten wie bei `cities` und historische Vorgängerstaaten (SPARQL).

Historisch heißt: P31/P279* historischer Staat (Q3024240), aufgelöst (P576) ab 1800, und entweder
Kontinent Europa (P30 Q46) oder Hauptstadt in einem heutigen Staat der Liste. Der Hauptstadt-Staat
bestimmt den Grenzfall (Türkei, Kaukasus, Russland/Kasachstan). Ausgabe config/europa_staaten.yaml.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import yaml

from ..sources.wikidata import Wikidata

HIST_QUERY = """SELECT DISTINCT ?st ?l ?start ?end ?via ?capc WHERE {{
  ?st wdt:P31 ?cls . ?cls wdt:P279* wd:Q3024240 .
  ?st wdt:P576 ?end . FILTER(YEAR(?end) >= {since})
  OPTIONAL {{ ?st wdt:P571 ?start }}
  {{ ?st wdt:P30 wd:Q46 . BIND("P30" AS ?via) }}
  UNION {{ VALUES ?capc {{ {current} }} ?st wdt:P36 ?cap . ?cap wdt:P17 ?capc . BIND("P36" AS ?via) }}
  OPTIONAL {{ ?st rdfs:label ?l FILTER(LANG(?l) = "de") }}
}}"""


def _q(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def _year(v: str) -> int | None:
    v = (v or "").lstrip("+")
    try:
        return int(v[:v.index("-", 1)]) if "-" in v[1:] else int(v[:4])
    except ValueError:
        return None


def build(wd: Wikidata, extra: dict[str, str], borderline: dict[str, str], since: int = 1800) -> dict:
    current = dict(wd.european_countries())
    current.update(extra)
    rows = wd.query(HIST_QUERY.format(since=since, current=" ".join("wd:" + q for q in current)))
    hist: dict[str, dict] = {}
    for r in rows:
        q = _q(r["st"])
        h = hist.setdefault(q, {"name": r.get("l", ""), "von": _year(r.get("start", "")), "bis": _year(r["end"]),
                                "ueber": set(), "hauptstadt_staat": set()})
        h["ueber"].add(r["via"])
        if r.get("capc"):
            h["hauptstadt_staat"].add(_q(r["capc"]))
        if r.get("start"):
            y = _year(r["start"])
            h["von"] = min(x for x in (h["von"], y) if x is not None) if y is not None else h["von"]
    for h in hist.values():
        tags = sorted({borderline[c] for c in h["hauptstadt_staat"] if c in borderline})
        h["grenzfall"] = ",".join(tags)
        h["ueber"] = sorted(h["ueber"])
        h["hauptstadt_staat"] = sorted(h["hauptstadt_staat"])
    return {
        "stand": dt.date.today().isoformat(),
        "abfrage_historisch": HIST_QUERY.format(since=since, current="<heutige Staaten der Liste>"),
        "heutig": {q: {"name": n, "grenzfall": borderline.get(q, "")} for q, n in current.items()},
        "historisch": dict(sorted(hist.items(), key=lambda kv: (kv[1]["bis"] or 0, kv[1]["name"]))),
    }


def write(data: dict, path: Path) -> None:
    head = ("# Vom Tool erzeugt (python -m glamsync scientists props) – nicht von Hand ändern.\n"
            "# Ausnahmen gehören in config/naturwissenschaft.yaml (europa).\n")
    path.write_text(head + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")


def load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}


def state_set(data: dict, active_from: int | None = None) -> dict[str, str]:
    """Staat → Grenzfall ('' = normal). Historische nur, wenn sie bis mindestens `active_from` bestanden."""
    out = {q: v.get("grenzfall", "") for q, v in (data.get("heutig") or {}).items()}
    for q, v in (data.get("historisch") or {}).items():
        if active_from is None or (v.get("bis") or 0) >= active_from:
            out[q] = v.get("grenzfall", "")
    return out
