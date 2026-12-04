"""Kontakt: Telefon (P1329) und E-Mail (P968) für Items mit deutscher ISIL – aus der Standortangabe
des ISIL-Verzeichnisses (Staatsbibliothek zu Berlin, CC0; Feld 035B mit $a = S). Ohne Netz und getestet.

Zuordnung nur über die ISIL am Item (exakter Schlüssel). Vorhandene Werte werden verglichen (nur
Bericht), fehlende ergänzt (QuickStatements mit S248 ISIL-Verzeichnis + S791 ISIL + S813).
Öffnungszeiten (032P $i) stehen nur im Bericht.

Schreibweise:
  P1329  RFC 3966 wie bei den meisten vorhandenen Werten deutscher Einrichtungen (29.11.2026: 249 von
         400 „+49-2834-6598“): +Land-Vorwahl-Rufnummer[-Durchwahl], Leerzeichen entfernt; hinter einer
         Rufnummer mit mehr als 6 Ziffern die Durchwahl ohne Bindestrich (Format-Constraint). Stehen im
         Register mehrere Nummern („27-141 und -145“, „-12 (Fernleihe)“), gilt die erste.
  P968   mailto:adresse

Item-Status (überspringt beide Properties):
  isil_mehrdeutig    die ISIL steht an mehreren Items
  nicht_im_register  keine der ISIL ist (aktiv) im Verzeichnis
  nicht_physisch     alle Klassen (P31) sind nicht physisch (wie in locations.py)
  aufgeloest         P576 am Item
  bearbeitet         sonst

Property-Status:
  neu / pruefen  fehlt in Wikidata → QuickStatement; pruefen (auskommentiert): Name passt kaum, Klasse
                 teils nicht physisch, oder der Wert steht im Register auch bei anderen ISIL
                 (Zentrale einer Universität, Fernleihstelle) bzw. – nur E-Mail – an anderen Items
  vorhanden      derselbe Wert steht schon da (Telefon: gleiche Ziffern, Schreibweise egal)
  abweichend     ein anderer Wert steht da → Bericht
  geteilt        Telefon: steht schon an einem anderen Item oder wird für mehrere Items vorgeschlagen
                 (P1329 hat eine Einzelwert-Beschränkung) → Bericht
  mehrdeutig     die ISIL des Items haben verschiedene Werte → Bericht
  abgelehnt      derselbe Wert steht in Wikidata mit Rang „veraltet“ → Bericht
  ungueltig      Registerwert nicht verwertbar (z. B. ohne Landesvorwahl, E-Mail ohne Domain)
  keine_quelle   das Register hat keinen Wert
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

PROPS = ("P1329", "P968")
SOURCE_ITEM = "Q28657655"  # ISIL Datei und Sigelverzeichnis
NAME_MIN = 0.5

# Item-Status
ISIL_MEHRDEUTIG, NICHT_IM_REGISTER, NICHT_PHYSISCH = "isil_mehrdeutig", "nicht_im_register", "nicht_physisch"
AUFGELOEST, BEARBEITET = "aufgeloest", "bearbeitet"
ITEM_STATUSES = [BEARBEITET, ISIL_MEHRDEUTIG, NICHT_IM_REGISTER, NICHT_PHYSISCH, AUFGELOEST]
# Property-Status
NEU, PRUEFEN, VORHANDEN, ABWEICHEND, GETEILT = "neu", "pruefen", "vorhanden", "abweichend", "geteilt"
MEHRDEUTIG, ABGELEHNT, UNGUELTIG, KEINE_QUELLE = "mehrdeutig", "abgelehnt", "ungueltig", "keine_quelle"
STATUSES = [NEU, PRUEFEN, VORHANDEN, ABWEICHEND, GETEILT, MEHRDEUTIG, ABGELEHNT, UNGUELTIG, KEINE_QUELLE]

_COUNTRY_WORDS = {"deutschland": "49", "germany": "49", "de": "49"}
# Ende der ersten Nummer: weitere Nummern, Zusätze in Klammern, Aufzählungen
_FIRST = re.compile(r"\s*(?:\(|,|;|\bund\b|\bbis\b|\boder\b|\bu\.\s|[^\W\d_])", re.I)  # auch Text („Zentrale“)
_EMAIL = re.compile(r"[^@\s;,<>\"()]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,13}")


@dataclass
class Contact:
    """Kontakt einer ISIL laut Verzeichnis (Standortangabe)."""

    isil: str
    name: str
    alt_names: list[str] = field(default_factory=list)
    phone_country: str = ""
    phone_area: str = ""
    phone_local: str = ""
    email: str = ""
    opening_hours: str = ""
    parent: str = ""

    @property
    def phone_raw(self) -> str:
        return " ".join(x for x in (self.phone_country, self.phone_area, self.phone_local) if x)


def contact_from_record(r) -> Contact:
    return Contact(r.value, r.name, list(r.alt_names), r.phone_country, r.phone_area, r.phone_local,
                   r.email, r.opening_hours, r.parent)


# --- Telefon ----------------------------------------------------------------------------
def phone_value(country: str, area: str, local: str) -> tuple[str, str]:
    """(P1329-Wert, Hinweis) aus den Teilen 035B $d/$e/$f; Wert leer = nicht verwertbar (Hinweis = Grund).
    '49', '2834', '65 98' → '+49-2834-6598'; '30', '3 15 17 37-0' → '+49-30-3151737-0'."""
    local = (local or "").strip()
    if not local:
        return "", ""
    first = _FIRST.split(local, maxsplit=1)[0].strip()
    note = f"erste Nummer aus „{local}“" if first != local else ""
    c = (country or "").strip().casefold()
    c = _COUNTRY_WORDS.get(c, re.sub(r"^(?:\+|00?)", "", c))
    if not c:
        return "", "ohne Landesvorwahl"
    if not re.fullmatch(r"[1-9]\d{0,2}", c):
        return "", f"Landesvorwahl „{country}“"
    a = re.sub(r"[\s()]", "", area or "").lstrip("0")
    if not re.fullmatch(r"\d{1,6}", a):
        return "", f"Vorwahl „{area}“" if area else "ohne Vorwahl"
    m = re.fullmatch(r"([\d ]+?)\s*(?:-\s*([\d ]+))?", first)
    if not m:
        return "", f"Rufnummer „{local}“"
    main, ext = m.group(1).replace(" ", ""), (m.group(2) or "").replace(" ", "")
    if not main or (m.group(2) is not None and not ext):
        return "", f"Rufnummer „{local}“"
    digits = len(a) + len(main) + len(ext)
    if not 5 <= digits <= 14:
        return "", f"Rufnummer „{local}“ ({digits} Ziffern)"
    # Format-Constraint von P1329: nach einem Bindestrich höchstens 6 Ziffern je Block, die Durchwahl
    # hinter einer längeren Rufnummer also ohne Trennzeichen (+49-30-3151737-0 → +49-30-31517370)
    if ext and len(main) > 6:
        main, ext = main + ext, ""
    return f"+{c}-{a}-{main}" + (f"-{ext}" if ext else ""), note


def phone_key(v: str, default_country: str = "49") -> str:
    """Ziffern einer Rufnummer mit Landesvorwahl, für den Vergleich unabhängig von der Schreibweise:
    '+49 (0) 2834 65 98', '0049-2834-6598' und '02834 6598' → '4928346598'."""
    v = (v or "").strip()
    v = re.sub(r"^tel:", "", v, flags=re.I)
    v = re.sub(r"\(0\)", "", v)
    v = re.split(r"[;,]|\s(?:ext|x|durchwahl)\b", v, maxsplit=1, flags=re.I)[0]
    d = re.sub(r"\D", "", v)
    if v.startswith("+"):
        return d
    if d.startswith("00"):
        return d[2:]
    if d.startswith("0"):
        return default_country + d[1:]
    return d


# --- E-Mail -----------------------------------------------------------------------------
def email_value(raw: str) -> tuple[str, str]:
    """(P968-Wert 'mailto:…', Hinweis); Domain klein geschrieben."""
    s = re.sub(r"^mailto:", "", (raw or "").strip(), flags=re.I).strip()
    if not s:
        return "", ""
    if not _EMAIL.fullmatch(s):
        return "", f"E-Mail „{raw.strip()}“"
    user, domain = s.rsplit("@", 1)
    return f"mailto:{user}@{domain.lower()}", ""


def email_key(v: str) -> str:
    return re.sub(r"^mailto:", "", (v or "").strip(), flags=re.I).strip().casefold()


KEYS = {"P1329": phone_key, "P968": email_key}


def register_value(prop: str, c: Contact) -> tuple[str, str]:
    if prop == "P1329":
        return phone_value(c.phone_country, c.phone_area, c.phone_local)
    return email_value(c.email)


def register_raw(prop: str, c: Contact) -> str:
    return c.phone_raw if prop == "P1329" else c.email


# --- Klassifikation -------------------------------------------------------------------------
@dataclass
class Proposal:
    qid: str
    isil: str
    prop: str
    status: str
    value: str = ""  # Vorschlag bzw. Registerwert in Vorschlagsform
    register: str = ""  # Registerwert wie im Verzeichnis
    wikidata: str = ""  # vorhandene Werte, '; '-getrennt
    note: str = ""


def _values(claims: dict, prop: str, deprecated: bool = False) -> list[str]:
    return [s["value"] for s in claims.get(prop, []) if isinstance(s.get("value"), str)
            and (s.get("rank") == "deprecated") == deprecated]


def classify(qid: str, claims: dict, contacts: list[Contact], prop: str, held: str = "") -> Proposal:
    """Vorschlag für eine Property. `contacts`: Registereinträge der ISIL des Items (ohne
    Teileinrichtungen, deren Haupteinrichtung ebenfalls am Item steht). `held`: Grund, warum ein neuer
    Wert nur auskommentiert vorgeschlagen wird (leer = direkt). Geteilte Werte: resolve_shared."""
    key = KEYS[prop]
    found = []  # (Wert, Kontakt, Hinweis)
    bad = []
    for c in contacts:
        v, note = register_value(prop, c)
        if v:
            found.append((v, c, note))
        elif note:
            bad.append(f"{c.isil}: {note}")
    wd = _values(claims, prop)
    wd_s = "; ".join(wd)
    if not found:
        isil = ", ".join(c.isil for c in contacts)
        if bad:
            return Proposal(qid, isil, prop, UNGUELTIG, wikidata=wd_s, note="; ".join(bad))
        return Proposal(qid, isil, prop, KEINE_QUELLE, wikidata=wd_s)
    by_key: dict[str, list] = {}
    for f in found:
        by_key.setdefault(key(f[0]), []).append(f)
    value, c, note = next(iter(by_key.values()))[0]
    p = Proposal(qid, c.isil, prop, "", value, register_raw(prop, c), wd_s, note)
    if len(by_key) > 1:
        p.status = MEHRDEUTIG
        p.isil = ", ".join(c.isil for c in contacts)
        p.register = " | ".join(f"{fs[0][1].isil}: {fs[0][0]}" for fs in by_key.values())
        return p
    wd_keys = {key(v) for v in wd}
    if key(value) in wd_keys:
        p.status = VORHANDEN
    elif wd:
        p.status = ABWEICHEND
    elif key(value) in {key(v) for v in _values(claims, prop, deprecated=True)}:
        p.status, p.note = ABGELEHNT, "steht am Item mit Rang „veraltet“"
    else:
        p.status = PRUEFEN if held else NEU
        p.note = "; ".join(x for x in (held, note) if x)
    return p


def resolve_shared(proposals: list[Proposal], owners: dict[str, set[str]],
                   register_holders: dict[tuple[str, str], set[str]],
                   isils_of: dict[str, list[str]] | None = None) -> int:
    """Neue Werte, die anderswo stehen. `owners`: (Property, Schlüssel) → QIDs mit diesem Wert in
    Wikidata; `register_holders`: (Property, Schlüssel) → ISIL mit diesem Wert im Verzeichnis.
    `isils_of`: QID → ISIL des Items (zählen nicht als andere ISIL).
    Telefon an anderem Item oder für mehrere Items vorgeschlagen → geteilt; sonst → pruefen."""
    isils_of = isils_of or {}
    new_for: dict[tuple[str, str], list[Proposal]] = defaultdict(list)
    for p in proposals:
        if p.status in (NEU, PRUEFEN):
            new_for[(p.prop, KEYS[p.prop](p.value))].append(p)
    n = 0
    for k, ps in new_for.items():
        for p in ps:
            in_wd = sorted(owners.get(k, set()) - {p.qid}, key=lambda q: int(q[1:]))
            in_run = sorted({x.qid for x in ps} - {p.qid}, key=lambda q: int(q[1:]))
            mine = {i.upper() for i in isils_of.get(p.qid, [])} | {p.isil.upper()}
            isils = sorted(i for i in register_holders.get(k, set()) if i.upper() not in mine)
            notes = [f"{what} {_few(xs)}" for what, xs in (("steht an", in_wd), ("Vorschlag auch für", in_run),
                                                           ("im Register auch bei", isils)) if xs]
            if not notes:
                continue
            n += 1
            p.status = GETEILT if p.prop == "P1329" and (in_wd or in_run) else PRUEFEN
            p.note = "; ".join([*notes, *([p.note] if p.note else [])])
    return n


def _few(xs: list[str], n: int = 5) -> str:
    return ", ".join(xs[:n]) + (f" … (+{len(xs) - n})" if len(xs) > n else "")


# --- QuickStatements ---------------------------------------------------------------------
def qs_line(p: Proposal, date: str) -> str:
    v = p.value.replace('"', '\\"')
    return f'{p.qid}|{p.prop}|"{v}"|S248|{SOURCE_ITEM}|S791|"{p.isil}"|S813|+{date}T00:00:00Z/11'
