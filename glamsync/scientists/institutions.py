"""Schritt 5: Institutionen mit belegter Verbindung zu den Personen.

Grundlage sind nur Institutionen, die in den Faktendateien als Wert einer belegten Aussage stehen
(P108, P69, P463, P1416) oder die GEPRIS als Wirkungsort eines Antrags nennt, aber ohne Wikidata-Item.

- **Zuordnung ohne Namensabgleich (Lehre 2):** Eine GEPRIS-Einrichtung ohne Item wird nur über ihre
  GND (von GEPRIS recherchiert) einem Item zugeordnet, das genau diese GND als P227 trägt. Der Name des
  GND-Satzes muss zur Einrichtung oder ihrer Wurzeleinrichtung passen, die GND darf nicht umgelenkt sein,
  und das Item darf nicht erst nach dem Antrag gegründet bzw. vorher aufgelöst sein.
- **Typfilter:** Die GND-Tabelle für Forschungseinrichtungen (`data/scientists/gnd_forschung.sqlite`)
  nimmt Körperschaften unter den Wurzeln aus RESEARCH_ROOTS auf (hergeleitet über die
  Sachbegriff-Hierarchie, explore/explore_gnd_forschung.py) und dazu jede GND, die an einem der
  Institutions-Items steht oder von GEPRIS genannt wird.
- **Zeitliche Ketten:** Regeln aus glamsync/gnddates.py (Umbenennung = dieselbe Organisation;
  Fusion/Teilung nur mit Items aller Beteiligten). Items, deren GND schon in der GLAM-Tabelle steht
  (Museen, Bibliotheken, Archive), bleiben dem Kommando gnd-daten.
- **Kaiser-Wilhelm-Institute:** nur Befund; die Modellierung (eigenes Item je KWI oder Namensphase des
  Max-Planck-Instituts) entscheidet der Nutzer.
- **Forschungsschwerpunkt (P101):** nur Hinweise (GEPRIS-Fachsparten der Anträge); keine Aussage.
"""

from __future__ import annotations

import csv
import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .. import config
from ..orgs import names_match, norm_name
from . import entities, quellen

DATA = config.DATA_DIR / "scientists"
TABLE = DATA / "gnd_forschung.sqlite"
LINK_PROPS = ("P108", "P69", "P463", "P1416")

# Wurzel-Sachbegriffe für Forschungseinrichtungen (exakter Name im Sachbegriff-Dump; Erkundung 08.12.2026:
# Hochschule 4072560-1, Forschungseinrichtung 4017909-6, Akademie 4138124-5,
# Wissenschaftliche Gesellschaft 4066581-1, Sternwarte 4183154-8)
RESEARCH_ROOTS = {"hochschule": "Hochschule", "forschung": "Forschungseinrichtung", "akademie": "Akademie",
                  "gesellschaft": "Wissenschaftliche Gesellschaft", "sternwarte": "Sternwarte"}

# GEPRIS-Einrichtungstypen, die keine Einrichtung bezeichnen
NOT_INSTITUTION = {"Unbekannt", "Privatpersonen"}
KWI = "Kaiser-Wilhelm-Institute"
KWG = "Q708038"  # Kaiser-Wilhelm-Gesellschaft (P749 an den KWI-Items)
KWI_OPEN = ("Kaiser-Wilhelm-Institut, Modell A (Entscheidung 08.12.): Nachfolger ist ein eigenes Item, "
            "keine Nachfolger-GND am KWI-Item – Verknüpfung über P1365/P1366")


def hold_kwi(props: list, kwi_items: set[str]) -> list:
    """Modell A: Vorschläge an KWI-Items, die KWI und Nachfolger als eine Organisation behandeln
    (Nachfolger-GND am KWI-Item, P1365/P1366 aus gnddates), nur als Bericht – die Kette liefert
    kwi_model_a. P580/P582 an der eigenen P227 und Gründung/Auflösung des KWI bleiben."""
    from .. import gnddates as D

    for x in props:
        if x.qid in kwi_items and x.action == D.PRUEFEN and x.prop in ("P227", "P1365", "P1366", "P807"):
            x.action, x.note = D.BERICHT, f"{KWI_OPEN}; {x.note}"
    return props

