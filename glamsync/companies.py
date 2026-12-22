"""Unternehmen in Europa mit Technik-, Wissenschafts- oder GLAM-Bezug ↔ GLEIF (`unternehmen`). Schreibt nur Dateien.

Pool je Land (P17): Items, deren P31 unter Unternehmen (Q4830453, Q783794, Q6881511) fällt – ohne Hochschulen,
Bildungseinrichtungen und Behörden –, und die mindestens einen Bezug haben:
  wissenschaft  ROR-ID (P6782) oder EU-Teilnehmercode (P5785)
  technik       Branche (P452) unter einer der TECH_ROOTS
  glam          Betreiber oder Eigentümer (P137/P127) eines Museums, Archivs oder einer Bibliothek
  kennung       ISIN (P946) oder BIC (P2627) – Kandidaten für P1278 über die GLEIF-Zuordnungsdateien

Zuordnung nur über Kennungen, nie über Namen:
  - Items mit genau einer LEI (P1278) bekommen Vorschläge aus ihrem GLEIF-Satz.
  - P1278 neu nur über die Registernummer des Landes (REGISTRY) mit genau einem passenden GLEIF-Satz,
    oder über ISIN (P946) / BIC (P2627) mit den Zuordnungsdateien von GLEIF: alle Kennungen des Items führen
    zu genau einer LEI, Sitz laut GLEIF im Land, Name teilt ein Wort mit Label/Alias (sonst Prüfdatei).
  - Mit `--namensuche`: P1278 über Name + Sitz, nur Prüfdatei (match_name). GLEIF-Volltextsuche im Land, ohne
    Fonds; Kandidat, wenn der Namenskern (ohne Rechtsform) des GLEIF-Namens den eines Labels/Alias/P1448
    enthält oder umgekehrt, und die Stadt (Rechts- oder Hauptsitz) P159 oder einem Ort darüber gleicht.
    Genau ein Kandidat → Prüfdatei (ohne P159 mit Hinweis); mehrere oder anderer Sitz → nur Bericht.

Felder (Aktion neu | pruefen | bericht | vorhanden):
  P1278  LEI über die Registernummer; nur wenn kein anderes Item die LEI trägt
  P1448  rechtlicher Name. Neu nur, wenn das Item keinen hat und die Schreibweise gesichert ist (GLEIF schreibt
         viele Namen in Großbuchstaben: dann nur mit gleich geschriebenem Label/Alias). Namensänderung laut GLEIF:
         neuer Name mit P580, früherer mit P582 (Prüfdatei)
  P1454  Rechtsform über den ELF-Code (P10421), nur wenn genau ein Item den Code trägt
  P749   direkte Mutter (GLEIF Level 2, IS_DIRECTLY_CONSOLIDATED_BY) als Item mit dieser LEI
  P576   Auflösung (GLEIF: Unternehmen INACTIVE) – nur Prüfdatei, mit Nachfolger (P1366) falls bekannt
Abweichungen (anderer Name, andere Rechtsform, andere Mutter, anderes Land) stehen nur im Bericht.
Abgelaufene LEIs (LAPSED) liefern nur Prüfvorschläge; DUPLICATE/ANNULLED gar keine.
Fundstelle: S248 Q55259097 (Global LEI Index) + S1278 <LEI> + S813.
"""

from __future__ import annotations

import csv
import logging
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from . import export
from .sources import gleif as G

log = logging.getLogger(__name__)

FIELDS = ("P1278", "P1448", "P1454", "P749", "P576")
BEZUG = ("wissenschaft", "technik", "glam", "kennung")
NEU, PRUEFEN, BERICHT, VORHANDEN = "neu", "pruefen", "bericht", "vorhanden"

BUSINESS_ROOTS = ("Q4830453", "Q783794", "Q6881511")  # Unternehmen, Gesellschaft, Betrieb
GLAM_ROOTS = ("Q33506", "Q166118", "Q7075")  # Museum, Archiv, Bibliothek
# keine Unternehmen, auch wenn ihre Klassen in Wikidata teils unter „Unternehmen“ hängen
EXCLUDE_ROOTS = ("Q3918", "Q38723", "Q2385804", "Q327333")  # Universität, Hochschule, Bildungseinrichtung, Behörde
TECH_ROOTS = (
    "Q11023",  # Ingenieurwesen
    "Q11661",  # Informationstechnik
    "Q43035",  # Elektrotechnik
    "Q101333",  # Maschinenbau
    "Q207652",  # chemische Industrie
    "Q507443",  # pharmazeutische Industrie
    "Q3477363",  # Luft- und Raumfahrtindustrie
    "Q190117",  # Automobilindustrie
    "Q880371",  # Softwareindustrie
    "Q7108",  # Biotechnologie
    "Q2151621",  # Energiewirtschaft
    "Q2316331",  # Elektrizitätswirtschaft
    "Q48767813",  # erneuerbare Energien (Branche)
    "Q2401742",  # Telekommunikation (Branche)
    "Q2986369",  # Halbleiterindustrie
    "Q5358497",  # Elektronikindustrie
    "Q56604313",  # optische Industrie
    "Q474200",  # Schiffbau
    "Q1519843",  # Medizintechnik
    "Q276099",  # Forschung und Entwicklung
)

