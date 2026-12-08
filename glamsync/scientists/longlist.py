"""Longlist und Shortlist einer Kohorte (`scientists longlist`).

Quellen (alle schon freigegeben bzw. CC0, gecacht):
  - Ausgangslage (`scientists baseline`, data/scientists/ausgangslage_<kohorte>_<datum>.json)
  - Wikidata-Items vollständig mit Referenzen (wbgetentities), P138/P61 rückwärts (SPARQL)
  - query-scholarly: gibt es Artikel mit P50 = Person?
  - GND-Personen-Dump (Auszug data/scientists/gnd_personen_pilot_<datum>.json, CC0)
  - Europeana-Agents (Cache von `persons`), Objektzahl über das Suchfeld edm_agent (Lehre 7)

Scouting (Entscheidung 07.12.2026): Basis ist die Wikidata-Kohorte; dazu GND-Personen mit Pilotberuf.
GND-Biografietext und -Affiliation nur als Hinweis, Europeana nur als Beleg-/Materialquelle.
Personen ohne Item kommen nur in „Fehlende Items“ (Kandidaten, keine Namenssuche: Lehre 2).
"""

from __future__ import annotations

import json
import logging
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .. import config
from ..http import CachedClient
from ..sources.wikidata import Wikidata, _chunks
from . import baseline, dates, entities, europe, evidence, profile
from .props import fetch_entities

log = logging.getLogger(__name__)

DATA = config.DATA_DIR / "scientists"
REVERSE = """SELECT ?p ?x ?t ?via WHERE {{ VALUES ?p {{ {values} }}
  {{ ?x wdt:P138 ?p . BIND("P138" AS ?via) }} UNION {{ ?x wdt:P61 ?p . BIND("P61" AS ?via) }}
  OPTIONAL {{ ?x wdt:P31 ?t }} }}"""
SCHOLARLY = "SELECT ?p WHERE {{ VALUES ?p {{ {values} }} FILTER EXISTS {{ ?a wdt:P50 ?p }} }}"
AGENT_URI = "http://data.europeana.eu/agent/"


def latest(pattern: str) -> Path | None:
    files = sorted(DATA.glob(pattern))
    return files[-1] if files else None


@dataclass
class Row:
    qid: str
    label: str = ""
    description: str = ""
    birth: str = ""
    death: str = ""
    status: str = ""
    europa: str = ""
    grenzfall: str = ""
    countries: list[str] = field(default_factory=list)
    via: str = ""
    gnd: str = ""
    strength: int = 0
    per_class: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)
    gap: float = 0.0
    gap_fillable: float = 0.0
    missing: list[str] = field(default_factory=list)
    fillable: list[str] = field(default_factory=list)
    readable: list[str] = field(default_factory=list)      # belegbar nach Lesen einer gezählten Quelle
    sitelinks: int = 0
    agents: list[str] = field(default_factory=list)
    objects: int | None = None
    conflicts: list[dict] = field(default_factory=list)
    gnd_hints: dict = field(default_factory=dict)
    gender: str = ""
    decade: int | None = None

    @property
    def classes(self) -> int:
        return len(self.per_class)


def _label(e: dict) -> str:
    lab = e.get("labels") or {}
    for k in ("de", "mul", "en"):
        if lab.get(k):
            return lab[k]
    return next(iter(lab.values()), "")


def _year_text(vals: list) -> str:
    ys = sorted({p[0] for p in (dates.wd_parts(v) for v in vals) if p})
    return "/".join(str(y) for y in ys)


# --- GND -------------------------------------------------------------------------------------------
def load_gnd(path: Path) -> tuple[dict[str, dict], dict[str, list[str]]]:
    d = json.loads(path.read_text(encoding="utf-8"))
    by_id = {r["gnd"]: r for r in d["persons"]}
    by_qid: dict[str, list[str]] = defaultdict(list)
    for r in d["persons"]:
        for q in r.get("wikidata") or []:
            by_qid[q].append(r["gnd"])
    return by_id, dict(by_qid)