# Status der Zuordnung einer GEPRIS-Einrichtung ohne Item
UEBER_GND = "identisch"  # GND → genau ein Item, Name passt, Zeitraum passt
PRUEFEN = "pruefen"
FEHLT = "fehlt_in_wikidata"  # GND ohne Item
KEIN_GND = "kein_treffer"  # GEPRIS nennt keine GND
KEIN_INSTITUT = "kein_institut"


@dataclass
class Link:
    person: str
    prop: str
    qid: str
    source: str


@dataclass
class GeprisInst:
    eid: str
    name: str
    typ: str
    typ_fein: str
    root_name: str
    ort: str
    land: str
    gnd: str
    nf_qid: str  # Nachfolger laut GEPRIS
    antraege: list[tuple[str, str, str, str]] = field(default_factory=list)  # (Person-QID, GEPRIS-ID, Antrag, Jahr)
    fachsparten: Counter = field(default_factory=Counter)
    hint: str = ""

    @property
    def years(self) -> list[int]:
        return sorted({int(y) for *_, y in self.antraege if y.isdigit()})


def _qid(url: str) -> str:
    return url.rstrip("/").rsplit("/", 1)[-1] if url else ""


def links_from_facts(paths: list[Path]) -> tuple[list[Link], list[dict]]:
    """(belegte Verknüpfungen Person → Institution, Hinweise „kein Item“ aus dem Trockenlauf)."""
    links, missing = [], []
    for p in paths:
        d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        for q, person in (d.get("personen") or {}).items():
            for a in person.get("aussagen") or []:
                if a.get("p") not in LINK_PROPS:
                    continue
                if a.get("v"):
                    links.append(Link(q, a["p"], str(a["v"]), str(a.get("quelle", ""))))
                elif "kein Item" in (a.get("hinweis") or "") and not str(a.get("quelle", "")).startswith("gepris"):
                    missing.append({"person": q, "prop": a["p"], "quelle": a.get("quelle", ""),
                                    "hinweis": a.get("hinweis", "")})
    return links, missing


def gepris_unresolved(folder: Path, pid_person: dict[str, str]) -> dict[str, GeprisInst]:
    """GEPRIS-Wirkungsorte ohne Wikidata-Item aus den Anträgen der Personen (gleiche Auswahl wie
    quellen.gepris_load: Antragsteller/in, Beihilfearten mit Forschungsbezug)."""
    out: dict[str, GeprisInst] = {}
    with (folder / "GH_KERNDATEN.csv").open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            pid = r["P_Identifier"]
            if pid not in pid_person or r["P_Antragsrolle"] not in quellen.GEPRIS_ROLLEN:
                continue
            if r["E_Rolle"] != "Wirkungsort" or r["A_Beihilfeart"] not in quellen.GEPRIS_BEIHILFEN:
                continue
            if r["E_Wikidata_Link"]:
                continue
            eid = r["E_Einrichtungs_Identifier"]
            inst = out.get(eid) or out.setdefault(eid, GeprisInst(
                eid, r["E_Name"], r["E_Typ"], r["E_Typ_Fein"], r["E_Wurzeleinrichtung_Name"], r["E_Ort"],
                r["E_Land"], _qid(r["E_GND_Link"]), _qid(r["E_Wikidata_NF_Link"])))
            m = re.search(r"(\d{4})$", r["A_Entscheidungsdatum"])
            inst.antraege.append((pid_person[pid], pid, r["A_Antrags_ID"], m.group(1) if m else "?"))
            if r["A_Fachsparte"]:
                inst.fachsparten[r["A_Fachsparte"]] += 1
    return out


