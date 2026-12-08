"""Nach dem Einspielen: Was aus den QS-Dateien ist in Wikidata angekommen? (Cache 0 h empfohlen)

Je Befehlszeile (auch auskommentierte Prüfzeilen – vielleicht von Hand freigegeben) wird live geprüft:
- `angekommen`: Aussage mit gleichem Wert, alle Qualifikatoren und eine Fundstelle mit gleichem S248
  (und gleicher Kennung, falls angegeben); bei Labels/Beschreibungen: gleicher Text;
- `teilweise`: Aussage da, aber Qualifikator oder Fundstelle fehlt;
- `fehlt`: kein Wert.
CREATE-Blöcke werden über ihre GND (P227) gesucht.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import entities, statements

NAME = re.compile(r"^\d{4}-\d{2}-\d{2}_(P\d+|[LDA][a-z]{2,3})_naturwissenschaft_.*_part\d+\.txt$")


@dataclass
class Command:
    datei: str
    zeile: int
    qid: str
    prop: str
    value: str
    qualifiers: list[tuple[str, str]] = field(default_factory=list)
    refs: list[tuple[str, str]] = field(default_factory=list)
    commented: bool = False
    create_gnd: str = ""  # CREATE-Block: GND aus der P227-Zeile


def parse_file(path: Path) -> list[Command]:
    out: list[Command] = []
    create: Command | None = None
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.startswith("## "):
            continue
        commented = raw.startswith("#")
        line = raw[1:] if commented else raw
        if line.strip() == "CREATE":
            create = Command(path.name, n, "", "CREATE", "", commented=commented)
            out.append(create)
            continue
        f = line.split("\t")
        if len(f) < 3:
            continue
        if f[0] == "LAST":
            if create and f[1] == "P227":
                create.create_gnd = f[2].strip('"')
            continue
        create = None
        c = Command(path.name, n, f[0], f[1], f[2], commented=commented)
        rest = f[3:]
        for k, v in zip(rest[0::2], rest[1::2]):
            (c.refs if k.startswith("S") else c.qualifiers).append(("P" + k[1:] if k.startswith("S") else k, v))
        out.append(c)
    return out


def _match(wd_value, v: str) -> bool:
    if v.startswith('"'):
        return wd_value == v.strip('"')
    return statements.equal(wd_value, v)


def check(c: Command, e: dict | None) -> tuple[str, str]:
    """(Status, Hinweis) für einen Befehl gegen das Item (slim-Form von entities.fetch)."""
    if not e or e.get("missing"):
        return "fehlt", "Item nicht gefunden"
    if c.prop[0] in "LD" and c.prop[1:].isalpha():
        kind = "labels" if c.prop[0] == "L" else "descriptions"
        have = (e.get(kind) or {}).get(c.prop[1:])
        want = c.value.strip('"')
        if have == want:
            return "angekommen", ""
        return ("fehlt", "leer") if not have else ("fehlt", f"anderer Text: {have}")
    sts = [s for s in entities.statements(e, c.prop, deprecated=True) if _match(s["v"], c.value)]
    if not sts:
        return "fehlt", ""
    best, missing = "teilweise", []
    for s in sts:
        miss = [f"{p}={v}" for p, v in c.qualifiers if not any(_match(x, v) for x in (s.get("q") or {}).get(p, []))]
        ref_ok = not c.refs or any(all(any(_match(x, v) for x in r.get(p, [])) for p, v in c.refs if p != "P813")
                                   for r in s.get("refs") or [])
        if not miss and ref_ok:
            return "angekommen", "" if s.get("rank") != "deprecated" else "Rang veraltet"
        missing = miss + ([] if ref_ok else ["Fundstelle"])
    return best, "fehlt: " + ", ".join(missing)