def gnd_for(qid: str, entity: dict, by_id: dict, by_qid: dict) -> tuple[dict | None, str]:
    """GND-Satz einer Person: über P227 des Items, sonst über sameAs der GND. → (Satz, Hinweis)."""
    ids = [v for v in entities.values(entity, "P227") if v in by_id]
    back = by_qid.get(qid, [])
    cand = list(dict.fromkeys(ids + back))
    cand = [g for g in cand if "DifferentiatedPerson" in by_id[g].get("types", [])] or cand
    if not cand:
        return None, ""
    note = "mehrere GND-Sätze: " + ", ".join(cand) if len(cand) > 1 else ""
    return by_id[cand[0]], note


def gnd_occupations(rec: dict, mapping: dict) -> set[str]:
    return {mapping[g]["p106"] for g in rec.get("professions") or [] if g in mapping}


# --- Laden -----------------------------------------------------------------------------------------
@dataclass
class Inputs:
    cohort: list[str]
    people: dict
    classes: dict
    ents: dict
    gnd_by_id: dict
    gnd_by_qid: dict
    named: dict
    discoverer: set
    scholarly: set
    agents: dict
    objects: dict
    langs: dict
    external_ids: set
    subject_of: dict
    formatter: dict
    missing_items: list
    stats: dict


