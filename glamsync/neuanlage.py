"""Vorschläge für neue Wikidata-Items aus Registern (ICCU, LIBRIS, Archives Portal Europe).

Es wird nichts angelegt: Die Vorschläge gehen als Mix'n'match-Katalog (CSV) und – für ICCU und LIBRIS –
als auskommentierte QuickStatements-Prüfdatei hinaus. Je Bibliothek eine Kommentarzeile `## …`
und darunter die CREATE-Befehle mit `#`; geprüfte Blöcke entkommentieren, den Rest mit
grep -v '^#' entfernen.

Vorgeschlagen wird nur, was nach dem Abgleich ohne jeden Treffer bleibt (`kein_treffer`, auch kein
gleichnamiges Item außerhalb des Pools) und im Register als bestehend geführt wird.
"""

from __future__ import annotations

import re
from collections import Counter

from .registry import KEIN_TREFFER, RegistryMatch, norm_name

# --- ICCU ---------------------------------------------------------------------------
# Status der Anagrafe, die als bestehende Bibliothek gelten (leer = regulär erfasst)
ICCU_ACTIVE = {"", "Temporaneamente chiusa", "Servizi sospesi causa sisma"}
# Nicht in Mix'n'match: keine Bibliotheken im eigentlichen Sinn
ICCU_NOT_LIBRARY = ("Altri istituti collegati", "Deposito librario senza punto di servizio")

# tipologia-funzionale → (P31, it, de, en)
ICCU_TYPES = {
    "Pubblica": ("Q28564", "biblioteca pubblica", "öffentliche Bibliothek", "public library"),
    "Specializzata": ("Q385994", "biblioteca specializzata", "Fachbibliothek", "special library"),
    "Istituto di insegnamento superiore": ("Q856234", "biblioteca accademica", "Hochschulbibliothek",
                                           "academic library"),
    "Scolastica": ("Q1076099", "biblioteca scolastica", "Schulbibliothek", "school library"),
    "Nazionale": ("Q22806", "biblioteca nazionale", "Nationalbibliothek", "national library"),
    "Itinerante": ("Q65770401", "biblioteca itinerante", "Fahrbibliothek", "mobile library"),
}
ICCU_DEFAULT_TYPE = ("Q7075", "biblioteca", "Bibliothek", "library")
ITALY = "Q38"
ICCU_ITEM = "Q19753501"
# Nebenkennungen der Anagrafe → Wikidata
ICCU_SECONDARY = {"acnp": "P10667", "rism": "P11550", "cei": "P8199"}
_CEI_LIBRARY = re.compile(r"^CEI\d{3}B\d{5}$")


def iccu_type(record) -> tuple[str, str, str, str]:
    return ICCU_TYPES.get(record.extra.get("tipologia_funzionale", ""), ICCU_DEFAULT_TYPE)


def iccu_secondary(record) -> dict[str, str]:
    """Nebenkennungen eines ICCU-Satzes, die als Wikidata-Wert taugen → {Property: Wert}."""
    out = {}
    for key, prop in ICCU_SECONDARY.items():
        v = (record.extra.get(key) or "").strip()
        if v and (key != "cei" or _CEI_LIBRARY.match(v)):  # CEI-Codes mit A sind Archive
            out[prop] = v
    return out


def iccu_is_active(record) -> bool:
    return record.extra.get("stato", "") in ICCU_ACTIVE


def _qs(v: str) -> str:
    return '"' + v.replace('"', '\\"') + '"'


def _ref(date: str, item: str = ICCU_ITEM) -> str:
    return f"|S248|{item}|S813|+{date}T00:00:00Z/11"


def _in_it(city: str) -> str:
    """„a Roma“, aber „ad Agrigento“ (euphonisches d vor a)."""
    return f"ad {city}" if city[:1].lower() == "a" else f"a {city}"


def website(urls: list[str]) -> str:
    """Genau eine Website → mit Schema; mehrere oder keine → leer (P856 nur, wenn eindeutig)."""
    urls = [u.strip() for u in urls if u.strip()]
    if len(urls) != 1:
        return ""
    u = urls[0]
    return u if re.match(r"^https?://", u, re.I) else f"http://{u}"