# Registernummer je Land (ISO): Property und Varianten der Schreibweise für die GLEIF-Suche
REGISTRY = {
    "DK": "P1059",  # CVR
    "FR": "P1616",  # SIREN
    "NL": "P3220",  # KvK
    "BE": "P3376",  # Unternehmensnummer
    "SE": "P6460",  # Organisationsnummer
    "FI": "P12980",  # Y-tunnus
    "CZ": "P4156",  # IČO
    "PL": "P12228",  # KRS
    "AT": "P5285",  # Firmenbuchnummer
}

# Sprache des rechtlichen Namens, wenn GLEIF keine angibt (nur Länder mit einer Amtssprache für Firmennamen)
COUNTRY_LANG = {"DE": "de", "AT": "de", "FR": "fr", "IT": "it", "ES": "es", "PT": "pt", "NL": "nl", "DK": "da",
                "SE": "sv", "PL": "pl", "CZ": "cs", "SK": "sk", "HU": "hu", "SI": "sl", "HR": "hr", "RO": "ro",
                "BG": "bg", "GR": "el", "CY": "el", "IE": "en", "EE": "et", "LV": "lv", "LT": "lt", "TR": "tr"}
BAD_LEI = {"DUPLICATE", "ANNULLED"}
ELF_NONE = {"8888", "9999"}  # kein ELF-Code vergeben


@dataclass
class Row:
    qid: str
    prop: str
    value: str  # Vorschlag; bei P1448 „sprache:text“, bei Beziehungen das Ziel-Item, bei P576 das Datum
    action: str
    note: str = ""
    lei: str = ""
    current: str = ""  # Wert(e) am Item
    quals: str = ""  # fertige QS-Qualifikatoren, z. B. "\tP580\t+2026-11-25T00:00:00Z/11"


# --- Hilfen (ohne Netz) ------------------------------------------------------------------------------------
def norm_name(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).casefold().replace("ı", "i")  # türkisch: ALTINDAĞ = Altındağ
    return "".join(c for c in s if c.isalnum())


def norm_number(s: str) -> str:
    """Registernummer zum Vergleich: nur Buchstaben/Ziffern, groß, ohne „FN“-Präfix und führende Nullen."""
    s = re.sub(r"[^0-9A-Za-z]", "", s or "").upper()
    if s.startswith("FN") and s[2:3].isdigit():
        s = s[2:]
    return s.lstrip("0")


def number_variants(iso: str, v: str) -> list[str]:
    """Schreibweisen einer Registernummer, wie sie bei GLEIF vorkommen können."""
    raw = (v or "").strip()
    alnum = re.sub(r"[^0-9A-Za-z]", "", raw)
    out = [raw, alnum]
    digits = re.sub(r"\D", "", raw)
    if iso == "SE" and len(digits) == 10:
        out.append(f"{digits[:6]}-{digits[6:]}")
    if iso == "FI" and len(digits) == 8:
        out.append(f"{digits[:7]}-{digits[7]}")
    if iso == "BE" and len(digits) in (9, 10):
        d = digits.zfill(10)
        out += [d, f"{d[:4]}.{d[4:7]}.{d[7:]}"]
    if iso == "AT":
        m = re.match(r"^(?:FN)?\s*0*(\d+)\s*([a-zA-Z])$", alnum)
        if m:
            out += [f"FN {m[1]}{m[2].lower()}", f"{m[1]}{m[2].lower()}", f"FN{m[1]}{m[2].lower()}"]
    if iso == "PL" and digits:
        out.append(digits.zfill(10))
    return list(dict.fromkeys(x for x in out if x))


def is_upper(s: str) -> bool:
    """Schreibweise ungesichert: ein Wort ab 5 Buchstaben ganz in Großbuchstaben (STEELSERIES ApS, OMTERRA SA);
    kurze Abkürzungen (DHI, SP Group) gelten als gewollt."""
    return any(len(w) >= 5 and w.isupper() for w in re.findall(r"[^\W\d_]+", s))


def known_spellings(e: dict) -> list[str]:
    out = list((e.get("labels") or {}).values())
    for xs in (e.get("aliases") or {}).values():
        out += xs
    return out


def spelled(name: str, e: dict) -> str | None:
    """Name in gesicherter Schreibweise: GLEIF-Name, falls nicht in Großbuchstaben, sonst ein gleich lautendes
    Label/Alias des Items."""
    if not is_upper(name):
        return name
    n = norm_name(name)
    return next((x for x in known_spellings(e) if norm_name(x) == n and not is_upper(x)), None)


def name_lang(rec: G.LeiRecord) -> str:
    lang = (rec.language or "").split("-")[0].lower()
    return lang if re.fullmatch(r"[a-z]{2,3}", lang) else COUNTRY_LANG.get(rec.country, "")


def _vals(e: dict, prop: str) -> list:
    from .scientists import entities as E

    return [v for v in E.values(e, prop) if v is not None]


def _monolingual(e: dict) -> list[tuple[str, str, dict]]:
    """P1448-Aussagen als (Sprache, Text, Qualifikatoren)."""
    from .scientists import entities as E

    out = []
    for st in E.statements(e, "P1448"):
        v = st["v"]
        if isinstance(v, str) and ":" in v:
            lang, text = v.split(":", 1)
            out.append((lang, text, st.get("q") or {}))
    return out


def _day(d: str) -> str:
    return f"+{d}T00:00:00Z/11"


