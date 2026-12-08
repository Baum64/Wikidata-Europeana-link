"""Ausgangslage einer Kohorte per SPARQL (`scientists baseline`).

Abfragen klein halten: erst die Personen je Beruf bzw. Fach (einzeln), dann Merkmale in VALUES-Paketen.
Kein Label-Service, kein GROUP BY. Gezählt wird ohne Netz in `summarize` (getestet).
Die Zahlen sind Testfälle für spätere Läufe und Grundlage der Lückengewichte.
"""

from __future__ import annotations

import json
import logging
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field

from .. import config
from ..sources.wikidata import Wikidata, _chunks

log = logging.getLogger(__name__)

Q_OCCUPATION = "SELECT DISTINCT ?p WHERE {{ ?p wdt:P106 wd:{q} ; wdt:P31 wd:Q5 . }}"
Q_FIELD = "SELECT DISTINCT ?p WHERE {{ ?p wdt:P101 wd:{q} ; wdt:P31 wd:Q5 . }}"
Q_YEARS = """SELECT ?p ?b ?d WHERE {{ VALUES ?p {{ {values} }}
  OPTIONAL {{ ?p wdt:P569 ?b }} OPTIONAL {{ ?p wdt:P570 ?d }} }}"""
FLAG_PROPS = ("P101", "P106", "P108", "P69", "P569", "P570", "P27", "P19", "P20", "P227", "P214", "P7902",
              "P7704", "P184", "P1066", "P800", "P463", "P166", "P21")
Q_FLAGS = """SELECT ?p ?sl {binds} WHERE {{ VALUES ?p {{ {values} }}
  OPTIONAL {{ ?p wikibase:sitelinks ?sl }}
  {exists} }}"""
Q_PLACES = """SELECT ?p ?c ?via WHERE {{ VALUES ?p {{ {values} }}
  {{ ?p wdt:P27 ?c . BIND("P27" AS ?via) }}
  UNION {{ ?p wdt:P108|wdt:P69|wdt:P937|wdt:P1416 ?o . ?o wdt:P17 ?c . BIND("wirken" AS ?via) }}
  UNION {{ ?p wdt:P937 ?c . BIND("wirken" AS ?via) }} }}"""
Q_GENDER = """SELECT ?p ?g WHERE {{ VALUES ?p {{ {values} }} ?p wdt:P21 ?g . }}"""
TERMS = {"label_de": ("rdfs:label", "de"), "label_en": ("rdfs:label", "en"), "label_mul": ("rdfs:label", "mul"),
         "beschreibung_de": ("schema:description", "de"), "beschreibung_en": ("schema:description", "en")}
SHARE_KEYS = ("P101", "P106", "P108", "P69", "P569", "P570", "P27", "P227", "P214", "P7902", "P7704",
              "P184", "P1066", "P800", "P463", "P166", "label_de", "label_en", "label_mul",
              "beschreibung_de", "beschreibung_en", "sitelinks")


@dataclass
class Person:
    qid: str
    via: set[str] = field(default_factory=set)          # beruf | fach
    births: set[int] = field(default_factory=set)
    deaths: set[int] = field(default_factory=set)
    flags: dict[str, bool] = field(default_factory=dict)
    sitelinks: int = 0
    citizenship: set[str] = field(default_factory=set)
    work_countries: set[str] = field(default_factory=set)
    gender: set[str] = field(default_factory=set)