def iccu_create_block(record, comune: str | None, date: str, note: str = "") -> list[str]:
    """Kommentarzeile + auskommentierte CREATE-Befehle für eine Bibliothek."""
    p31, t_it, t_de, t_en = iccu_type(record)
    city = record.city
    ref = _ref(date)
    head = " · ".join(x for x in (
        record.value, record.name, f"{city} ({record.extra.get('provincia', '')})" if city else "",
        record.extra.get("tipologia_funzionale", ""), record.extra.get("ente", ""), record.url, note) if x)
    lines = ["CREATE", f"LAST|Lit|{_qs(record.name)}"]
    if city:
        lines += [f"LAST|Dit|{_qs(f'{t_it} {_in_it(city)}')}",
                  f"LAST|Dde|{_qs(f'{t_de} in {city}, Italien')}",
                  f"LAST|Den|{_qs(f'{t_en} in {city}, Italy')}"]
    lines += [f"LAST|P31|{p31}{ref}", f"LAST|P17|{ITALY}"]
    if comune:
        lines.append(f"LAST|P131|{comune}{ref}")
    if record.lat is not None and record.lon is not None:
        lines.append(f"LAST|P625|@{record.lat}/{record.lon}{ref}")
    if record.street and record.postal_code and city:
        lines.append(f'LAST|P6375|it:{_qs(f"{record.street}, {record.postal_code} {city}")}{ref}')
    if record.postal_code:
        lines.append(f"LAST|P281|{_qs(record.postal_code)}{ref}")
    lines.append(f"LAST|P791|{_qs(record.value)}{ref}")
    for prop, v in iccu_secondary(record).items():
        lines.append(f"LAST|{prop}|{_qs(v)}{ref}")
    site = website(record.websites)
    if site:
        lines.append(f"LAST|P856|{_qs(site)}{ref}")
    return [f"## {head}"] + ["#" + x for x in lines]


def iccu_new_items(matches: list[RegistryMatch], comuni: dict[str, list[str]], date: str
                   ) -> tuple[list[list[str]], Counter]:
    """CREATE-Blöcke für bestehende Bibliotheken ohne Treffer.

    Ausgelassen (gezählt in der Statistik): geschlossene/zusammengelegte/nicht erfasste Bibliotheken,
    Einträge ohne Ort, und Namensgleiche im selben Comune (Label + Beschreibung wären nicht eindeutig)."""
    stats: Counter = Counter()
    todo = []
    for m in matches:
        if m.status != KEIN_TREFFER:
            continue
        r = m.record
        if not iccu_is_active(r):
            stats["nicht aktiv (Status der Anagrafe)"] += 1
        elif not r.name or not r.city:
            stats["ohne Name oder Ort"] += 1
        else:
            todo.append(r)
    same = Counter((norm_name(r.name), r.extra.get("istat", "")) for r in todo)
    groups = []
    for r in sorted(todo, key=lambda r: r.value):
        if same[(norm_name(r.name), r.extra.get("istat", ""))] > 1:
            stats["gleicher Name im selben Comune"] += 1
            continue
        hits = comuni.get(r.extra.get("istat", ""), [])
        comune = hits[0] if len(hits) == 1 else None
        note = "" if comune else "P131 fehlt: ISTAT-Code ohne eindeutiges Comune-Item"
        groups.append(iccu_create_block(r, comune, date, note))
        stats["vorgeschlagen"] += 1
        if not comune:
            stats["davon ohne P131"] += 1
    return groups, stats


# --- LIBRIS (Schweden) --------------------------------------------------------------
SWEDEN = "Q34"
LIBRIS_ITEM = "Q55502519"  # Libris library database
# library_type → (P31, sv, de, en)
_PUBLIC = ("Q28564", "folkbibliotek", "öffentliche Bibliothek", "public library")
_SCHOOL = ("Q1076099", "skolbibliotek", "Schulbibliothek", "school library")
_UPPER = ("Q1076099", "gymnasiebibliotek", "Schulbibliothek", "school library")
_SPECIAL = ("Q385994", "specialbibliotek", "Fachbibliothek", "special library")
LIBRIS_TYPES = {
    "folkbib": _PUBLIC, "folkskolbib": _PUBLIC,
    "skolbib": _SCHOOL, "friskol": _SCHOOL, "statskol": _SCHOOL,
    "gymbib": _UPPER, "frisgym": _UPPER,
    "univbib": ("Q856234", "högskolebibliotek", "Hochschulbibliothek", "academic library"),
    "specbib": _SPECIAL, "myndbib": _SPECIAL,
    "sjukbib": ("Q1786555", "sjukhusbibliotek", "Krankenhausbibliothek", "hospital library"),
    "folkhogbib": ("Q7075", "folkhögskolebibliotek", "Bibliothek", "library"),
    "vuxbib": ("Q7075", "bibliotek", "Bibliothek", "library"),
}
LIBRIS_DEFAULT_TYPE = ("Q7075", "bibliotek", "Bibliothek", "library")
LIBRIS_BOOKMOBILE = ("Q65770401", "bokbuss", "Fahrbibliothek", "mobile library")
# Nur Mix'n'match, kein CREATE: Firmenbibliotheken (oft erloschen), interne KB-Sigel,
# Museumsbibliotheken (Name meist = Museum → Dublettengefahr), Sonstiges
LIBRIS_MNM_ONLY = {"busbib", "natbib", "ovrbib", "musbib", "muslan", "muskom", "musstat", ""}
_TEST = re.compile(r"\btest", re.I)


