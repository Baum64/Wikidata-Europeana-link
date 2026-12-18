"""Freigegebene Fachquellen in größerem Umfang lesen → Faktendatei für `scientists aussagen` (Skalierung).

Freigabe des Nutzers am 07.12.2026: ÖBL, Biografický slovník českých zemí (BSČZ), GEPRIS Historisch (nur der
Zenodo-Datensatz, CC BY 4.0) und der Datenabzug der Deutschen Biographie. Zurückgestellt sind SBL,
Professorenkataloge, Treccani und weitere Quellen. Am 08.12.2026 freigegeben: Sächsische Biografie
(nur die Datenfelder neben dem Artikel).

Was ohne Raten maschinell lesbar ist:
  ÖBL     Kopfzeile „* Ort, T. M. JJJJ; † Ort, T. M. JJJJ.“ → P569/P570; Orte nur als Bestätigung eines
          vorhandenen Wikidata-Werts (Lehre 2: kein Namensabgleich, der ein neues Item wählt)
  BSČZ    Felder „Datum/Místo narození/úmrtí“ → wie ÖBL
  SäBi    Felder „geboren:/gestorben:“ → wie ÖBL
  GEPRIS  Anträge aus den Bundesarchiv-Akten: Antragsteller/in mit Wirkungsort und von GEPRIS recherchiertem
          Wikidata-Item der damaligen Einrichtung → P108 (ohne Zeitqualifikatoren; die Antragsjahre stehen im
          Hinweis). Lebensdaten, Orte, Kurztext und Geschlecht übernimmt GEPRIS aus GND und Wikidata
          (Datenhandbuch 4.3.9–4.3.16) – sie sind kein unabhängiger Beleg und werden nicht verwendet.
  DB      Der Datenabzug hat nur Jahre, automatisch geokodierte Orte (OSM, mit „?“) und Freitext-Berufe;
          er dient hier nicht als Beleg (siehe README).
Fließtext (Arbeitgeber, Mitgliedschaften aus den Artikeln) wird hier nicht ausgewertet.
Konfession, Herkunft, Familie werden nie gelesen.
"""

from __future__ import annotations

import csv
import re
from datetime import date as _date
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from . import dates
from . import entities as E

OEBL, BSCZ, GEPRIS, SAEBI = "P6194", "P9160", "P9044", "P1710"
SOURCES = {
    "oebl": {"s248": "Q25666", "prop": OEBL, "url": "https://www.biographien.ac.at/oebl/oebl_{}.xml",
             "lizenz": "CC BY-NC-SA 3.0 AT", "abstand": 1.0},
    "bscz": {"s248": "Q29538944", "prop": BSCZ, "url": "https://biography.hiu.cas.cz/wiki/?curid={}",
             "lizenz": "CC BY-NC-SA 4.0", "abstand": 5.0},
    "gepris": {"s248": "Q104599609", "prop": GEPRIS, "url": "", "lizenz": "CC BY 4.0 (Zenodo 10.5281/zenodo.14849869)",
               "abstand": 0.0},
    "saebi": {"s248": "Q1228663", "prop": SAEBI, "url": "https://saebi.isgv.de/person/snr/{}",
              "lizenz": "Urheberrecht ISGV, keine freie Lizenz (nur Einzelfakten)", "abstand": 5.0},
}
# GEPRIS: Beihilfearten, bei denen der Wirkungsort der Antragstellenden ihre Arbeitsstätte ist
# (Druckzuschüsse: auch posthum; Stipendien: Wirkungsort der Stipendiaten → ausgeschlossen)
GEPRIS_BEIHILFEN = {"Sachbeihilfe", "Geräte", "Reisebeihilfe", "Forschungsauftrag", "Literaturbeschaffung"}
GEPRIS_ROLLEN = {"Antragsteller", "Antragstellerin"}
UNSICHER = re.compile(r"\b(um|ca\.?|vor|nach|zwischen|oder|bzw\.?|kolem|asi|před|po)\b|\?", re.I)


# --- Daten ----------------------------------------------------------------------------------------------
_DMY = re.compile(r"^(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{3,4})$")
_Y = re.compile(r"^(\d{3,4})$")