# --- Prüfungen (ohne Netz) ---------------------------------------------------------------------------------
def check_name(qid: str, e: dict, rec: G.LeiRecord) -> list[Row]:
    lang = name_lang(rec)
    have = _monolingual(e)
    cur = "; ".join(f"{lg}:{t}" for lg, t, _ in have)
    new_n = norm_name(rec.legal_name)
    prev = [p for p in rec.previous_names if norm_name(p) != new_n]
    change = rec.name_changes[-1] if len(rec.name_changes) == 1 and len(prev) == 1 else ""
    if not rec.legal_name:
        return []
    if not lang:
        return [Row(qid, "P1448", rec.legal_name, BERICHT, "Sprache des Namens unbekannt", rec.lei, cur)]
    name = spelled(rec.legal_name, e)
    if any(norm_name(t) == new_n for _, t, _ in have):
        return [Row(qid, "P1448", rec.legal_name, VORHANDEN, "", rec.lei, cur)]
    old_hits = [(lg, t, q) for lg, t, q in have if prev and norm_name(t) == norm_name(prev[0])]
    rows: list[Row] = []
    if old_hits:  # Item kennt nur den früheren Namen
        if not change:
            return [Row(qid, "P1448", rec.legal_name, BERICHT, f"früherer Name am Item; GLEIF heute "
                        f"„{rec.legal_name}“, Stichtag unbekannt", rec.lei, cur)]
        lg, t, q = old_hits[0]
        if "P582" not in q:
            rows.append(Row(qid, "P1448", f"{lg}:{t}", PRUEFEN, f"früherer Name, Ende laut GLEIF {change}",
                            rec.lei, cur, f"\tP582\t{_day(change)}"))
        if name:
            rows.append(Row(qid, "P1448", f"{lang}:{name}", PRUEFEN, f"Namensänderung laut GLEIF am {change}",
                            rec.lei, cur, f"\tP580\t{_day(change)}"))
        else:
            rows.append(Row(qid, "P1448", rec.legal_name, BERICHT, f"Namensänderung am {change}; Schreibweise "
                            "ungesichert (Großbuchstaben)", rec.lei, cur))
        return rows
    if have:
        return [Row(qid, "P1448", rec.legal_name, BERICHT, "anderer rechtlicher Name am Item", rec.lei, cur)]
    if not name:
        return [Row(qid, "P1448", f"{lang}:{rec.legal_name}", PRUEFEN, "GLEIF schreibt Großbuchstaben – "
                    "Schreibweise prüfen", rec.lei)]
    if change:
        rows.append(Row(qid, "P1448", f"{lang}:{name}", PRUEFEN, f"Namensänderung laut GLEIF am {change}",
                        rec.lei, "", f"\tP580\t{_day(change)}"))
        old = spelled(prev[0], e)
        if old:
            rows.append(Row(qid, "P1448", f"{lang}:{old}", PRUEFEN, f"früherer Name, Ende laut GLEIF {change}",
                            rec.lei, "", f"\tP582\t{_day(change)}"))
        return rows
    return [Row(qid, "P1448", f"{lang}:{name}", NEU, "", rec.lei)]


def check_legal_form(qid: str, e: dict, rec: G.LeiRecord, elf_items: dict[str, list[str]]) -> list[Row]:
    if not rec.legal_form or rec.legal_form in ELF_NONE:
        return []
    items = elf_items.get(rec.legal_form, [])
    have = _vals(e, "P1454")
    cur = ", ".join(have)
    if len(items) != 1:
        note = "kein Item mit diesem ELF-Code" if not items else f"ELF-Code an {', '.join(items)}"
        return [Row(qid, "P1454", rec.legal_form, BERICHT, note, rec.lei, cur)]
    if items[0] in have:
        return [Row(qid, "P1454", items[0], VORHANDEN, "", rec.lei, cur)]
    if have:
        return [Row(qid, "P1454", items[0], BERICHT, f"andere Rechtsform am Item (ELF {rec.legal_form})", rec.lei, cur)]
    return [Row(qid, "P1454", items[0], NEU, "", rec.lei)]


def check_parent(qid: str, e: dict, rec: G.LeiRecord, parents: dict[str, tuple[str, str]],
                 lei_items: dict[str, list[str]]) -> list[Row]:
    p = parents.get(rec.lei)
    if not p:
        return []
    plei, status = p
    items = [q for q in lei_items.get(plei, []) if q != qid]
    have = _vals(e, "P749")
    cur = ", ".join(have)
    if len(items) != 1:
        if not items:
            return [Row(qid, "P749", plei, BERICHT, "Mutter-LEI ohne Item", rec.lei, cur)]
        return [Row(qid, "P749", plei, BERICHT, f"Mutter-LEI an mehreren Items: {', '.join(items)}", rec.lei, cur)]
    target = items[0]
    if target in have:
        return [Row(qid, "P749", target, VORHANDEN, "", rec.lei, cur)]
    if have:
        return [Row(qid, "P749", target, BERICHT, "andere Mutter am Item", rec.lei, cur)]
    note = "statt P361 (Teil von)" if target in _vals(e, "P361") else ""
    if status != "PUBLISHED":
        return [Row(qid, "P749", target, PRUEFEN, f"Beziehung bei GLEIF {status}", rec.lei)]
    return [Row(qid, "P749", target, PRUEFEN if note else NEU, note, rec.lei)]