def libris_type(record) -> tuple[str, str, str, str]:
    if "bokbuss" in record.name.lower():
        return LIBRIS_BOOKMOBILE
    return LIBRIS_TYPES.get(record.extra.get("bibliotekstyp", ""), LIBRIS_DEFAULT_TYPE)


def libris_is_library(record) -> bool:
    """Bibliothek im eigentlichen Sinn: Typ „library“ (keine Bibliografie, kein Verlag) und kein Testsigel."""
    return record.extra.get("typ") == "library" and not _TEST.search(record.name)


def libris_create_block(record, kommun: str | None, date: str, note: str = "") -> list[str]:
    """Kommentarzeile + auskommentierte CREATE-Befehle für eine schwedische Bibliothek."""
    p31, t_sv, t_de, t_en = libris_type(record)
    city = record.city
    ref = _ref(date, LIBRIS_ITEM)
    head = " · ".join(x for x in (
        record.value, record.name, city, record.extra.get("bibliotekstyp", ""),
        record.extra.get("organisation", ""), record.url, note) if x)
    lines = ["CREATE", f"LAST|Lsv|{_qs(record.name)}",
             f"LAST|Dsv|{_qs(f'{t_sv} i {city}')}",
             f"LAST|Dde|{_qs(f'{t_de} in {city}, Schweden')}",
             f"LAST|Den|{_qs(f'{t_en} in {city}, Sweden')}",
             f"LAST|P31|{p31}{ref}", f"LAST|P17|{SWEDEN}"]
    if kommun:
        lines.append(f"LAST|P131|{kommun}{ref}")
    if record.lat is not None and record.lon is not None:
        lines.append(f"LAST|P625|@{record.lat}/{record.lon}{ref}")
    if record.street and record.postal_code and record.site_city:
        lines.append(f'LAST|P6375|sv:{_qs(f"{record.street}, {record.postal_code} {record.site_city}")}{ref}')
        lines.append(f"LAST|P281|{_qs(record.postal_code)}{ref}")
    lines.append(f"LAST|P13421|{_qs(record.value)}{ref}")
    site = website(record.websites)
    if site:
        lines.append(f"LAST|P856|{_qs(site)}{ref}")
    return [f"## {head}"] + ["#" + x for x in lines]


def libris_new_items(matches: list[RegistryMatch], kommuner: dict[str, list[str]], date: str
                     ) -> tuple[list[list[str]], Counter]:
    """CREATE-Blöcke für schwedische Bibliotheken ohne Treffer (Filter wie bei der ICCU, dazu Typliste)."""
    stats: Counter = Counter()
    todo = []
    for m in matches:
        if m.status != KEIN_TREFFER:
            continue
        r = m.record
        if r.country != "SE":
            stats["nicht in Schweden"] += 1
        elif not libris_is_library(r):
            stats["keine Bibliothek (Bibliografie, Verlag, Testsigel)"] += 1
        elif r.extra.get("bibliotekstyp", "") in LIBRIS_MNM_ONLY:
            stats["nur Mix'n'match (Firmen-, Museums-, KB-interne Bibliothek, ohne Typ)"] += 1
        elif not r.name or not r.city:
            stats["ohne Name oder Ort"] += 1
        else:
            todo.append(r)
    same = Counter((norm_name(r.name), r.extra.get("kommun") or r.city) for r in todo)
    groups = []
    for r in sorted(todo, key=lambda r: r.value.lower()):
        if same[(norm_name(r.name), r.extra.get("kommun") or r.city)] > 1:
            stats["gleicher Name in derselben Kommun"] += 1
            continue
        hits = kommuner.get(r.extra.get("kommun", ""), [])
        kommun = hits[0] if len(hits) == 1 else None
        note = "" if kommun else "P131 fehlt: Kommunkod ohne eindeutiges Kommun-Item"
        groups.append(libris_create_block(r, kommun, date, note))
        stats["vorgeschlagen"] += 1
        if not kommun:
            stats["davon ohne P131"] += 1
    return groups, stats