def gather(client: CachedClient, prof: dict, key: str, engineering: bool = False,
           europeana: bool = True) -> Inputs:
    co = profile.cohort(prof, key)
    states = europe.load(profile.STATES_PATH)
    eu = europe.state_set(states, co.active_from)
    cutoff = profile.living_cutoff_year(prof)
    raw = latest(f"ausgangslage_{key}_*.json")
    gpath = latest("gnd_personen_pilot_*.json")
    if raw is None or gpath is None:
        raise SystemExit("Zuerst `scientists baseline` und `explore.explore_gnd_personen` ausführen.")
    people = baseline.load_raw(raw)
    classes = {q: baseline.classify(p, co.born_from, co.born_to, cutoff, eu) for q, p in people.items()}
    cohort = [q for q in people if baseline.in_cohort(classes[q])]
    stats: dict = {"ausgangslage": raw.name, "gnd_auszug": gpath.name, "kohorte_wikidata": len(cohort)}
    wd = Wikidata(client, patient=True)

    # GND: Personen mit Pilotberuf
    by_id, by_qid = load_gnd(gpath)
    occ = co.gnd_occupations
    pilot = [r for r in by_id.values() if set(r.get("professions") or []) & set(occ)
             and "DifferentiatedPerson" in r.get("types", [])]
    linked = {q for r in pilot for q in r.get("wikidata") or []}
    unlinked = [r for r in pilot if not r.get("wikidata")]
    found = wd.lookup("P227", [r["gnd"] for r in unlinked]) if unlinked else {}
    for g, qs in found.items():
        for q in qs:
            by_qid.setdefault(q, []).append(g)
    extra = (linked | {q for qs in found.values() for q in qs}) - set(cohort)
    new = {q: baseline.Person(q, via={"gnd"}) for q in extra if q not in people}
    if new:
        baseline.fetch_features(wd, new)
        people.update(new)
    added = []
    for q in sorted(extra):
        people[q].via.add("gnd")
        classes[q] = baseline.classify(people[q], co.born_from, co.born_to, cutoff, eu)
        if baseline.in_cohort(classes[q]):
            added.append(q)
    cohort += added
    stats.update(gnd_pilot=len(pilot), gnd_pilot_mit_wikidata=len(linked), gnd_pilot_ohne_link=len(unlinked),
                 gnd_ohne_link_ueber_p227=len(found), gnd_ausserhalb_kohorte=len(extra),
                 gnd_zusaetzlich_in_kohorte=len(added))
    missing_items = [r for r in unlinked if r["gnd"] not in found]

    # Items vollständig
    ents = entities.fetch(client, cohort)
    cohort = [q for q in cohort if not ents.get(q, {}).get("missing")]
    props_used = sorted({p for q in cohort for p in ents[q].get("claims", {})}, key=lambda p: int(p[1:]))
    pmeta = fetch_entities(client, props_used, "datatype")
    external_ids = {p for p, e in pmeta.items() if e.get("datatype") == "external-id"}
    src = profile.evidence_sources(prof)
    id_props = sorted(set().union(*(src[c]["kennungen"] for c in ("fachlexikon", "akademie",
                                                                    "professorenkatalog", "nachlass"))))
    subject_of, formatter = {}, {}
    hint_props = sorted(src["nur_hinweis"])
    for p, e in fetch_entities(client, id_props + hint_props, "claims").items():
        cl = e.get("claims") or {}
        subj = [s["mainsnak"].get("datavalue", {}).get("value", {}).get("id") for s in cl.get("P1629", [])]
        if subj and subj[0] and p in id_props:
            subject_of[p] = subj[0]
        fmt = [s["mainsnak"].get("datavalue", {}).get("value") for s in cl.get("P1630", [])
               if s.get("rank") != "deprecated"]
        if fmt and fmt[0]:
            formatter[p] = fmt[0]

    # Benennungen und Entdeckungen (rückwärts)
    named_raw: dict[str, dict[str, set]] = defaultdict(lambda: defaultdict(set))
    discoverer: set[str] = set()
    for chunk in _chunks(sorted(cohort), 250):
        for r in wd.query(REVERSE.format(values=" ".join("wd:" + q for q in chunk))):
            p, x = r["p"].rsplit("/", 1)[-1], r["x"].rsplit("/", 1)[-1]
            if r["via"] == "P61":
                discoverer.add(p)
                continue
            named_raw[p][x].update({r["t"].rsplit("/", 1)[-1]} if r.get("t") else set())
    wanted = {x for p, xs in named_raw.items() for x, ts in xs.items() if ts & src["benennung_klassen"]}
    nents = entities.fetch(client, wanted) if wanted else {}
    named: dict[str, list[dict]] = {}
    for p, xs in named_raw.items():
        lst = []
        for x, ts in xs.items():
            sts = [s for s in entities.statements(nents.get(x, {}), "P138") if s["v"] == p]
            lst.append({"item": x, "types": ts, "real_ref": any(entities.has_real_reference(s) for s in sts),
                        "label": _label(nents.get(x, {}))})
        named[p] = lst

    # query-scholarly
    sch = Wikidata(client, patient=True, endpoint=config.WIKIDATA_SPARQL_SCHOLARLY)
    scholarly: set[str] = set()
    for chunk in _chunks(sorted(cohort), 200):
        scholarly |= {r["p"].rsplit("/", 1)[-1] for r in sch.query(SCHOLARLY.format(
            values=" ".join("wd:" + q for q in chunk)))}

    # Europeana: Agents über sameAs bzw. P7704, Objekte über edm_agent
    agents: dict[str, list[str]] = defaultdict(list)
    objects: dict[str, int] = {}
    if europeana and config.EUROPEANA_API_KEY:
        from ..sources import agents as agent_src
        cset = set(cohort)
        for a in agent_src.fetch_all(client):
            for q in a["qids"]:
                if q in cset:
                    agents[q].append(a["id"])
        for q in cohort:
            for v in entities.values(ents[q], "P7704"):
                num = str(v).rsplit("/", 1)[-1]
                if str(v).startswith("agent/") and num not in agents[q]:
                    agents[q].append(num)
        for q, nums in agents.items():
            objects[q] = sum(count_objects(client, n) for n in nums)
    else:
        log.warning("Europeana nicht abgefragt (kein EUROPEANA_API_KEY): Spalte europeana_objekte bleibt leer")
    stats["europeana_abgefragt"] = bool(europeana and config.EUROPEANA_API_KEY)

    # Landessprachen
    all_c = {c for q in cohort for c in (people[q].work_countries | people[q].citizenship) if c in eu}
    langs = wd.country_languages(all_c)
    return Inputs(cohort, people, classes, ents, by_id, by_qid, named, discoverer, scholarly, dict(agents),
                  objects, langs, external_ids, subject_of, formatter, missing_items, stats)


def count_objects(client: CachedClient, num: str) -> int:
    from ..sources.europeana import _require_key
    d = client.get_json(config.EUROPEANA_SEARCH, params={"query": f'edm_agent:"{AGENT_URI}{num}"', "rows": 0,
                                                         "wskey": _require_key()})
    return int(d.get("totalResults", 0) or 0)


