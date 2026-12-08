"""Erkundung der Europeana-Agents (Personen) für `scientists`.

Aufruf:  python -m explore.explore_europeana_agents [--sample 200] [--kohorte material] [--control Q…,Q…]

Prüft:
 1. Felder der Agents (volle Entity, Stichprobe): Lebensdaten, Orte, Beruf, Biografie, Objektzahl
 2. Objektzahl je Agent: welches Suchfeld stimmt? Positivkontrollen = Agents mit vielen Objekten laut
    Entity API und angegebene QIDs; verglichen werden isAggregatedBy.recordCount und Suchvarianten
 3. Schnitt mit der Kohorte (aus `scientists baseline`): Agents, P7704 in Wikidata, Vorschläge vom 19.11.

Liest den Agent-Cache von `persons` (kompakt: Id, Label, QIDs, GND); volle Agents nur für die Stichprobe.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from collections import Counter
from pathlib import Path

from glamsync import config, export
from glamsync.http import CachedClient
from glamsync.sources import agents as agent_src
from glamsync.sources.europeana import _require_key

AGENT = "http://data.europeana.eu/agent/"
FIELDS = ("prefLabel", "altLabel", "dateOfBirth", "dateOfDeath", "begin", "end", "placeOfBirth", "placeOfDeath",
          "professionOrOccupation", "biographicalInformation", "gender", "sameAs", "isAggregatedBy", "note",
          "hasMet", "isRelatedTo", "dateOfEstablishment", "identifier", "isPartOf")


def h(title: str) -> None:
    print(f"\n=== {title} ===")


def record_count(a: dict | None) -> int:
    return int(((a or {}).get("isAggregatedBy") or {}).get("recordCount") or 0)


def search_variants(client: CachedClient, num: str) -> dict[str, int]:
    uri = AGENT + num
    variants = {
        "edm_agent": f'edm_agent:"{uri}"',
        "proxy_dc_creator": f'proxy_dc_creator:"{uri}"',
        "proxy_dc_contributor": f'proxy_dc_contributor:"{uri}"',
        "proxy_dc_subject": f'proxy_dc_subject:"{uri}"',
        "who": f'who:"{uri}"',
        "frei": f'"{uri}"',
    }
    out = {}
    for k, q in variants.items():
        try:
            d = client.get_json(config.EUROPEANA_SEARCH, params={"query": q, "rows": 0, "wskey": _require_key()})
            out[k] = int(d.get("totalResults", -1))
        except Exception as exc:  # Erkundung: Fehler nur melden
            out[k] = -1
            print(f"  {num} {k}: Fehler {type(exc).__name__}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=200)
    ap.add_argument("--kohorte", default="material")
    ap.add_argument("--control", default="", help="QIDs als zusätzliche Positivkontrollen")
    args = ap.parse_args()
    client = CachedClient()
    compact = agent_src.fetch_all(client)
    by_qid: dict[str, list[str]] = {}
    for a in compact:
        for q in a["qids"]:
            by_qid.setdefault(q, []).append(a["id"])
    h("Agent-Cache")
    print(f"{len(compact)} Agents, {len(by_qid)} QIDs, mit GND: {sum(1 for a in compact if a['gnd'])}")

    rnd = random.Random(20261207)
    sample = rnd.sample(compact, min(args.sample, len(compact)))
    full = {a["id"]: agent_src.fetch_agent(client, a["id"]) for a in sample}
    h(f"1. Felder (Stichprobe {len(full)} volle Agents)")
    present = Counter()
    occ_kinds, bio_langs, dob_forms = Counter(), Counter(), Counter()
    for a in full.values():
        if not a:
            present["(404)"] += 1
            continue
        for f in FIELDS:
            if a.get(f):
                present[f] += 1
        for v in a.get("professionOrOccupation") or []:
            occ_kinds["URI" if str(v).startswith("http") else "Text"] += 1
        for lang in (a.get("biographicalInformation") or {}):
            bio_langs[lang] += 1
        for v in a.get("dateOfBirth") or []:
            dob_forms[re.sub(r"\d", "9", str(v))[:20]] += 1
    n = len(full)
    for f in FIELDS:
        print(f"  {f:26} {present[f]:5} ({100 * present[f] / n:5.1f} %)")
    print(f"  Beruf als: {dict(occ_kinds)}")
    print(f"  Biografie Sprachen (Top 8): {dict(bio_langs.most_common(8))}")
    print(f"  Form dateOfBirth (Top 8): {dict(dob_forms.most_common(8))}")
    ex = next((a for a in full.values() if a and a.get("professionOrOccupation") and a.get("dateOfBirth")), None)
    if ex:
        keep = {k: ex[k] for k in ("id", "dateOfBirth", "dateOfDeath", "professionOrOccupation", "isAggregatedBy")
                if k in ex}
        print("  Beispiel:", json.dumps(keep, ensure_ascii=False)[:600])
    rc = sorted((record_count(a), k) for k, a in full.items() if a)
    print(f"  recordCount: 0 bei {sum(1 for c, _ in rc if c == 0)}, Median {rc[len(rc) // 2][0] if rc else 0}")

    h("2. Objektzahl: Suchfeld an Positivkontrollen")
    controls = [k for c, k in rc[-5:]] + [k for c, k in rc[:3]]
    for q in [x.strip() for x in args.control.split(",") if x.strip()]:
        controls += by_qid.get(q, [])
    for num in dict.fromkeys(controls):
        a = full.get(num) or agent_src.fetch_agent(client, num)
        label = ((a or {}).get("prefLabel") or {}).get("en") or ((a or {}).get("prefLabel") or {}).get("de") or ""
        v = search_variants(client, num)
        print(f"  agent/{num} {label[:40]:40} recordCount {record_count(a):7}  " +
              "  ".join(f"{k} {c}" for k, c in v.items()))

    h(f"3. Schnitt mit der Kohorte „{args.kohorte}“")
    raw = sorted((config.DATA_DIR / "scientists").glob(f"ausgangslage_{args.kohorte}_*.json"))
    csvs = export.find(f"*_naturwissenschaft_ausgangslage_{args.kohorte}.csv")
    if not raw or not csvs:
        print("  (keine Ausgangslage – zuerst `python -m glamsync scientists baseline`)")
        return
    with open(csvs[-1], encoding="utf-8") as fh:
        rows = {r["qid"]: r for r in csv.DictReader(fh, delimiter=";")}
    cohort = [q for q, r in rows.items() if r["kohorte"] == "1"]
    with_agent = [q for q in cohort if q in by_qid]
    with_p7704 = [q for q in with_agent if rows[q]["P7704"] == "1"]
    proposed = set()
    for f in export.find("*_P7704_personen_neu_part*.txt"):
        proposed |= set(re.findall(r"^(Q\d+)\|P7704", Path(f).read_text(encoding="utf-8"), re.M))
    print(f"  Kohorte {len(cohort)}, mit Europeana-Agent {len(with_agent)}, davon mit P7704 {len(with_p7704)}")
    missing = [q for q in with_agent if q not in with_p7704]
    print(f"  Agent ohne P7704: {len(missing)}, davon in den Vorschlägen vom 19.11.: "
          f"{sum(1 for q in missing if q in proposed)}")
    counts = []
    for q in with_agent[:60]:
        for num in by_qid[q]:
            counts.append(record_count(agent_src.fetch_agent(client, num)))
    if counts:
        counts.sort()
        print(f"  recordCount (bis 60 Personen): 0 bei {sum(1 for c in counts if c == 0)} von {len(counts)}, "
              f"Median {counts[len(counts) // 2]}, Max {counts[-1]}")


if __name__ == "__main__":
    main()