def item_years(e: dict) -> tuple[int | None, int | None]:
    """(frühestes P571-Jahr, spätestes P576-Jahr) eines Items (slim-Form von entities.fetch)."""
    def ys(prop: str) -> list[int]:
        out = []
        for v in entities.values(e, prop):
            m = re.match(r"[+-](\d+)", v.get("time", "")) if isinstance(v, dict) else None
            if m:
                out.append(int(m.group(1)))
        return out
    inc, dis = ys("P571"), ys("P576")
    return (min(inc) if inc else None), (max(dis) if dis else None)


def resolve(inst: GeprisInst, holders: dict[str, list[str]], gnd_names: dict[str, list[str]],
            redirects: dict, ents: dict[str, dict]) -> tuple[str, str, str]:
    """(Status, QID, Hinweis) für eine GEPRIS-Einrichtung ohne Item. Kein Namensabgleich: nur die GND."""
    if inst.typ in NOT_INSTITUTION or inst.name.startswith(("Einrichtung unbekannt", "Privatperson")):
        return KEIN_INSTITUT, "", f"GEPRIS-Typ „{inst.typ}“ – keine Einrichtung"
    if not inst.gnd:
        return KEIN_GND, "", "GEPRIS nennt keine GND"
    if inst.gnd in redirects:
        r = redirects[inst.gnd]
        return PRUEFEN, "", f"GND {inst.gnd} {getattr(r, 'kind', 'umgelenkt')} → {getattr(r, 'new_id', '') or '–'}"
    items = holders.get(inst.gnd, [])
    if not items:
        return FEHLT, "", f"GND {inst.gnd} an keinem Item"
    if len(items) > 1:
        return PRUEFEN, "", f"GND {inst.gnd} an mehreren Items: {', '.join(items)}"
    q = items[0]
    names = gnd_names.get(inst.gnd, [])
    own, sim_own = names_match([inst.name], names)
    root, sim_root = names_match([inst.root_name], names)
    if not (own or root or max(sim_own, sim_root) >= 0.8):
        return PRUEFEN, q, (f"Name des GND-Satzes „{(names or ['?'])[0]}“ passt weder zu „{inst.name}“ noch zu "
                            f"„{inst.root_name}“ (Ähnlichkeit {max(sim_own, sim_root):.2f})")
    inc, dis = item_years(ents.get(q, {}))
    ys = inst.years
    if ys and ((inc and inc > ys[0]) or (dis and dis < ys[-1])):
        return PRUEFEN, q, f"Zeitraum des Items ({inc or '?'}–{dis or ''}) passt nicht zu den Anträgen {ys[0]}–{ys[-1]}"
    part = "" if own or norm_name(inst.name) == norm_name(inst.root_name) else \
        f"; „{inst.name}“ ist Untereinheit/Standort von „{inst.root_name}“"
    return UEBER_GND, q, f"über GND {inst.gnd} (von GEPRIS recherchiert) = P227 am Item{part}"


def p108_facts(inst: GeprisInst, status: str, qid: str, hint: str) -> dict[str, list[dict]]:
    """Je Person eine P108-Aussage (Quelle: GEPRIS-Anträge, wie quellen.gepris_facts)."""
    by: dict[str, list[tuple]] = defaultdict(list)
    for a in inst.antraege:
        by[a[0]].append(a)
    out: dict[str, list[dict]] = {}
    for person, xs in by.items():
        years = sorted({x[3] for x in xs})
        span = years[0] if len(years) == 1 else f"{years[0]}–{years[-1]}"
        nums = ", ".join(x[2] for x in xs[:5]) + (" …" if len(xs) > 5 else "")
        fact = {"p": "P108", "quelle": f"gepris_{person}",
                "fundstelle": f"Wirkungsort „{inst.name}“ ({inst.root_name}) in {len(xs)} Antrag/Anträgen {span} "
                              f"(Antrag {nums})",
                "hinweis": f"Antragsjahre {span}; {hint}"}
        if status == UEBER_GND:
            fact["v"] = qid
        else:
            fact["status"] = "pruefen"
            if qid:
                fact["v"] = qid
        out[person] = [fact]
    return out


