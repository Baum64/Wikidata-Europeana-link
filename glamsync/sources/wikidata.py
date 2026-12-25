"""Wikidata-SPARQL: Einrichtungen je Land/Typ und Identifikator-Aussagen.

Leitlinien (Timeouts vermeiden):
- pro Land und Typ getrennt abfragen,
- kein Label-Service; Labels separat in Batches,
- keine wdt:P279*-Pfade, außer mit subclasses=True,
- Detaildaten über VALUES-Batches.
"""

from __future__ import annotations

import logging
import re
import time
from collections import defaultdict
from collections.abc import Iterable

from .. import config
from ..http import CachedClient, SkippedRequest
from ..models import Statement, WikidataItem
from ..normalize import PROPERTIES

log = logging.getLogger(__name__)

TYPES = {"museum": "Q33506", "library": "Q7075", "archive": "Q166118"}
ENTITY = "http://www.wikidata.org/entity/"

# Fundstellen-Items (per SPARQL geprüft am 15.11.2026):
#   Q234110 = Europeana (so auch in 228 bestehenden P7704-Referenzen verwendet)
#   Q621630 = Deutsche Digitale Bibliothek
#   Achtung: Q6955 ist „19. Jahrhundert“, NICHT Europeana.
#   Q28657655 = ISIL Datei und Sigelverzeichnis (so in 3.888 bestehenden P791-Referenzen)
#   Für „Museen in Österreich“ (P7917) gibt es kein Item → Referenz über S854 (URL des Eintrags).
SOURCE_ITEMS = {"europeana": "Q234110", "ddb": "Q621630", "isil": "Q28657655",
                "iccu": "Q19753501", "ape": "Q15427386",
                "libris": "Q55502519"}