def check_dissolution(qid: str, e: dict, rec: G.LeiRecord, lei_items: dict[str, list[str]]) -> list[Row]:
    if rec.status != "INACTIVE":
        return []
    have = _vals(e, "P576")
    if have:
        return [Row(qid, "P576", rec.expiration_date, VORHANDEN, "", rec.lei, "vorhanden")]
    reason = rec.expiration_reason or "ohne Grund"
    rows = []
    if rec.expiration_date:
        rows.append(Row(qid, "P576", rec.expiration_date, PRUEFEN, f"GLEIF: inaktiv ({reason})", rec.lei))
    else:
        rows.append(Row(qid, "P576", "", BERICHT, f"GLEIF: inaktiv ({reason}), ohne Datum", rec.lei))
    for s in rec.successors:
        items = [q for q in lei_items.get(s, []) if q != qid]
        if len(items) == 1 and items[0] not in _vals(e, "P1366"):
            rows.append(Row(qid, "P1366", items[0], PRUEFEN, f"Nachfolger laut GLEIF ({reason})", rec.lei))
        elif not items:
            rows.append(Row(qid, "P1366", s, BERICHT, "Nachfolge-LEI ohne Item", rec.lei))
    return rows


def check_record(qid: str, e: dict, rec: G.LeiRecord, iso: str, fields: tuple[str, ...],
                 elf_items: dict[str, list[str]], parents: dict[str, tuple[str, str]],
                 lei_items: dict[str, list[str]]) -> list[Row]:
    if rec.registration_status in BAD_LEI:
        return [Row(qid, "P1278", rec.lei, BERICHT, f"LEI ungültig ({rec.registration_status})", rec.lei, rec.lei)]
    rows: list[Row] = []
    if "P1448" in fields:
        rows += check_name(qid, e, rec)
    if "P1454" in fields:
        rows += check_legal_form(qid, e, rec, elf_items)
    if "P749" in fields:
        rows += check_parent(qid, e, rec, parents, lei_items)
    if "P576" in fields:
        rows += check_dissolution(qid, e, rec, lei_items)
    if rec.country and iso and rec.country != iso:
        rows.append(Row(qid, "P17", rec.country, BERICHT, f"Sitz laut GLEIF in {rec.country} ({rec.city})", rec.lei))
    if rec.registration_status == "LAPSED":
        for r in rows:
            if r.action == NEU:
                r.action = PRUEFEN
                r.note = "LEI abgelaufen (LAPSED), Daten evtl. veraltet"
    return rows


def match_registry(qid: str, e: dict, iso: str, numbers: list[str], hits: list[G.LeiRecord],
                   lei_items: dict[str, list[str]]) -> list[Row]:
    """P1278 über die Registernummer."""
    wanted = {norm_number(n) for n in numbers if norm_number(n)}
    found = [r for r in hits if r.country == iso and norm_number(r.registered_as) in wanted
             and r.registration_status not in BAD_LEI]
    if not found:
        return []
    names = {norm_name(x) for x in known_spellings(e)}
    rows = []
    for r in found:
        other = [q for q in lei_items.get(r.lei, []) if q != qid]
        if other:
            rows.append(Row(qid, "P1278", r.lei, PRUEFEN, f"LEI schon an {', '.join(other)}", r.lei))
        elif len(found) > 1:
            rows.append(Row(qid, "P1278", r.lei, PRUEFEN, f"{len(found)} GLEIF-Sätze mit dieser Registernummer", r.lei))
        elif r.registration_status == "LAPSED":
            rows.append(Row(qid, "P1278", r.lei, PRUEFEN, "LEI abgelaufen (LAPSED)", r.lei))
        elif r.status == "INACTIVE":
            rows.append(Row(qid, "P1278", r.lei, PRUEFEN, "Unternehmen laut GLEIF inaktiv", r.lei))
        elif names and not any(_share_word(r.legal_name, x) for x in known_spellings(e)):
            rows.append(Row(qid, "P1278", r.lei, PRUEFEN, f"Name bei GLEIF „{r.legal_name}“ passt nicht", r.lei))
        else:
            rows.append(Row(qid, "P1278", r.lei, NEU, "", r.lei))
    return rows


def match_identifier(qid: str, e: dict, iso: str, via: dict[str, str], recs: dict[str, G.LeiRecord],
                     lei_items: dict[str, list[str]]) -> list[Row]:
    """P1278 über ISIN/BIC. via: LEI → Kennung(en), über die sie gefunden wurde (alle Kennungen des Items)."""
    found = {lei: how for lei, how in via.items() if lei in recs and recs[lei].registration_status not in BAD_LEI}
    if not found:
        return []
    rows = []
    for lei, how in sorted(found.items()):
        r = recs[lei]
        other = [q for q in lei_items.get(lei, []) if q != qid]
        if len(found) > 1:
            note = f"{len(found)} LEIs über ISIN/BIC ({'; '.join(f'{k}: {v}' for k, v in sorted(found.items()))})"
        elif other:
            note = f"LEI schon an {', '.join(other)}"
        elif r.country and r.country != iso:
            note = f"Sitz laut GLEIF in {r.country}"
        elif r.registration_status == "LAPSED":
            note = "LEI abgelaufen (LAPSED)"
        elif r.status == "INACTIVE":
            note = "Unternehmen laut GLEIF inaktiv"
        elif not any(_share_word(r.legal_name, x) for x in known_spellings(e)):
            note = f"Name bei GLEIF „{r.legal_name}“ passt nicht"
        else:
            note = ""
        rows.append(Row(qid, "P1278", lei, PRUEFEN if note else NEU, note or f"über {how}", lei))
    return rows


