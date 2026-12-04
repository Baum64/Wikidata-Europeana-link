"""Ergänzungen aus der GND für Items, die schon eine GND (P227) tragen.

Nur wo Wikidata noch nichts hat; Quelle immer S248 GND (Q36578) + Abrufdatum.

- P214 VIAF und P213 ISNI: Wert aus dem GND-Satz, wenn das Item keinen hat und der Wert in
  Wikidata nirgends sonst steht.
- P571 Gründung: nur genaues Jahr (GND start_year), Genauigkeit Jahr. Hat der GND-Satz einen
  Vorgänger (gndo:precedingCorporateBody), ist der Beginn meist das Jahr einer Umbenennung oder
  Neuordnung, nicht der Gründung (ULB Tirol 2007, Vorgänger UB Innsbruck): nur Bericht – außer ein
  Vorgänger hat ein eigenes Item; dann beschreibt das Item die Nachfolge-Organisation. Hat das Item
  Hinweise auf ein Gebäude (P84 Architekt, P1435 Denkmalstatus, P149 Baustil, P31 Bauwerk, das nicht
  zugleich Museum/Bibliothek/Archiv ist), bekommt P571 den Qualifikator P518 = Museum/Bibliothek/Archiv
  (wie in Wikidata üblich: P518 = Q33506 bzw. Q41176 für das Gebäude), damit es nicht als Baujahr
  gelesen wird.
- P571-Nachprüfung (eigene, schon eingespielte Werte: Wert = GND-Jahr, einzige Fundstelle S248 GND,
  ohne Qualifikator): nach denselben Regeln Löschzeilen (Vorgänger) bzw. P518 nachtragen (Gebäude).
- P131 Ort: nur wenn das Item keinen hat und die GND genau einen Ort mit QID nennt. Nennt der Name
  (Item-Label oder GND-Name) einen Ortsteil dieses Ortes, aber nicht den Ort selbst, kein Vorschlag
  („Heimatmuseum Kirchheim“ liegt in Kirchheim, nicht allgemein in Heidelberg).
- P31 Art: der GND-Oberbegriff ersetzt eine allgemeine Klasse (Museum/Bibliothek/Archiv), über
  eine freigegebene Zuordnungstabelle (data/gnd_oberbegriff_p31.csv, Spalte freigegeben = ja).
  Die allgemeine Aussage wird nur entfernt, wenn sie weder Fundstellen noch Qualifikatoren hat.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from .gnd import GND_ITEM
from .normalize import normalize
from .sources.gnd import GndBody

GENERIC = {"Q33506": "Museum", "Q7075": "Bibliothek", "Q166118": "Archiv"}
PROPS = ("P227", "P214", "P213", "P571", "P131", "P31")
BUILDING_PROPS = ("P84", "P1435", "P149")  # Architekt, Denkmalstatus, Baustil
ORG_PART = {"museum": "Q33506", "library": "Q7075", "archive": "Q166118"}  # Wert für P518
ORGANISATION = "Q43229"  # P518, wenn die Art nicht eindeutig ist
PRED_NAME_MIN = 0.8  # Vorgänger-Item zählt nur bei passendem Namen (29.11.: echte ≥ 0,83, falsche 0,42–0,55)
STRUCTURE = "Q811979"  # Bauwerk; P31-Klassen darunter (ohne Museum/Bibliothek/Archiv) → Gebäudehinweis


@dataclass
class Proposal:
    qid: str
    prop: str
    value: str  # Item-ID, Zeichenkette (ohne Anführungszeichen) oder QS-Zeit
    note: str = ""
    remove: str = ""  # P31: zu ersetzende allgemeine Klasse (leer = nur ergänzen)
    action: str = "neu"  # neu | bericht | loeschen | qualifizieren
    qualifiers: str = ""  # QS-Qualifikatoren, z. B. "\tP518\tQ33506"

    def commands(self, date: str) -> list[str]:
        v = f'"{self.value}"' if self.prop in ("P214", "P213") else self.value
        if self.action == "loeschen":
            return [f"-{self.qid}\t{self.prop}\t{v}"]
        if self.action == "qualifizieren":  # Qualifikator an die vorhandene Aussage (ohne neue Fundstelle)
            return [f"{self.qid}\t{self.prop}\t{v}{self.qualifiers}"]
        ref = f"\tS248\t{GND_ITEM}\tS813\t+{date}T00:00:00Z/11"
        out = [f"-{self.qid}\tP31\t{self.remove}"] if self.remove else []
        return out + [f"{self.qid}\t{self.prop}\t{v}{self.qualifiers}{ref}"]


def _values(entity: dict, prop: str) -> list:
    return [s["value"] for s in entity["claims"].get(prop, []) if s["rank"] != "deprecated"]


def _words(text: str) -> str:
    return " " + re.sub(r"[^\w]+", " ", text.casefold()) + " "


def _place_core(place: str) -> str:
    """„Polling (Landkreis Weilheim-Schongau)“ → „Polling“, „Schwarzenberg/Erzgeb.“ → „Schwarzenberg“."""
    return re.split(r"\s*[(/,]", place, maxsplit=1)[0].strip()


def _mentions(names: list[str], place: str) -> bool:
    p = _words(_place_core(place)).strip()
    return bool(p) and any(f" {p} " in _words(n) for n in names)


def id_proposals(entity_qid: str, entity: dict, b: GndBody, owners: dict[str, dict[str, list[str]]]) -> list[Proposal]:
    """P214/P213 aus der GND; `owners` = {P: {wert: [QIDs]}} über ganz Wikidata."""
    out = []
    for prop, raw in (("P214", b.viaf[:1]), ("P213", b.isni[:1])):
        if not raw or _values(entity, prop):
            continue
        v = normalize(prop, raw[0])
        if not v:
            continue
        others = set(owners.get(prop, {}).get(v, [])) - {entity_qid}
        if others:
            out.append(Proposal(entity_qid, prop, v, f"schon an {', '.join(sorted(others))}", action="bericht"))
        else:
            out.append(Proposal(entity_qid, prop, v))
    return out


def predecessor_problem(qid: str, b: GndBody, pred_items: dict[str, list[str]] | None) -> str:
    """Grund, warum der GND-Beginn nicht als Gründung gilt ('' = er gilt). `pred_items`: GND → QIDs."""
    if not b.predecessors:
        return ""
    items = {q for g in b.predecessors for q in (pred_items or {}).get(g, [])}
    if items - {qid}:
        return ""  # Vorgänger hat ein eigenes Item → dieses Item ist die Nachfolge-Organisation
    where = "am selben Item" if qid in items else "ohne eigenes Item"
    return f"GND-Satz mit Vorgänger {', '.join(b.predecessors)} ({where}) – Beginn meist Umbenennung/Neuordnung"


def building_hints(entity: dict, building_classes: set[str] | frozenset = frozenset()) -> list[str]:
    """Hinweise, dass das Item (auch) ein Gebäude beschreibt."""
    out = [p for p in BUILDING_PROPS if _values(entity, p)]
    cls = [c for c in _values(entity, "P31") if c in building_classes]
    return out + ([f"P31 {', '.join(cls)}"] if cls else [])


def org_part(entity: dict, b: GndBody) -> str:
    """P518-Wert für die Organisation: aus der GND-Art, sonst aus der allgemeinen P31, sonst Organisation."""
    kinds = {ORG_PART[t] for t in b.types if t in ORG_PART}
    if len(kinds) == 1:
        return kinds.pop()
    generic = {c for c in _values(entity, "P31") if c in GENERIC}
    return generic.pop() if len(generic) == 1 else ORGANISATION


def inception_proposal(qid: str, entity: dict, b: GndBody, pred_items: dict[str, list[str]] | None = None,
                       building_classes: set[str] | frozenset = frozenset()) -> Proposal | None:
    if not b.start_year or _values(entity, "P571"):
        return None
    value, note = f"+{b.start_year:04d}-00-00T00:00:00Z/9", f"GND: {b.period_raw or b.established}"
    if why := predecessor_problem(qid, b, pred_items):
        return Proposal(qid, "P571", value, f"{note}; {why}", action="bericht")
    if hints := building_hints(entity, building_classes):
        return Proposal(qid, "P571", value, f"{note}; Gebäudehinweise: {', '.join(hints)}",
                        qualifiers=f"\tP518\t{org_part(entity, b)}")
    return Proposal(qid, "P571", value, note)


def own_inception(statements: list[dict], b: GndBody) -> dict | None:
    """Die von uns eingespielte P571-Aussage (Wikidata-JSON) für den GND-Beginn: Wert = Jahr, Genauigkeit
    Jahr, ohne Qualifikator, genau eine Fundstelle mit P248 = GND (und höchstens P813)."""
    if not b.start_year:
        return None
    want = f"+{b.start_year:04d}-00-00T00:00:00Z"
    for st in statements:
        v = st.get("mainsnak", {}).get("datavalue", {}).get("value", {})
        refs = st.get("references", [])
        if not isinstance(v, dict) or v.get("time") != want or v.get("precision") != 9 or st.get("qualifiers"):
            continue
        if len(refs) != 1 or set(refs[0].get("snaks", {})) - {"P248", "P813"}:
            continue
        src = [x.get("datavalue", {}).get("value", {}).get("id") for x in refs[0]["snaks"].get("P248", [])]
        if src == [GND_ITEM] and st.get("rank") != "deprecated":
            return st
    return None


def inception_review(qid: str, entity: dict, statements: list[dict], b: GndBody,
                     pred_items: dict[str, list[str]] | None, building_classes: set[str] | frozenset) -> Proposal | None:
    """Nachprüfung einer eingespielten GND-P571 (`statements` = P571 im Wikidata-JSON): loeschen bei
    Vorgänger, qualifizieren (P518) bei Gebäudehinweisen, sonst None."""
    if own_inception(statements, b) is None:
        return None
    value, note = f"+{b.start_year:04d}-00-00T00:00:00Z/9", f"GND: {b.period_raw or b.established}"
    if why := predecessor_problem(qid, b, pred_items):
        return Proposal(qid, "P571", value, f"{note}; {why}", action="loeschen")
    if hints := building_hints(entity, building_classes):
        return Proposal(qid, "P571", value, f"{note}; Gebäudehinweise: {', '.join(hints)}", action="qualifizieren",
                        qualifiers=f"\tP518\t{org_part(entity, b)}")
    return None


def place_proposal(qid: str, entity: dict, b: GndBody, districts: dict[str, set[str]]) -> Proposal | None:
    """P131 aus dem einzigen GND-Ort; Ortsteil im Namen (ohne den Ort selbst) → Bericht."""
    if _values(entity, "P131"):
        return None
    places = {p["qid"]: p.get("name", "") for p in b.places if p.get("qid")}
    if len(places) != 1:
        return None
    pq, pname = next(iter(places.items()))
    names = list(entity["labels"].values()) + [b.name, *b.variants]
    if not _mentions(names, pname):
        core = _place_core(pname).casefold()
        hit = sorted(d for d in districts.get(pq, ())
                     if len(d) >= 4 and _place_core(d).casefold() != core and _mentions(names, d))
        if hit:
            return Proposal(qid, "P131", pq, f"Ortsteil im Namen: {', '.join(hit)} (GND-Ort {pname})", action="bericht")
    return Proposal(qid, "P131", pq, f"GND-Ort {pname}")


# --- P31 über die Zuordnungstabelle ----------------------------------------------------
MAP_COLUMNS = ["oberbegriff", "anzahl", "anzahl_Q183", "anzahl_Q40", "anzahl_Q39", "qid", "wurzel", "alternativen",
               "freigegeben"]


def load_class_map(path: Path) -> tuple[dict[str, str], dict[str, str], dict[str, dict]]:
    """(Oberbegriff → Klassen-QID, Klassen-QID → Wurzel) nur für freigegebene Zeilen, dazu alle Zeilen."""
    if not path.exists():
        return {}, {}, {}
    with path.open(encoding="utf-8") as fh:
        rows = {r["oberbegriff"]: r for r in csv.DictReader(fh, delimiter=";")}
    ok = {t: r for t, r in rows.items()
          if r.get("qid") and r.get("wurzel") in GENERIC and r.get("freigegeben", "").strip().casefold() in ("ja", "x", "1")}
    return {t: r["qid"] for t, r in ok.items()}, {r["qid"]: r["wurzel"] for r in ok.values()}, rows


def write_class_map(path: Path, rows: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=MAP_COLUMNS, delimiter=";")
        w.writeheader()
        for r in sorted(rows.values(), key=lambda r: -int(r.get("anzahl") or 0)):
            w.writerow({k: r.get(k, "") for k in MAP_COLUMNS})


def class_proposal(qid: str, entity: dict, b: GndBody, class_map: dict[str, str],
                   class_root: dict[str, str]) -> Proposal | None:
    """Erster GND-Oberbegriff mit freigegebener Klasse ersetzt die passende allgemeine P31-Aussage."""
    sts = [s for s in entity["claims"].get("P31", []) if s["rank"] != "deprecated"]
    if not sts or any(s["value"] not in GENERIC for s in sts):
        return None  # schon spezifisch oder gemischt (z. B. Gebäude + Museum) → nicht anfassen
    for term in b.broader:
        c = class_map.get(term)
        if not c:
            continue
        root = class_root.get(c)
        target = next((s for s in sts if s["value"] == root), None)
        if target is None:
            continue  # Oberbegriff passt nicht zur Art (z. B. Archiv-Begriff an einem Museum)
        if target["refs"] or target["quals"]:
            return Proposal(qid, "P31", c, f"{term}; {GENERIC[root]} bleibt (hat Fundstellen/Qualifikatoren)")
        return Proposal(qid, "P31", c, f"{term} ersetzt {GENERIC[root]}", remove=root)
    return None