def _q(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def _year(v: str) -> int | None:
    if not v or v.startswith("http"):            # unbekannter Wert (somevalue)
        return None
    s = v.lstrip("+")
    neg = s.startswith("-")
    s = s.lstrip("-")
    try:
        y = int(s.split("-", 1)[0])
    except ValueError:
        return None
    return -y if neg else y


def fetch(wd: Wikidata, occupations: list[str], fields: list[str], batch: int = 250) -> dict[str, Person]:
    people: dict[str, Person] = {}
    for q in occupations:
        for r in wd.query(Q_OCCUPATION.format(q=q)):
            people.setdefault(_q(r["p"]), Person(_q(r["p"]))).via.add("beruf")
    for q in fields:
        for r in wd.query(Q_FIELD.format(q=q)):
            people.setdefault(_q(r["p"]), Person(_q(r["p"]))).via.add("fach")
    log.info("Ausgangslage: %d Personen (Beruf oder Fach)", len(people))
    fetch_features(wd, people, batch)
    return people


def fetch_features(wd: Wikidata, people: dict[str, Person], batch: int = 250) -> None:
    """Lebensjahre, Merkmale, Staaten und P21 für schon ausgewählte Personen (in place)."""
    binds = " ".join(f"?h{p}" for p in FLAG_PROPS) + " " + " ".join(f"?{k}" for k in TERMS)
    exists = "\n  ".join([f"BIND(EXISTS {{ ?p wdt:{p} [] }} AS ?h{p})" for p in FLAG_PROPS]
                         + [f'BIND(EXISTS {{ ?p {pred} ?t{k} FILTER(LANG(?t{k}) = "{lang}") }} AS ?{k})'
                            for k, (pred, lang) in TERMS.items()])
    qids = sorted(people, key=lambda q: int(q[1:]))
    for i, chunk in enumerate(_chunks(qids, batch), 1):
        values = " ".join("wd:" + q for q in chunk)
        for r in wd.query(Q_YEARS.format(values=values)):
            p = people[_q(r["p"])]
            if (y := _year(r.get("b", ""))) is not None:
                p.births.add(y)
            if "d" in r:
                p.deaths.add(_year(r["d"]) if _year(r["d"]) is not None else 0)   # 0 = unbekannter Wert
        for r in wd.query(Q_FLAGS.format(binds=binds, values=values, exists=exists)):
            p = people[_q(r["p"])]
            p.sitelinks = int(r.get("sl", 0) or 0)
            p.flags = {pr: r.get(f"h{pr}") == "true" for pr in FLAG_PROPS}
            p.flags.update({k: r.get(k) == "true" for k in TERMS})
        for r in wd.query(Q_PLACES.format(values=values)):
            p = people[_q(r["p"])]
            (p.citizenship if r["via"] == "P27" else p.work_countries).add(_q(r["c"]))
        for r in wd.query(Q_GENDER.format(values=values)):
            people[_q(r["p"])].gender.add(_q(r["g"]))
        if i % 10 == 0:
            log.info("Ausgangslage: %d/%d Personen", min(i * batch, len(qids)), len(qids))


def load_raw(path) -> dict[str, Person]:
    """Rohdaten von `save_raw` wieder einlesen."""
    d = json.loads(open(path, encoding="utf-8").read())
    return {q: Person(q, via=set(v["via"]), births=set(v["births"]), deaths=set(v["deaths"]), flags=v["flags"],
                      sitelinks=v["sitelinks"], citizenship=set(v["citizenship"]),
                      work_countries=set(v["work_countries"]), gender=set(v["gender"])) for q, v in d.items()}


def classify(p: Person, born_from: int, born_to: int, living_cutoff: int, europe: dict[str, str]) -> dict:
    """Einordnung einer Person (ohne Netz)."""
    birth = min(p.births) if p.births else None
    if birth is None:
        period = "ohne_geburtsjahr"
    elif born_from <= birth <= born_to:
        period = "im_zeitraum"
    else:
        period = "ausserhalb"
    if p.deaths:
        status = "historisch"
    elif birth is not None and birth <= living_cutoff:
        status = "historisch_tod_unbelegt"
    elif birth is None:
        status = "unbekannt"
    else:
        status = "lebend"
    if p.work_countries & set(europe):
        eu = "wirken"
    elif p.citizenship & set(europe):
        eu = "nur_p27"
    elif p.work_countries or p.citizenship:
        eu = "nicht_europa"
    else:
        eu = "unbekannt"
    border = sorted({europe[c] for c in (p.work_countries | p.citizenship) if europe.get(c)})
    return {"period": period, "status": status, "europa": eu, "grenzfall": ",".join(border),
            "birth": birth, "birth_conflict": len(p.births) > 1}


def in_cohort(c: dict) -> bool:
    return (c["period"] == "im_zeitraum" and c["status"] in ("historisch", "historisch_tod_unbelegt")
            and c["europa"] in ("wirken", "nur_p27"))


def summarize(people: dict[str, Person], born_from: int, born_to: int, living_cutoff: int,
              europe: dict[str, str], country_names: dict[str, str]) -> dict:
    cls = {q: classify(p, born_from, born_to, living_cutoff, europe) for q, p in people.items()}
    cohort = [q for q in people if in_cohort(cls[q])]
    s: dict = {
        "gesamt": len(people),
        "via": Counter("+".join(sorted(p.via)) for p in people.values()),
        "zeitraum": Counter(c["period"] for c in cls.values()),
        "status_im_zeitraum": Counter(c["status"] for c in cls.values() if c["period"] == "im_zeitraum"),
        "europa_im_zeitraum_historisch": Counter(
            c["europa"] for c in cls.values()
            if c["period"] == "im_zeitraum" and c["status"].startswith("historisch")),
        "kohorte": len(cohort),
    }
    n = len(cohort) or 1
    shares = {}
    for k in SHARE_KEYS:
        if k == "sitelinks":
            hit = sum(1 for q in cohort if people[q].sitelinks > 0)
        else:
            hit = sum(1 for q in cohort if people[q].flags.get(k))
        shares[k] = (hit, round(100 * hit / n, 1))
    s["anteile"] = shares
    s["geburtsjahr_widerspruch"] = sum(1 for q in cohort if cls[q]["birth_conflict"])
    s["grenzfall"] = Counter(cls[q]["grenzfall"] for q in cohort if cls[q]["grenzfall"])
    s["kohorte_europa"] = Counter(cls[q]["europa"] for q in cohort)
    s["dekade"] = dict(sorted(Counter(cls[q]["birth"] // 10 * 10 for q in cohort).items()))
    land = Counter()
    for q in cohort:
        for c in people[q].citizenship & set(europe):
            land[country_names.get(c, c)] += 1
    s["p27_land"] = dict(land.most_common(25))
    s["p21"] = Counter(",".join(sorted(people[q].gender)) or "ohne" for q in cohort)
    s["sitelinks_median"] = sorted(people[q].sitelinks for q in cohort)[len(cohort) // 2] if cohort else 0
    s["ohne_sitelinks_dekade"] = dict(sorted(Counter(
        cls[q]["birth"] // 10 * 10 for q in cohort if people[q].sitelinks == 0).items()))
    return {"summary": s, "classes": cls, "cohort": cohort}


def save_raw(people: dict[str, Person], key: str, date: str) -> str:
    d = config.DATA_DIR / "scientists"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"ausgangslage_{key}_{date}.json"
    path.write_text(json.dumps({q: {**asdict(p), "via": sorted(p.via), "births": sorted(p.births),
                                    "deaths": sorted(p.deaths), "citizenship": sorted(p.citizenship),
                                    "work_countries": sorted(p.work_countries), "gender": sorted(p.gender)}
                                for q, p in people.items()}, ensure_ascii=False), encoding="utf-8")
    return str(path)