def name_core(s: str) -> frozenset[str]:
    """Wörter des Namens ohne Rechtsform und Füllwörter (STOP); „Türk Anonim Şirketi“ (T.A.Ş.) ist eine Rechtsform."""
    words = [norm_name(w) for w in re.split(r"\W+", s)]
    words = [w for i, w in enumerate(words) if not (w == "turk" and words[i + 1:i + 3] == ["anonim", "sirketi"])]
    return frozenset(set(words) - STOP - {""})


def match_name(qid: str, e: dict, iso: str, hits: list[G.LeiRecord], seat_names: set[str] | None,
               lei_items: dict[str, list[str]]) -> list[Row]:
    """P1278 über Name + Sitz (nur Prüfdatei oder Bericht). seat_names: normalisierte Namen von P159 und den
    Orten darüber; None = Item ohne P159."""
    names = {name_core(x) for x in known_spellings(e) + [t for _, t, _ in _monolingual(e)]} - {frozenset()}
    cands = []
    for r in hits:
        core = name_core(r.legal_name)
        if (r.category == "FUND" or r.registration_status in BAD_LEI or r.country != iso or not core
                or any(q != qid for q in lei_items.get(r.lei, []))):
            continue
        if any(n <= core or core <= n for n in names):
            cands.append(r)
    if not cands:
        return []
    if seat_names is not None:
        located = [r for r in cands if {norm_name(r.city), norm_name(r.hq_city)} & seat_names]
        if not located:
            return [Row(qid, "P1278", r.lei, BERICHT, f"Name + Sitz: „{r.legal_name}“ ({r.city}) – Sitz passt nicht",
                        r.lei) for r in cands[:3]]
        cands = located
    others = ""
    if len(cands) > 1:  # der Kandidat mit den wenigsten zusätzlichen Wörtern, wenn eindeutig
        def surplus(r: G.LeiRecord) -> int:
            core = name_core(r.legal_name)
            return min(len(core ^ n) for n in names if n <= core or core <= n)
        best = min(surplus(r) for r in cands)
        top = [r for r in cands if surplus(r) == best]
        if len(top) > 1:
            return [Row(qid, "P1278", r.lei, BERICHT, f"Name + Sitz: {len(top)} gleich gute Kandidaten, u. a. "
                        f"„{r.legal_name}“", r.lei) for r in top[:3]]
        others = f"; weitere Kandidaten: {', '.join(x.legal_name for x in cands if x is not top[0])[:200]}"
        cands = top
    r = cands[0]
    extra = others + ("; LAPSED" if r.registration_status == "LAPSED" else "")
    extra += "; laut GLEIF inaktiv" if r.status == "INACTIVE" else ""
    seat = f"Sitz {r.city}" if seat_names is not None else "ohne Sitzvergleich (kein P159)"
    return [Row(qid, "P1278", r.lei, PRUEFEN, f"Name + Sitz: GLEIF „{r.legal_name}“, {seat}{extra}", r.lei)]


STOP = {"gmbh", "ag", "sa", "se", "as", "ab", "bv", "nv", "spa", "srl", "sas", "oy", "oyj", "ltd", "kg", "co",
        "the", "und", "and", "et", "de", "der", "die", "das", "group", "holding", "company", "aps", "sro",
        "anonim", "sirketi", "ve", "ticaret", "sanayi", "limited"}


def _share_word(a: str, b: str) -> bool:
    wa = {norm_name(w) for w in re.split(r"\W+", a)} - STOP - {""}
    wb = {norm_name(w) for w in re.split(r"\W+", b)} - STOP - {""}
    return bool(wa & wb)


# --- QuickStatements ------------------------------------------------------------------------------------------
def reference(lei: str, date: str) -> str:
    return f'\tS248\t{G.GLEIF_DB}\tS1278\t"{lei}"\tS813\t+{date}T00:00:00Z/11'


def command(r: Row, date: str) -> str | None:
    if r.prop == "P1278":
        return f'{r.qid}\tP1278\t"{r.value}"\tS248\t{G.GLEIF_DB}\tS813\t+{date}T00:00:00Z/11'
    if r.prop == "P1448":
        lang, text = r.value.split(":", 1)
        if not export.qs_safe(text):
            return None
        value = f'{lang}:"{text}"'
    elif r.prop == "P576":
        value = _day(r.value)
    else:
        value = r.value
    return f"{r.qid}\t{r.prop}\t{value}{r.quals}{reference(r.lei, date)}"


def groups(rows: list[Row], action: str, date: str, labels: dict[str, str]) -> list[list[str]]:
    out = []
    for r in rows:
        if r.action != action:
            continue
        cmd = command(r, date)
        if cmd is None:
            continue
        if action == NEU:
            out.append([cmd])
        else:
            target = f" → {r.value} „{labels.get(r.value, '')}“" if re.fullmatch(r"Q\d+", r.value) else ""
            out.append([f"## {r.qid} „{labels.get(r.qid, '')}“ (LEI {r.lei}){target} – {r.note}".replace("\n", " "),
                        "#" + cmd])
    return out


