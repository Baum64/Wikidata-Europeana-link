"""Erkundung: Körperschaftstyp für Forschungseinrichtungen über die GND-Sachbegriff-Hierarchie.

Der Typfilter von glamsync kennt nur Museum, Bibliothek und Archiv (Wurzeln per exaktem Namen im
Sachbegriff-Dump). Für Schritt 5 der Naturwissenschaftler (Institutionen) werden weitere Wurzeln
gebraucht. Dieses Skript leitet sie aus den Daten her statt aus dem Gedächtnis:

1. GND-Sätze der Institutionen mit belegter Verbindung zu Personen (P227 der Items, GND aus GEPRIS)
   → ihre Oberbegriffe (`broaderTermInstantial`);
2. diese Sachbegriffe in der Hierarchie (`broaderTermGeneral`/`broaderTermGeneric`) nach oben;
3. Kandidaten-Wurzeln: Sachbegriffe, unter denen viele dieser Oberbegriffe liegen; dazu je Kandidat
   die Zahl der Körperschaften im ganzen Dump (DE/AT/CH und alle Länder).

    python -m explore.explore_gnd_forschung --gnd-liste <datei mit GND-IDs>   # ~5 min

Schreibt nur nach stdout und data/scientists/gnd_forschung_erkundung_<datum>.json (lokal).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from glamsync import config, export
from glamsync.sources import gnd as G

# Kandidaten für Wurzeln, per exaktem Namen gesucht und am Ergebnis geprüft (nicht vorgegeben)
CANDIDATES = ["Hochschule", "Universität", "Technische Hochschule", "Forschungseinrichtung", "Forschungsinstitut",
              "Institut", "Akademie", "Wissenschaftliche Akademie", "Sternwarte", "Wissenschaftliche Gesellschaft",
              "Gesellschaft", "Verein", "Behörde", "Unternehmen", "Museum", "Bibliothek", "Archiv",
              "Hochschulinstitut", "Universitätsinstitut", "Wissenschaftliche Einrichtung", "Bildungseinrichtung",
              "Einrichtung", "Organisation", "Labor", "Versuchsanstalt", "Prüfanstalt"]


def ancestors(g: str, parents: dict[str, set[str]]) -> set[str]:
    seen: set[str] = set()
    stack = [g]
    while stack:
        x = stack.pop()
        for p in parents.get(x, ()):
            if p not in seen:
                seen.add(p)
                stack.append(p)
    return seen


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gnd-liste", required=True, help="Textdatei, eine GND-ID je Zeile")
    args = ap.parse_args(argv)
    wanted = {x.strip() for x in Path(args.gnd_liste).read_text(encoding="utf-8").split() if x.strip()}
    dump = config.gnd_dump_path()
    if not dump or not dump.is_file():
        dump = sorted((config.DATA_DIR / "gnd").glob("authorities-gnd-koerperschaft_lds*.jsonld.gz"))[-1]
    stats: Counter = Counter()
    labels, parents = G.load_subjects(G.sibling_dump(dump, "sachbegriff"), stats)
    by_name = defaultdict(list)
    for g, l in labels.items():
        by_name[l].append(g)

    # Körperschaften: Oberbegriffe der gesuchten Sätze; Zählung je Oberbegriff im ganzen Dump
    found: dict[str, dict] = {}
    broader_count: Counter = Counter()
    broader_count_dach: Counter = Counter()
    for node in G.iter_nodes(dump, stats):
        if not G.is_record(node):
            continue
        kinds = [G._short(t) for t in node.get("@type", []) if isinstance(t, str)]
        if not G.is_corporate(kinds):
            continue
        gid = G._gnd(node["@id"])
        broader = [G._gnd(b) for b in G._ids(node, G.GNDO + "broaderTermInstantial")]
        areas = [G._short(a) for a in G._ids(node, G.GNDO + "geographicAreaCode")]
        dach = bool(G.country_of(areas))
        for b in set(broader):
            broader_count[b] += 1
            broader_count_dach[b] += dach
        if gid in wanted:
            found[gid] = {"name": (G._vals(node, G.GNDO + "preferredNameForTheCorporateBody") or [""])[0],
                          "kinds": kinds, "broader": broader, "areas": areas}

    print(f"Gesucht {len(wanted)}, gefunden {len(found)} Körperschaften (Typfilter Körperschaft)")
    anc_hits: Counter = Counter()
    for g, d in sorted(found.items()):
        names = [labels.get(b, b) for b in d["broader"]]
        anc = set().union(*(ancestors(b, parents) | {b} for b in d["broader"])) if d["broader"] else set()
        for a in anc:
            anc_hits[a] += 1
        chain = " | ".join(" > ".join([labels.get(b, b)] + [labels.get(a, a) for a in sorted(ancestors(b, parents),
                                                                                         key=lambda x: labels.get(x, x))][:6])
                           for b in d["broader"])
        print(f"  {g:12} {d['name'][:60]:60} Oberbegriff: {', '.join(names) or '–'}")
        if chain:
            print(f"  {'':12} Hierarchie: {chain[:220]}")
    print("\nHäufigste Vorfahren der Oberbegriffe (Anzahl gesuchter Sätze):")
    for a, n in anc_hits.most_common(25):
        print(f"  {n:3}  {a:12} {labels.get(a, a)}")

    # Kandidaten-Wurzeln: Unterbegriffe und Körperschaften darunter
    children: dict[str, set[str]] = defaultdict(set)
    for c, ps in parents.items():
        for p in ps:
            children[p].add(c)

    def below(root: str) -> set[str]:
        out, stack = {root}, [root]
        while stack:
            for c in children.get(stack.pop(), ()):
                if c not in out:
                    out.add(c)
                    stack.append(c)
        return out

    print("\nKandidaten-Wurzeln (exakter Name im Sachbegriff-Dump):")
    result = {"gefunden": found, "wurzeln": {}}
    for name in CANDIDATES:
        hits = by_name.get(name, [])
        if len(hits) != 1:
            print(f"  {name}: {len(hits)} Treffer {hits[:3]}")
            continue
        root = hits[0]
        sub = below(root)
        n_all = sum(broader_count[s] for s in sub)
        n_dach = sum(broader_count_dach[s] for s in sub)
        n_ours = sum(1 for d in found.values() if set(d["broader"]) & sub)
        result["wurzeln"][name] = {"gnd": root, "unterbegriffe": len(sub), "koerperschaften": n_all,
                                   "koerperschaften_dach": n_dach, "gesuchte": n_ours,
                                   "beispiele": sorted(labels.get(s, s) for s in sub)[:40]}
        print(f"  {name:32} {root:12} {len(sub):5} Begriffe, {n_all:7} Körperschaften ({n_dach} DE/AT/CH), "
              f"{n_ours} der gesuchten")
    out = config.DATA_DIR / "scientists" / f"gnd_forschung_erkundung_{export.today()}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n→ {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
