"""Entwürfe für neue Personen-Items: GND-Personen mit Pilotberuf ohne Wikidata-Item (nur Prüfdateien).

Alles ist auskommentiert; angelegt wird von Hand nach Prüfung. Regeln:
  - Dublettenprüfung vor jedem Entwurf: P227, VIAF (P214), Label/Alias. Ein Treffer ist nie eine Zuordnung,
    sondern verhindert nur den Entwurf (Lehre 2).
  - Entwurf nur, wenn neben Name und Geburtsjahr noch Sterbedatum, Kurzangabe oder Zugehörigkeit vorliegt.
  - Verwendet werden nur Felder des GND-Satzes. Orte (P19, P20, P937) nur, wenn ihre GND an genau einem Item
    mit Koordinate steht; Berufe über die Profiltabelle oder die GND des Berufs-Items. Zugehörigkeit → P1416
    (nicht P108/P69: die GND sagt nicht, ob Anstellung, Studium oder Mitgliedschaft), Fachgebiet → P101,
    beides nur über die GND des Ziel-Items. Die Kurzangabe steht nur im Hinweis (kein Fließtext auswerten).
  - P21 nur aus dem Geschlechtsfeld der GND. Familie und Konfession werden nie gelesen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .. import export
from . import dates
from . import entities as E

NEU, DUENN, VIAF_TREFFER, DUBLETTE, VORHANDEN = ("entwurf", "zu_duenn", "viaf_treffer", "moegliche_dublette",
                                                 "vorhanden")
GENDER = {"male": "Q6581097", "female": "Q6581072"}
GND_ITEM = "Q36578"
OCCUPATION_CLASSES = {"Q28640", "Q12737077", "Q4164871", "Q66666685"}
JULIAN_CODES = {"XA-RU": 1918, "XA-UA": 1918, "XA-BY": 1918, "XA-GR": 1923, "XA-RS": 1919, "XA-BG": 1916,
                "XA-RO": 1919}


def gnd_ref(value: str) -> str:
    return value.rsplit("/", 1)[-1]


def codes(rec: dict) -> list[str]:
    return [c.rsplit("#", 1)[-1] for c in rec.get("geographicAreaCode") or []]


def natural_name(preferred: str) -> str:
    """„Kohler, Ewald E.“ → „Ewald E. Kohler“."""
    last, _, first = preferred.partition(",")
    return f"{first.strip()} {last.strip()}".strip()


def search_names(rec: dict) -> list[str]:
    """Namen für die Dublettenprüfung: mit mindestens einem ausgeschriebenen Vornamen."""
    out = []
    for raw in (rec.get("preferredNameForThePerson") or []) + (rec.get("variantNameForThePerson") or []):
        _, comma, first = raw.partition(",")
        if comma and any(len(w.strip(".-")) > 1 and not w.endswith(".") for w in first.split()):
            out.append(natural_name(raw))
    return list(dict.fromkeys(out))


def is_thin(rec: dict) -> str:
    """Grund, warum der Satz für einen Entwurf nicht reicht, sonst ""."""
    if not search_names(rec):
        return "Vorname nur als Initiale oder fehlend"
    if not (rec.get("dateOfDeath") or rec.get("biographicalOrHistoricalInformation") or rec.get("affiliation")):
        return "nur Name, Beruf und Geburtsjahr"
    return ""


def life_date(rec: dict, key: str) -> tuple[dates.GndDate, str]:
    g = dates.parse_gnd((rec.get(key) or [""])[0])
    if g.usable and g.precision == 11:
        hit = [c for c in codes(rec) if g.year <= JULIAN_CODES.get(c, 0)]
        if hit:
            return g, f"{key} {g.text()}: julianischer Kalender möglich ({', '.join(hit)}), nicht übernommen"
    if g.status in (dates.CHECK, dates.UNREADABLE):
        return g, f"{key} unsicher: „{g.raw}“, nicht übernommen"
    return g, ""


def duplicate(rec: dict, p227: dict, p214: dict, hits: dict, ents: dict) -> tuple[str, list[str]]:
    """(Status oder "", Items). Mögliche Dublette nur bei passendem Geburtsjahr (±1); bei Status "" sind die
    Items namensgleiche Personen ohne Geburtsdatum, die im Hinweis des Entwurfs stehen."""
    if p227.get(rec["gnd"]):
        return VORHANDEN, sorted(p227[rec["gnd"]])
    via = sorted({q for v in rec.get("viaf") or [] for q in p214.get(v, [])})
    if via:
        return VIAF_TREFFER, via
    year = dates.parse_gnd((rec.get("dateOfBirth") or [""])[0]).year
    out, open_ = [], []
    for q in sorted({q for n in search_names(rec) for q in hits.get(n, ())}):
        e = ents.get(q) or {}
        if "Q5" not in E.values(e, "P31"):
            continue
        born = [p[0] for p in (dates.wd_parts(v) for v in E.values(e, "P569")) if p]
        if not born or year is None:
            died = [p[0] for p in (dates.wd_parts(v) for v in E.values(e, "P570")) if p]
            if year is None or not died or any(y >= year + 15 for y in died):
                open_.append(q)
        elif any(abs(y - year) <= 1 for y in born):
            out.append(q)
    return (DUBLETTE, out) if out else ("", open_)


@dataclass
class Draft:
    lines: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def description(rec: dict, occ: dict, born: dates.GndDate, died: dates.GndDate) -> dict[str, str]:
    """Dde/Den aus Beruf (erster Pilotberuf) und Jahren."""
    out = {}
    b = born.year if born.usable and born.precision >= 9 else None
    d = died.year if died.usable and died.precision >= 9 else None
    for lang, born_word in (("de", "geboren"), ("en", "born")):
        name = occ.get(lang)
        if name and b:
            out[lang] = f"{name} ({b}–{d})" if d else f"{name} ({born_word} {b})"
    return out


def aliases(rec: dict, label: str) -> list[str]:
    """Namensvarianten mit ausgeschriebenem Vornamen in lateinischer Schrift."""
    names = search_names({"preferredNameForThePerson": rec.get("variantNameForThePerson") or []})
    return [n for n in names if n != label and export.qs_safe(n) and all(ord(c) < 0x250 for c in n)]


def build(rec: dict, occupations: list[dict], places: dict[str, str], date: str,
          links: dict[str, str] | None = None) -> Draft:
    """CREATE-Block (auskommentiert). occupations: [{qid, de, de_f, en, pilot}], places/links: GND → QID."""
    links = links or {}
    out = Draft()
    name = natural_name(rec["preferredNameForThePerson"][0])
    gnd = rec["gnd"]
    ref = f'S248\t{GND_ITEM}\tS227\t"{gnd}"\tS813\t+{date}T00:00:00Z/11'
    born, note_b = life_date(rec, "dateOfBirth")
    died, note_d = life_date(rec, "dateOfDeath")
    out.notes += [n for n in (note_b, note_d) if n]
    sex = [gnd_ref(g.rsplit("#", 1)[-1]) for g in rec.get("gender") or []]
    sex = sex[0] if len(sex) == 1 and sex[0] in GENDER else ""
    first = next((o for o in occupations if o.get("pilot")), occupations[0] if occupations else {})
    occ = {"de": first.get("de_f") if sex == "female" else first.get("de") if sex == "male" else None,
           "en": first.get("en")}
    lines = [f'LAST\tLmul\t"{name}"', f'LAST\tLde\t"{name}"']
    lines += [f'LAST\tD{lang}\t"{text}"' for lang, text in description(rec, occ, born, died).items()]
    lines += [f'LAST\tAmul\t"{a}"' for a in aliases(rec, name)]
    lines.append("LAST\tP31\tQ5")
    if sex:
        lines.append(f"LAST\tP21\t{GENDER[sex]}\t{ref}")
    lines += [f"LAST\tP106\t{o['qid']}\t{ref}" for o in occupations]
    for prop, g, note in (("P569", born, note_b), ("P570", died, note_d)):
        if g.usable and not note:
            lines.append(f"LAST\t{prop}\t{g.qs_time()}\t{ref}")
    for prop, key in (("P19", "placeOfBirth"), ("P20", "placeOfDeath")):
        for v in rec.get(key) or []:
            if q := places.get(gnd_ref(v)):
                lines.append(f"LAST\t{prop}\t{q}\t{ref}")
            else:
                out.notes.append(f"{key} GND {gnd_ref(v)} ohne eindeutiges Item")
    for prop, key, table in (("P937", "placeOfActivity", places), ("P1416", "affiliation", links),
                             ("P101", "fieldOfStudy", links)):
        for v in rec.get(key) or []:
            if q := table.get(gnd_ref(v)):
                lines.append(f"LAST\t{prop}\t{q}\t{ref}")
            else:
                out.notes.append(f"{key} https://d-nb.info/gnd/{gnd_ref(v)} ohne eindeutiges Item")
    lines.append(f'LAST\tP227\t"{gnd}"')
    lines += [f'LAST\tP214\t"{v}"\t{ref}' for v in (rec.get("viaf") or [])[:1]]
    out.lines = ["#CREATE"] + ["#" + x for x in lines]
    return out
