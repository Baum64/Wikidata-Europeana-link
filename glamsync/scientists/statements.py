"""Aussagen aus gelesenen Fachquellen → QuickStatements zur Prüfung (Schritt 3–4, `scientists aussagen`).

Eingabe ist eine lokal gepflegte Faktendatei (data/scientists/aussagen_<kohorte>_<datum>.yaml, nicht
versioniert): je Quelle das Fundstellen-Item (S248) und die Kennung bzw. URL, je Person die Identitätsprüfung
und die Aussagen mit wörtlicher Fundstelle. Diese Datei schreibt ein Mensch (oder Claude) nach dem Lesen der
Quelle; das Modul prüft und ordnet ein, es leitet nichts ab.

Einordnung gegen den aktuellen Stand des Items (ohne Netz, getestet):
  neu        Wert fehlt → neue Aussage mit Referenz
  korrektur  Wert vorhanden → QuickStatements ergänzt Referenz/Qualifikatoren an derselben Aussage (V1 legt
             keine zweite Aussage mit gleichem Wert an, Lehre 3)
  vorhanden  Wert schon mit dieser Quelle belegt → nichts zu tun
  pruefen    Widerspruch, unsicher, Qualifikator nicht geplant, gesperrte Property → auskommentiert mit „## “
Beschreibungen (Dde/Den) nur, wo keine vorhanden ist (V1 überschreibt, Lehre 3).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import dates
from . import entities as E
from . import privacy
from .props import QUALIFIER_PLAN

TERMS = {"Lde", "Len", "Dde", "Den", "Lmul"}
# Lebensdaten und Orte: ein Wert erwartet, ein anderer Wert ist ein Widerspruch
SINGLE = {"P569", "P570", "P19", "P20", "P21"}
ARTS = ("neu", "korrektur", "pruefen")


@dataclass
class Source:
    key: str
    s248: str
    id_prop: str = ""
    id_value: str = ""
    url: str = ""
    lizenz: str = ""


@dataclass
class Fact:
    qid: str
    prop: str
    value: str = ""
    qualifiers: dict[str, str] = field(default_factory=dict)
    source: str = ""
    fundstelle: str = ""
    status: str = ""            # "" oder "pruefen" (in der Faktendatei gesetzt)
    hint: str = ""
    art: str = ""               # Ergebnis der Einordnung
    note: str = ""


def load(path: Path) -> tuple[dict[str, Source], dict[str, dict], list[Fact]]:
    d = yaml.safe_load(path.read_text(encoding="utf-8"))
    sources = {k: Source(k, str(v["s248"]), str(v.get("kennung", ["", ""])[0]), str(v.get("kennung", ["", ""])[1]),
                         str(v.get("url", "")), str(v.get("lizenz", "")))
               for k, v in (d.get("quellen") or {}).items()}
    persons, facts = {}, []
    for q, p in (d.get("personen") or {}).items():
        persons[q] = {k: v for k, v in p.items() if k != "aussagen"}
        for a in p.get("aussagen") or []:
            facts.append(Fact(q, str(a["p"]), str(a.get("v", "") or ""),
                              {str(k): str(v) for k, v in (a.get("q") or {}).items()},
                              str(a.get("quelle", "")), str(a.get("fundstelle", "")), str(a.get("status", "")),
                              str(a.get("hinweis", ""))))
    return sources, persons, facts


# --- Werte -------------------------------------------------------------------------------------------
_TIME = re.compile(r"^([+-]\d{4,}-\d{2}-\d{2}T00:00:00Z)/(\d{1,2})$")


def parse_time(v: str) -> dict | None:
    m = _TIME.match(v)
    return {"time": m.group(1), "precision": int(m.group(2))} if m else None


def qs_value(v: str) -> str:
    if re.fullmatch(r"[QP]\d+", v) or parse_time(v):
        return v
    return '"' + v.replace('"', "'") + '"'


def equal(wd_value, v: str) -> bool:
    t = parse_time(v)
    if t:
        p, q = dates.wd_parts(wd_value), dates.wd_parts(t)
        return bool(p and q) and p == q
    return wd_value == v


def ref_snaks(src: Source, date: str) -> list[str]:
    out = ["S248", src.s248]
    if src.id_prop:
        out += ["S" + src.id_prop[1:], qs_value(src.id_value)]
    elif src.url:
        out += ["S854", qs_value(src.url)]
    return out + ["S813", f"+{date}T00:00:00Z/11"]


def line(f: Fact, src: Source | None, date: str) -> str:
    if f.prop in TERMS:
        return "\t".join([f.qid, f.prop, qs_value(f.value)])
    parts = [f.qid, f.prop, qs_value(f.value)]
    for qp, qv in f.qualifiers.items():
        parts += [qp, qs_value(qv)]
    if src:
        parts += ref_snaks(src, date)
    return "\t".join(parts)


def _cites(st: dict, src: Source) -> bool:
    """Ist die Aussage schon mit dieser Quelle belegt (gleiches S248 oder gleiche Kennung)?"""
    for r in st.get("refs", []):
        if src.s248 in (r.get("P248") or []):
            return True
        if src.id_prop and src.id_value in (r.get(src.id_prop) or []):
            return True
    return False


def _has_qualifiers(st: dict, quals: dict[str, str]) -> bool:
    return all(any(equal(x, v) for x in (st.get("q") or {}).get(p, [])) for p, v in quals.items())


# --- Einordnung (ohne Netz) ------------------------------------------------------------------------------
def classify(f: Fact, entity: dict, sources: dict[str, Source], blocklist: dict, living: bool = False) -> Fact:
    def done(art: str, note: str = "") -> Fact:
        f.art, f.note = art, note
        return f

    if f.status == "pruefen":
        return done("pruefen", f.hint)
    if f.prop in TERMS:
        lang = f.prop[1:]
        have = (entity.get("descriptions" if f.prop[0] == "D" else "labels") or {}).get(lang)
        if have:
            return done("vorhanden" if have == f.value else "pruefen",
                        "" if have == f.value else f"vorhanden: „{have}“ – V1 würde überschreiben")
        return done("neu", f.hint)
    src = sources.get(f.source)
    if src is None:
        return done("pruefen", f"Quelle „{f.source}“ fehlt in der Faktendatei")
    ok, why = privacy.allowed(f.prop, living, blocklist, source_kind="fachlexikon")
    if not ok:
        return done("pruefen", f"gesperrt: {why}")
    extra = set(f.qualifiers) - set(QUALIFIER_PLAN.get(f.prop, set(f.qualifiers)))
    if extra:
        return done("pruefen", f"Qualifikator nicht geplant/geprüft: {', '.join(sorted(extra))}")
    sts = E.statements(entity, f.prop)
    same = [s for s in sts if equal(s["v"], f.value)]
    if same:
        if any(_cites(s, src) and _has_qualifiers(s, f.qualifiers) for s in same):
            return done("vorhanden")
        return done("korrektur", "Referenz/Qualifikator an vorhandener Aussage")
    others = [s for s in sts if s["v"] not in ("novalue", "somevalue")]
    if f.prop in SINGLE and others:
        shown = ", ".join(_show(s["v"]) for s in others)
        return done("pruefen", f"Widerspruch: Wikidata hat {shown}")
    return done("neu")


def _show(v) -> str:
    if isinstance(v, dict) and "time" in v:
        return f"{v['time'][1:11]}/{v['precision']}"
    return str(v)


# --- Ausgabe ---------------------------------------------------------------------------------------------
def commands(facts: list[Fact], sources: dict[str, Source], date: str, labels: dict[str, str]) \
        -> dict[tuple[str, str], list[list[str]]]:
    """(Property, Art) → Befehlsgruppen. Prüffälle auskommentiert mit Hinweiszeile „## …“."""
    out: dict[tuple[str, str], list[list[str]]] = {}
    for f in facts:
        if f.art not in ARTS or (f.art == "pruefen" and not f.value):
            continue
        cmd = line(f, sources.get(f.source), date)
        if f.art == "pruefen":
            who = labels.get(f.qid, f.qid)
            group = [f"## {who} ({f.qid}) {f.prop}: {f.note}".rstrip(), "#" + cmd]
        else:
            group = [cmd]
        out.setdefault((f.prop, f.art), []).append(group)
    return out
