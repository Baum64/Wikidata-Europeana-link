"""Bedeutung der GND-Zeitangaben einer Körperschaft → Wikidata. Ohne Netz und getestet.

Ein GND-Satz einer Körperschaft beschreibt eine NAMENSPHASE einer Organisation – nie ein Gebäude
und nicht automatisch die ganze Einrichtung. Bei Umbenennung legt die GND einen neuen Satz an und
verknüpft beide (Vorgänger/Nachfolger); ein Umzug allein erzeugt keinen neuen Satz. Jedes Datum wird
deshalb nach der Stellung des Satzes in seiner Kette gedeutet.

Beginn eines Satzes (start_kind):
  gruendung      kein Vorgänger                       → P571 (strenge Bedingungen → neu, sonst pruefen)
  umbenennung    genau ein Vorgänger, der nur diesen Nachfolger hat → kein P571 (nur P580 an P227)
  fusion         mehrere Vorgänger                    → P571 + P1365 je Vorgänger, nur wenn alle Vorgänger
                                                        ein eigenes Item mit passendem Namen haben (pruefen)
  ausgliederung  der Vorgänger hat mehrere Nachfolger → P571 + P807, Bedingung wie bei fusion (pruefen)
Ende eines Satzes (end_kind):
  aufloesung     kein Nachfolger                      → P576 (neu, wenn P571 = GND-Beginn; sonst pruefen)
  umbenennung    genau ein Nachfolger, der nur diesen Vorgänger hat → kein P576 (nur P582 an P227;
                                                        frühere GND am selben Item: P2868 „früherer Name“)
  aufgegangen    der Nachfolger hat mehrere Vorgänger (Fusion) → P576 + P1366, nur mit Nachfolger-Item
  teilung        mehrere Nachfolger                   → P576 + P1366 je Nachfolger, nur mit Nachfolger-Items
Ungenaue Daten (19XX, ca., ohne Jahr) und mehrere Zeiträume (Wiedereröffnung, „ / “) → nur Bericht.

Strenge Bedingungen für P571 neu (Exploration 05.12.2026, DE/AT/CH, n = 446: 76 % gleich einer
unabhängig belegten P571, 81 % ±1 Jahr; ohne Gebäudehinweis 81 %/85 %; übrige Fälle nur 66 %):
kein Nachfolger, das Item trägt nur diese GND, der Freitext deutet nicht auf ältere Wurzeln hin
(HISTORY_CUE), einfacher Zeitraum. Beginn eines Satzes mit Vorgänger = P571 nur in 19 % (n = 457).

Gebäude: Ein GND-Satz einer Körperschaft beschreibt nie das Gebäude. Hat das Item Gebäudehinweise
(P84, P1435, P149, P31 Bauwerk ohne Museum/Bibliothek/Archiv), bekommt P571/P576 P518 = Museum/
Bibliothek/Archiv (in Wikidata üblich: P518 = Q33506 bzw. Q41176 für das Gebäude).

Fundstelle immer S248 GND + S227 (GND-ID des Satzes, also der Namensphase) + S813.
Eigene, schon eingespielte Aussagen (einzige Fundstelle S248 GND, ggf. mit S227/S813) werden nach
denselben Regeln nachgeprüft: Umbenennungs- bzw. Fusionsjahre als P571 und Umbenennungsjahre als P576
→ löschen; P571 an Items mit Gebäudehinweisen ohne P518 → P518 nachtragen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .orgs import names_match
from .sources.gnd import GndBody

GND_ITEM = "Q36578"
FORMER_NAME = "Q29569274"  # „früherer Name“ – P2868 an der P227 einer abgelösten Namensphase
NAME_MIN = 0.8  # Nachbar-Item zählt nur bei passendem Namen (29.11.: echte ≥ 0,83, falsche 0,42–0,55)
BUILDING_PROPS = ("P84", "P1435", "P149")  # Architekt, Denkmalstatus, Baustil
GENERIC = {"Q33506": "Museum", "Q7075": "Bibliothek", "Q166118": "Archiv"}
ORG_PART = {"museum": "Q33506", "library": "Q7075", "archive": "Q166118"}  # Wert für P518
ORGANISATION = "Q43229"
STRUCTURE = "Q811979"  # Bauwerk
# Freitext, der auf ältere Wurzeln, Umbenennung oder Eröffnung statt Gründung deutet (NFC, ohne Groß/klein)
HISTORY_CUE = re.compile(
    r"(?:gegr\.|gegründet|gründung|errichtet|entstand)\D{0,30}?(1[0-9]{3}|20[0-2][0-9])|umbenann|umbenennung|"
    r"hervorgegangen|ehemals|als .{0,40}gegr|nachfolge|fusion|zusammen|ursprüng|anfänge|begonnen|vorläufer|"
    r"neugründung|wiedergründung|eröffne|seit \d{4}", re.I)
MOVE_CUE = re.compile(r"umzug|umgezogen|verlegt|verlegung|übersied|neuer standort", re.I)

# Art von Beginn und Ende
GRUENDUNG, UMBENENNUNG, FUSION, AUSGLIEDERUNG = "gruendung", "umbenennung", "fusion", "ausgliederung"
AUFLOESUNG, AUFGEGANGEN, TEILUNG = "aufloesung", "aufgegangen", "teilung"
UNGENAU, MEHRERE, OFFEN = "ungenau", "mehrere_zeitraeume", "offen"
# Aktionen
NEU, PRUEFEN, BERICHT, LOESCHEN, QUALIFIZIEREN = "neu", "pruefen", "bericht", "loeschen", "qualifizieren"
LOESCHEN_PRUEFEN = "loeschen_pruefen"  # Löschzeile, aber auskommentiert


@dataclass
class Proposal:
    qid: str
    prop: str
    value: str  # QS-Form: Zeit (+1983-00-00T00:00:00Z/9), Item-ID oder "Zeichenkette"
    action: str  # neu | pruefen | bericht | loeschen | qualifizieren
    rule: str  # z. B. P571:gruendung, P227:zeitraum, P576:umbenennung
    gnd: str = ""  # GND-ID des Satzes (S227)
    qualifiers: str = ""  # QS-Qualifikatoren, z. B. "\tP518\tQ33506"
    note: str = ""

    def commands(self, date: str) -> list[str]:
        if self.action in (LOESCHEN, LOESCHEN_PRUEFEN):
            return [f"-{self.qid}\t{self.prop}\t{self.value}"]
        if self.action == QUALIFIZIEREN:  # Qualifikator an die vorhandene Aussage, ohne neue Fundstelle
            return [f"{self.qid}\t{self.prop}\t{self.value}{self.qualifiers}"]
        if self.action == BERICHT:
            return []
        ref = f"\tS248\t{GND_ITEM}" + (f'\tS227\t"{self.gnd}"' if self.gnd else "") + f"\tS813\t+{date}T00:00:00Z/11"
        return [f"{self.qid}\t{self.prop}\t{self.value}{self.qualifiers}{ref}"]


@dataclass
class Context:
    """Was die Regeln über Wikidata wissen müssen."""

    holders: dict[str, list[str]] = field(default_factory=dict)  # GND → QIDs mit dieser P227 (nicht deprecated)
    labels: dict[str, list[str]] = field(default_factory=dict)  # QID → Labels (für die Namensprüfung)
    building_classes: set[str] = field(default_factory=set)
    current_year: int = 9999


def year_value(y: int) -> str:
    return f"+{y:04d}-00-00T00:00:00Z/9"


# --- Art von Beginn und Ende -------------------------------------------------------------
def start_kind(b: GndBody) -> str:
    if " / " in b.period_raw:
        return MEHRERE
    if b.start_year is None:
        return UNGENAU
    if not b.predecessors:
        return GRUENDUNG
    if len(b.predecessors) > 1:
        return FUSION
    if b.neighbors.get(b.predecessors[0], {}).get("succs", 1) > 1:
        return AUSGLIEDERUNG
    return UMBENENNUNG


def end_kind(b: GndBody) -> str:
    if " / " in b.period_raw:
        return MEHRERE
    if b.end_year is None:
        return UNGENAU if b.closed else OFFEN
    if not b.successors:
        return AUFLOESUNG
    if len(b.successors) > 1:
        return TEILUNG
    if b.neighbors.get(b.successors[0], {}).get("preds", 1) > 1:
        return AUFGEGANGEN
    return UMBENENNUNG


def history_cue(b: GndBody) -> str:
    """Erster Freitext-Hinweis auf ältere Wurzeln; „gegründet 1975“ bei GND-Beginn 1975 bestätigt nur."""
    for m in HISTORY_CUE.finditer(b.history or ""):
        if not (m.group(1) and b.start_year and int(m.group(1)) == b.start_year):
            return m.group(0)
    return ""


def neighbor_items(qid: str, gnd: str, b: GndBody, ctx: Context) -> list[str]:
    """Andere Items mit der GND des Nachbarsatzes, deren Name zu ihm passt (falsche P227 kommen vor:
    GND 10192-8 „UB Innsbruck“ an Q114588747 „Bibliothek des Ferdinandeums“)."""
    n = b.neighbors.get(gnd, {})
    names = [x for x in (n.get("name"), *n.get("names", [])) if x]
    return [q for q in ctx.holders.get(gnd, []) if q != qid and names
            and names_match(names, ctx.labels.get(q, []))[1] >= NAME_MIN]


# --- Wikidata-Aussagen (wbgetentities-JSON) -------------------------------------------------
def _snak_value(snak: dict):
    v = snak.get("datavalue", {}).get("value")
    if isinstance(v, dict):
        return v.get("id") or v.get("time") or v
    return v


def statements(claims: dict, prop: str, deprecated: bool = False) -> list[dict]:
    return [s for s in claims.get(prop, []) if deprecated or s.get("rank") != "deprecated"]


def values(claims: dict, prop: str) -> list:
    return [_snak_value(s["mainsnak"]) for s in statements(claims, prop)]


def years(claims: dict, prop: str) -> set[int]:
    out = set()
    for v in values(claims, prop):
        m = re.match(r"[+-](\d{4})", v) if isinstance(v, str) else None
        if m:
            out.add(int(m.group(1)))
    return out


def is_own(st: dict) -> bool:
    """Von uns: genau eine Fundstelle S248 GND (höchstens mit S227/S813), keine Qualifikatoren außer P518."""
    refs = st.get("references", [])
    if len(refs) != 1 or set(refs[0].get("snaks", {})) - {"P248", "P227", "P813"}:
        return False
    if set(st.get("qualifiers", {})) - {"P518"}:
        return False
    return [_snak_value(x) for x in refs[0]["snaks"].get("P248", [])] == [GND_ITEM]


def building_hints(claims: dict, building_classes: set[str]) -> list[str]:
    out = [p for p in BUILDING_PROPS if statements(claims, p)]
    cls = [c for c in values(claims, "P31") if c in building_classes]
    return out + ([f"P31 {', '.join(cls)}"] if cls else [])


def org_part(claims: dict, b: GndBody) -> str:
    kinds = {ORG_PART[t] for t in b.types if t in ORG_PART}
    if len(kinds) == 1:
        return kinds.pop()
    generic = {c for c in values(claims, "P31") if c in GENERIC}
    return generic.pop() if len(generic) == 1 else ORGANISATION


# --- Regeln je Item ------------------------------------------------------------------------
def p227_qualifiers(qid: str, claims: dict, bodies: list[GndBody], ctx: Context) -> list[Proposal]:
    """Zeitraum der Namensphase (P580/P582) und P2868 „früherer Name“ an der P227-Aussage. Nur wenn die
    GND an genau diesem Item steht, genau eine nicht-deprecated Aussage hat und der Qualifikator fehlt."""
    on_item = {b.gnd for b in bodies}
    out = []
    for b in bodies:
        sts = [s for s in statements(claims, "P227") if _snak_value(s["mainsnak"]) == b.gnd]
        if len(sts) != 1 or ctx.holders.get(b.gnd, [qid]) != [qid] or " / " in b.period_raw:
            continue
        have = sts[0].get("qualifiers", {})
        start, end = b.start_year, b.end_year
        if (start and end and start > end) or (start and start > ctx.current_year) or (end and end > ctx.current_year):
            continue
        quals, notes = "", []
        if start and "P580" not in have:
            quals += f"\tP580\t{year_value(start)}"
        if end and "P582" not in have:
            quals += f"\tP582\t{year_value(end)}"
        roles = [_snak_value(x) for x in have.get("P2868", [])]
        if end_kind(b) == UMBENENNUNG and b.successors[0] in on_item and FORMER_NAME not in roles:
            quals += f"\tP2868\t{FORMER_NAME}"
            notes.append(f"abgelöst durch {b.successors[0]} am selben Item")
        if quals:
            out.append(Proposal(qid, "P227", f'"{b.gnd}"', QUALIFIZIEREN, "P227:zeitraum", b.gnd, quals,
                                "; ".join(notes)))
    return out


def inception(qid: str, claims: dict, bodies: list[GndBody], all_gnd: list[str], ctx: Context) -> list[Proposal]:
    """P571 (und bei Fusion/Ausgliederung P1365/P807), nur wenn das Item keine P571 hat (gleich welcher Rang)."""
    if statements(claims, "P571", deprecated=True):
        return []
    if len(bodies) != 1:
        if any(start_kind(b) == GRUENDUNG for b in bodies):
            starts = ", ".join(f"{b.gnd} {b.start_year}" for b in bodies if b.start_year)
            return [Proposal(qid, "P571", "", BERICHT, "P571:mehrere_gnd", note=f"mehrere GND am Item ({starts}) – "
                             "früheste ist nur in 39 % die Gründung")]
        return []
    b = bodies[0]
    if ctx.holders.get(b.gnd, [qid]) != [qid] or (b.start_year or 0) > ctx.current_year:
        return []
    kind = start_kind(b)
    hints = building_hints(claims, ctx.building_classes)
    quals = f"\tP518\t{org_part(claims, b)}" if hints else ""
    hint_note = f"Gebäudehinweise: {', '.join(hints)} → P518" if hints else ""
    if kind == GRUENDUNG:
        why = []
        if b.successors:
            why.append("Satz hat Nachfolger")
        if len(all_gnd) > 1:
            why.append(f"Item trägt weitere GND ({', '.join(g for g in all_gnd if g != b.gnd)})")
        if cue := history_cue(b):
            why.append(f"Freitext: „{cue}“")
        note = "; ".join([*why, *([hint_note] if hint_note else [])])
        return [Proposal(qid, "P571", year_value(b.start_year), PRUEFEN if why else NEU, "P571:gruendung", b.gnd,
                         quals, note)]
    if kind == UMBENENNUNG:
        return [Proposal(qid, "P571", year_value(b.start_year), BERICHT, "P571:umbenennung", b.gnd,
                         note=f"Beginn = Umbenennung (Vorgänger {b.predecessors[0]} "
                              f"„{b.neighbors.get(b.predecessors[0], {}).get('name', '')}“) – kein Gründungsjahr")]
    if kind in (FUSION, AUSGLIEDERUNG):
        rel = "P1365" if kind == FUSION else "P807"
        found = {p: neighbor_items(qid, p, b, ctx) for p in b.predecessors}
        if all(len(v) == 1 for v in found.values()):
            note = f"{kind}: Vorgänger " + ", ".join(f"{p} → {v[0]}" for p, v in found.items())
            out = [Proposal(qid, "P571", year_value(b.start_year), PRUEFEN, f"P571:{kind}", b.gnd, quals,
                            "; ".join(x for x in (note, hint_note) if x))]
            out += [Proposal(qid, rel, v[0], PRUEFEN, f"{rel}:{kind}", b.gnd, note=f"Vorgänger-GND {p}")
                    for p, v in found.items()]
            return out
        missing = [p for p, v in found.items() if len(v) != 1]
        return [Proposal(qid, "P571", year_value(b.start_year), BERICHT, f"P571:{kind}", b.gnd,
                         note=f"{kind}: Vorgänger ohne (eindeutiges) eigenes Item: {', '.join(missing)} – "
                              "das Item setzt dann meist einen Vorgänger fort (nur 38 % gleich)")]
    if kind == MEHRERE:
        return [Proposal(qid, "P571", "", BERICHT, "P571:mehrere_zeitraeume", b.gnd, note=f"GND: {b.period_raw}")]
    return []


def dissolution(qid: str, claims: dict, bodies: list[GndBody], all_gnd: list[str], ctx: Context) -> list[Proposal]:
    """P576 (und P1366), nur wenn das Item keine P576 hat und alle seine GND-Sätze abgeschlossen sind."""
    if statements(claims, "P576", deprecated=True) or not bodies or not all(b.closed for b in bodies):
        return []
    on_item = {b.gnd for b in bodies}
    last = [b for b in bodies if not set(b.successors) & on_item]  # jüngste Namensphase(n) am Item
    if len(last) != 1:
        return []
    b = last[0]
    if ctx.holders.get(b.gnd, [qid]) != [qid]:
        return []
    kind = end_kind(b)
    if kind == AUFLOESUNG:
        if b.end_year > ctx.current_year or (b.start_year and b.start_year > b.end_year):
            return []
        why = []
        p571 = years({"P571": [s for s in statements(claims, "P571") if not is_own(s)]}, "P571")
        first = min((x.start_year for x in bodies if x.start_year), default=None)
        if not p571:
            why.append("Item ohne P571 aus anderer Quelle als der GND" if statements(claims, "P571") else "Item ohne P571")
        elif first not in p571:
            why.append(f"P571 {', '.join(map(str, sorted(p571)))} ≠ GND-Beginn {first}")
        others = [g for g in all_gnd if g not in on_item]
        if others:
            why.append(f"weitere GND ohne Tabelleneintrag: {', '.join(others)}")
        hints = building_hints(claims, ctx.building_classes)
        quals = f"\tP518\t{org_part(claims, b)}" if hints else ""
        return [Proposal(qid, "P576", year_value(b.end_year), PRUEFEN if why else NEU, "P576:aufloesung", b.gnd,
                         quals, "; ".join(why))]
    if kind in (AUFGEGANGEN, TEILUNG):
        found = {s: neighbor_items(qid, s, b, ctx) for s in b.successors}
        if all(len(v) == 1 for v in found.values()):
            out = [Proposal(qid, "P576", year_value(b.end_year), PRUEFEN, f"P576:{kind}", b.gnd,
                            note=f"{kind}: Nachfolger " + ", ".join(f"{s} → {v[0]}" for s, v in found.items()))]
            out += [Proposal(qid, "P1366", v[0], PRUEFEN, f"P1366:{kind}", b.gnd, note=f"Nachfolger-GND {s}")
                    for s, v in found.items()]
            return out
        return [Proposal(qid, "P576", year_value(b.end_year), BERICHT, f"P576:{kind}", b.gnd,
                         note=f"{kind}: Nachfolger ohne (eindeutiges) eigenes Item")]
    if kind == UMBENENNUNG:
        s = b.successors[0]
        found = neighbor_items(qid, s, b, ctx)
        name = b.neighbors.get(s, {}).get("name", "")
        if not ctx.holders.get(s):  # aktuelle Namensphase fehlt in Wikidata → GND hier ergänzen
            return [Proposal(qid, "P227", f'"{s}"', PRUEFEN, "P227:nachfolger_fehlt", b.gnd,
                             note=f"Ende {b.end_year} = Umbenennung in „{name}“ (GND {s}, an keinem Item) – "
                                  "kein P576; aktuelle GND am selben Item ergänzen?")]
        if len(found) == 1:
            return [Proposal(qid, "P1366", found[0], PRUEFEN, "P1366:umbenennung", b.gnd,
                             note=f"Ende {b.end_year} = Umbenennung in „{name}“, eigenes Item {found[0]} – kein P576")]
        return [Proposal(qid, "P576", year_value(b.end_year), BERICHT, "P576:umbenennung", b.gnd,
                         note=f"Ende = Umbenennung in „{name}“ (GND {s} an {', '.join(ctx.holders[s])}) – kein P576")]
    return []


def review(qid: str, claims: dict, bodies: list[GndBody], ctx: Context) -> list[Proposal]:
    """Eigene, schon eingespielte P571/P576 nach denselben Regeln nachprüfen."""
    out = []
    by_start = {b.start_year: b for b in bodies if b.start_year}
    founded = {b.start_year for b in bodies if start_kind(b) == GRUENDUNG}
    by_end = {b.end_year: b for b in bodies if b.end_year}
    hints = building_hints(claims, ctx.building_classes)

    def unique(prop: str, v: str) -> bool:  # QuickStatements löscht nach Wert: nur bei genau einer Aussage
        return sum(_snak_value(x["mainsnak"]) == v for x in statements(claims, prop, deprecated=True)) == 1

    for st in statements(claims, "P571"):
        v = _snak_value(st["mainsnak"])
        m = re.match(r"\+(\d{4})-00-00T00:00:00Z", v) if isinstance(v, str) else None
        prec = st["mainsnak"].get("datavalue", {}).get("value", {}).get("precision")
        if not m or prec != 9 or not is_own(st) or int(m.group(1)) not in by_start:
            continue
        b = by_start[int(m.group(1))]
        kind = start_kind(b)
        wrong = int(m.group(1)) not in founded and (kind == UMBENENNUNG or (kind in (FUSION, AUSGLIEDERUNG) and not all(
            len(neighbor_items(qid, p, b, ctx)) == 1 for p in b.predecessors)))
        if wrong and not unique("P571", v):
            continue
        if wrong and kind == UMBENENNUNG:
            out.append(Proposal(qid, "P571", year_value(b.start_year), LOESCHEN, f"P571:{kind}", b.gnd,
                                note=f"P571 nur aus der GND = Beginn einer Umbenennung (GND {b.gnd}), kein Gründungsjahr"))
        elif wrong:  # das Item kann die durch Fusion/Ausgliederung neu entstandene Organisation sein
            out.append(Proposal(qid, "P571", year_value(b.start_year), LOESCHEN_PRUEFEN, f"P571:{kind}", b.gnd,
                                note=f"P571 nur aus der GND = Beginn einer {kind} (GND {b.gnd}), Vorgänger ohne "
                                     "eigenes Item – beschreibt das Item die neue Organisation, bleibt sie"))
        elif hints and "P518" not in st.get("qualifiers", {}):
            out.append(Proposal(qid, "P571", year_value(b.start_year), QUALIFIZIEREN, "P571:gebaeude", b.gnd,
                                f"\tP518\t{org_part(claims, b)}", f"Gebäudehinweise: {', '.join(hints)}"))
    for st in statements(claims, "P576"):
        v = _snak_value(st["mainsnak"])
        m = re.match(r"\+(\d{4})-00-00T00:00:00Z", v) if isinstance(v, str) else None
        prec = st["mainsnak"].get("datavalue", {}).get("value", {}).get("precision")
        if not m or prec != 9 or not is_own(st) or int(m.group(1)) not in by_end:
            continue
        b = by_end[int(m.group(1))]
        if end_kind(b) == UMBENENNUNG and unique("P576", v):
            out.append(Proposal(qid, "P576", year_value(b.end_year), LOESCHEN, "P576:umbenennung", b.gnd,
                                note=f"P576 nur aus der GND = Ende durch Umbenennung (GND {b.gnd}), keine Auflösung"))
    return out


def item_proposals(qid: str, claims: dict, bodies: list[GndBody], ctx: Context) -> list[Proposal]:
    """Alle Datumsvorschläge für ein Item. `bodies`: GND-Sätze aus der Tabelle, die am Item stehen."""
    all_gnd = [v for v in values(claims, "P227") if isinstance(v, str)]
    out = p227_qualifiers(qid, claims, bodies, ctx)
    out += inception(qid, claims, bodies, all_gnd, ctx)
    out += dissolution(qid, claims, bodies, all_gnd, ctx)
    out += review(qid, claims, bodies, ctx)
    for b in bodies:  # Umzug ändert kein Datum der Organisation – nur Bericht
        if MOVE_CUE.search(b.history or ""):
            out.append(Proposal(qid, "P159", "", BERICHT, "ort:umzug", b.gnd, note=f"Freitext: {b.history[:160]}"))
    return out
