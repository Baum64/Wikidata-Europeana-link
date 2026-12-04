"""Deutsche Beschreibungen „<Art> in <Ort>, Deutschland“ für Museen, Bibliotheken und Archive
(ohne Netzzugriff, damit testbar).

Drei Fälle, die in getrennten Dateien landen:

  neu        Item ohne deutsche Beschreibung: Art aus P31 (TYPE_WORDS), Ort = Gemeinde.
  schaerfen  vorhandene Beschreibung ist nur die Art, höchstens mit „in Deutschland“ („Museum“,
             „öffentliche Bibliothek in Deutschland“): Die vorhandene Art bleibt, der Ort kommt
             dazu.
  bundesland vorhandene Beschreibung ist die Art mit einem Flächenland („Archiv in Bayern“): Der Ort
             ersetzt das Land. Das Land muss zum Gemeindeschlüssel der gefundenen Gemeinde passen.
             Stadtstaaten („Bibliothek in Hamburg“) gelten schon als Ort.

Alle anderen vorhandenen Beschreibungen bleiben unangetastet.

Ort ist die Gemeinde (Item mit aktuellem Gemeindeschlüssel P439), erreicht über die P131-Kette
des Items, ersatzweise über P159 oder P276. Stadt- und Ortsteile werden so auf die Gemeinde
angehoben; aufgelöste Gemeinden folgen P1366. Ohne Gemeinde gibt es keinen Vorschlag.

Gegenprobe ist das deutsche ISIL-Verzeichnis: Liegt der Standort einer ISIL, die nur dieses Item
trägt, in einer anderen Gemeinde als der gefundenen (und ist diese nicht darin aufgegangen), ist eine der beiden Angaben falsch.

Zweifelsfälle (status `pruefen`) kommen auskommentiert in eine Prüfdatei: mehrere Gemeinden,
Name nennt einen anderen Ort („Marktbücherei X“, „Standort X“), ISIL-Verzeichnis nennt einen
anderen Ort,
Arten verschiedener Gattungen, Bundesland passt nicht, Item zugleich Bauwerk (nur bei neu), aufgelöste Einrichtung mit
vorhandener Beschreibung, Label + Beschreibung nicht eindeutig.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from . import locations as L

TERM_MAX = 250  # Wikidata-Grenze für Beschreibungen
COUNTRIES = {"Q183": "Deutschland"}
ITEM_PROPS = ("P31", "P131", "P159", "P276", "P576", "P3999")
PLACE_PROPS = ("P131", "P439", "P576", "P1366")
PLACE_DEPTH = 6

# Wurzelklassen → Gattung
ROOTS = {"Q33506": "museum", "Q1007870": "museum", "Q7075": "library", "Q166118": "archive"}
STRUCTURE = "Q811979"  # Bauwerk (einschließlich Gebäude)
GENERIC = {"Q33506": "Museum", "Q7075": "Bibliothek", "Q166118": "Archiv"}

# P31 → deutsches Artwort, in der Reihenfolge des Vorrangs (genauer vor allgemeiner)
TYPE_WORDS = {
    # Museen nach Thema
    "Q18704634": "Eisenbahnmuseum", "Q787934": "Automuseum", "Q4828724": "Luftfahrtmuseum",
    "Q1863818": "Schifffahrtsmuseum", "Q2516357": "Verkehrsmuseum", "Q575727": "Museumsschiff",
    "Q1602776": "Museumshafen", "Q420962": "Museumsbahn", "Q819426": "Bergbaumuseum",
    "Q1506469": "Schaubergwerk", "Q11786880": "Feuerwehrmuseum", "Q2310465": "Spielzeugmuseum",
    "Q1850552": "Puppenmuseum", "Q1865249": "Literaturmuseum", "Q27908105": "Literaturhaus",
    "Q1970365": "Naturkundemuseum", "Q26958726": "geologisches Museum", "Q3329412": "archäologisches Museum",
    "Q12104174": "ethnologisches Museum", "Q25047682": "Volkskundemuseum", "Q1307560": "jüdisches Museum",
    "Q2772772": "Militärmuseum", "Q1538669": "Schulmuseum", "Q1093436": "Computermuseum",
    "Q2176201": "Rundfunkmuseum", "Q1415133": "Filmmuseum", "Q17455058": "Musikmuseum",
    "Q17438516": "Musikinstrumentenmuseum", "Q119351997": "Uhrenmuseum", "Q25964553": "Keramikmuseum",
    "Q3330083": "Weinbaumuseum", "Q3329663": "Medizinmuseum", "Q17000324": "Sportmuseum",
    "Q1231888": "Diözesanmuseum", "Q62098611": "Kunstgewerbemuseum", "Q2066674": "Mühlenmuseum",
    "Q1575307": "Handwerksmuseum", "Q1662089": "Industriemuseum", "Q2398990": "Technikmuseum",
    "Q3499307": "Science-Center", "Q539615": "Lapidarium", "Q1759852": "Skulpturengarten",
    "Q207694": "Kunstmuseum", "Q3196771": "Kunstmuseum", "Q1475403": "Kunsthalle",
    "Q3867745": "Firmenmuseum", "Q2244602": "Schlossmuseum", "Q866133": "Universitätsmuseum",
    "Q1747681": "Künstlermuseum", "Q756102": "Freilichtmuseum", "Q2327632": "Stadtmuseum",
    "Q1595639": "Heimatmuseum", "Q26944924": "Regionalmuseum", "Q17105874": "kulturhistorisches Museum",
    "Q16735822": "historisches Museum", "Q1007870": "Kunstgalerie", "Q614316": "Privatmuseum",
    "Q18411786": "Besucherzentrum", "Q123124127": "ehemaliges Museum",
    # Archive
    "Q604177": "Kommunalarchiv", "Q118281267": "Kommunalarchiv", "Q130757255": "Kreisarchiv",
    "Q52341833": "Staatsarchiv", "Q10501291": "Unternehmensarchiv", "Q27032167": "Wirtschaftsarchiv",
    "Q2877653": "Kirchenarchiv", "Q2496264": "Universitätsarchiv", "Q27032435": "Hochschularchiv",
    "Q355358": "Adelsarchiv", "Q4344572": "Familienarchiv", "Q27032347": "Personenarchiv",
    "Q53251146": "Parlamentsarchiv", "Q56650887": "Pressearchiv", "Q65651503": "Zeitungsausschnittarchiv",
    "Q116809817": "Medienarchiv", "Q726929": "Filmarchiv", "Q28607652": "Literaturarchiv",
    "Q53759838": "Musikarchiv", "Q27032254": "Kunstarchiv", "Q53566456": "Museumsarchiv",
    "Q27030827": "Stiftungsarchiv", "Q27030820": "Verbandsarchiv", "Q27032392": "Regionalarchiv",
    "Q635801": "freies Archiv", "Q25504402": "Archivbibliothek", "Q27030941": "Facharchiv",
    # Bibliotheken
    "Q13866185": "Museumsbibliothek", "Q104099048": "Gerichtsbibliothek", "Q2052886": "Parlamentsbibliothek",
    "Q11499278": "Kirchenbibliothek", "Q1386438": "Staatsbibliothek", "Q20057682": "Regionalbibliothek",
    "Q1622062": "Hochschulbibliothek", "Q856234": "wissenschaftliche Bibliothek", "Q1076099": "Schulbibliothek",
    "Q671735": "Mediathek", "Q385994": "Fachbibliothek", "Q1438040": "Forschungsbibliothek",
    "Q2586205": "wissenschaftliche Bibliothek", "Q2326815": "öffentliche Bibliothek",
    "Q28564": "öffentliche Bibliothek", "Q11396180": "Zweigbibliothek", "Q130382535": "ehemalige Bibliothek",
    # nur die Gattung
    **GENERIC,
}
# Genauere Wörter, wenn sie im Namen stehen („Stadtarchiv Worms“ → „Stadtarchiv“)
_ARCHIVE_NAMES = ("Stadtarchiv", "Gemeindearchiv")
BY_NAME = {
    "Q604177": _ARCHIVE_NAMES, "Q118281267": _ARCHIVE_NAMES, "Q166118": _ARCHIVE_NAMES + ("Kreisarchiv",),
    "Q2326815": ("Stadtbibliothek", "Stadtbücherei", "Gemeindebibliothek", "Gemeindebücherei"),
    "Q28564": ("Stadtbibliothek", "Stadtbücherei", "Gemeindebibliothek", "Gemeindebücherei"),
    "Q856234": ("Universitätsbibliothek", "Hochschulbibliothek"), "Q1622062": ("Universitätsbibliothek",),
}
# Angebote ohne Standort (digital, Verbünde, Portale): keine Beschreibung mit Ort
ONLINE = {"Q27031827", "Q106778540", "Q1224870", "Q212805", "Q7096323", "Q2527949", "Q635985", "Q96636857",
          "Q1224984", "Q8513", "Q35127", "Q116485604"}
FORMER = {"Q123124127", "Q130382535", "Q15893266"}

_AUTO_NOUN = re.compile(r"^[A-ZÄÖÜ][\wäöüß-]*(museum|bibliothek|bücherei|archiv|galerie)$")


@dataclass
class ClassInfo:
    label: str = ""  # deutsches Label
    roots: set[str] = field(default_factory=set)  # museum | library | archive
    structure: bool = False


@dataclass
class DescProposal:
    qid: str
    label: str = ""
    now: str = ""
    new: str = ""
    kind: str = ""  # neu | schaerfen | bundesland
    status: str = ""  # kind | pruefen | kein_ort | kein_typ | online
    type_qid: str = ""
    place_qid: str = ""
    place: str = ""
    place_prop: str = ""
    isil_check: str = ""  # "" (kein ISIL-Standort) | passt | abweichend
    notes: list[str] = field(default_factory=list)


# --- Ort ------------------------------------------------------------------------------
def _dissolved(claims: dict) -> bool:
    """P576 an einem Ort. Daten vor 1900 sind Ereignisse heutiger Gemeinden (Waldburg: 1424)."""
    return any(not v.startswith("+") or v[1:5] >= "1900" for v in claims.get("P576", []))


def _current(place: dict) -> bool:
    c = place.get("claims", {})
    return bool(c.get("P439")) and not _dissolved(c)


def _parents(place: dict) -> list[str]:
    c = place.get("claims", {})
    if _dissolved(c):  # aufgelöst: Nachfolger vor übergeordneter Einheit
        return c.get("P1366") or c.get("P131", [])
    return c.get("P131", [])


def missing_places(items: dict[str, dict], places: dict[str, dict], extra: set[str] = frozenset()) -> set[str]:
    """Orte, die für die Gemeindesuche noch geladen werden müssen (extra: Gemeinden laut ISIL)."""
    want = {v for t in items.values() for p in ("P131", "P159", "P276") for v in t["claims"].get(p, [])} | extra
    for p in places.values():
        if not _current(p):
            want |= set(_parents(p))
    return want - set(places)


def municipalities(q: str, places: dict[str, dict], seen: frozenset = frozenset()) -> set[str]:
    """Gemeinde(n), in denen ein Ort liegt (der Ort selbst, wenn er eine ist)."""
    p = places.get(q)
    if p is None or q in seen or len(seen) > PLACE_DEPTH:
        return set()
    if _current(p):
        return {q}
    return {m for x in _parents(p) for m in municipalities(x, places, seen | {q})}


def item_municipalities(item: dict, places: dict[str, dict]) -> tuple[set[str], str]:
    """(Gemeinden, Property): P131, sonst P159, sonst P276."""
    for prop in ("P131", "P159", "P276"):
        found = {m for q in item["claims"].get(prop, []) for m in municipalities(q, places)}
        if found:
            return found, prop
    return set(), ""


def chain_names(item: dict, places: dict[str, dict]) -> set[str]:
    """Deutsche/mul-Namen aller Orte, die vom Item über P131/P159/P276 erreichbar sind
    (bis zur Gemeinde)."""
    todo = [(q, 0) for p in ("P131", "P159", "P276") for q in item["claims"].get(p, [])]
    seen: set[str] = set()
    while todo:
        q, depth = todo.pop()
        if q in seen or q not in places:
            continue
        seen.add(q)
        if not _current(places[q]) and depth < PLACE_DEPTH:
            todo += [(x, depth + 1) for x in _parents(places[q])]
    return {n for q in seen if (n := place_name(q, places))}


def place_name(q: str, places: dict[str, dict]) -> str:
    labels = places.get(q, {}).get("labels", {})
    return labels.get("de") or labels.get("mul") or ""


_NAMED_AFTER = re.compile(r"(?:^(?:Stadt|Gemeinde|Markt)(?:archiv|bibliothek|bücherei)|\bStandort) "
                          r"([A-ZÄÖÜ][\wäöüß-]+)")


def other_place(label: str, place: str, chain: set[str]) -> str:
    """Ort, den ein Name wie „Marktbücherei Tittling“ oder „…, Standort Wernigerode“ nennt, wenn
    weder er noch die gefundene Gemeinde zusammenpassen (dann ist P131 zu prüfen); sonst leer."""
    m = _NAMED_AFTER.search(label)
    if not m:
        return ""
    name = label.casefold()
    if any(w.casefold() in name for w in re.split(r"[\s\-/().]+", place) if len(w) > 2):
        return ""
    x = m.group(1)
    return "" if any(x.casefold() in n.casefold() for n in (place, *chain)) else x


def isil_places(isils_of: dict[str, list[str]], holders: dict[str, set[str]], sites: dict[str, L.Site],
                ags_map: dict[str, list[tuple[str, bool]]], name_index: dict[tuple[str, str], set[str]],
                names: dict[str, str]) -> dict[str, dict[str, tuple[str, str, bool]]]:
    """QID → {Gemeinde laut ISIL-Verzeichnis: (Name, ISIL, nur über den Ortsnamen bestimmt)}. Gemeinde wie bei `locations` (AGS, sonst
    eindeutiger Ortsname im Bundesland). ISIL, die auch ein anderes Item trägt, zählen nicht."""
    out: dict[str, dict[str, tuple[str, str]]] = {}
    for q, isils in isils_of.items():
        for isil in isils:
            if len(holders.get(isil, ())) > 1 or isil not in sites:
                continue
            muni, way = L.municipality(sites[isil], ags_map, name_index)
            if muni:
                out.setdefault(q, {}).setdefault(muni, (names.get(muni) or muni, sites[isil].isil, way == "Ortsname"))
    return out


def same_municipality(seat: str, name: str, by_name: bool, place_qid: str, place: str,
                      places: dict[str, dict]) -> bool:
    """Passt die Gemeinde laut Verzeichnis (seat) zur gefundenen? Auch, wenn sie in ihr aufgegangen
    ist (Bad Bederkesa → Geestland). Wurde sie nur über den Ortsnamen bestimmt, genügt derselbe Name."""
    claims = places.get(seat, {}).get("claims", {})
    if place_qid in (seat, *claims.get("P131", []), *claims.get("P1366", [])):
        return True
    if place_qid in municipalities(seat, places):
        return True
    return by_name and L.norm_place(name) == L.norm_place(place)


# --- Art ------------------------------------------------------------------------------
def _root_in_name(name: str) -> set[str]:
    n = name.casefold()
    words = {"museum": ("museum", "museen"), "library": ("bibliothek", "bücherei"), "archive": ("archiv",)}
    return {root for root, ws in words.items() if any(w in n for w in ws)}


def type_word(p31: list[str], classes: dict[str, ClassInfo], name: str) -> tuple[str, str, str]:
    """(Artwort, Klasse, Hinweis). Leeres Artwort, wenn keine Art bekannt ist; ein Hinweis, wenn
    Arten verschiedener Gattungen in Frage kommen und der Name nicht entscheidet."""
    order = {q: i for i, q in enumerate(TYPE_WORDS)}
    cands: list[tuple[int, str, str, str]] = []  # (Vorrang, Klasse, Wort, Gattung)
    for q in p31:
        info = classes.get(q) or ClassInfo()
        word = TYPE_WORDS.get(q)
        if not word and info.roots and _AUTO_NOUN.match(info.label):
            word = info.label  # seltene Unterklasse mit sprechendem Namen („Brauereimuseum“)
        if not word:
            continue
        found = _root_in_name(word)
        root = ROOTS.get(q) or (next(iter(found)) if len(found) == 1 else "") \
            or (sorted(info.roots)[0] if info.roots else "museum")
        cands.append((order.get(q, order["Q614316"] - 1), q, word, root))
    if not cands:
        return "", "", ""
    specific = [c for c in cands if c[1] not in GENERIC]
    # eine allgemeine Gattung neben einer genaueren Art einer anderen Gattung bleibt ein Widerspruch
    pool = specific + [c for c in cands if c[1] in GENERIC and c[3] not in {s[3] for s in specific}]
    note = ""
    if len({c[3] for c in pool}) > 1:
        named = _root_in_name(name)
        matching = [c for c in pool if c[3] in named]
        if len({c[3] for c in matching}) == 1:
            pool = matching
        else:
            note = "Arten verschiedener Gattungen: " + ", ".join(sorted({c[2] for c in pool}))
    n = name.casefold()
    pool.sort(key=lambda c: (c[1] in GENERIC, c[2].split()[-1].casefold() not in n, c[0], c[1]))
    _, q, word, _ = pool[0]
    word = next((w for w in BY_NAME.get(q, ()) if w.casefold() in n), word)
    return word, q, note


def former_form(word: str) -> str:
    """„Museum“ → „ehemaliges Museum“; leer, wenn das Geschlecht nicht aus der Endung folgt."""
    if word.startswith("ehemalig"):
        return word
    last = word.split()[-1].casefold()
    for endings, adj in ((("museum", "archiv", "werk", "schiff", "haus", "zentrum", "center", "lapidarium"), "ehemaliges"),
                         (("bibliothek", "bücherei", "galerie", "mediathek", "halle", "bahn"), "ehemalige"),
                         (("garten", "hafen"), "ehemaliger")):
        if last.endswith(endings):
            return f"{adj} {word}"
    return ""


# --- vorhandene Beschreibung -----------------------------------------------------------
_ADJ = (r"(?:[Öö]ffentliche|[Ww]issenschaftliche|[Kk]ommunale|[Kk]irchliche|[Ss]tädtische|[Pp]rivate[sr]?|"
        r"[Hh]istorische[sr]?|[Aa]rchäologische[sr]?|[Ee]thnologische[sr]?|[Kk]ulturhistorische[sr]?|"
        r"[Nn]aturkundliche[sr]?|[Ee]hemalige[sr]?|[Dd]eutsche[sr]?|Stadt- oder)")
_GENERIC_DESC = re.compile(
    rf"^(?P<type>(?:{_ADJ} ){{0,2}}(?:[A-ZÄÖÜ][\wäöüß-]*(?:museum|bibliothek|bücherei|archiv|galerie|mediathek)"
    r"|Museum|Bibliothek|Bücherei|Archiv|Galerie|Mediathek))"
    r"(?: in (?:Deutschland|der Bundesrepublik Deutschland))?\.?$")
_DEMONYM = re.compile(r"\b[Dd]eutsche[sr]? ")


def generic_type(desc: str) -> str:
    """Art aus einer nur generischen Beschreibung („öffentliche Bibliothek in Deutschland“ →
    „öffentliche Bibliothek“, „deutsches Museum“ → „Museum“); sonst leer."""
    m = _GENERIC_DESC.match(" ".join(desc.split()))
    return _DEMONYM.sub("", m.group("type")) if m else ""


# Flächenländer → erste zwei Stellen des Gemeindeschlüssels
STATES = {"Schleswig-Holstein": "01", "Niedersachsen": "03", "Nordrhein-Westfalen": "05", "Hessen": "06",
          "Rheinland-Pfalz": "07", "Baden-Württemberg": "08", "Bayern": "09", "Saarland": "10",
          "Brandenburg": "12", "Mecklenburg-Vorpommern": "13", "Sachsen": "14", "Sachsen-Anhalt": "15",
          "Thüringen": "16"}
_STATE_DESC = re.compile(r"^(?P<type>.+?) (?:in|im) (?P<state>" + "|".join(STATES)
                         + r")(?:, Deutschland| \(Deutschland\))?\.?$")


def state_type(desc: str) -> tuple[str, str]:
    """(Art, Land) aus „Archiv in Bayern“; sonst ("", "")."""
    m = _STATE_DESC.match(" ".join(desc.split()))
    kept = generic_type(m.group("type")) if m else ""
    return (kept, m.group("state")) if kept else ("", "")


# --- Vorschläge -----------------------------------------------------------------------
def description_proposals(items: dict[str, dict], places: dict[str, dict], classes: dict[str, ClassInfo],
                          country: str = "Q183",
                          register: dict[str, dict[str, tuple[str, str, bool]]] | None = None) -> list[DescProposal]:
    """items: QID → {labels, descriptions, claims} (live, ITEM_PROPS); places: ebenso mit
    PLACE_PROPS; register: Gemeinden laut ISIL-Verzeichnis (isil_places). Liefert alle Items ohne, mit nur generischer oder nur nach dem Bundesland
    unterschiedener deutscher Beschreibung."""
    land = COUNTRIES[country]
    out: list[DescProposal] = []
    for q in sorted(items, key=lambda x: int(x[1:])):
        t = items[q]
        now = t["descriptions"].get("de", "")
        kept, state = generic_type(now) if now else "", ""
        if now and not kept:
            kept, state = state_type(now)
            if not kept:
                continue  # genauere Beschreibung bleibt
        label = t["labels"].get("de") or t["labels"].get("mul") or ""
        name = label or t["labels"].get("en", "")
        claims = t["claims"]
        p31 = claims.get("P31", [])
        p = DescProposal(q, label, now, kind="bundesland" if state else "schaerfen" if now else "neu")
        out.append(p)
        if ONLINE & set(p31):
            p.status = "online"
            continue
        word, p.type_qid, type_note = type_word(p31, classes, name)
        if now:
            word = kept
        elif not word:
            p.status = "kein_typ"
            continue
        found, p.place_prop = item_municipalities(t, places)
        names = {m: place_name(m, places) for m in found}
        found = {m for m in found if names[m]}
        if not found:
            p.status = "kein_ort"
            continue
        # bei mehreren Gemeinden: die im Namen genannte
        if len(found) > 1:
            named = {m for m in found if names[m].casefold() in name.casefold()}
            if len(named) == 1:
                found = named
            else:
                p.notes.append("mehrere Gemeinden: " + ", ".join(sorted(names[m] for m in found)))
        p.place_qid = sorted(found, key=lambda x: int(x[1:]))[0]
        p.place = names[p.place_qid]
        if seats := (register or {}).get(q):
            ok = any(same_municipality(m, n, by_name, p.place_qid, p.place, places)
                     for m, (n, _, by_name) in seats.items())
            p.isil_check = "passt" if ok else "abweichend"
            if not ok:
                where = ", ".join(f"{n} ({isil})" for n, isil, _ in seats.values())
                p.notes.append(f"ISIL-Verzeichnis nennt anderen Ort: {where}, laut Wikidata {p.place}")
        if state:
            ags = places[p.place_qid]["claims"].get("P439", [""])[0]
            if ags[:2] != STATES[state]:
                p.notes.append(f"Bundesland passt nicht: bisher {state}, Gemeindeschlüssel {ags}")
        if x := other_place(label, p.place, chain_names(t, places)):
            p.notes.append(f"Name nennt anderen Ort: {x}, laut Wikidata {p.place}")
        former = bool(claims.get("P576") or claims.get("P3999") or FORMER & set(p31))
        if now:
            if former and "ehemalig" not in word.casefold():
                p.notes.append("Einrichtung aufgelöst (P576/P3999), Beschreibung ohne „ehemalig“")
        else:
            if type_note:
                p.notes.append(type_note)
            if former:
                if f := former_form(word):
                    word = f
                else:
                    p.notes.append(f"Einrichtung aufgelöst, „ehemalig…“ zu „{word}“ von Hand")
            if any(classes.get(x) and classes[x].structure and not classes[x].roots for x in p31):
                p.notes.append("Item ist zugleich Bauwerk")
        p.new = f"{word} in {p.place}, {land}"
        if len(p.new) > TERM_MAX or any(c in p.new for c in '"\t\n\r') or p.new.casefold() == label.casefold():
            p.notes.append("Wert ungeeignet")
        p.status = "pruefen" if p.notes else p.kind

    _check_unique(items, out)
    return out


def _check_unique(items: dict[str, dict], proposals: list[DescProposal]) -> None:
    """Wikidata verlangt Label + Beschreibung je Sprache eindeutig: Kollisionen im Pool → prüfen."""
    new = {p.qid: p.new for p in proposals if p.new}
    pairs: dict[tuple[str, str], list[str]] = defaultdict(list)
    for q, t in items.items():
        label = t["labels"].get("de") or t["labels"].get("mul") or ""
        desc = new.get(q) or t["descriptions"].get("de", "")
        if label and desc:
            pairs[(label.casefold(), desc.casefold())].append(q)
    by_qid = {p.qid: p for p in proposals}
    for qids in pairs.values():
        if len(qids) < 2:
            continue
        for q in qids:
            if q in new:
                p = by_qid[q]
                p.notes.append("Label + Beschreibung nicht eindeutig: " + ", ".join(x for x in sorted(qids) if x != q))
                p.status = "pruefen"


def _flat(s: str) -> str:
    return " ".join((s or "").split())


def description_commands(proposals: list[DescProposal], status: str) -> list[list[str]]:
    """QuickStatements je Item für status neu | schaerfen | bundesland | pruefen (auskommentiert, mit
    Beschreibungszeile „## …“)."""
    groups = []
    for p in proposals:
        if p.status != status:
            continue
        line = f'{p.qid}\tDde\t"{p.new}"'
        if status == "pruefen":
            before = f"; bisher „{_flat(p.now)}“" if p.now else ""
            groups.append([f"## „{_flat(p.label)}“ – {_flat('; '.join(p.notes))}{before}", "#" + line])
        else:
            groups.append([line])
    return groups
