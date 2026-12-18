"""Property- und QID-Prüfung beim Start (`scientists props`).

- Je Property: Datentyp und Label live lesen. Weicht der Datentyp ab → Abbruch (Zweck unklar).
  Weicht nur das Label ab → melden; der Nutzer entscheidet (ACCEPTED_LABELS).
- Constraints (P2302) je Property lesen: Subjekt-/Werttyp, erlaubte Qualifikatoren, Einzelwert u. a.
  Für die geplanten Qualifikatoren (QUALIFIER_PLAN) wird geprüft, ob sie erlaubt sind.
- Jede im Code oder Profil stehende QID auflösen (Label, Beschreibung) → NOTIZEN.md.

Die Prüflogik (ohne Netz) ist getestet; das Laden steht in `fetch_*`.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from .. import config
from ..http import CachedClient

log = logging.getLogger(__name__)

# Erwartete Labels (aus der Aufgabenstellung, aus dem Gedächtnis notiert) und Datentypen
EXPECTED: dict[str, tuple[str, str]] = {
    # Person
    "P31": ("instance of", "wikibase-item"), "P21": ("sex or gender", "wikibase-item"),
    "P27": ("country of citizenship", "wikibase-item"), "P569": ("date of birth", "time"),
    "P570": ("date of death", "time"), "P19": ("place of birth", "wikibase-item"),
    "P20": ("place of death", "wikibase-item"), "P106": ("occupation", "wikibase-item"),
    "P101": ("field of work", "wikibase-item"),
    # Linien
    "P69": ("educated at", "wikibase-item"), "P512": ("academic degree", "wikibase-item"),
    "P1026": ("doctoral thesis", "wikibase-item"), "P184": ("doctoral advisor", "wikibase-item"),
    "P185": ("doctoral student", "wikibase-item"), "P1066": ("student of", "wikibase-item"),
    "P802": ("student", "wikibase-item"),
    # Laufbahn
    "P108": ("employer", "wikibase-item"), "P1416": ("affiliation", "wikibase-item"),
    "P39": ("position held", "wikibase-item"), "P937": ("work location", "wikibase-item"),
    "P551": ("residence", "wikibase-item"), "P463": ("member of", "wikibase-item"),
    "P166": ("award received", "wikibase-item"),
    # Wirken
    "P800": ("notable work", "wikibase-item"), "P61": ("discoverer or inventor", "wikibase-item"),
    "P575": ("time of discovery or invention", "time"), "P138": ("named after", "wikibase-item"),
    "P50": ("author", "wikibase-item"), "P485": ("archives at", "wikibase-item"),
    # Kennungen
    "P227": ("GND ID", "external-id"), "P214": ("VIAF cluster ID", "external-id"),
    "P496": ("ORCID iD", "external-id"), "P549": ("Mathematics Genealogy Project ID", "external-id"),
    "P1153": ("Scopus author ID", "external-id"), "P10283": ("OpenAlex ID", "external-id"),
    "P7902": ("Deutsche Biographie (GND) ID", "external-id"), "P7704": ("Europeana entity", "external-id"),
    "P13081": ("DDB institution ID", "external-id"), "P791": ("ISIL", "external-id"),
    "P6782": ("ROR ID", "external-id"),
    # Institutionen
    "P571": ("inception", "time"), "P576": ("dissolved", "time"), "P17": ("country", "wikibase-item"),
    "P131": ("located in the administrative territorial entity", "wikibase-item"),
    "P159": ("headquarters location", "wikibase-item"), "P625": ("coordinate location", "globe-coordinate"),
    "P112": ("founded by", "wikibase-item"), "P1037": ("director/manager", "wikibase-item"),
    "P361": ("part of", "wikibase-item"), "P527": ("has part(s)", "wikibase-item"),
    "P749": ("parent organization", "wikibase-item"), "P355": ("subsidiary", "wikibase-item"),
    "P1365": ("replaces", "wikibase-item"), "P1366": ("replaced by", "wikibase-item"),
    "P2868": ("subject has role", "wikibase-item"), "P518": ("applies to part", "wikibase-item"),
    "P856": ("official website", "url"),
    # Belege und Qualifikatoren
    "P248": ("stated in", "wikibase-item"), "P854": ("reference URL", "url"), "P813": ("retrieved", "time"),
    "P304": ("page(s)", "string"), "P1810": ("subject named as", "string"), "P580": ("start time", "time"),
    "P582": ("end time", "time"), "P585": ("point in time", "time"), "P1545": ("series ordinal", "string"),
    # intern: Sperrliste und Constraint-Lesen
    "P8274": ("living people protection class", "wikibase-item"),
    "P2302": ("property constraint", "wikibase-item"), "P2308": ("class", "wikibase-item"),
    "P2309": ("relation", "wikibase-item"), "P2306": ("property", "wikibase-property"),
    "P2305": ("item of property constraint", "wikibase-item"), "P2316": ("constraint status", "wikibase-item"),
    "P5314": ("property scope", "wikibase-item"),
    # nie erzeugt (privacy.NEVER) – nur zur Prüfung der Nummern
    "P172": ("ethnic group", "wikibase-item"), "P140": ("religion or worldview", "wikibase-item"),
    "P91": ("sexual orientation", "wikibase-item"), "P102": ("member of political party", "wikibase-item"),
}

# Labelabweichungen, die der Nutzer bestätigt hat (P → aktuelles en-Label), Entscheidung 07.12.2026.
# P1026 nur mit Items von Dissertationen verwenden (das Label ist allgemeiner: „academic thesis“).
ACCEPTED_LABELS: dict[str, str] = {
    "P1026": "academic thesis", "P576": "dissolved, abolished or demolished", "P112": "founder",
    "P749": "parent organization or unit", "P355": "child organization or unit",
}

# Constraint-Arten (live aufgelöst 07.12.2026, siehe NOTIZEN.md)
CONSTRAINT_TYPES = {
    "Q21510851": "allowed qualifiers constraint", "Q21503250": "subject type constraint",
    "Q21510865": "value-type constraint", "Q53869507": "property scope constraint",
    "Q19474404": "single-value constraint", "Q52060874": "single-best-value constraint",
    "Q21502838": "conflicts-with constraint", "Q21510859": "one-of constraint", "Q52558054": "none-of constraint",
    "Q25796498": "contemporary constraint", "Q54554025": "citation-needed constraint",
    "Q21510856": "required qualifier constraint", "Q21502404": "format constraint",
    "Q21502410": "distinct-values constraint", "Q21503247": "item-requires-statement constraint",
    "Q21510864": "value-requires-statement constraint", "Q21510855": "inverse constraint",
    "Q52004125": "allowed-entity-types constraint", "Q21510854": "difference-within-range constraint",
    "Q21510860": "range constraint",
}
ALLOWED_QUALIFIERS = "Q21510851"

# Welche Qualifikatoren das Werkzeug an welcher Hauptaussage setzen will
QUALIFIER_PLAN: dict[str, list[str]] = {
    "P108": ["P580", "P582", "P1810"], "P69": ["P580", "P582", "P512"], "P463": ["P580", "P582"],
    "P39": ["P580", "P582"], "P27": ["P580", "P582"], "P1416": ["P580", "P582"], "P937": ["P580", "P582"],
    "P166": ["P585", "P1027"], "P101": ["P580", "P582"], "P227": ["P580", "P582", "P2868"],
    "P571": ["P518"], "P576": ["P518"], "P1037": ["P580", "P582"], "P112": [],
    "P485": [], "P61": [], "P800": [], "P184": [], "P1066": [], "P7704": [],
}

# QIDs, die im Code stehen (Fundstellen, Rollen, Klassen); Profil-QIDs kommen aus profile.annotated_qids
CODE_QIDS: dict[str, str] = {
    "Q5": "human",
    "Q234110": "Europeana",
    "Q621630": "Deutsche Digitale Bibliothek",
    "Q36578": "Integrated Authority File",
    "Q28657655": "directory of German Library Codes",
    "Q29569274": "former name",
    "Q44597997": "property likely to be challenged",
    "Q3024240": "historical country",
    "Q3624078": "sovereign state",
    "Q46": "Europe",
    "Q708038": "Kaiser Wilhelm Society",  # institutions.KWG (P749 der Kaiser-Wilhelm-Institute)
    "Q104599609": "GEPRIS Historisch",
    "Q1228663": "Sächsische Biografie",
    "Q110235640": "Research Organisation Registry",  # institutions.ROR_ITEM (S248 für P6782, laut P9073)
    **{q: n for q, n in CONSTRAINT_TYPES.items()},
}


@dataclass
class PropCheck:
    prop: str
    expected_label: str
    expected_type: str
    label_en: str = ""
    label_de: str = ""
    description_en: str = ""
    datatype: str = ""
    status: str = "ok"           # ok | label_abweichung | datentyp_abweichung | fehlt
    constraints: list[dict] = field(default_factory=list)
    qualifier_issues: list[str] = field(default_factory=list)

    @property
    def fatal(self) -> bool:
        return self.status in ("datentyp_abweichung", "fehlt")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\s*/\s*", "/", s.strip().lower()))


def check_property(prop: str, entity: dict | None) -> PropCheck:
    exp_label, exp_type = EXPECTED[prop]
    pc = PropCheck(prop, exp_label, exp_type)
    if not entity or "missing" in entity:
        pc.status = "fehlt"
        return pc
    labels = entity.get("labels", {})
    pc.label_en = labels.get("en", {}).get("value", "")
    pc.label_de = labels.get("de", {}).get("value", "")
    pc.description_en = entity.get("descriptions", {}).get("en", {}).get("value", "")
    pc.datatype = entity.get("datatype", "")
    pc.constraints = parse_constraints(entity.get("claims", {}))
    if pc.datatype != exp_type:
        pc.status = "datentyp_abweichung"
    elif _norm(pc.label_en) != _norm(exp_label) and ACCEPTED_LABELS.get(prop) != pc.label_en:
        pc.status = "label_abweichung"
    return pc


def _ids(snaks: list[dict]) -> list[str]:
    out = []
    for s in snaks:
        v = (s.get("datavalue") or {}).get("value")
        if isinstance(v, dict) and v.get("id"):
            out.append(v["id"])
        elif s.get("snaktype") in ("novalue", "somevalue"):
            out.append(s["snaktype"])
    return out


def parse_constraints(claims: dict) -> list[dict]:
    """P2302-Aussagen → [{type, name, classes, relation, properties, items, status}] (ohne veraltete)."""
    out = []
    for st in claims.get("P2302", []):
        if st.get("rank") == "deprecated":
            continue
        ctype = ((st.get("mainsnak") or {}).get("datavalue") or {}).get("value", {}).get("id", "")
        q = st.get("qualifiers", {})
        out.append({
            "type": ctype, "name": CONSTRAINT_TYPES.get(ctype, ctype),
            "classes": _ids(q.get("P2308", [])), "relation": _ids(q.get("P2309", [])),
            "properties": _ids(q.get("P2306", [])), "items": _ids(q.get("P2305", [])),
            "scope": _ids(q.get("P5314", [])), "status": _ids(q.get("P2316", [])),
        })
    return out


def allowed_qualifiers(constraints: list[dict]) -> set[str] | None:
    """Erlaubte Qualifikatoren laut Constraint; None = keine Beschränkung."""
    allowed = [c for c in constraints if c["type"] == ALLOWED_QUALIFIERS]
    if not allowed:
        return None
    return {p for c in allowed for p in c["properties"]}


def qualifier_issues(prop: str, constraints: list[dict]) -> list[str]:
    allowed = allowed_qualifiers(constraints)
    if allowed is None:
        return []
    return [q for q in QUALIFIER_PLAN.get(prop, []) if q not in allowed]


def check_qid(qid: str, expected: str, entity: dict | None) -> tuple[str, str, str, str]:
    """→ (status, label_en, label_de, description_en). Status ok | name_abweichung | fehlt | weiterleitung.

    `expected` darf mehrere Namen enthalten, getrennt mit „ / “ (z. B. „metallurgist / Metallurg“);
    einer davon muss dem en- oder de-Label gleichen. Leere Erwartung → nur auflösen."""
    if not entity or "missing" in entity:
        return "fehlt", "", "", ""
    if entity.get("id") and entity["id"] != qid:
        return "weiterleitung", entity["id"], "", ""
    en = entity.get("labels", {}).get("en", {}).get("value", "")
    de = entity.get("labels", {}).get("de", {}).get("value", "")
    desc = entity.get("descriptions", {}).get("en", {}).get("value", "")
    # ganzer Name oder Name ohne Klammerzusatz („Metallurg (Hüttenwesen)“)
    names = {_norm(x) for x in re.split(r"\s+/\s+", expected) if x.strip()}
    names |= {_norm(x) for x in re.split(r"\s+/\s+", expected.split("(")[0]) if x.strip()}
    if names and not names & {_norm(en), _norm(de)}:
        return "name_abweichung", en, de, desc
    return "ok", en, de, desc


# --- Laden (Netz) ---------------------------------------------------------------------------------
def fetch_entities(client: CachedClient, ids: list[str], props: str, languages: str = "en|de") -> dict[str, dict]:
    out: dict[str, dict] = {}
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        d = client.get_json(config.WIKIDATA_API, params={
            "action": "wbgetentities", "ids": "|".join(chunk), "props": props,
            "languages": languages, "format": "json"})
        for key, e in d.get("entities", {}).items():
            out[key] = e
        # Weiterleitungen: die API liefert das Ziel unter der alten ID mit anderem "id"
    return out


def run_checks(client: CachedClient, profile_qids: dict[str, str]) -> tuple[list[PropCheck], list[tuple]]:
    ents = fetch_entities(client, list(EXPECTED), "labels|descriptions|datatype|claims")
    checks = []
    for p in EXPECTED:
        pc = check_property(p, ents.get(p))
        pc.qualifier_issues = qualifier_issues(p, pc.constraints)
        checks.append(pc)
    wanted = {**CODE_QIDS, **profile_qids}
    qents = fetch_entities(client, sorted(wanted, key=lambda q: (q[0], int(q[1:]))), "labels|descriptions")
    qrows = []
    for q in sorted(wanted, key=lambda q: (q[0], int(q[1:]))):
        status, en, de, desc = check_qid(q, wanted[q], qents.get(q))
        qrows.append((q, wanted[q], status, en, de, desc))
    return checks, qrows