def ensure_table(dump: Path, keep: set[str], rebuild: bool = False) -> dict:
    """GND-Tabelle der Forschungseinrichtungen; neu gebaut, wenn Dump, Schema oder Wurzeln sich ändern oder
    eine angeforderte GND (`keep`) noch nicht aufgenommen wurde."""
    import json

    from ..sources import gnd as G

    roots = "|".join(sorted(RESEARCH_ROOTS.values()))
    if not rebuild and TABLE.is_file():
        meta = G.table_meta(TABLE)
        stored = set(json.loads(meta.get("keep", "[]")))
        if (meta.get("dump") == dump.name and meta.get("schema") == G.SCHEMA_VERSION
                and meta.get("roots") == roots and keep <= stored):
            return meta["stats"]
        keep = keep | stored
    return G.build_table(dump, TABLE, RESEARCH_ROOTS, keep,
                         extra_meta={"roots": roots, "keep": json.dumps(sorted(keep))})


def inventory_row(q: str, e: dict, links: list[Link], bodies: list, glam: bool, kwi_nf: set[str]) -> dict:
    """Eine Zeile des Blatts „Institutionen“ (Stand am Item, Lücken, Verbindungen)."""
    lab = (e.get("labels") or {})
    inc, dis = item_years(e)
    props = Counter(l.prop for l in links)
    gaps = [p for p in ("P227", "P571", "P17", "P131") if not entities.values(e, p)]
    gaps += [k for k in ("Dde", "Den") if not (e.get("descriptions") or {}).get(k[1:])]
    hints = []
    if glam:
        hints.append("GND in der GLAM-Tabelle: Daten über gnd-daten")
    if q in kwi_nf:
        hints.append("Nachfolger eines Kaiser-Wilhelm-Instituts laut GEPRIS (Modellierung offen)")
    if entities.values(e, "P101"):
        hints.append("P101 vorhanden")
    return {"qid": q, "institution": lab.get("de") or lab.get("en") or lab.get("mul") or "",
            "p31": ", ".join(v for v in entities.values(e, "P31") if isinstance(v, str)),
            "gruendung": inc or "", "aufloesung": dis or "",
            "gnd": ", ".join(v for v in entities.values(e, "P227") if isinstance(v, str)),
            "gnd_typ": ", ".join(sorted({t for b in bodies for t in b.types})),
            "ror": ", ".join(entities.values(e, "P6782")), "isil": ", ".join(entities.values(e, "P791")),
            "personen": len({l.person for l in links}),
            "verbindungen": ", ".join(f"{p} {n}" for p, n in sorted(props.items())),
            "quellen": ", ".join(sorted({re.sub(r"_Q\d+$", "", l.source) for l in links})),
            "luecken": ", ".join(gaps), "hinweis": "; ".join(hints)}


# --- Kaiser-Wilhelm-Institute: Modell A (Entscheidung 08.12.2026) ------------------------------------
# Eigenes Item je KWI; Nachfolger (MPI, Neugründung an anderem Ort) sind eigene Items, verbunden über
# P1365/P1366 nach der GND-Kette (nur 1:1-Übergänge, nur wenn beide Items die GND des Satzes tragen).
RESEARCH_INSTITUTE = "Q31855"
GEPRIS_ITEM = "Q104599609"
_DMY = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$")


def gnd_time(raw: str) -> str:
    """GND-Datum → QS-Zeit; nur genaue Formen (TT.MM.JJJJ, JJJJ), sonst leer (nie raten)."""
    raw = (raw or "").strip()
    m = _DMY.match(raw)
    if m:
        return f"+{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}T00:00:00Z/11"
    if re.fullmatch(r"\d{4}", raw):
        return f"+{raw}-00-00T00:00:00Z/9"
    return ""