def _strip(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def _chunks(seq: list, n: int) -> Iterable[list]:
    for i in range(0, len(seq), n):
        yield seq[i : i + n]


def _lit(v: str) -> str:
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


PATIENT_MAX_SLEEP = 300  # geduldiger Modus: höchstens so lange je Pause (Sekunden)
PATIENT_RETRIES = 2


class Wikidata:
    def __init__(self, client: CachedClient, patient: bool = False, endpoint: str | None = None) -> None:
        """`patient`: bei Drosselung (429 mit langem Retry-After) die verlangte Zeit abwarten und
        die Abfrage wiederholen, statt sie nach MAX_WAIT aufzugeben – für lange Abfrageserien, bei
        denen eine fehlende Antwort zu falschen Vorschlägen führen könnte."""
        self.client = client
        self.patient = patient
        self.endpoint = endpoint or config.WIKIDATA_SPARQL     # z. B. config.WIKIDATA_SPARQL_SCHOLARLY
        if not config.CONTACT:
            log.warning("GLAMSYNC_CONTACT ist leer – Wikimedia verlangt eine Kontaktangabe im User-Agent.")

    def query(self, sparql: str) -> list[dict[str, str]]:
        for attempt in range(PATIENT_RETRIES + 1 if self.patient else 1):
            try:
                d = self.client.post_json(
                    self.endpoint,
                    data={"query": sparql},
                    headers={"Accept": "application/sparql-results+json"},
                    timeout=120,
                )
                break
            except SkippedRequest as exc:
                if not self.patient or attempt == PATIENT_RETRIES:
                    raise
                pause = min(max(exc.delay, 30.0), PATIENT_MAX_SLEEP)
                log.warning("%s – warte %g s und versuche es erneut (%d/%d)", exc, pause, attempt + 1, PATIENT_RETRIES)
                time.sleep(pause)
        return [{k: v["value"] for k, v in b.items()} for b in d["results"]["bindings"]]

    # --- Grundmenge -----------------------------------------------------------
    def country_label_en(self, country: str) -> str | None:
        rows = self.query(f'SELECT ?l WHERE {{ wd:{country} rdfs:label ?l FILTER(LANG(?l)="en") }}')
        return rows[0]["l"] if rows else None

    def base_set(self, country: str, type_qid: str, subclasses: bool = False) -> list[str]:
        """QIDs mit P31 = Typ (direkt bzw. mit Unterklassen) und P17 = Land."""
        path = "wdt:P31/wdt:P279*" if subclasses else "wdt:P31"
        rows = self.query(f"SELECT DISTINCT ?item WHERE {{ ?item {path} wd:{type_qid} ; wdt:P17 wd:{country} . }}")
        return sorted({_strip(r["item"]) for r in rows}, key=lambda q: int(q[1:]))

    def big_cities(self, country: str, city_class: str = "Q1549591", min_population: int = 100_000,
                   subclasses: bool = True, only_population: bool = False) -> list[str]:
        """Großstädte: P31 = Großstadt (Q1549591) ODER Stadt (Q515) mit ≥ min_population Einwohnern (P1082).

        Die Klasse allein reicht nicht – z. B. fehlt Berlin (P31 Stadtstaat/Metropole).
        Mit only_population gilt die Einwohnergrenze auch für die Großstadt-Klasse.
        """
        path = "wdt:P31/wdt:P279*" if subclasses else "wdt:P31"
        big = f"{{ ?item {path} wd:{city_class} }}"
        if only_population:
            big = f"{{ ?item {path} wd:{city_class} ; wdt:P1082 ?p . FILTER(?p >= {int(min_population)}) }}"
        rows = self.query(f"""
SELECT DISTINCT ?item WHERE {{
  ?item wdt:P17 wd:{country} .
  {big}
  UNION {{ ?item {path} wd:Q515 ; wdt:P1082 ?pop . FILTER(?pop >= {int(min_population)}) }}
  FILTER NOT EXISTS {{ ?item wdt:P576 ?aufgeloest }}   # keine aufgelösten Städte (z. B. Altona)
}}""")
        return sorted({_strip(r["item"]) for r in rows}, key=lambda q: int(q[1:]))

    # Städte in den Niederlanden und Dänemark tragen P17 = Landesteil, nicht das Königreich
    EUROPE_EXTRA = {"Q55": "Niederlande", "Q35": "Dänemark"}

    def european_countries(self) -> dict[str, str]:
        """Souveräne Staaten (Q3624078) mit Kontinent Europa (P30 Q46), ohne aufgelöste → {QID: Name}."""
        rows = self.query("""
SELECT ?c ?l WHERE {
  ?c wdt:P31 wd:Q3624078 ; wdt:P30 wd:Q46 . FILTER NOT EXISTS { ?c wdt:P576 ?e }
  OPTIONAL { ?c rdfs:label ?l FILTER(LANG(?l) = "de") }
}""")
        out = {_strip(r["c"]): r.get("l", _strip(r["c"])) for r in rows}
        out.update(self.EUROPE_EXTRA)
        return dict(sorted(out.items(), key=lambda kv: kv[1]))

    # --- Detaildaten ----------------------------------------------------------
    def fetch_items(self, qids: Iterable[str], batch: int = 150) -> dict[str, WikidataItem]:
        qids = sorted(set(qids))
        items = {q: WikidataItem(q) for q in qids}
        prop_values = " ".join(f'("{p}" p:{p} ps:{p})' for p in PROPERTIES)
        for chunk in _chunks(qids, batch):
            values = " ".join(f"wd:{q}" for q in chunk)
            rows = self.query(f"""
SELECT ?item ?prop ?value ?st ?rank ?hasRef ?hasQual WHERE {{
  VALUES ?item {{ {values} }}
  VALUES (?prop ?p ?ps) {{ {prop_values} }}
  ?item ?p ?st . ?st ?ps ?value ; wikibase:rank ?rank .
  BIND(EXISTS {{ ?st prov:wasDerivedFrom ?ref }} AS ?hasRef)
  BIND(EXISTS {{ ?st ?pq ?qv . FILTER(STRSTARTS(STR(?pq), "http://www.wikidata.org/prop/qualifier/P")) }} AS ?hasQual)
}}""")
            for r in rows:
                it = items[_strip(r["item"])]
                it.claims.setdefault(r["prop"], []).append(
                    Statement(
                        value=r["value"],
                        statement_id=_strip(r["st"]).replace("-", "$", 1),
                        rank=_strip(r["rank"]).replace("Rank", "").lower(),
                        has_refs=r["hasRef"] == "true",
                        has_qualifiers=r["hasQual"] == "true",
                    )
                )
            rows = self.query(f"""
SELECT ?item ?prop ?v WHERE {{
  VALUES ?item {{ {values} }}
  {{ ?item wdt:P31 ?v . BIND("P31" AS ?prop) }} UNION {{ ?item wdt:P17 ?v . BIND("P17" AS ?prop) }}
}}""")
            for r in rows:
                it = items[_strip(r["item"])]
                if r["prop"] == "P31":
                    it.p31.append(_strip(r["v"]))
                else:
                    it.p17.append(_strip(r["v"]))
            self._labels(chunk, items)
        return items

    def _labels(self, chunk: list[str], items: dict[str, WikidataItem], langs: Iterable[str] = ("de", "en")) -> None:
        values = " ".join(f"wd:{q}" for q in chunk)
        wanted = ", ".join(f'"{lang}"' for lang in langs)
        rows = self.query(f"""
SELECT ?item ?lang ?l WHERE {{
  VALUES ?item {{ {values} }}
  ?item rdfs:label ?l . BIND(LANG(?l) AS ?lang) FILTER(?lang IN ({wanted}))
}}""")
        for r in rows:
            items[_strip(r["item"])].labels[r["lang"]] = r["l"]

    def add_labels(self, items: dict[str, WikidataItem], langs: Iterable[str], batch: int = 300) -> None:
        """Weitere Label-Sprachen (z. B. it, mul) für schon geladene Items nachtragen."""
        for chunk in _chunks(sorted(items), batch):
            self._labels(chunk, items, tuple(langs))

    # --- Rückwärtssuche nach Identifikatoren ----------------------------------
    def lookup(self, prop: str, values: Iterable[str], batch: int = 200) -> dict[str, list[str]]:
        """Wert → QIDs (alle Ränge außer deprecated), über ganz Wikidata."""
        values = sorted(set(values))
        out: dict[str, set[str]] = defaultdict(set)
        for chunk in _chunks(values, batch):
            rows = self.query(f"""
SELECT ?item ?value WHERE {{
  VALUES ?value {{ {" ".join(_lit(v) for v in chunk)} }}
  ?item p:{prop} ?st . ?st ps:{prop} ?value ; wikibase:rank ?rank .
  FILTER(?rank != wikibase:DeprecatedRank)
}}""")
            for r in rows:
                out[r["value"]].add(_strip(r["item"]))
        return {k: sorted(v) for k, v in out.items()}

    def p227_statements(self, values: Iterable[str], batch: int = 250) -> list[dict[str, str]]:
        """Alle P227-Aussagen (jeder Rang) mit diesen Werten: [{qid, value, rank, refs, quals}]."""
        out = []
        for chunk in _chunks(sorted(set(values)), batch):
            rows = self.query(f"""
SELECT ?item ?value ?rank (COUNT(DISTINCT ?ref) AS ?refs) (COUNT(DISTINCT ?qp) AS ?quals) WHERE {{
  VALUES ?value {{ {" ".join(_lit(v) for v in chunk)} }}
  ?item p:P227 ?st . ?st ps:P227 ?value ; wikibase:rank ?rank .
  OPTIONAL {{ ?st prov:wasDerivedFrom ?ref }}
  OPTIONAL {{ ?st ?qp ?qv . FILTER(STRSTARTS(STR(?qp), "http://www.wikidata.org/prop/qualifier/P")) }}
}} GROUP BY ?item ?value ?rank""")
            out += [{"qid": _strip(r["item"]), "value": r["value"], "rank": r["rank"],
                     "refs": r.get("refs", "0"), "quals": r.get("quals", "0")} for r in rows]
        return out

    def years(self, qids: Iterable[str], batch: int = 300) -> dict[str, tuple[set[int], set[int], bool, bool]]:
        """QID → (Jahre P571, Jahre P576, P571 vorhanden, P576 vorhanden).

        „Vorhanden“ zählt JEDE Aussage, gleich welcher Rang (auch deprecated) und welcher Wert (auch
        „unbekannter Wert“), damit Datumsvorschläge nie eine zweite Aussage erzeugen.
        """
        out: dict[str, tuple[set[int], set[int], bool, bool]] = {}
        for chunk in _chunks(sorted(set(qids)), batch):
            rows = self.query(f"""
SELECT ?item ?p ?v WHERE {{
  VALUES ?item {{ {" ".join("wd:" + q for q in chunk)} }}
  OPTIONAL {{ VALUES (?p ?ps) {{ (p:P571 ps:P571) (p:P576 ps:P576) }} ?item ?p ?st . ?st ?ps ?v }}
}}""")
            acc: dict[str, list] = {}
            for r in rows:
                t = acc.setdefault(_strip(r["item"]), [set(), set(), False, False])
                if not r.get("p"):
                    continue
                i = 0 if r["p"].endswith("P571") else 1
                t[2 + i] = True
                m = re.match(r"^([+-]?\d{1,4})-", r.get("v", ""))
                if m:
                    t[i].add(int(m.group(1)))
            for q, t in acc.items():
                out[q] = (t[0], t[1], t[2], t[3])
        return out

    def gnd_terms(self, values: Iterable[str], batch: int = 300) -> dict[str, dict]:
        """GND-Werte → Items mit P227 (nicht deprecated) und deren deutsche Bezeichnungen.

        QID → {gnd: set, human: bool (P31 = Q5), glam: bool (P31 Museum/Bibliothek/Archiv, mit
        Unterklassen), lde, lmul, dde: str, aliases: set (de + mul)}.
        """
        out: dict[str, dict] = {}
        for chunk in _chunks(sorted(set(values)), batch):
            rows = self.query(f"""
SELECT ?item ?g ?human ?glam ?lde ?lmul ?dde (GROUP_CONCAT(DISTINCT ?a; separator="\\t") AS ?aliases) WHERE {{
  VALUES ?g {{ {" ".join(_lit(v) for v in chunk)} }}
  ?item p:P227 ?st . ?st ps:P227 ?g ; wikibase:rank ?rank .
  FILTER(?rank != wikibase:DeprecatedRank)
  OPTIONAL {{ ?item rdfs:label ?lde FILTER(LANG(?lde) = "de") }}
  OPTIONAL {{ ?item rdfs:label ?lmul FILTER(LANG(?lmul) = "mul") }}
  OPTIONAL {{ ?item schema:description ?dde FILTER(LANG(?dde) = "de") }}
  OPTIONAL {{ ?item skos:altLabel ?a FILTER(LANG(?a) IN ("de", "mul")) }}
  BIND(EXISTS {{ ?item wdt:P31 wd:Q5 }} AS ?human)
  BIND(EXISTS {{ VALUES ?c {{ wd:Q33506 wd:Q7075 wd:Q166118 }} ?item wdt:P31/wdt:P279* ?c }} AS ?glam)
}} GROUP BY ?item ?g ?human ?glam ?lde ?lmul ?dde""")
            for r in rows:
                t = out.setdefault(_strip(r["item"]), {"gnd": set(), "human": False, "glam": False, "lde": "", "lmul": "",
                                                        "dde": "", "aliases": set()})
                t["gnd"].add(r["g"])
                t["human"] = t["human"] or r.get("human") in ("true", "1")
                t["glam"] = t["glam"] or r.get("glam") in ("true", "1")
                for k in ("lde", "lmul", "dde"):
                    t[k] = t[k] or r.get(k, "")
                t["aliases"] |= {a for a in (r.get("aliases") or "").split("\t") if a}
        return out

    def fetch_extras(self, qids: Iterable[str], batch: int = 200, langs: Iterable[str] = ("de", "en")):
        """Websites (P856), Aliasse (Standard de/en) und Koordinaten (P625) für den Namens-/Website-Abgleich."""
        from ..registry import Extras  # spätes Import, um Zirkelbezug zu vermeiden

        qids = sorted(set(qids))
        alias_langs = ", ".join(f'"{lang}"' for lang in langs)
        out = {q: Extras() for q in qids}
        for chunk in _chunks(qids, batch):
            values = " ".join(f"wd:{q}" for q in chunk)
            rows = self.query(f"""
SELECT ?item ?w ?a ?c WHERE {{
  VALUES ?item {{ {values} }}
  {{ ?item wdt:P856 ?w }} UNION {{ ?item skos:altLabel ?a FILTER(LANG(?a) IN ({alias_langs})) }}
  UNION {{ ?item wdt:P625 ?c }}
}}""")
            for r in rows:
                ex = out[_strip(r["item"])]
                if "w" in r:
                    ex.websites.append(r["w"])
                elif "a" in r:
                    ex.aliases.append(r["a"])
                elif "c" in r:
                    m = re.match(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)", r["c"])
                    if m:
                        ex.coords.append((float(m.group(2)), float(m.group(1))))
        return out

    def locations(self, qids: Iterable[str], batch: int = 200) -> dict[str, list[tuple[str, str]]]:
        """Orte der Items für den Ortsabgleich → {QID: [(Orts-QID, Label)]} (Labels de/fr/it/rm/sv/mul/en,
        je Sprache eine Zeile – Schweizer Orte heißen im Register oft „Genève“, „Lugano“ …, schwedische
        „Göteborg“).

        P131 eine und zwei Stufen (Bezirk → Stadt), P276 (Standort) und dessen P131, P159 (Sitz).
        """
        qids = sorted(set(qids))
        out: dict[str, list[tuple[str, str]]] = {q: [] for q in qids}
        for chunk in _chunks(qids, batch):
            rows = self.query(f"""
SELECT DISTINCT ?item ?p ?l WHERE {{
  VALUES ?item {{ {" ".join(f"wd:{q}" for q in chunk)} }}
  {{ ?item wdt:P131 ?p }} UNION {{ ?item wdt:P131/wdt:P131 ?p }} UNION {{ ?item wdt:P276 ?p }}
  UNION {{ ?item wdt:P276/wdt:P131 ?p }} UNION {{ ?item wdt:P159 ?p }}
  OPTIONAL {{ ?p rdfs:label ?l FILTER(LANG(?l) IN ("de", "fr", "it", "rm", "sv", "mul", "en")) }}
}}""")
            for r in rows:
                out[_strip(r["item"])].append((_strip(r["p"]), r.get("l", "")))
        return out

    def label_hits(self, names: Iterable[str], langs: Iterable[str], batch: int = 150) -> dict[str, set[str]]:
        """Exakte Labels/Aliase in den Sprachen `langs` → {Name: QIDs} (nur Items mit P31)."""
        names = sorted({n.strip() for n in names if n and n.strip()})
        langs = list(dict.fromkeys(langs))
        out: dict[str, set[str]] = defaultdict(set)
        for i, chunk in enumerate(_chunks(names, batch), 1):
            lits = " ".join(f"{_lit(n)}@{lang}" for n in chunk for lang in langs)
            rows = self.query(f"""
SELECT ?item ?l WHERE {{ VALUES ?l {{ {lits} }}
  {{ ?item rdfs:label ?l }} UNION {{ ?item skos:altLabel ?l }} ?item wdt:P31 ?t . }}""")
            for r in rows:
                out[r["l"]].add(_strip(r["item"]))
            if i % 20 == 0:
                log.info("Labelsuche: %d/%d Namen", min(i * batch, len(names)), len(names))
        return out

    def values_of_class(self, prop: str, cls: str) -> dict[str, list[str]]:
        """Wert → QIDs einer Property für bestehende (ohne P576) Items einer Klasse, z. B. ISTAT-Code der Comuni."""
        rows = self.query(f"""
SELECT ?item ?v WHERE {{ ?item wdt:{prop} ?v ; wdt:P31 wd:{cls} . FILTER NOT EXISTS {{ ?item wdt:P576 ?e }} }}""")
        out: dict[str, set[str]] = defaultdict(set)
        for r in rows:
            out[r["v"]].add(_strip(r["item"]))
        return {k: sorted(v) for k, v in out.items()}

    def all_values(self, prop: str, prefix: str | None = None) -> list[tuple[str, str]]:
        """Alle (QID, Wert) einer Property (ohne deprecated), optional nur Werte mit Präfix."""
        return [(s["qid"], s["value"]) for s in self.all_statements(prop, prefix)]

    def all_statements(self, prop: str, prefix: str | None = None) -> list[dict]:
        """Alle Aussagen einer Property (ohne deprecated) mit Angabe, ob Quellen/Qualifier vorhanden sind."""
        filt = f'FILTER(STRSTARTS(UCASE(?v), "{prefix.upper()}"))' if prefix else ""
        rows = self.query(f"""
SELECT ?item ?v ?hasRef ?hasQual WHERE {{
  ?item p:{prop} ?st . ?st ps:{prop} ?v ; wikibase:rank ?rank .
  FILTER(?rank != wikibase:DeprecatedRank) {filt}
  BIND(EXISTS {{ ?st prov:wasDerivedFrom ?ref }} AS ?hasRef)
  BIND(EXISTS {{ ?st ?pq ?qv . FILTER(STRSTARTS(STR(?pq), "http://www.wikidata.org/prop/qualifier/P")) }} AS ?hasQual)
}}""")
        return [{"qid": _strip(r["item"]), "value": r["v"], "has_refs": r["hasRef"] == "true",
                 "has_qualifiers": r["hasQual"] == "true"} for r in rows]

    def agent_query(self, body: str) -> list[dict[str, str]]:
        """Abfrage über alle agent/base/<n>- und agent/<n>-Werte, zerlegt nach erster Ziffer (vermeidet Timeouts).

        `body` enthält den Platzhalter {prefix} für FILTER(STRSTARTS(?v, "{prefix}")).
        """
        rows: list[dict[str, str]] = []
        for form in ("agent/base/", "agent/"):
            for d in "123456789":
                rows += self.query(body.replace("{prefix}", f"{form}{d}"))
        return rows

    def p7704_non_agent(self) -> list[dict[str, str]]:
        """Alle P7704-Aussagen außer agent/… (Organisationen, Orte, Begriffe, Fehlformen)."""
        rows = self.query("""
SELECT ?item ?value ?rank WHERE {
  ?item p:P7704 ?st . ?st ps:P7704 ?value ; wikibase:rank ?rank .
  FILTER(!STRSTARTS(?value, "agent/"))
}""")
        return [{"qid": _strip(r["item"]), "value": r["value"], "rank": _strip(r["rank"])} for r in rows]

    def entity_claims(self, qids: Iterable[str], props: Iterable[str], batch: int = 50) -> dict[str, dict]:
        """Über die Wikidata-API (nicht den Query-Service, der schnell drosselt), immer aktuell:
        QID → {labels: {sprache: label}, claims: {P: [{value, rank, refs, quals, qual_props, id}]}}.
        Werte: Item-ID, Zeichenkette oder Zeitstring; deprecated-Aussagen sind enthalten."""
        props = list(props)
        out: dict[str, dict] = {}
        for chunk in _chunks(sorted(set(qids)), batch):
            d = self.client.get_json(config.WIKIDATA_API, params={
                "action": "wbgetentities", "ids": "|".join(chunk), "props": "claims|labels", "format": "json"})
            for q, e in (d or {}).get("entities", {}).items():
                if "missing" in e:
                    continue
                claims = {}
                for prop in props:
                    sts = []
                    for st in e.get("claims", {}).get(prop, []):
                        v = st["mainsnak"].get("datavalue", {}).get("value")
                        if isinstance(v, dict):
                            v = v.get("id") or v.get("time") or v
                        sts.append({"value": v, "rank": st.get("rank"), "id": st.get("id"),
                                    "refs": len(st.get("references", [])), "quals": len(st.get("qualifiers", {})),
                                    "qual_props": sorted(st.get("qualifiers", {}))})
                    claims[prop] = sts
                out[q] = {"labels": {k: x["value"] for k, x in e.get("labels", {}).items()}, "claims": claims}
        return out

    def settlement_labels(self, places: Iterable[str], batch: int = 10) -> dict[str, set[str]]:
        """Ort-QID → Labels (de/mul) der Siedlungen mit P131 = Ort (Ortsteile, Stadtteile, Dörfer).

        Zwei leichte Abfragen statt P31/P279* über alle Kinder (zu schwer für große Städte):
        Kinder mit Klasse, dann welche dieser Klassen Siedlungen (Q486972) sind."""
        kids: list[tuple[str, str, str]] = []
        for chunk in _chunks(sorted(set(places)), batch):
            rows = self.query(f"""
SELECT ?place ?l ?t WHERE {{
  VALUES ?place {{ {" ".join("wd:" + q for q in chunk)} }}
  ?c wdt:P131 ?place ; wdt:P31 ?t ; rdfs:label ?l .
  FILTER(LANG(?l) IN ("de", "mul"))
}}""")
            kids += [(_strip(r["place"]), r["l"], _strip(r["t"])) for r in rows]
        settle: set[str] = set()
        for chunk in _chunks(sorted({t for _, _, t in kids}), 200):
            rows = self.query(f"""
SELECT ?t WHERE {{ VALUES ?t {{ {" ".join("wd:" + t for t in chunk)} }} ?t wdt:P279* wd:Q486972 . }}""")
            settle |= {_strip(r["t"]) for r in rows}
        out: dict[str, set[str]] = defaultdict(set)
        for place, label, t in kids:
            if t in settle:
                out[place].add(label)
        return dict(out)

    def class_by_label(self, labels: Iterable[str], roots: Iterable[str], batch: int = 60) -> dict[str, list[tuple[str, str]]]:
        """Deutsches Label → [(QID, Wurzel)] der Klassen, die (transitiv) Unterklasse einer Wurzel sind.
        Sucht auch die Form mit kleinem Anfangsbuchstaben („archäologisches Museum“)."""
        out: dict[str, list[tuple[str, str]]] = defaultdict(list)
        roots = " ".join("wd:" + r for r in roots)
        forms = {f: t for t in set(labels) for f in (t, t[:1].lower() + t[1:])}
        for chunk in _chunks(sorted(forms), batch):
            rows = self.query(f"""
SELECT DISTINCT ?l ?c ?root WHERE {{
  VALUES ?l {{ {" ".join(_lit(x) + "@de" for x in chunk)} }}
  VALUES ?root {{ {roots} }}
  ?c rdfs:label ?l ; wdt:P279+ ?root .
}}""")
            for r in rows:
                out[forms[r["l"]]].append((_strip(r["c"]), _strip(r["root"])))
        return dict(out)

    def all_names(self, qids: Iterable[str], batch: int = 100) -> dict[str, dict[str, list[str]]]:
        """Labels und Aliasse aller Sprachen → {QID: {"labels": {Sprache: Label}, "aliases": [...]}}."""
        qids = sorted(set(qids))
        out: dict[str, dict] = {q: {"labels": {}, "aliases": []} for q in qids}
        for chunk in _chunks(qids, batch):
            rows = self.query(f"""
SELECT ?item ?l ?lang ?kind WHERE {{
  VALUES ?item {{ {" ".join(f"wd:{q}" for q in chunk)} }}
  {{ ?item rdfs:label ?l . BIND("label" AS ?kind) }} UNION {{ ?item skos:altLabel ?l . BIND("alias" AS ?kind) }}
  BIND(LANG(?l) AS ?lang)
}}""")
            for r in rows:
                d = out[_strip(r["item"])]
                if r["kind"] == "label":
                    d["labels"][r.get("lang", "")] = r["l"]
                else:
                    d["aliases"].append(r["l"])
        return out

    def having(self, qids: Iterable[str], prop: str, batch: int = 300) -> set[str]:
        """Die Items, die mindestens eine (beste) Aussage zu `prop` haben."""
        qids = sorted(set(qids))
        out: set[str] = set()
        for chunk in _chunks(qids, batch):
            rows = self.query(f"""
SELECT DISTINCT ?item WHERE {{ VALUES ?item {{ {" ".join(f"wd:{q}" for q in chunk)} }} ?item wdt:{prop} [] . }}""")
            out |= {_strip(r["item"]) for r in rows}
        return out

    def by_website(self, iris: Iterable[str], batch: int = 150) -> dict[str, list[str]]:
        """Website-IRI → QIDs mit genau dieser P856 (beste Rang-Werte)."""
        iris = sorted(set(iris))
        out: dict[str, set[str]] = defaultdict(set)
        for chunk in _chunks(iris, batch):
            rows = self.query(f"""
SELECT ?item ?w WHERE {{ VALUES ?w {{ {" ".join(f"<{v}>" for v in chunk)} }} ?item wdt:P856 ?w . }}""")
            for r in rows:
                out[r["w"]].add(_strip(r["item"]))
        return {k: sorted(v) for k, v in out.items()}

    def subclasses_of(self, classes: Iterable[str], root: str, batch: int = 40) -> set[str]:
        """Die Klassen, die (P279*) Unterklasse von `root` sind.

        `hint:gearing "forward"` lässt Blazegraph den Pfad von der Klasse aufwärts verfolgen statt
        vom (riesigen) Unterbaum der Wurzel aus – rund zehnmal schneller (27.11.2026: 40 Klassen in 9 s).
        """
        classes = sorted(set(classes))
        out: set[str] = set()
        for i, chunk in enumerate(_chunks(classes, batch), 1):
            rows = self.query(f"""
SELECT DISTINCT ?c WHERE {{ VALUES ?c {{ {" ".join(f"wd:{c}" for c in chunk)} }}
  ?c wdt:P279* wd:{root} . hint:Prior hint:gearing "forward" . }}""")
            out |= {_strip(r["c"]) for r in rows}
            if i % 5 == 0:
                log.info("Klassenprüfung: %d/%d Klassen", min(i * batch, len(classes)), len(classes))
        return out

    def superclasses(self, classes: Iterable[str], batch: int = 20) -> dict[str, set[str]]:
        """Klasse → alle Oberklassen (P279*, einschließlich der Klasse selbst)."""
        out: dict[str, set[str]] = {c: {c} for c in classes}
        for i, chunk in enumerate(_chunks(sorted(out), batch), 1):
            rows = self.query(f"""
SELECT ?c ?s WHERE {{ VALUES ?c {{ {" ".join(f"wd:{c}" for c in chunk)} }}
  ?c wdt:P279* ?s . hint:Prior hint:gearing "forward" . }}""")
            for r in rows:
                out[_strip(r["c"])].add(_strip(r["s"]))
            if i % 20 == 0:
                log.info("Oberklassen: %d/%d Klassen", min(i * batch, len(out)), len(out))
        return out

    def with_designation(self, country: str, designations: Iterable[str]) -> list[str]:
        """Items mit Denkmalstatus (P1435) aus `designations` und P17 = Staat; je Status eine Abfrage
        (alle auf einmal laufen bei großen Staaten wie Spanien in einen Timeout)."""
        out: set[str] = set()
        for d in designations:
            rows = self.query(f"""
SELECT DISTINCT ?item WHERE {{ ?item wdt:P1435 wd:{d} ; wdt:P17 wd:{country} . }}""")
            out |= {_strip(r["item"]) for r in rows}
        return sorted(out, key=lambda q: int(q[1:]))

    def sitelink_titles(self, qids: Iterable[str], langs: Iterable[str] = ("de",),
                        batch: int = 300) -> dict[str, dict[str, str]]:
        """QID → {Sprache: Titel des Artikels in der Wikipedia dieser Sprache}."""
        wikis = " ".join(f"<https://{lang}.wikipedia.org/>" for lang in sorted(set(langs)))
        out: dict[str, dict[str, str]] = defaultdict(dict)
        for chunk in _chunks(sorted(set(qids)), batch):
            rows = self.query(f"""
SELECT ?i ?w ?t WHERE {{ VALUES ?i {{ {" ".join(f"wd:{q}" for q in chunk)} }} VALUES ?w {{ {wikis} }}
  ?a schema:about ?i ; schema:isPartOf ?w ; schema:name ?t . }}""")
            for r in rows:
                out[_strip(r["i"])][r["w"].split("//")[1].split(".")[0]] = r["t"]
        return dict(out)

    def without_en_mul(self, country: str, type_qid: str) -> list[str]:
        """Items mit P31/P279* = Typ und P17 = Land, die weder ein en- noch ein mul-Label haben."""
        rows = self.query(f"""
SELECT DISTINCT ?item WHERE {{ ?item wdt:P31/wdt:P279* wd:{type_qid} ; wdt:P17 wd:{country} .
  FILTER NOT EXISTS {{ ?item rdfs:label ?l FILTER(LANG(?l) IN ("en", "mul")) }} }}""")
        return sorted({_strip(r["item"]) for r in rows}, key=lambda q: int(q[1:]))

    def country_languages(self, countries: Iterable[str]) -> dict[str, set[str]]:
        """Staat → Wikimedia-Sprachcodes (P424) seiner Amtssprachen (P37)."""
        out: dict[str, set[str]] = defaultdict(set)
        for chunk in _chunks(sorted(set(countries)), 100):
            rows = self.query(f"""
SELECT ?c ?code WHERE {{ VALUES ?c {{ {" ".join(f"wd:{c}" for c in chunk)} }} ?c wdt:P37 ?l . ?l wdt:P424 ?code . }}""")
            for r in rows:
                out[_strip(r["c"])].add(r["code"])
        return dict(out)

    def official_names(self, qids: Iterable[str], lang: str = "en", batch: int = 300) -> dict[str, list[str]]:
        """QID → offizielle Namen (P1448, beste Ränge) in einer Sprache."""
        out: dict[str, list[str]] = defaultdict(list)
        for chunk in _chunks(sorted(set(qids)), batch):
            rows = self.query(f"""
SELECT ?item ?n WHERE {{ VALUES ?item {{ {" ".join(f"wd:{q}" for q in chunk)} }}
  ?item wdt:P1448 ?n . FILTER(LANG(?n) = {_lit(lang)}) }}""")
            for r in rows:
                out[_strip(r["item"])].append(r["n"])
        return dict(out)

    def having_any(self, qids: Iterable[str], props: Iterable[str], batch: int = 300) -> set[str]:
        """Die Items, die mindestens eine der Properties tragen."""
        path = "|".join(f"wdt:{p}" for p in props)  # VALUES ?p { … } ?item ?p ?v liefert bei WDQS nichts
        out: set[str] = set()
        for chunk in _chunks(sorted(set(qids)), batch):
            rows = self.query(f"""
SELECT DISTINCT ?item WHERE {{ VALUES ?item {{ {" ".join(f"wd:{q}" for q in chunk)} }}
  ?item {path} ?v . }}""")
            out |= {_strip(r["item"]) for r in rows}
        return out

    def terms(self, qids: Iterable[str], batch: int = 50) -> dict[str, dict]:
        """Über die Wikidata-API (aktuell): QID → {labels: {sprache: label}, aliases: {sprache: [alias]}}."""
        out: dict[str, dict] = {}
        qids = sorted(set(qids))
        for i, chunk in enumerate(_chunks(qids, batch), 1):
            d = self.client.get_json(config.WIKIDATA_API, params={
                "action": "wbgetentities", "ids": "|".join(chunk), "props": "labels|aliases", "format": "json"})
            for q, e in (d or {}).get("entities", {}).items():
                if "missing" in e:
                    continue
                out[q] = {"labels": {k: x["value"] for k, x in e.get("labels", {}).items()},
                          "aliases": {k: [x["value"] for x in v] for k, v in e.get("aliases", {}).items()}}
            if i % 20 == 0:
                log.info("Bezeichnungen: %d/%d Items", min(i * batch, len(qids)), len(qids))
        return out

    def entities(self, qids: Iterable[str], props: Iterable[str], languages: str = "de|mul",
                 batch: int = 50) -> dict[str, dict]:
        """Über die Wikidata-API (aktuell): QID → {labels, descriptions: {sprache: text},
        claims: {P: [wert]}}. Je Property nur die besten Ränge, ohne beendete Aussagen
        (Qualifikator P582). Gecacht wird nur diese kompakte Form. Wartet bei Drosselung."""
        props = sorted(set(props))

        def slim(d: dict) -> dict:
            if "error" in d:
                raise ValueError(f"Wikidata-API: {d['error'].get('code')}")
            out = {}
            for q, e in d.get("entities", {}).items():
                if "missing" in e:
                    continue
                claims = {}
                for p in props:
                    sts = [s for s in e.get("claims", {}).get(p, []) if s.get("rank") != "deprecated"]
                    if any(s.get("rank") == "preferred" for s in sts):
                        sts = [s for s in sts if s.get("rank") == "preferred"]
                    values = []
                    for s in sts:
                        v = s["mainsnak"].get("datavalue", {}).get("value")
                        if isinstance(v, dict):
                            v = v.get("id") or v.get("time") or v.get("text")
                        # P582 „kein Wert“ heißt: gilt noch
                        ended = any(x.get("snaktype") != "novalue" for x in s.get("qualifiers", {}).get("P582", []))
                        if v and not ended:
                            values.append(v)
                    if values:
                        claims[p] = values
                out[q] = {"labels": {k: x["value"] for k, x in e.get("labels", {}).items()},
                          "descriptions": {k: x["value"] for k, x in e.get("descriptions", {}).items()},
                          "claims": claims}
            return out

        out: dict[str, dict] = {}
        qids = sorted(set(qids))
        for i, chunk in enumerate(_chunks(qids, batch), 1):
            params = {"action": "wbgetentities", "ids": "|".join(chunk), "format": "json",
                      "props": "labels|descriptions|claims", "languages": languages}
            for attempt in range(PATIENT_RETRIES + 1):
                try:
                    out.update(self.client.get_json(config.WIKIDATA_API, params=params, transform=slim,
                                                    cache_tag="slim2:" + ",".join(props)))
                    break
                except SkippedRequest as exc:
                    if attempt == PATIENT_RETRIES:
                        raise
                    pause = min(max(exc.delay, 30.0), PATIENT_MAX_SLEEP)
                    log.warning("%s – warte %g s (%d/%d)", exc, pause, attempt + 1, PATIENT_RETRIES)
                    time.sleep(pause)
            if i % 40 == 0:
                log.info("Items über die API: %d/%d", min(i * batch, len(qids)), len(qids))
        return out

    def labels_of(self, qids: Iterable[str], lang: str = "de", batch: int = 300) -> dict[str, str]:
        """QID → Label in einer Sprache."""
        out: dict[str, str] = {}
        for chunk in _chunks(sorted(set(qids)), batch):
            rows = self.query(f"""
SELECT ?i ?l WHERE {{ VALUES ?i {{ {" ".join(f"wd:{q}" for q in chunk)} }} ?i rdfs:label ?l FILTER(LANG(?l) = {_lit(lang)}) }}""")
            out.update({_strip(r["i"]): r["l"] for r in rows})
        return out

    def country_and_classes(self, qids: Iterable[str], batch: int = 300) -> dict[str, tuple[set[str], set[str]]]:
        """QID → (P17, P31) für nicht aufgelöste Items (ohne P576)."""
        out: dict[str, tuple[set[str], set[str]]] = {}
        for i, chunk in enumerate(_chunks(sorted(set(qids)), batch), 1):
            rows = self.query(f"""
SELECT ?item ?c ?t WHERE {{ VALUES ?item {{ {" ".join(f"wd:{q}" for q in chunk)} }}
  ?item wdt:P17 ?c ; wdt:P31 ?t . FILTER NOT EXISTS {{ ?item wdt:P576 ?e }} }}""")
            for r in rows:
                cs, ts = out.setdefault(_strip(r["item"]), (set(), set()))
                cs.add(_strip(r["c"]))
                ts.add(_strip(r["t"]))
            if i % 20 == 0:
                log.info("P17/P31: %d Pakete", i)
        return out

    def resolve_redirects(self, qids: Iterable[str], batch: int = 200) -> dict[str, str]:
        """QID → Ziel-QID für Weiterleitungen."""
        qids = sorted(set(qids))
        out: dict[str, str] = {}
        for chunk in _chunks(qids, batch):
            rows = self.query(f"""
SELECT ?item ?target WHERE {{ VALUES ?item {{ {" ".join(f"wd:{q}" for q in chunk)} }} ?item owl:sameAs ?target . }}""")
            out.update({_strip(r["item"]): _strip(r["target"]) for r in rows})
        return out
