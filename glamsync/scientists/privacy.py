"""Sperrliste für lebende Personen aus P8274 („living people protection class“).

Nicht aus dem Gedächtnis: Die Liste wird per SPARQL aus den P8274-Werten aller Properties abgeleitet
und mit Stand und Abfrage in config/sperrliste_p8274.yaml geschrieben. Regeln (ohne Netz, getestet):

- P21 nie aus dem GND-Feld `gender`: Es ist nicht erkennbar, ob es aus einer Quelle oder aus dem
  Vornamen stammt (Entscheidung 07.12.2026). P21 nur mit ausdrücklicher Quelle, nie aus dem Namen.
- Ethnie, Religion, sexuelle Orientierung, Parteizugehörigkeit werden nie erzeugt (NEVER), auch nicht
  für Verstorbene; P21 nur mit ausdrücklicher Quelle, nie aus dem Namen.
- Für Lebende: Properties der Sperrliste nur mit Beleg aus offener Quelle (Zeitung, Verlag, Institution),
  nie aus geschlossenen Datenbanken.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import yaml

from ..sources.wikidata import Wikidata

QUERY = """SELECT ?prop ?cls WHERE { ?prop wdt:P8274 ?cls . ?prop a wikibase:Property . }"""

# Properties, die das Werkzeug grundsätzlich nicht erzeugt (Aufgabenstellung), auch nicht für Verstorbene.
# Labels prüft `scientists props` (props.EXPECTED). Das Werkzeug erzeugt ohnehin nur Properties aus
# einer festen Liste; diese Menge sichert das zusätzlich ab.
NEVER = {"P172": "ethnic group", "P140": "religion or worldview", "P91": "sexual orientation",
         "P102": "member of political party"}

OPEN_SOURCE_KINDS = frozenset({"zeitung", "verlag", "institution"})


def build(wd: Wikidata, labels: dict[str, dict]) -> dict:
    """→ {stand, abfrage, klassen: {Q: label}, properties: {P: {label, klassen}}, nie_erzeugen: [P]}"""
    rows = wd.query(QUERY)
    props: dict[str, set[str]] = {}
    for r in rows:
        p = r["prop"].rsplit("/", 1)[-1]
        props.setdefault(p, set()).add(r["cls"].rsplit("/", 1)[-1])
    classes = sorted({c for cs in props.values() for c in cs})
    lab = lambda q: (labels.get(q, {}).get("labels", {}).get("en", {}) or {}).get("value", "")
    out = {
        "stand": dt.date.today().isoformat(),
        "abfrage": QUERY,
        "klassen": {c: lab(c) for c in classes},
        "properties": {p: {"label": lab(p), "klassen": sorted(cs)}
                       for p, cs in sorted(props.items(), key=lambda kv: int(kv[0][1:]))},
    }
    out["nie_erzeugen"] = sorted(NEVER, key=lambda p: int(p[1:]))
    return out


def write(data: dict, path: Path) -> None:
    head = ("# Vom Tool erzeugt (python -m glamsync scientists props) – nicht von Hand ändern.\n"
            "# Properties mit P8274 „living people protection class“; Abfrage und Stand siehe unten.\n")
    path.write_text(head + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")


def load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}


def allowed(prop: str, living: bool, blocklist: dict, source_kind: str = "") -> tuple[bool, str]:
    """Darf eine Aussage mit `prop` erzeugt werden? → (erlaubt, Grund)."""
    if prop in NEVER or prop in set(blocklist.get("nie_erzeugen", [])):
        return False, "wird nie erzeugt"
    if living and prop in (blocklist.get("properties") or {}):
        if source_kind not in OPEN_SOURCE_KINDS:
            return False, "Lebende: nur mit Beleg aus offener Quelle (Zeitung, Verlag, Institution)"
    return True, ""