# --- Mix'n'match --------------------------------------------------------------------
MNM_TYPE = {"iccu": "Q7075", "ape": "Q166118", "libris": "Q7075"}


def mnm_rows(matches: list[RegistryMatch], source: str) -> list[dict]:
    """Einträge ohne Treffer als Mix'n'match-Zeilen (id, name, description, url, type)."""
    rows = []
    for m in matches:
        if m.status != KEIN_TREFFER:
            continue
        r = m.record
        if source == "iccu":
            stato = r.extra.get("stato", "")
            if stato.startswith(ICCU_NOT_LIBRARY):
                continue
            desc = "; ".join(x for x in (
                f"{r.city} ({r.extra.get('provincia', '')})" if r.city else "",
                r.extra.get("tipologia_funzionale", ""), r.extra.get("ente", ""), stato) if x)
        elif source == "libris":
            if r.country != "SE" or not libris_is_library(r):
                continue
            desc = "; ".join(x for x in (r.city, r.extra.get("bibliotekstyp", ""),
                                         r.extra.get("organisation", "")) if x)
        else:
            desc = "; ".join(x for x in (r.country, f"ISIL {r.extra['isil']}" if r.extra.get("isil") else "") if x)
        rows.append({"id": r.value, "name": r.name, "description": desc, "url": r.url, "type": MNM_TYPE[source]})
    return sorted(rows, key=lambda x: x["id"])


# --- Archives Portal Europe: Kandidaten nach Name ---------------------------------------
# Land (englischer Name im Portal) → (QID, Sprachen der Labelsuche)
APE_COUNTRIES = {
    "Austria": ("Q40", ("de",)), "Belgium": ("Q31", ("nl", "fr", "de")), "Bulgaria": ("Q219", ("bg",)),
    "Croatia": ("Q224", ("hr",)), "Cyprus": ("Q229", ("el", "tr")), "Czech Republic": ("Q213", ("cs",)),
    "Czechia": ("Q213", ("cs",)), "Denmark": ("Q35", ("da",)), "Estonia": ("Q191", ("et",)),
    "Finland": ("Q33", ("fi", "sv")), "France": ("Q142", ("fr",)), "Georgia": ("Q230", ("ka",)),
    "Germany": ("Q183", ("de",)), "Greece": ("Q41", ("el",)), "Hungary": ("Q28", ("hu",)),
    "Iceland": ("Q189", ("is",)), "Ireland": ("Q27", ("en", "ga")), "Italy": ("Q38", ("it",)),
    "Latvia": ("Q211", ("lv",)), "Liechtenstein": ("Q347", ("de",)), "Lithuania": ("Q37", ("lt",)),
    "Luxembourg": ("Q32", ("lb", "fr", "de")), "Malta": ("Q233", ("mt", "en")), "Montenegro": ("Q236", ("sr", "sh")),
    "Netherlands": ("Q55", ("nl",)), "Norway": ("Q20", ("nb", "nn")), "Poland": ("Q36", ("pl",)),
    "Portugal": ("Q45", ("pt",)), "Romania": ("Q218", ("ro",)), "Serbia": ("Q403", ("sr",)),
    "Slovakia": ("Q214", ("sk",)), "Slovenia": ("Q215", ("sl",)), "Spain": ("Q29", ("es", "ca", "eu", "gl")),
    "Sweden": ("Q34", ("sv",)), "Switzerland": ("Q39", ("de", "fr", "it")), "Ukraine": ("Q212", ("uk",)),
    "United Kingdom": ("Q145", ("en", "cy")), "Israel": ("Q801", ("he", "en")),
}
BASE_LANGS = ("mul", "en")


def ape_candidate_block(m: RegistryMatch, date: str) -> list[str]:
    r = m.record
    head = " · ".join(x for x in (r.value, r.name, r.country, r.url, m.note) if x)
    return [f"## {head}"] + [f"#{q}|P7764|{_qs(r.value)}{_ref(date, 'Q15427386')}" for q in m.qids]