def parse_date(raw: str) -> dict | None:
    """„3. 10. 1869“ → Tag, „1869“ → Jahr; alles Unsichere → None."""
    s = raw.strip().rstrip(".").strip()
    if not s or UNSICHER.search(s):
        return None
    m = _DMY.match(s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            _date(y, mo, d)                                # 31. 2. → unlesbar
        except ValueError:
            return None
        return {"time": f"+{y:04d}-{mo:02d}-{d:02d}T00:00:00Z", "precision": 11}
    m = _Y.match(s)
    if m:
        return {"time": f"+{int(m.group(1)):04d}-00-00T00:00:00Z", "precision": 9}
    return None


def qs_time(v: dict) -> str:
    return f"{v['time']}/{v['precision']}"


# --- ÖBL ------------------------------------------------------------------------------------------------
_DATE_TAIL = r"((?:\d{1,2}\.\s*\d{1,2}\.\s*)?\d{3,4})"
_SEG = r"\s*([^;†*]*?),?\s*" + _DATE_TAIL + r"(?=\s*(?:[;.(]|$))"
# ältere Bände „* Ort, Datum; † Ort, Datum.“, Online-Edition „Geb. Ort, Datum; gest. Ort, Datum;“
# („geb.“ klein = geborene, gehört zu Angehörigen → nicht als Marke)
_OEBL_BIRTH = re.compile(r"(?:\*|\bGeb\.)" + _SEG)
_OEBL_DEATH = re.compile(r"(?:†|\bgest\.)" + _SEG)
_EBENDA = re.compile(r"^(ebenda|ebd\.?|ebendort|ebda\.?)$", re.I)


@dataclass
class Lebensdaten:
    geburt_ort: str = ""
    geburt_datum: str = ""
    tod_ort: str = ""
    tod_datum: str = ""
    zeile: str = ""
    hinweise: list[str] = field(default_factory=list)


def oebl_header(text: str) -> Lebensdaten | None:
    """Lebensdaten vom Anfang des Artikels; der Todeseintrag muss direkt auf den Geburtseintrag folgen
    (spätere „gest.“ gehören zu Angehörigen)."""
    for para in text.split("\n"):
        p = para.strip()
        b = _OEBL_BIRTH.search(p)
        if not b or b.start() > 250:
            continue
        rest = p[b.end(): b.end() + 120]
        d = _OEBL_DEATH.match(rest.lstrip(" ;"))
        out = Lebensdaten(geburt_ort=b.group(1).strip(" ,"), geburt_datum=b.group(2))
        end = b.end()
        if d:
            out.tod_ort, out.tod_datum = d.group(1).strip(" ,"), d.group(2)
            end += (len(rest) - len(rest.lstrip(" ;"))) + d.end()
            if _EBENDA.match(out.tod_ort) and out.geburt_ort:
                out.tod_ort = out.geburt_ort
        out.zeile = p[b.start():end].strip()
        return out
    return None


# --- BSČZ -----------------------------------------------------------------------------------------------
BSCZ_FIELDS = {"Datum narození": "geburt_datum", "Místo narození": "geburt_ort",
               "Datum úmrtí": "tod_datum", "Místo úmrtí": "tod_ort"}
# alle Feldlabels der Seite: leeres Feld → nächste Zeile ist ein Label, kein Wert
BSCZ_LABELS = set(BSCZ_FIELDS) | {"Povolání", "Významnost", "Trvalý odkaz", "Literatura", "Reference", "Pseudonym",
                                  "Jiné jméno", "Rodné jméno", "Dílo", "Prameny"}


def bscz_fields(text: str) -> Lebensdaten | None:
    lines = [x.strip() for x in text.split("\n") if x.strip()]
    out, seen = Lebensdaten(), False
    for i, x in enumerate(lines[:-1]):
        if x in BSCZ_FIELDS and not getattr(out, BSCZ_FIELDS[x]):
            nxt = lines[i + 1]
            if nxt not in BSCZ_LABELS:
                setattr(out, BSCZ_FIELDS[x], nxt)
                seen = True
    if not seen:
        return None
    out.zeile = "; ".join(f"{k}: {getattr(out, v)}" for k, v in BSCZ_FIELDS.items() if getattr(out, v))
    return out


# --- Sächsische Biografie -------------------------------------------------------------------------------
SAEBI_FIELDS = {"geboren:": "geburt", "gestorben:": "tod"}
_SAEBI_VALUE = re.compile(r"^(?P<datum>.*?)\s*(?:(?:^|\s)in\s+(?P<ort>.+))?$")


def saebi_fields(text: str) -> Lebensdaten | None:
    """„geboren:“ / „03.05.1912 in München“ – nur die erste Nennung je Feld (Datenspalte der Person)."""
    lines = [x.strip() for x in text.split("\n") if x.strip()]
    out, shown = Lebensdaten(), {}
    for i, x in enumerate(lines[:-1]):
        key = SAEBI_FIELDS.get(x)
        if not key or x in shown or lines[i + 1].endswith(":"):
            continue
        shown[x] = lines[i + 1]
        m = _SAEBI_VALUE.match(lines[i + 1])
        setattr(out, f"{key}_datum", m["datum"].strip())
        setattr(out, f"{key}_ort", (m["ort"] or "").strip())
    if not shown:
        return None
    out.zeile = "; ".join(f"{k} {v}" for k, v in shown.items())
    return out


# --- Orte: nur Bestätigung vorhandener Werte --------------------------------------------------------------
PLACE_LANGS = ("de", "cs", "en", "mul", "sk", "pl", "hu", "sl", "hr", "it")


def place_names(raw: str) -> list[str]:
    """„Brünn (Brno)“ → [Brünn, Brno]; „Neudorf, Mähren“ → [Neudorf]."""
    names = [raw.split("(")[0].split(",")[0]]
    names += re.findall(r"\(([^),]+)", raw)
    return [n.strip() for n in names if len(n.strip()) > 2 and not n.strip().endswith(".")]   # „(D)“, „(Stmk.)“


def entity_names(e: dict) -> set[str]:
    out = {(e.get("labels") or {}).get(l) for l in PLACE_LANGS}
    for l in PLACE_LANGS:
        out.update((e.get("aliases") or {}).get(l, []) or [])
    return {x.casefold() for x in out if x}


def place_fact_kind(raw: str, wd_places: dict[str, dict]) -> tuple[str, str]:
    """→ (art, QID oder Hinweis). art: bestaetigt | widerspruch | fehlt | unklar."""
    if not raw:
        return "unklar", ""
    if re.search(r"\b(bei|nahe|u\.|in der Nähe|u)\b", raw) or UNSICHER.search(raw):
        return "unklar", f"Ort ungenau: „{raw}“"
    if not wd_places:
        return "fehlt", f"Ort laut Quelle „{raw}“ – Item von Hand wählen"
    names = {n.casefold() for n in place_names(raw)}
    hits = [q for q, e in wd_places.items() if names & entity_names(e)]
    if len(hits) == 1:
        return "bestaetigt", hits[0]
    shown = ", ".join(f"{q} {next(iter(sorted(entity_names(e))), '')}" for q, e in wd_places.items())
    return "widerspruch", f"Quelle „{raw}“, Wikidata {shown}"


# --- GEPRIS ---------------------------------------------------------------------------------------------
@dataclass
class Antrag:
    antrag: str
    datum: str
    beihilfe: str
    einrichtung: str
    ort: str
    qid: str
    quelle: str


def _qid(link: str) -> str:
    m = re.search(r"(Q\d+)$", link.strip())
    return m.group(1) if m else ""


def gepris_load(folder: Path, ids: set[str]) -> tuple[dict[str, list[Antrag]], dict[str, str]]:
    """(GEPRIS-Personen-ID → Anträge mit Wirkungsort-Item, ID → Wikidata-QID laut GEPRIS)."""
    out: dict[str, list[Antrag]] = defaultdict(list)
    with (folder / "GH_KERNDATEN.csv").open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            pid = r["P_Identifier"]
            if pid not in ids or r["P_Antragsrolle"] not in GEPRIS_ROLLEN or r["E_Rolle"] != "Wirkungsort":
                continue
            if r["A_Beihilfeart"] not in GEPRIS_BEIHILFEN:
                continue
            out[pid].append(Antrag(r["A_Antrags_ID"], r["A_Entscheidungsdatum"], r["A_Beihilfeart"],
                                   r["E_Name"], r["E_Ort"], _qid(r["E_Wikidata_Link"]), r["A_Quellen"]))
    wd: dict[str, str] = {}
    with (folder / "GH_PERSONMERKMAL.csv").open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            if r["P_Identifier"] in ids:
                wd[r["P_Identifier"]] = _qid(r["P_Wikidata_Link"])
    return dict(out), wd


def _year(datum: str) -> str:
    m = re.search(r"(\d{4})$", datum)
    return m.group(1) if m else "?"


def gepris_facts(qid: str, pid: str, antraege: list[Antrag], gepris_qid: str, key: str) -> list[dict]:
    """Je Einrichtung eine P108-Aussage; Einrichtungen ohne Item nur als Prüfhinweis."""
    if gepris_qid and gepris_qid != qid:
        return [{"p": "P108", "quelle": key, "status": "pruefen",
                 "hinweis": f"GEPRIS {pid} verweist auf {gepris_qid}, nicht auf {qid} – Identität klären"}]
    by: dict[str, list[Antrag]] = defaultdict(list)
    for a in antraege:
        by[a.qid or f"ohne:{a.einrichtung}"].append(a)
    out = []
    for k, xs in by.items():
        years = sorted({_year(a.datum) for a in xs})
        span = years[0] if len(years) == 1 else f"{years[0]}–{years[-1]}"
        names = sorted({a.einrichtung for a in xs})
        fund = (f"Wirkungsort „{'; '.join(names)}“ in {len(xs)} Antrag/Anträgen {span} "
                f"(Antrag {', '.join(a.antrag for a in xs[:5])}{' …' if len(xs) > 5 else ''})")
        if k.startswith("ohne:"):
            out.append({"p": "P108", "quelle": key, "status": "pruefen", "fundstelle": fund,
                        "hinweis": "Einrichtung ohne Wikidata-Item in GEPRIS – Schritt 5"})
        else:
            out.append({"p": "P108", "v": k, "quelle": key, "fundstelle": fund,
                        "hinweis": f"Antragsjahre {span}; keine Beginn-/Enddaten"})
    return out


# --- Lebensdaten → Fakten ---------------------------------------------------------------------------------
def life_facts(e: dict, ld: Lebensdaten, key: str, place_entities: dict[str, dict],
               julian_until: dict[str, int]) -> list[dict]:
    out: list[dict] = []
    countries = set(E.values(e, "P27"))
    for prop, raw in (("P569", ld.geburt_datum), ("P570", ld.tod_datum)):
        if not raw:
            continue
        v = parse_date(raw)
        if v is None:
            out.append({"p": prop, "quelle": key, "status": "pruefen", "fundstelle": ld.zeile,
                        "hinweis": f"Datum unsicher oder unlesbar: „{raw}“"})
            continue
        have = [x for x in E.values(e, prop) if dates.wd_parts(x)]
        if v["precision"] == 9 and any(dates.wd_parts(x)[0] == int(v["time"][1:5]) for x in have):
            continue                                       # nur Jahr, passt zu genauerem Wikidata-Wert
        fact = {"p": prop, "v": qs_time(v), "quelle": key, "fundstelle": ld.zeile}
        if v["precision"] == 11:
            g = dates.GndDate(raw, "ok", int(v["time"][1:5]), int(v["time"][6:8]), int(v["time"][9:11]), 11)
            g = dates.calendar_check(g, countries, julian_until)
            if not g.usable:
                fact.update(status="pruefen", hinweis=g.note)
        out.append(fact)
    for prop, raw in (("P19", ld.geburt_ort), ("P20", ld.tod_ort)):
        if not raw:
            continue
        have = {q: place_entities.get(q, {}) for q in E.values(e, prop) if isinstance(q, str) and q.startswith("Q")}
        kind, info = place_fact_kind(raw, have)
        if kind == "bestaetigt":
            out.append({"p": prop, "v": info, "quelle": key, "fundstelle": ld.zeile,
                        "hinweis": f"Ortsname „{raw}“ = Label/Alias des vorhandenen Werts"})
        elif info:
            out.append({"p": prop, "quelle": key, "status": "pruefen", "fundstelle": ld.zeile, "hinweis": info})
    return out