@dataclass
class KwiResult:
    chain: list = field(default_factory=list)  # (qid, prop, wert, gnd) – P1365/P1366 zwischen vorhandenen Items
    creates: list = field(default_factory=list)  # [Zeilen] je neuem Item (auskommentiert)
    handliste: list = field(default_factory=list)  # (qid, Befund)
    p108: dict = field(default_factory=dict)  # eid → (qid, hint) über einen Vorgängersatz
    later: list = field(default_factory=list)  # Aussagen für den zweiten Lauf (nach Anlage)


def _one(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ""


def kwi_model_a(kwi_gnds: set[str], by_gnd: dict, holders: dict[str, list[str]], claims_of: dict[str, dict],
                unresolved: dict[str, GeprisInst], label_hits: dict[str, set[str]], date: str) -> KwiResult:
    """Vorschläge nach Modell A. claims_of: QID → Aussagen (wbgetentities) der beteiligten Items."""
    from .. import gnddates as D

    out = KwiResult()
    ref = lambda g: f"\tS248\tQ36578\tS227\t\"{g}\"\tS813\t+{date}T00:00:00Z/11"  # noqa: E731
    seen_pairs = set()
    for g in sorted(kwi_gnds):
        b = by_gnd.get(g)
        if not b:
            continue
        own = _one(holders.get(g, []))
        # 1:1-Übergänge der Kette
        succ = b.successors[0] if len(b.successors) == 1 and b.neighbors.get(b.successors[0], {}).get("preds", 1) == 1 \
            else ""
        pred = b.predecessors[0] if len(b.predecessors) == 1 and b.neighbors.get(b.predecessors[0], {}).get("succs", 1) == 1 \
            else ""
        s_item, p_item = _one(holders.get(succ, [])) if succ else "", _one(holders.get(pred, [])) if pred else ""
        if own:
            cl = claims_of.get(own, {})
            if s_item and (own, s_item) not in seen_pairs:
                seen_pairs.add((own, s_item))
                if s_item not in D.values(cl, "P1366"):
                    out.chain.append((own, "P1366", s_item, g))
                if own not in D.values(claims_of.get(s_item, {}), "P1365"):
                    out.chain.append((s_item, "P1365", own, succ))
                # Gründungsjahr des Vorgängers am Nachfolger-Item (Modell A: Nachfolger beginnt mit seinem GND-Satz)
                sb = by_gnd.get(succ)
                s_years = D.years(claims_of.get(s_item, {}), "P571")
                if sb and sb.start_year and s_years and min(s_years) < sb.start_year:
                    out.handliste.append((s_item, f"P571 {min(s_years)} am Nachfolger-Item, GND-Satz {succ} beginnt "
                                                  f"{sb.start_year} (Gründungsjahr des KWI {b.start_year or '?'}) – "
                                                  f"nach Modell A Gründung des Nachfolgers prüfen"))
            elif succ and not s_item:
                n = b.neighbors.get(succ, {}).get("name", "")
                out.handliste.append((own, f"Nachfolger „{n}“ (GND {succ}) ohne Item – P1366 erst nach Anlage"))
            continue
        # GEPRIS-Standorte, deren Anträge in die Zeit eines Vorgängersatzes mit Item fallen → dorthin (prüfen)
        pb = by_gnd.get(pred) if pred else None
        for eid, i in unresolved.items():
            if i.gnd != g or not p_item or not pb or not i.years:
                continue
            if pb.start_year and pb.end_year and pb.start_year <= i.years[0] and i.years[-1] <= pb.end_year:
                out.p108[eid] = (p_item, f"GEPRIS-GND {g} ist der Folgesatz; Anträge {i.years[0]}–{i.years[-1]} fallen in "
                                         f"den Vorgängersatz {pred} ({pb.period_raw}) am Item {p_item}")
        persons = sorted({a[0] for eid, i in unresolved.items() if i.gnd == g and eid not in out.p108
                          for a in i.antraege})
        if not persons:  # Schritt 5 nur für Institutionen mit belegter Verbindung zu Personen
            out.handliste.append((p_item or "–", f"„{b.name}“ (GND {g}, {b.period_raw}) ohne Item und ohne Person mit "
                                                 f"Antrag in dieser Phase – kein CREATE-Entwurf"
                                                 + (f"; Kette {p_item} → GND {g} → {s_item}" if p_item or s_item else "")
                                                 + (f"; GND-Freitext: {b.history[:120]}" if b.history else "")))
            continue
        short = re.sub(r"\s*\([^)]*\)$", "", b.name)
        out.later.append(("P108", f"{len(persons)} Personen", f"<neu: {short}>", g))
        # KWI ohne Item → CREATE-Entwurf (auskommentiert), Dublettenprüfung über GND, Labels und Aliase
        name = re.sub(r"\s*\([^)]*\)$", "", b.name)
        place = _one([p["qid"] for p in b.places if p.get("qid")])
        place_name = _one([p["name"] for p in b.places if p.get("name")])
        span = "–".join(x for x in (b.established[-4:], b.terminated[-4:]) if x)
        dups = sorted(label_hits.get(name, set()))
        hint = (f"## {name} – GND {g} ({b.period_raw}, {place_name or '–'}); Quellen: GND-Satz und GEPRIS "
                f"(Einrichtungstyp Kaiser-Wilhelm-Institut). Dublettenprüfung: GND an keinem Item; "
                + (f"gleiches Label an {', '.join(dups)} (anderer GND-Satz bzw. andere Phase – kein Duplikat, prüfen)"
                   if dups else "kein Item mit diesem Label/Alias"))
        if b.history:
            hint += f"; GND-Freitext: {b.history[:160]}"
        lines = [hint, "#CREATE", f'#LAST\tLde\t"{name}"']
        if place_name and span:
            lines.append(f'#LAST\tDde\t"Forschungsinstitut der Kaiser-Wilhelm-Gesellschaft in {place_name} ({span})"')
            lines.append(f'#LAST\tDen\t"research institute of the Kaiser Wilhelm Society in {place_name} ({span})"')
        lines.append(f"#LAST\tP31\t{RESEARCH_INSTITUTE}" + ref(g))
        lines.append(f"#LAST\tP749\tQ708038\tS248\t{GEPRIS_ITEM}\tS813\t+{date}T00:00:00Z/11")
        q227 = "".join(f"\t{p}\t{t}" for p, t in (("P580", gnd_time(b.established)), ("P582", gnd_time(b.terminated))) if t)
        lines.append(f'#LAST\tP227\t"{g}"{q227}' + ref(g))
        for p, raw in (("P571", b.established), ("P576", b.terminated)):
            if gnd_time(raw):
                lines.append(f"#LAST\t{p}\t{gnd_time(raw)}" + ref(g))
        if place:
            lines.append(f"#LAST\tP131\t{place}" + ref(g))
        if p_item:
            lines.append(f"#LAST\tP1365\t{p_item}" + ref(g))
            out.later.append((p_item, "P1366", f"<neu: {name}>", pred))
        if s_item:
            lines.append(f"#LAST\tP1366\t{s_item}" + ref(g))
            out.later.append((s_item, "P1365", f"<neu: {name}>", succ))
        elif succ:
            n = b.neighbors.get(succ, {}).get("name", "")
            hits = sorted(label_hits.get(n, set()))
            lines.insert(1, f"## Nachfolger „{n}“ (GND {succ}) ohne Item mit dieser GND"
                            + (f"; gleiches Label an {', '.join(hits)} – GND dort nachtragen? (nur von Hand)" if hits else ""))
        out.creates.append(lines)
    return out


# --- ROR (P6782), Dump von Zenodo (CC0), Freigabe 08.12.2026 -----------------------------------------
# Zuordnung nur über die Wikidata-Kennung im ROR-Satz (external_ids.wikidata). Diese Verweise hat ROR teils
# aus Wikidata übernommen (Lehre 1): Sie ordnen zu, belegen aber keine anderen Aussagen.
ROR_ITEM = "Q110235640"  # Research Organisation Registry (P9073 an P6782)
ROR_DIR = DATA / "quellen" / "ror"
ROR_PREFIX = "https://ror.org/"


def ror_dump() -> Path | None:
    hits = sorted(ROR_DIR.glob("*/v*-ror-data.json"))
    return hits[-1] if hits else None


def ror_index(dump: Path) -> dict[str, dict]:
    """ROR-ID → {status, established, wikidata, name}; als kleine JSON-Datei neben dem Dump zwischengespeichert."""
    import json

    idx_path = dump.with_name(dump.stem + "_index.json")
    if idx_path.is_file() and idx_path.stat().st_mtime >= dump.stat().st_mtime:
        return json.loads(idx_path.read_text(encoding="utf-8"))
    out = {}
    for r in json.loads(dump.read_text(encoding="utf-8")):
        rid = r["id"].removeprefix(ROR_PREFIX)
        wd = [q for e in r.get("external_ids") or [] if e.get("type") == "wikidata" for q in e.get("all") or []]
        name = next((n["value"] for n in r.get("names") or [] if "ror_display" in (n.get("types") or [])), "")
        out[rid] = {"status": r.get("status", ""), "established": r.get("established"), "wikidata": wd, "name": name,
                    "successors": [x["id"].removeprefix(ROR_PREFIX) for x in r.get("relationships") or []
                                   if x.get("type") == "successor"]}
    idx_path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def ror_check(qid: str, e: dict, index: dict[str, dict], by_qid: dict[str, list[str]],
              holders: dict[str, list[str]]) -> list[tuple[str, str, str]]:
    """[(Aktion, ROR-ID, Hinweis)] für ein Item; Aktion neu | pruefen | bericht | vorhanden."""
    have = [v for v in entities.values(e, "P6782") if isinstance(v, str)]
    inc, dis = item_years(e)
    out = []
    for v in have:  # vorhandene Werte gegenprüfen (nur Bericht)
        r = index.get(v)
        if not r:
            out.append(("bericht", v, "ROR-ID nicht im Dump"))
        elif r["status"] == "withdrawn":
            out.append(("bericht", v, "ROR-Satz zurückgezogen (withdrawn)"))
        elif r["wikidata"] and qid not in r["wikidata"]:
            out.append(("bericht", v, f"ROR-Satz nennt {', '.join(r['wikidata'])}, nicht dieses Item"))
        else:
            out.append(("vorhanden", v, ""))
    if have:
        return out
    cands = [rid for rid in by_qid.get(qid, []) if index[rid]["status"] != "withdrawn"]
    if not cands:
        return []
    if len(cands) > 1:
        return [("pruefen", rid, f"mehrere ROR-Sätze nennen dieses Item: {', '.join(cands)}") for rid in cands]
    rid = cands[0]
    r = index[rid]
    other = [q for q in holders.get(rid, []) if q != qid]
    if other:
        return [("pruefen", rid, f"ROR-ID schon an {', '.join(other)}")]
    if dis and r["status"] == "active":
        return [("bericht", rid, f"Item aufgelöst {dis}, ROR-Satz „{r['name']}“ aktiv – vermutlich Nachfolger, "
                                 "nicht übernehmen")]
    if r["established"] and inc and abs(int(r["established"]) - inc) > 1:
        return [("pruefen", rid, f"ROR gegründet {r['established']}, Item P571 {inc} – Phase/Nachfolger prüfen")]
    note = f"ROR „{r['name']}“ ({r['status']}" + (f", gegründet {r['established']}" if r["established"] else "") + ")"
    return [("neu", rid, note)]