def mark_unsafe(rows: list[Row]) -> None:
    """Namen mit Zeichen, die QuickStatements verfälscht, nur in den Bericht."""
    for r in rows:
        if r.prop == "P1448" and r.action in (NEU, PRUEFEN) and not export.qs_safe(r.value.split(":", 1)[-1]):
            r.action, r.note = BERICHT, "Zeichen, die QuickStatements verfälscht"


# --- Pool (Wikidata) ------------------------------------------------------------------------------------------
def _q(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def classes_under(wd, classes, roots, batch: int = 40) -> set[str]:
    """Die Klassen, die (P279*) unter einer der Wurzeln liegen – eine Abfrage je Block für alle Wurzeln."""
    from .sources.wikidata import _chunks

    classes = sorted(set(classes))
    out: set[str] = set()
    vals = " ".join(f"wd:{r}" for r in roots)
    for chunk in _chunks(classes, batch):
        rows = wd.query(f"""
SELECT DISTINCT ?c WHERE {{ VALUES ?c {{ {" ".join(f"wd:{c}" for c in chunk)} }} VALUES ?root {{ {vals} }}
  ?c wdt:P279* ?root . hint:Prior hint:gearing "forward" . }}""")
        out |= {_q(r["c"]) for r in rows}
    return out


def related_pairs(wd, pairs: set[tuple[str, str]], batch: int = 80) -> set[tuple[str, str]]:
    """Die Paare (a, b), bei denen a Unterklasse von b ist oder umgekehrt (P279*)."""
    from .sources.wikidata import _chunks

    out: set[tuple[str, str]] = set()
    for chunk in _chunks(sorted(pairs), batch):
        vals = " ".join(f"(wd:{a} wd:{b})" for a, b in chunk)
        rows = wd.query(f"""
SELECT ?a ?b WHERE {{ VALUES (?a ?b) {{ {vals} }}
  {{ ?a wdt:P279* ?b . hint:Prior hint:gearing "forward" . }} UNION {{ ?b wdt:P279* ?a . hint:Prior hint:gearing "forward" . }} }}""")
        out |= {(_q(r["a"]), _q(r["b"])) for r in rows}
    return out


def mark_related_forms(rows: list[Row], related: set[tuple[str, str]]) -> None:
    """Rechtsform am Item enger oder weiter gefasst als die des ELF-Codes (SE ↔ Europäische AG,
    GmbH & Co. KG ↔ KG): gilt als vorhanden."""
    for r in rows:
        if r.prop == "P1454" and r.action == BERICHT and r.note.startswith("andere Rechtsform"):
            if any((h, r.value) in related for h in r.current.split(", ")):
                r.action, r.note = VORHANDEN, "verwandte Rechtsform am Item"


def pool(wd, country: str, bezug: tuple[str, ...]) -> dict[str, set[str]]:
    """QID → Bezüge, nur Unternehmen."""
    cls: dict[str, set[str]] = defaultdict(set)
    why: dict[str, set[str]] = defaultdict(set)
    if "wissenschaft" in bezug:
        for r in wd.query(f"SELECT DISTINCT ?item ?c WHERE {{ ?item wdt:P17 wd:{country} ; wdt:P31 ?c . "
                          f"{{ ?item wdt:P6782 [] }} UNION {{ ?item wdt:P5785 [] }} }}"):
            q = _q(r["item"])
            cls[q].add(_q(r["c"]))
            why[q].add("wissenschaft")
    if "technik" in bezug:
        rows = wd.query(f"SELECT DISTINCT ?item ?c ?ind WHERE {{ ?item wdt:P17 wd:{country} ; wdt:P31 ?c ; "
                        f"wdt:P452 ?ind . }}")
        tech = classes_under(wd, {_q(r["ind"]) for r in rows}, TECH_ROOTS)
        for r in rows:
            if _q(r["ind"]) in tech:
                q = _q(r["item"])
                cls[q].add(_q(r["c"]))
                why[q].add("technik")
    if "glam" in bezug:
        rows = wd.query(f"SELECT DISTINCT ?item ?c ?t WHERE {{ ?g wdt:P137|wdt:P127 ?item . "
                        f"?item wdt:P17 wd:{country} ; wdt:P31 ?c . ?g wdt:P31 ?t . }}")
        glam = classes_under(wd, {_q(r["t"]) for r in rows}, GLAM_ROOTS)
        for r in rows:
            if _q(r["t"]) in glam:
                q = _q(r["item"])
                cls[q].add(_q(r["c"]))
                why[q].add("glam")
    if "kennung" in bezug:
        for r in wd.query(f"SELECT DISTINCT ?item ?c WHERE {{ ?item wdt:P17 wd:{country} ; wdt:P31 ?c . "
                          f"{{ ?item wdt:P946 [] }} UNION {{ ?item wdt:P2627 [] }} }}"):
            q = _q(r["item"])
            cls[q].add(_q(r["c"]))
            why[q].add("kennung")
    all_cls = {c for cs in cls.values() for c in cs}
    business = classes_under(wd, all_cls, BUSINESS_ROOTS)
    excluded = classes_under(wd, all_cls, EXCLUDE_ROOTS)
    return {q: why[q] for q, cs in cls.items() if cs & business and not cs & excluded}


# --- Lauf -----------------------------------------------------------------------------------------------------
def run(client, country: str = "Q183", fields: tuple[str, ...] = FIELDS, bezug: tuple[str, ...] = BEZUG,
        limit: int | None = None, name_search: bool = False) -> dict:
    from .ror import iso_codes
    from .scientists import entities as E
    from .sources.wikidata import Wikidata

    unknown = set(fields) - set(FIELDS)
    if unknown:
        raise SystemExit(f"unternehmen: unbekannte Felder {', '.join(sorted(unknown))}; möglich: {', '.join(FIELDS)}")
    date, tag = export.today(), f"unternehmen_{country}"
    wd = Wikidata(client, patient=True)
    iso = iso_codes(wd, [country]).get(country)
    if not iso:
        raise SystemExit(f"unternehmen: kein ISO-Code (P297) für {country}")

    why = pool(wd, country, bezug)
    qids = sorted(why, key=lambda q: int(q[1:]))[:limit] if limit else sorted(why, key=lambda q: int(q[1:]))
    log.info("Pool %s: %d Unternehmen", country, len(qids))
    ents = {q: e for q, e in E.fetch(client, qids).items() if not e.get("missing")}
    labels = {q: (e.get("labels") or {}).get("de") or (e.get("labels") or {}).get("mul")
              or (e.get("labels") or {}).get("en") or "" for q, e in ents.items()}

    leis = {q: [v for v in _vals(e, "P1278") if isinstance(v, str)] for q, e in ents.items()}
    one = {q: v[0] for q, v in leis.items() if len(v) == 1}
    rows: list[Row] = [Row(q, "P1278", "", BERICHT, "mehrere LEIs – keine Feldvorschläge", "", ", ".join(v))
                       for q, v in leis.items() if len(v) > 1]
    recs = G.fetch_many(client, one.values())
    log.info("GLEIF-Sätze: %d von %d LEIs", len(recs), len(one))
    for q, lei in one.items():
        if lei not in recs:
            rows.append(Row(q, "P1278", lei, BERICHT, "LEI bei GLEIF unbekannt", lei, lei))

    # Nachschlagetabellen
    parents = G.direct_parents(G.rr_file(client)) if "P749" in fields else {}
    need = {parents[x][0] for x in one.values() if x in parents}
    need |= {s for r in recs.values() for s in r.successors}
    elf_items: dict[str, list[str]] = defaultdict(list)
    if "P1454" in fields:
        for q, v in wd.all_values("P10421"):
            elf_items[v].append(q)

    # P1278 über Registernummer
    reg_rows: list[Row] = []
    prop = REGISTRY.get(iso)
    if "P1278" in fields and prop:
        nums = {q: [v for v in _vals(e, prop) if isinstance(v, str)] for q, e in ents.items() if not leis.get(q)}
        nums = {q: v for q, v in nums.items() if v}
        hits = G.by_registration(client, iso, {x for v in nums.values() for n in v for x in number_variants(iso, n)})
        need |= {h.lei for h in hits}
        by_num: dict[str, list[G.LeiRecord]] = defaultdict(list)
        for h in hits:
            by_num[norm_number(h.registered_as)].append(h)
        lei_items = wd.lookup("P1278", need) if need else {}
        for q, v in nums.items():
            cand = [h for n in v for h in by_num.get(norm_number(n), [])]
            reg_rows += match_registry(q, ents[q], iso, v, list({h.lei: h for h in cand}.values()), lei_items)
        log.info("Registernummer (%s): %d Items, %d GLEIF-Treffer", prop, len(nums), len(hits))
    else:
        lei_items = wd.lookup("P1278", need) if need else {}
    rows += reg_rows

    # P1278 über ISIN/BIC (GLEIF-Zuordnungsdateien)
    if "P1278" in fields:
        done = {r.qid for r in reg_rows}
        idents = {q: {"isin": [G.norm_isin(v) for v in _vals(e, "P946") if isinstance(v, str)],
                      "bic": [G.norm_bic(v) for v in _vals(e, "P2627") if isinstance(v, str)]}
                  for q, e in ents.items() if not leis.get(q) and q not in done}
        idents = {q: v for q, v in idents.items() if v["isin"] or v["bic"]}
        maps = {kind: G.read_mapping(G.mapping_file(client, kind), kind,
                                     {x for v in idents.values() for x in v[kind]})
                for kind in ("isin", "bic") if any(v[kind] for v in idents.values())}
        via_of: dict[str, dict[str, str]] = {}
        for q, v in idents.items():
            via: dict[str, list[str]] = defaultdict(list)
            for kind, values in v.items():
                for x in values:
                    for lei in maps.get(kind, {}).get(x, ()):
                        via[lei].append(f"{kind.upper()} {x}")
            if via:
                via_of[q] = {lei: ", ".join(hows) for lei, hows in via.items()}
        new_leis = {lei for v in via_of.values() for lei in v}
        id_recs = G.fetch_many(client, new_leis) if new_leis else {}
        id_items = wd.lookup("P1278", new_leis) if new_leis else {}
        for q, via in via_of.items():
            rows += match_identifier(q, ents[q], iso, via, id_recs, id_items)
        log.info("ISIN/BIC: %d Items mit Kennung, %d mit LEI-Treffer", len(idents), len(via_of))

    # P1278 über Name + Sitz (nur Prüfdatei)
    if "P1278" in fields and name_search:
        done = {r.qid for r in rows if r.prop == "P1278"}
        todo = [q for q in ents if not leis.get(q) and q not in done]
        seats = {q: [v for v in _vals(ents[q], "P159") if isinstance(v, str)] for q in todo}
        places: dict[str, dict] = {}
        want = {v for vs in seats.values() for v in vs}
        for _ in range(4):  # Sitz und Orte darüber (P131)
            want -= set(places)
            if not want:
                break
            got = wd.entities(want, ("P131",), languages="de|mul|tr|en|" + COUNTRY_LANG.get(iso, "en"))
            places.update(got)
            want = {v for p in got.values() for v in p["claims"].get("P131", [])}

        def seat_names(q: str) -> set[str] | None:
            if not seats[q]:
                return None
            out, stack, seen = set(), list(seats[q]), set()
            while stack:
                x = stack.pop()
                if x in seen or x not in places:
                    continue
                seen.add(x)
                out |= {norm_name(re.sub(r"^(?:Provinz|Province of)\s+|\s+(?:ili|Province)$", "", v))
                        for v in places[x]["labels"].values()}
                stack += places[x]["claims"].get("P131", [])
            return out - {""}

        name_hits: dict[str, list[G.LeiRecord]] = {}
        for q in todo:
            lb = ents[q].get("labels") or {}
            term = lb.get(COUNTRY_LANG.get(iso, "")) or lb.get("mul") or lb.get("en") or lb.get("de")
            term = term.get("value") if isinstance(term, dict) else term
            if term:
                name_hits[q] = G.search_name(client, iso, term)
        cand_leis = {r.lei for hs in name_hits.values() for r in hs}
        name_items = wd.lookup("P1278", cand_leis) if cand_leis else {}
        for q, hs in name_hits.items():
            rows += match_name(q, ents[q], iso, hs, seat_names(q), name_items)
        log.info("Name + Sitz: %d Items gesucht, %d Prüffälle", len(name_hits),
                 sum(1 for r in rows if r.prop == "P1278" and r.note.startswith("Name + Sitz") and r.action == PRUEFEN))

    for q, lei in one.items():
        if lei in recs:
            rows += check_record(q, ents[q], recs[lei], iso, fields, elf_items, parents, lei_items)
    mark_unsafe(rows)
    pairs = {(h, r.value) for r in rows if r.prop == "P1454" and r.action == BERICHT
             and r.note.startswith("andere Rechtsform") for h in r.current.split(", ") if h}
    if pairs:
        mark_related_forms(rows, related_pairs(wd, pairs))

    # Dateien
    extra = {r.value for r in rows if re.fullmatch(r"Q\d+", r.value) and r.value not in labels}
    if extra:
        for q, e in E.fetch(client, extra).items():
            labels[q] = (e.get("labels") or {}).get("de") or (e.get("labels") or {}).get("mul") \
                or (e.get("labels") or {}).get("en") or ""
    files: list[Path] = []
    by_prop: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        by_prop[r.prop].append(r)
    for p, rs in sorted(by_prop.items()):
        for action in (NEU, PRUEFEN):
            if p in ("P576", "P1366", "P17") and action == NEU:
                continue
            files += export.write_qs_groups(groups(rs, action, date, labels), p, tag, action, date)
    report = export.out_path(date, f"{tag}_bericht", ".csv")
    with report.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["qid", "label", "bezug", "lei", "property", "wert_wikidata", "wert_gleif", "aktion", "hinweis"])
        for r in sorted(rows, key=lambda r: (r.prop, r.action, int(r.qid[1:]))):
            if r.action != VORHANDEN:
                w.writerow([r.qid, labels.get(r.qid, ""), ",".join(sorted(why.get(r.qid, ()))), r.lei, r.prop,
                            r.current, r.value, r.action, r.note])

    stats = Counter((r.prop, r.action) for r in rows)
    summary = {"date": date, "country": country, "iso": iso, "pool": len(qids), "mit_lei": len(one),
               "gleif": len(recs), "bezug": Counter(b for q in qids for b in why[q]), "stats": stats,
               "registry": prop or "", "files": [p.name for p in files] + [report.name]}
    write_summary(summary, export.out_path(date, tag, ".md"))
    return summary


def write_summary(s: dict, path: Path) -> None:
    props = sorted({p for p, _ in s["stats"]})
    actions = [NEU, PRUEFEN, BERICHT, VORHANDEN]
    out = [f"# Unternehmen ↔ GLEIF {s['country']} ({s['date']})", "",
           f"Pool: {s['pool']} Unternehmen (" + ", ".join(f"{k} {v}" for k, v in sorted(s["bezug"].items())) +
           f"); mit genau einer LEI: {s['mit_lei']}, davon bei GLEIF gefunden: {s['gleif']}. "
           f"Registernummer für P1278: {s['registry'] or '–'}.", "",
           "| Eigenschaft | " + " | ".join(actions) + " |", "|---|" + "---:|" * len(actions)]
    for p in props:
        out.append(f"| {p} | " + " | ".join(str(s["stats"].get((p, a), 0)) for a in actions) + " |")
    out += ["", "Dateien:", ""] + [f"- `{f}`" for f in s["files"]]
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