# --- Auswerten (ohne Netz) ------------------------------------------------------------------------
def person_langs(p, eu: dict, langs: dict) -> set[str]:
    cs = [c for c in sorted(p.work_countries) if c in eu] or [c for c in sorted(p.citizenship) if c in eu]
    return {x for c in cs for x in langs.get(c, ())} - {"de", "en"}


def evaluate(inp: Inputs, prof: dict, key: str, names: dict[str, str]) -> list[Row]:
    co = profile.cohort(prof, key)
    states = europe.load(profile.STATES_PATH)
    eu = europe.state_set(states, co.active_from)
    src = profile.evidence_sources(prof)
    julian = profile.julian_until(prof)
    occ = co.gnd_occupations
    rows: list[Row] = []
    feats: dict[str, dict] = {}
    for q in inp.cohort:
        e, p, c = inp.ents[q], inp.people[q], inp.classes[q]
        rec, gnote = gnd_for(q, e, inp.gnd_by_id, inp.gnd_by_qid)
        named = inp.named.get(q, [])
        work_link = q in inp.discoverer or any(n["types"] & src["benennung_klassen"] for n in named)
        feats[q] = evidence.features(e, person_langs(p, eu, inp.langs), work_link)
        r = Row(q, _label(e), (e.get("descriptions") or {}).get("de", ""),
                _year_text(entities.values(e, "P569")), _year_text(entities.values(e, "P570")),
                c["status"], c["europa"], c["grenzfall"],
                [names.get(x, x) for x in sorted((p.work_countries | p.citizenship) & set(eu))],
                "+".join(sorted(p.via)), rec["gnd"] if rec else "", sitelinks=len(e.get("sitelinks") or []),
                agents=inp.agents.get(q, []), objects=inp.objects.get(q) if inp.agents.get(q) else None,
                gender=",".join(sorted(p.gender)), decade=(c["birth"] // 10 * 10) if c["birth"] else None)
        r.evidence = evidence.collect(e, src, named, q in inp.scholarly, rec, inp.subject_of)
        r.strength, r.per_class = evidence.strength(r.evidence, prof["belegstaerke"])
        if gnote:
            r.gnd_hints["hinweis"] = gnote
        if rec:
            r.gnd_hints.update({k: rec.get(k) for k in ("preferredNameForThePerson", "dateOfBirth", "dateOfDeath",
                                                        "biographicalOrHistoricalInformation", "affiliation",
                                                        "placeOfBirth", "placeOfDeath", "professions",
                                                        "academicDegree") if rec.get(k)})
        rows.append(r)
    share = evidence.shares(list(feats.values()))
    for r in rows:
        e, p = inp.ents[r.qid], inp.people[r.qid]
        rec = inp.gnd_by_id.get(r.gnd) if r.gnd else None
        fill, unref_fill = fillable(r, e, rec, p, occ, julian)
        r.readable = sorted({k for c in r.per_class for k in (prof.get("belegbar_aus") or {}).get(c) or ()} - fill)
        fill |= set(r.readable)
        un, total = evidence.unreferenced(e, inp.external_ids)
        r.gap, r.gap_fillable, r.missing = evidence.gap(
            feats[r.qid], share, prof["sichtbarkeitsluecke"], un / total if total else 1.0,
            fill, unref_fill / total if total else 0.0)
        r.fillable = [k for k in r.missing if k in fill]
        r.readable = [k for k in r.readable if k in r.missing]
    return rows


def fillable(r: Row, e: dict, rec: dict | None, p, occ: dict, julian: dict) -> tuple[set[str], int]:
    """Lücken, für die der GND-Satz einen Wert liefert, und Zahl der Aussagen, die er belegen kann.
    Daneben werden Widersprüche (Lebensdaten) in r.conflicts eingetragen."""
    fill: set[str] = set()
    unref_fill = 0
    if not rec:
        if r.description == "" and entities.statements(e, "P106") and (r.birth or r.death):
            fill |= {"desc_de", "desc_en"}
        return fill, 0
    countries = p.work_countries | p.citizenship
    for prop, field_ in (("P569", "dateOfBirth"), ("P570", "dateOfDeath")):
        raw = (rec.get(field_) or [""])[0]
        g = dates.calendar_check(dates.parse_gnd(raw), countries, julian)
        sts = entities.statements(e, prop)
        vals = [s["v"] for s in sts]
        res = dates.compare(vals, g)
        if res == "fehlt_in_wikidata":
            fill.add(prop)
        elif res == "konflikt":
            r.conflicts.append({"qid": r.qid, "property": prop, "wikidata": _year_text(vals) or "",
                                "wikidata_genau": "; ".join(v["time"] + f"/{v['precision']}" for v in vals
                                                            if isinstance(v, dict) and "time" in v),
                                "gnd": raw, "gnd_status": g.status, "anmerkung": g.note})
        elif res == "identisch":
            unref_fill += sum(1 for s in sts if dates.same(s["v"], g) and not entities.has_real_reference(s))
        wd_years = {pp[0] for pp in (dates.wd_parts(v) for v in vals) if pp}
        if raw and not g.usable and g.status != "unbekannt" and g.year not in wd_years:
            # unsicheres GND-Datum nur melden, wenn das Jahr in Wikidata fehlt oder abweicht
            r.conflicts.append({"qid": r.qid, "property": prop, "wikidata": _year_text(vals) or "", "wikidata_genau": "",
                                "gnd": raw, "gnd_status": g.status, "anmerkung": g.note or "GND-Datum unsicher"})
    if rec.get("placeOfBirth"):
        fill.add("P19")
    if rec.get("placeOfDeath"):
        fill.add("P20")
    g_occ = gnd_occupations(rec, occ)
    if g_occ:
        fill.add("P106")
        unref_fill += sum(1 for s in entities.statements(e, "P106")
                          if s["v"] in g_occ and not entities.has_real_reference(s))
    if r.qid in (rec.get("wikidata") or []):
        fill.add("id:P227")
    if rec.get("viaf"):
        fill.add("id:P214")
    if rec.get("preferredNameForThePerson"):
        fill |= {"label_de", "label_en"}
    if (entities.statements(e, "P106") or g_occ) and (r.birth or r.death or rec.get("dateOfBirth")):
        fill |= {"desc_de", "desc_en"}
    return fill, unref_fill


def shortlist(rows: list[Row], prof: dict, target: int) -> list[Row]:
    s = prof["shortlist"]
    ok = [r for r in rows if r.strength >= int(s["min_belegstaerke"]) and r.classes >= int(s["min_quellenklassen"])
          and r.status.startswith("historisch")]
    ok.sort(key=lambda r: (-r.gap_fillable, -r.gap, -r.strength, int(r.qid[1:])))
    return ok[:target]


def missing_rows(recs: list[dict], co, cutoff: int) -> tuple[list[dict], Counter]:
    """GND-Personen mit Pilotberuf ohne Item (P227 in Wikidata geprüft): Kandidaten, kein Anlegen."""
    out, why = [], Counter()
    for r in recs:
        b = dates.parse_gnd((r.get("dateOfBirth") or [""])[0])
        d = dates.parse_gnd((r.get("dateOfDeath") or [""])[0])
        codes = [c.rsplit("#", 1)[-1] for c in r.get("geographicAreaCode") or []]
        if b.year is None:
            why["ohne_geburtsjahr"] += 1
            continue
        if not co.born_from <= b.year <= co.born_to:
            why["geburtsjahr_ausserhalb"] += 1
            continue
        if d.year is None and b.year > cutoff:
            why["lebend_moeglich"] += 1         # nicht ausgeben (Schutz lebender Personen)
            continue
        if codes and not any(c.startswith("XA") for c in codes):
            why["nicht_europa_laut_gnd"] += 1
            continue
        why["aufgenommen"] += 1
        out.append({"gnd": r["gnd"], "name": (r.get("preferredNameForThePerson") or [""])[0],
                    "geburt": b.text() or (r.get("dateOfBirth") or [""])[0],
                    "tod": d.text() or (r.get("dateOfDeath") or [""])[0],
                    "laendercode": ", ".join(codes), "biografie": "; ".join(
                        r.get("biographicalOrHistoricalInformation") or [])[:200],
                    "status": "kein_treffer", "hinweis": "keine Aussage P227 in Wikidata; Identität und Belege "
                                                         "erst in Schritt 3 prüfen (keine Namenssuche)"})
    return out, why
