"""Suchprofil laden (config/naturwissenschaft.yaml) und die darin genannten QIDs aufzählen."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .. import config

CONFIG_DIR = config.PROJECT_ROOT / "config"
PROFILE_PATH = CONFIG_DIR / "naturwissenschaft.yaml"
STATES_PATH = CONFIG_DIR / "europa_staaten.yaml"
BLOCKLIST_PATH = CONFIG_DIR / "sperrliste_p8274.yaml"


@dataclass
class Cohort:
    key: str
    description: str
    status: str
    born_from: int
    born_to: int
    active_from: int
    active_to: int
    occupations: dict[str, str]
    fields: dict[str, str]
    engineering_occupations: dict[str, str] = field(default_factory=dict)
    target: int = 30
    gnd_occupations: dict[str, dict] = field(default_factory=dict)   # GND-Sachbegriff → {name, p106}

    def occupation_qids(self, engineering: bool = False) -> list[str]:
        occ = dict(self.occupations)
        if engineering:
            occ.update(self.engineering_occupations)
        return list(occ)


def load(path: Path | None = None) -> dict:
    return yaml.safe_load((path or PROFILE_PATH).read_text(encoding="utf-8"))


def cohort(profile: dict, key: str) -> Cohort:
    c = profile["kohorten"][key]
    return Cohort(
        key=key, description=c.get("beschreibung", ""), status=c.get("status", "historisch"),
        born_from=int(c["geboren_von"]), born_to=int(c["geboren_bis"]),
        active_from=int(c["wirken_von"]), active_to=int(c["wirken_bis"]),
        occupations=dict(c.get("berufe") or {}), fields=dict(c.get("fachgebiete") or {}),
        engineering_occupations=dict(c.get("berufe_ingenieur") or {}), target=int(c.get("ziel_shortlist", 30)),
        gnd_occupations={str(k): v for k, v in (c.get("gnd_berufe") or {}).items()},
    )


def living_cutoff_year(profile: dict, today: dt.date | None = None) -> int:
    """Geboren nach diesem Jahr und ohne Sterbedatum → gilt als lebend (Wikidata:Living people)."""
    today = today or dt.date.today()
    return today.year - int(profile.get("lebend_grenze_jahre", 110))


def annotated_qids(profile: dict) -> dict[str, str]:
    """Alle QIDs des Profils mit ihrer Anmerkung (erwarteter Name), zur Prüfung gegen Wikidata."""
    out: dict[str, str] = {}
    for c in (profile.get("kohorten") or {}).values():
        for key in ("berufe", "berufe_ingenieur", "berufe_nicht_im_pilot", "fachgebiete"):
            out.update({q: str(v) for q, v in (c.get(key) or {}).items()})
    eu = profile.get("europa") or {}
    out.update({q: str(v) for q, v in (eu.get("zusaetzlich") or {}).items()})
    for q, v in (eu.get("grenzfaelle") or {}).items():
        out[q] = str(v.get("name", "")) if isinstance(v, dict) else str(v)
    for src in (profile.get("belege") or {}).values():
        if not isinstance(src, dict):
            continue
        for key in ("kennungen", "beschrieben_in", "mitglied_in", "klassen"):
            out.update({q: str(v or "") for q, v in (src.get(key) or {}).items()})
    for q, v in ((profile.get("kalender") or {}).get("julianisch_bis") or {}).items():
        out[q] = str(v.get("name", ""))
    return out


def evidence_sources(profile: dict) -> dict:
    """Belegquellen je Klasse: {klasse: {"kennungen": {P}, "beschrieben_in": {Q}, "mitglied_in": {Q},
    "aussagen": {P}}}, dazu "benennung_klassen" und "nur_hinweis". Allgemeine Nachschlagewerke werden nach
    Schalter der Klasse fachlexikon zugeschlagen."""
    b = profile.get("belege") or {}
    out: dict = {}
    for cls in ("fachlexikon", "akademie", "professorenkatalog", "nachlass"):
        src = b.get(cls) or {}
        out[cls] = {k: set(src.get(k) or ()) for k in ("kennungen", "beschrieben_in", "mitglied_in", "aussagen")}
    if b.get("allgemeine_nachschlagewerke_zaehlen"):
        gen = b.get("allgemeinlexikon") or {}
        out["fachlexikon"]["kennungen"] |= set(gen.get("kennungen") or ())
        out["fachlexikon"]["beschrieben_in"] |= set(gen.get("beschrieben_in") or ())
    out["benennung_klassen"] = set((b.get("benennung") or {}).get("klassen") or ())
    out["nur_hinweis"] = set((b.get("nur_hinweis") or {}).get("kennungen") or ())
    return out


def julian_until(profile: dict) -> dict[str, int]:
    """Staat → letztes Jahr mit julianischem Kalender (Tagesdaten davor: zu_pruefen)."""
    return {q: int(v["bis"]) for q, v in ((profile.get("kalender") or {}).get("julianisch_bis") or {}).items()}


def borderline(profile: dict) -> dict[str, str]:
    """Staat → Art des Grenzfalls (TR, kaukasus, asiatisch_pruefen)."""
    g = (profile.get("europa") or {}).get("grenzfaelle") or {}
    return {q: (v.get("art") if isinstance(v, dict) else str(v)) for q, v in g.items()}
