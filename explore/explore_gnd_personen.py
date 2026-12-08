"""Erkundung des GND-Dumps Personen für `scientists`.

Aufruf:  python -m explore.explore_gnd_personen [--path DUMP] [--limit N]

Gelesen werden lokale Dumps (Bezug siehe README, „GND-Dump Personen“):
  --path       authorities-gnd-person_lds_<datum>.jsonld.gz      (Standard: neuester in data/gnd/)
  Sachbegriffe authorities-gnd-sachbegriff_lds_<datum>.jsonld.gz  (im selben Ordner)

Prüft (ein Durchlauf):
 1. Aufbau: Knoten, Typen (@type), defekte Knoten, Anteil NFD-Texte
 2. Prädikate aller Personensätze und ihre Anteile (keine Feldnamen vorgegeben)
 3. Datumsformen (Ziffern → 9) für Geburt, Tod, Wirkungszeit
 4. Berufe der Pilotkohorte: Sachbegriffe, deren Name auf Mineralogie, Kristallographie, Metallkunde,
    Metallurgie, Werkstoff-/Materialwissenschaft oder Hüttenkunde passt, mit Personenzahl
 5. Welche GND-Berufe tragen die Wikidata-Kohortenpersonen (über den Wikidata-Link der GND)?
    Daraus ergibt sich, wie Metallkundler und Kristallographen in der GND beschrieben sind.
 6. Pilotpersonen (Beruf aus 4, Biografie-Freitext oder Wikidata-Kohorte): Felder, Land × Geburtsdekade
Pilotpersonen werden kompakt in data/scientists/gnd_personen_pilot_<datum>.json abgelegt.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from glamsync import config, export
from glamsync.normalize import gnd_checksum_ok
from glamsync.sources.gnd import GNDO, SAMEAS, _gnd, _ids, _vals, is_record, iter_nodes, load_subjects, sibling_dump

PILOT_RE = re.compile(r"mineralog|kristallog|metallurg|metallkund|metallograph|werkstoffwiss|werkstoffkund|"
                      r"werkstoffforsch|materialwiss|materialforsch|hüttenkund|hüttenmann|hütteningen|eisenhütten",
                      re.I)
# Freitext der Biografie: Fachbezeichnungen (nur Hinweis für die Longlist, nie Beleg allein)
BIO_RE = re.compile(r"kristallograph|kristallograf|metallurg|metallkund|metallograph|metallograf|mineralog|"
                    r"werkstoffwiss|werkstoffkund|werkstoffforsch|materialwiss|materialforsch|hüttenkund|"
                    r"hüttenmann|hütteningen|eisenhütten|röntgenstrukturanalyse", re.I)
DATE_PREDS = ("dateOfBirth", "dateOfDeath", "periodOfActivity", "dateOfBirthAndDeath")
KEEP = ("preferredNameForThePerson", "variantNameForThePerson", "dateOfBirth", "dateOfDeath", "periodOfActivity",
        "placeOfBirth", "placeOfDeath", "placeOfActivity", "professionOrOccupation", "affiliation",
        "academicDegree", "biographicalOrHistoricalInformation", "geographicAreaCode", "gndSubjectCategory",
        "fieldOfStudy", "gender", "titleOfNobility", "acquaintanceshipOrFriendship", "familialRelationship",
        "professionalRelationship")


def h(title: str) -> None:
    print(f"\n=== {title} ===")


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def pct(n: int, total: int) -> str:
    return f"{fmt(n):>11} ({100 * n / total:5.1f} %)" if total else f"{n:>11}"


def short(p: str) -> str:
    return p.rsplit("#", 1)[-1] if "#" in p else p.rsplit("/", 1)[-1]


def form(v: str) -> str:
    return re.sub(r"\d", "9", v)[:24]


def first_year(v: str) -> int | None:
    m = re.search(r"(\d{3,4})", v)
    return int(m.group(1)) if m else None


def values(node: dict, pred: str) -> list[str]:
    """Literale und IDs eines Prädikats (für die kompakte Ablage)."""
    out = []
    for v in node.get(GNDO + pred, []):
        if isinstance(v, dict):
            out.append(str(v.get("@value", v.get("@id", ""))))
    return out


RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"


def seq_members(node: dict) -> list[str]:
    """rdf:Seq eines leeren Knotens → Mitglieder in Reihenfolge (_1, _2, …)."""
    items = []
    for k, vs in node.items():
        if k.startswith(RDF + "_") and k[len(RDF) + 1:].isdigit():
            for v in vs:
                if isinstance(v, dict) and "@id" in v:
                    items.append((int(k[len(RDF) + 1:]), v["@id"]))
    return [u for _, u in sorted(items)]


def linked(node: dict, pred: str, blanks: dict[str, list[str]], stats: Counter) -> list[str]:
    """IDs eines Prädikats; leere Knoten (rdf:Seq) werden aufgelöst. Die Seq steht im Dump vor dem Satz."""
    out = []
    for u in _ids(node, GNDO + pred):
        if u.startswith("_:"):
            members = blanks.pop(u, None)
            if members is None:
                stats[f"seq_nicht_gefunden_{pred}"] += 1
                continue
            out += members
        else:
            out.append(u)
    return out


def latest_dump() -> Path | None:
    hits = sorted((config.DATA_DIR / "gnd").glob("authorities-gnd-person_lds_*.jsonld.gz"))
    return hits[-1] if hits else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", type=Path, default=None)
    ap.add_argument("--limit", type=int, default=0, help="nur die ersten N Personensätze (Test)")
    ap.add_argument("--kohorte", default="material", help="Wikidata-Kohorte aus `scientists baseline`")
    args = ap.parse_args()
    cohort: set[str] = set()
    csvs = export.find(f"*_naturwissenschaft_ausgangslage_{args.kohorte}.csv")
    if csvs:
        with open(csvs[-1], encoding="utf-8") as fh:
            cohort = {r["qid"] for r in csv.DictReader(fh, delimiter=";") if r["kohorte"] == "1"}
    print(f"Wikidata-Kohorte „{args.kohorte}“: {len(cohort)} Personen")
    path = args.path or latest_dump()
    if not path or not path.is_file():
        raise SystemExit("Personen-Dump nicht gefunden (data/gnd/authorities-gnd-person_lds_*.jsonld.gz)")
    t0 = time.time()
    stats: Counter = Counter()
    subj_labels, _ = load_subjects(sibling_dump(path, "sachbegriff"), stats)
    subj_labels = {g: unicodedata.normalize("NFC", l) for g, l in subj_labels.items()}
    pilot_terms = {g: l for g, l in subj_labels.items() if PILOT_RE.search(l)}
    print(f"Sachbegriffe: {fmt(len(subj_labels))}, davon Pilot-Muster: {len(pilot_terms)} ({time.time() - t0:.0f} s)")

    types, preds, nfd = Counter(), Counter(), 0
    date_forms: dict[str, Counter] = defaultdict(Counter)
    prof, cohort_prof = Counter(), Counter()
    cohort_hits = 0
    persons = records = 0
    pilot: list[dict] = []
    blanks: dict[str, list[str]] = {}
    for node in iter_nodes(path, stats):
        nid = node.get("@id", "")
        if nid.startswith("_:"):
            if RDF + "Seq" in (node.get("@type") or []):
                blanks[nid] = seq_members(node)
                stats["seq_knoten"] += 1
            else:
                stats["leere_knoten_sonst"] += 1
            continue
        if not is_record(node):
            stats["andere_knoten"] += 1
            continue
        records += 1
        ts = [short(t) for t in (node.get("@type") or [])]
        types.update(ts)
        if not any("Person" in t for t in ts):
            continue
        persons += 1
        for p in node:
            if not p.startswith("@"):
                preds[short(p)] += 1
        for d in DATE_PREDS:
            for v in _vals(node, GNDO + d):
                date_forms[d][form(v)] += 1
        profs = [_gnd(u) for u in linked(node, "professionOrOccupation", blanks, stats)]
        prof.update(profs)
        name = (_vals(node, GNDO + "preferredNameForThePerson") or [""])[0]
        if name and unicodedata.normalize("NFC", name) != name:
            nfd += 1
        wd = [u.rsplit("/", 1)[-1] for u in _ids(node, SAMEAS) if "wikidata.org" in u]
        in_cohort = bool(cohort & set(wd))
        if in_cohort:
            cohort_hits += 1
            cohort_prof.update(profs or ["(ohne Beruf)"])
        bio = " ".join(_vals(node, GNDO + "biographicalOrHistoricalInformation"))
        reasons = [r for r, ok in (("beruf", any(g in pilot_terms for g in profs)),
                                   ("biografie", bool(BIO_RE.search(unicodedata.normalize("NFC", bio)))),
                                   ("wikidata_kohorte", in_cohort)) if ok]
        if reasons:
            gid = _gnd(node["@id"])
            rec = {"gnd": gid, "types": ts, "checksum_ok": gnd_checksum_ok(gid), "grund": reasons,
                   "professions": profs, "wikidata": wd,
                   "viaf": [u.rsplit("/", 1)[-1] for u in _ids(node, SAMEAS) if "viaf.org" in u]}
            for k in KEEP:
                vs = values(node, k)
                if vs:
                    rec[k] = [unicodedata.normalize("NFC", v) for v in vs]
            pilot.append(rec)
        if args.limit and persons >= args.limit:
            break
        if persons % 1_000_000 == 0:
            print(f"  … {fmt(persons)} Personen ({time.time() - t0:.0f} s)", flush=True)

    h("1. Aufbau")
    print(f"Datensätze {fmt(records)}, Personen {fmt(persons)}, Laufzeit {time.time() - t0:.0f} s")
    stats["seq_unbenutzt"] = len(blanks)
    print(f"Knoten: {dict(stats)}")
    print("Typen:", ", ".join(f"{t} {fmt(n)}" for t, n in types.most_common(10)))
    print(f"Namen in NFD (nicht NFC): {pct(nfd, persons)}")

    h("2. Prädikate der Personensätze")
    for p, n in preds.most_common(60):
        print(f"  {p:45} {pct(n, persons)}")

    h("3. Datumsformen (Top 15 je Feld)")
    for d in DATE_PREDS:
        tot = sum(date_forms[d].values())
        print(f"  {d} ({fmt(tot)} Werte): " + ", ".join(f"{f!r} {fmt(n)}" for f, n in date_forms[d].most_common(15)))

    h("4. Berufe der Pilotkohorte (Sachbegriffe mit Personenzahl)")
    for g, l in sorted(pilot_terms.items(), key=lambda kv: -prof[kv[0]]):
        print(f"  {g:12} {l:45} {fmt(prof[g]):>7}")

    h(f"5. GND-Berufe der Wikidata-Kohorte ({fmt(cohort_hits)} GND-Sätze mit Link auf {len(cohort)} Personen)")
    for g, n in cohort_prof.most_common(40):
        print(f"  {g:12} {subj_labels.get(g, g):45} {n:6}")

    h(f"6. Pilotpersonen ({fmt(len(pilot))})")
    print("Grund:", dict(Counter("+".join(r["grund"]) for r in pilot)))
    diff = [r for r in pilot if "DifferentiatedPerson" in r["types"]]
    print(f"differenziert: {pct(len(diff), len(pilot))}, falsche Prüfziffer: {sum(not r['checksum_ok'] for r in pilot)}")
    for k in ("wikidata", "viaf", *KEEP):
        n = sum(1 for r in diff if r.get(k))
        print(f"  {k:40} {pct(n, len(diff))}")
    area_dec: dict[str, Counter] = defaultdict(Counter)
    for r in diff:
        area = (r.get("geographicAreaCode") or ["ohne"])[0].rsplit("#", 1)[-1].rsplit("/", 1)[-1]
        area = re.sub(r"^(XA-[A-Z]{2,4}).*$", r"\1", area)
        y = first_year((r.get("dateOfBirth") or [""])[0])
        area_dec[area][f"{y // 10 * 10}er" if y else "ohne"] += 1
    decades = [f"{d}er" for d in range(1780, 1960, 10)]
    print("  Land × Geburtsdekade (Top 15 Länder; Spalten 1780er–1950er, dann ohne/sonst):")
    for area, c in sorted(area_dec.items(), key=lambda kv: -sum(kv[1].values()))[:15]:
        rest = sum(v for k, v in c.items() if k not in decades and k != "ohne")
        print(f"  {area:10} {sum(c.values()):6}  " + " ".join(f"{c.get(d, 0):4}" for d in decades)
              + f"  {c.get('ohne', 0):4} {rest:4}")
    out = config.DATA_DIR / "scientists" / f"gnd_personen_pilot_{export.today()}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"dump": path.name, "terms": pilot_terms, "persons": pilot}, ensure_ascii=False),
                   encoding="utf-8")
    print(f"\nPilotpersonen abgelegt: {out.relative_to(config.PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
