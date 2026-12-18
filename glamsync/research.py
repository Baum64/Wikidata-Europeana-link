"""Universitäten und Forschungsinstitute in DE/AT/CH verfeinern (`forschung`). Schreibt nur Dateien.

Pool: P31/P279* Hochschule (Q38723) oder Forschungsinstitut (Q31855) mit P17 = Land (DE auch DDR).
  P571/P576   Regeln von gnddates auf den GND-Sätzen der Forschungseinrichtungen; Löschvorschläge nur im
              Bericht (keine Löschungen); Kaiser-Wilhelm-Institute wie Modell A (institutions.hold_kwi)
  P6782       ROR-Dump, nur wenn der ROR-Satz genau dieses Item nennt (institutions.ror_check)
  Lde/Ade     aus der GND (gnd.term_proposals); Lmul wie `labels --source wikidata`
  Dde         Untereinheit einer Hochschule: „Institut der <Hochschule>“ (Träger über P749/P361 oder am Anfang
              des Namens); sonst „<Art> in <Ort>, <Land>“ aus P31 und genau einem Ort (P159, sonst P131)
  P856        Websites aus GND und ROR mit Linkprüfung (websites)
  P159        Sitz laut GND, nur für Items ganz ohne Ortsangabe
GLAM-Sätze (Museum/Bibliothek/Archiv) bleiben den bestehenden Kommandos überlassen.
"""

from __future__ import annotations

import csv
import logging
import re
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher

from . import config, export

log = logging.getLogger(__name__)

CLASSES = {"Q38723": "Hochschule", "Q31855": "Forschungsinstitut"}
COUNTRIES = {"Q183": "Deutschland", "Q40": "Österreich", "Q39": "Schweiz"}
GDR = "Q16957"
# Klassenlabels, die als „Art“ in eine Beschreibung taugen (Endung des deutschen Labels)
KIND_END = re.compile(r"(universität|hochschule|institut|akademie|forschungszentrum|forschungseinrichtung|"
                      r"sternwarte|observatorium|kolleg|forschungsstelle)$", re.I)
GENERIC_KIND = {"Hochschule", "Forschungsinstitut", "Institut", "Forschungseinrichtung"}
FEMININE = re.compile(r"(universität|hochschule|akademie|einrichtung|sternwarte|stelle)$", re.I)


def kind_of(class_labels: list[str]) -> str:
    """Genaueste passende Art aus den deutschen Labels der P31-Klassen; mehrere genaue → keine (nie raten)."""
    fits = sorted({x for x in class_labels if x and KIND_END.search(x)})
    precise = [x for x in fits if x not in GENERIC_KIND]
    if len(precise) == 1:
        return precise[0]
    if not precise and len(fits) == 1:
        return fits[0]
    return ""


# Name einer Untereinheit: dann taugt eine Hochschul-Klasse am Item nicht als „Art“
SUBUNIT = re.compile(r"abteilung|fachbereich|fakultät|department|institut|lehrstuhl|seminar|klinik|zentrum|"
                     r"faculté|facoltà|faculty", re.I)
UNIVERSITY_KIND = re.compile(r"(universität|hochschule|akademie|kolleg)$", re.I)


# --- Untereinheit einer Hochschule: „Institut der Universität X“ -----------------------------------
UNIT = re.compile(r"(lehrstuhl|professur|abteilung|fachbereich|fakultät|seminar|klinik|department|zentrum|institut)"
                  r"(?![\wäöüß])", re.I)
UNIT_GENDER = {"Lehrstuhl": "r", "Fachbereich": "r", "Professur": "", "Abteilung": "", "Fakultät": "",
               "Klinik": "", "Seminar": "s", "Department": "s", "Zentrum": "s", "Institut": "s"}
HEAD = re.compile(r"(universität|hochschule|akademie)$", re.I)
HEAD_SHORT = {"TU", "FU", "RWTH", "ETH", "LMU"}
NOT_FEMININE = {"Institut", "Zentrum", "Seminar", "Department", "Klinikum", "Kolleg", "Fachbereich", "Lehrstuhl"}
ADJECTIVE = re.compile(r"^(.*(ische|liche|sche)|Freie|Duale|Private|Neue|Hohe)$")


def unit_of(label: str) -> str:
    """Art der Untereinheit: das letzte passende Wort im Namen („… Institut für X Abteilung Y“ → Abteilung)."""
    hits = UNIT.findall(label)
    return hits[-1].capitalize() if hits else ""


def genitive(parent: str) -> str:
    """„Technische Universität Berlin“ → „Technischen Universität Berlin“ (nach „der“); "" wenn der Name
    keine Universität/Hochschule/Akademie ist (anderes Genus oder fremdsprachig: nie raten)."""
    words = parent.split()
    head = next((i for i, w in enumerate(words) if HEAD.search(w.strip(",")) or w in HEAD_SHORT), None)
    if head is None or NOT_FEMININE & set(words[:head]):
        return ""
    return " ".join([w + "n" if i < head and ADJECTIVE.match(w) else w for i, w in enumerate(words)])


def unit_description(label: str, parent: str, former: bool) -> str:
    unit, owner = unit_of(label), genitive(parent)
    if not unit or not owner or label.casefold() == parent.casefold():
        return ""
    if former:
        unit = f"ehemalige{UNIT_GENDER[unit]} {unit}"
    return f"{unit} der {owner}"


def parent_universities(items: dict[str, dict], universities: dict[str, str], chain: dict[str, dict]) -> dict[str, str]:
    """QID → Name der Hochschule, zu der das Item gehört: über P749/P361 (bis drei Ebenen, genau eine) oder,
    ohne solche Aussage, weil der Name mit dem Hochschulnamen beginnt."""
    from .scientists import entities as E

    starts = sorted(universities.values(), key=len, reverse=True)
    out = {}
    for q, e in items.items():
        seen, level, found = {q}, [e], set()
        for _ in range(3):
            up = [v for x in level for p in ("P749", "P361") for v in E.values(x, p)
                  if isinstance(v, str) and v not in seen]
            found |= {v for v in up if v in universities}
            if found or not up:
                break
            seen |= set(up)
            level = [chain[v] for v in up if v in chain]
        if len(found) == 1:
            out[q] = universities[found.pop()]
            continue
        if found:
            continue  # mehrere Träger: nicht wählen
        label = (e.get("labels") or {}).get("de") or (e.get("labels") or {}).get("mul") or ""
        head = next((n for n in starts if label.casefold().startswith(n.casefold() + " ")
                     or label.casefold().startswith(n.casefold() + ". ")), "")
        if head:
            out[q] = head
    return out


def load_parents(client, wd, country: str, items: dict[str, dict]) -> dict[str, str]:
    """Träger-Hochschulen der Items ohne deutsche Beschreibung (Netz)."""
    from .scientists import entities as E

    ids = set(wd.base_set(country, "Q38723", True))
    unis = {q: (e.get("labels") or {}).get("de", "") for q, e in E.fetch(client, ids).items()}
    unis = {q: n for q, n in unis.items() if genitive(n)}
    open_ = {q: e for q, e in items.items() if not (e.get("descriptions") or {}).get("de")}
    chain: dict[str, dict] = {}
    level = open_
    for _ in range(2):
        up = {v for e in level.values() for p in ("P749", "P361") for v in E.values(e, p)
              if isinstance(v, str) and v.startswith("Q")} - set(chain) - set(unis)
        level = E.fetch(client, up)
        chain.update(level)
    return parent_universities(open_, unis, chain)


def description(kind: str, place: str, country: str, former: bool) -> str:
    if not kind or not place:
        return ""
    if former:
        kind = ("ehemalige " if FEMININE.search(kind) else "ehemaliges ") + kind
    return f"{kind} in {place}, {country}"


# --- Aliase (GND-Namensformen) streng auswählen ------------------------------------------------------
# Die GND führt für Forschungseinrichtungen viele Abkürzungs-, Schreib- und Übersetzungsformen. Als deutsche
# Aliase bleiben nur Namen, die nach üblicher deutscher Schreibung aussehen, höchstens ALIAS_MAX je Item.
ALIAS_MAX = 1  # ein Name je Item, dazu höchstens ein Kürzel (is_acronym)
ALIAS_DISTINCT = 0.6  # Ähnlichkeit, ab der ein weiterer Alias als bloße Variante gilt
GERMAN_CHARS = re.compile(r"^[A-Za-zÄÖÜäöüß0-9 \-–&,'’/+]+$")
FOREIGN_WORDS = re.compile(
    r"(?<![\w-])(?:and|for|of|the|in the|institute|institution|center|centre|research|school|college|department|society|"
    r"academy|studies|science|sciences|laboratory|national|federal|university|survey|"
    r"de|del|della|des|du|la|le|les|et|y|e|per|pour|dla|i|na|instituto|istituto|instytut|institutet|instituut|"
    r"centro|centrum|recherche|recherches|ricerca|universidad|università|université|uniwersytet|federalny|sur|"
    r"[dl]'\w+)(?![\w-])", re.I)
# Umschriften (Russisch/Chinesisch/Türkisch) und lateinische Formen („Rurskij Universitet“, „Lu'er-Daxue“)
TRANSLIT = re.compile(r"\b\w+(?:skij|skaja|skogo|skii|ski|sky)\b|\b(?:universitet|daxue|enstitüsü|"
                      r"üniversitesi|instituta|akademija|akademii|universitete|centr|pri|fondazione|fundación|"
                      r"academia|collegium|seminarium|universitas|institutum|studium|fondation|fundacja|"
                      r"deguo|deyizhi|lianbang|gongheguo|yanjiusuo|yanjiuyuan|yanjiu|xuehui|xueyuan|zhongxin|jijinhui|"
                      r"ji jin hui|guoji|daxue)\b", re.I)
# „des“ ist auch deutsch – nur fremd, wenn kein deutsches Funktionswort daneben steht
GERMAN_WORDS = re.compile(r"\b(?:für|und|der|die|das|des|dem|den|im|am|zur|zum|an|bei|beim|von|vom|auf)\b", re.I)


def _flat(v: str) -> str:
    """Vergleichsform: klein, ohne Akzente/Satzzeichen, Umlaute ausgeschrieben."""
    v = v.casefold().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    v = unicodedata.normalize("NFKD", v)
    return re.sub(r"[^a-z0-9]", "", v)


def _odd_word(alias: str, label: str) -> str:
    """Ein Wort des Alias, das ein Wort des Labels nur anders schreibt (Umlaut umschrieben, Buchstabendreher,
    alte Schreibung: „Universitaet“, „Elektronensynchrontron“, „Thierärztliche“) – kein eigener Name.
    Beugungsformen („Technischen“, „Berliner“) zählen nicht; schreibt das Label selbst ohne Umlaut
    („Universitat“), bleibt die richtige Form im Alias."""
    def words(v: str) -> list[str]:
        return [w.strip(",;:()") for w in re.split(r"[\s/]+", v) if w.strip(",;:()")]
    parts = words(label)
    surface = {w.casefold() for w in parts}
    for w in words(alias):
        if w.casefold() in surface or len(w) < 6:
            continue
        f = _flat(w)
        for t in parts:
            ft = _flat(t)
            if len(ft) < 6 or f == ft and "-" in w + t:
                continue
            short, long_ = sorted((f, ft), key=len)
            if long_.startswith(short) and long_[len(short):] in ("e", "n", "s", "en", "er", "es", "em", "ern", "ens"):
                continue
            plain = unicodedata.normalize("NFKD", w.casefold()).encode("ascii", "ignore").decode()
            if plain == t.casefold() and plain != w.casefold():
                continue                    # Label ohne Umlaut, Alias richtig
            if f == ft:
                return w
            # Tippfehler im Wortinnern: gleiche Länge ±1, gleicher Wortanfang und gleiches Wortende
            # (sonst Ortsadjektiv „Nordhäuser“/„Nordhausen“ oder andere Wortbildung)
            if abs(len(f) - len(ft)) <= 1 and f[:3] == ft[:3] and f[-2:] == ft[-2:] and \
                    SequenceMatcher(None, f, ft).ratio() >= 0.85:
                return w
    return ""


def alias_reason(alias: str, label: str) -> str:
    """Grund, aus dem eine GND-Namensform kein guter deutscher Alias ist; leer = taugt."""
    if "." in alias:
        return "Abkürzung"
    if not GERMAN_CHARS.match(re.sub(r"(?i)café", "Cafe", alias)) or TRANSLIT.search(alias):   # „Hofcafé“ ist deutsch
        return "Sonderzeichen/fremde Schrift"
    if alias.count(" / ") >= 2:
        return "Schlagwortkette"
    foreign = FOREIGN_WORDS.findall(alias)
    if foreign and not (GERMAN_WORDS.search(alias) and all(w.casefold() == "des" for w in foreign)):
        return "fremdsprachig"
    a, l = _flat(alias), _flat(label)
    if l and (a == l or SequenceMatcher(None, a, l).ratio() >= 0.9):
        return "Schreibvariante des Labels"
    if l and len(l) >= 8 and (a.startswith(l) or a.endswith(l)):
        return "Label mit Zusatz"
    m = re.match(r"^([\w-]+), ", alias)
    if m and m.group(1).casefold() in label.casefold().split():       # „Göttingen, Städtisches Museum“
        return "Ansetzungsform mit Komma"
    lw = label.split()
    for w in alias.split():
        if "-" in w and any(x.casefold().endswith("-" + w.casefold()) for x in lw):
            return "abgeschnittener Name"
    # fremdsprachiges Label („Musée … de Strasbourg“): deutsche Wortformen im Alias sind dann keine Tippfehler
    foreign_label = bool(re.search(r"[^\x00-\x7fÄÖÜäöüß–’„“]", label)) or \
        any(w.casefold() != "des" for w in FOREIGN_WORDS.findall(label))
    odd = "" if foreign_label else _odd_word(alias, label)
    if odd:
        return f"ungewöhnliche Schreibung „{odd}“"
    if l and len(a) >= 8 and a in l:
        return "verkürztes Label"
    words = alias.split()
    if len(words) >= 3 and words[-1].casefold() in label.casefold().split() and \
            _flat(" ".join(words[:-1])) in l:
        return "Label-Teil mit angehängtem Ort"
    return ""


def is_acronym(alias: str) -> bool:
    """Kürzel, ggf. mit einem Wort davor oder danach: „MPI-IB“, „HfM Würzburg“, „Fraunhofer IMWS“.
    Ein Kürzel-Wort besteht überwiegend aus Großbuchstaben („AlmaMater“ nicht)."""
    words = alias.split()
    def short(w: str) -> bool:
        letters = [c for c in w if c.isalpha()]
        return 2 <= len(letters) <= 8 and sum(c.isupper() for c in letters) * 2 >= len(letters) and \
            sum(c.isupper() for c in letters) >= 2
    return len(words) <= 3 and any(short(w) for w in words)


def trim_aliases(label: str, aliases: list[str], main_names: list[str]) -> list[str]:
    """Strenge Auswahl: erst die Hauptnamen der GND-Sätze (frühere amtliche Namen), dann Varianten in
    GND-Reihenfolge; Schreibvarianten untereinander zählen einmal; höchstens ALIAS_MAX."""
    mains = {_flat(m) for m in main_names}
    ordered = sorted(aliases, key=lambda a: _flat(a) not in mains)
    kept: list[str] = []
    acronym = ""
    for a in ordered:
        if alias_reason(a, label):
            continue
        fa = _flat(a)
        # ein zweiter Alias nur, wenn er deutlich anders lautet (nicht nur Ort oder Wortstellung anders)
        if any(SequenceMatcher(None, fa, _flat(k)).ratio() >= ALIAS_DISTINCT for k in kept):
            continue
        if is_acronym(a):
            acronym = acronym or a
            continue
        if len(kept) < ALIAS_MAX:
            kept.append(a)
    return kept + ([acronym] if acronym else [])


def descriptions(items: dict[str, dict], names: dict[str, str], country: str,
                 parents: dict[str, str] | None = None) -> list[tuple[str, str]]:
    """[(QID, Dde)] für Items ohne deutsche Beschreibung; gleiche Label+Beschreibung entfällt."""
    from .scientists import entities as E

    out, seen = [], Counter()
    for q, e in items.items():
        label = (e.get("labels") or {}).get("de") or (e.get("labels") or {}).get("mul") or ""
        if (e.get("descriptions") or {}).get("de") or not label:
            continue
        seats = E.values(e, "P159") or E.values(e, "P131")
        place = names.get(seats[0], "") if len(set(seats)) == 1 else ""
        kind = kind_of([names.get(c, "") for c in E.values(e, "P31")])
        if UNIVERSITY_KIND.search(kind) and SUBUNIT.search(label):
            kind = ""
        former = bool(E.values(e, "P576"))
        text = unit_description(label, (parents or {}).get(q, ""), former) \
            or description(kind, place, COUNTRIES[country], former)
        if text and label.casefold() != text.casefold():
            out.append((q, text, label))
            seen[(label, text)] += 1
    return [(q, text) for q, text, label in out if seen[(label, text)] == 1 and export.qs_safe(text)]


def description_names(client, items: dict[str, dict], country: str) -> dict[str, str]:
    """Deutsche Labels der P31-Klassen und der Orte. Orte nur mit Einwohnerzahl (sonst „in
    Johann-von-Neumann-Haus“) und im Land selbst (sonst „in Paris, Schweiz“)."""
    from .scientists import entities as E

    open_ = [e for e in items.values() if not (e.get("descriptions") or {}).get("de")]
    classes = {v for e in open_ for v in E.values(e, "P31") if isinstance(v, str)}
    places = {v for e in open_ for p in ("P159", "P131") for v in E.values(e, p) if isinstance(v, str)}
    out = {}
    for q, e in E.fetch(client, classes | places).items():
        if q in classes or (E.values(e, "P1082") and country in E.values(e, "P17")):
            out[q] = (e.get("labels") or {}).get("de", "")
    return out


def seat_proposals(items: dict[str, dict], bodies: dict, place_item: dict[str, str]) -> list[tuple[str, str, str]]:
    """[(QID, Ort-QID, GND)] für Items ohne P159/P131/P625/P276, deren GND-Satz genau einen Sitz nennt."""
    from .scientists import entities as E

    out = []
    for q, e in items.items():
        if any(E.values(e, p) for p in ("P159", "P131", "P625", "P276", "P576")):
            continue
        gnds = [g for g in E.values(e, "P227") if g in bodies]
        if len(gnds) != 1 or bodies[gnds[0]].historical:
            continue
        places = bodies[gnds[0]].places
        if len(places) == 1 and (p := place_item.get(places[0]["gnd"])):
            out.append((q, p, gnds[0]))
    return out


def load_pool(client, wd, country: str) -> dict[str, dict]:
    """QID → Item (entities-Form) aller Hochschulen und Forschungsinstitute des Landes (ohne Menschen)."""
    from .scientists import entities as E

    pool: set[str] = set()
    for c in [country] + ([GDR] if country == "Q183" else []):
        for cls in CLASSES:
            pool |= set(wd.base_set(c, cls, True))
    log.info("Pool %s: %d Items", country, len(pool))
    return {q: e for q, e in E.fetch(client, pool).items() if "Q5" not in E.values(e, "P31")}


def gnd_search(client, countries: list[str]) -> dict:
    """P227-Vorschläge für die Items ohne GND (alle Länder in einem Durchgang durch den Dump)."""
    from . import research_gnd as G
    from .sources.wikidata import Wikidata

    if unknown := [c for c in countries if c not in COUNTRIES]:
        raise SystemExit(f"forschung: nur {', '.join(COUNTRIES)}, nicht {', '.join(unknown)}.")
    dump = config.gnd_dump_path()
    if not dump or not dump.is_file():
        raise SystemExit("GND-Dump nicht gefunden: GND_DUMP_PATH in .env setzen.")
    date = export.today()
    wd = Wikidata(client, patient=True)
    items = {c: G.items_of(client, load_pool(client, wd, c)) for c in countries}
    by_qid = {it.qid: it for xs in items.values() for it in xs}
    found, _ = G.scan(dump, G.Index(list(by_qid.values())))
    log.info("GND-Sätze mit Treffer: %d", len(found))
    holders = wd.lookup("P227", found) if found else {}
    out = {}
    for c in countries:
        mine = {it.qid for it in items[c]}
        cands = []
        for body, hits in found.values():
            for q, how in hits.items():
                if q in mine:
                    cands.append(G.Candidate(by_qid[q], body, how, "Vorzugsname" in how,
                                             G.place_check(by_qid[q], body)))
        rows = G.classify(cands, holders)
        tag = f"forschung_{c}"
        files = export.write_qs_groups(G.commands(rows, G.STARK, date), "P227", tag, "stark_pruefen", date)
        files += export.write_qs_groups(G.commands(rows, G.PRUEFEN, date), "P227", tag, "pruefen", date)
        _csv(export.out_path(date, f"{tag}_gnd_vorschlaege", ".csv"),
             ["status", "qid", "item", "gnd", "gnd_name", "gnd_ort", "traeger", "belege", "hinweis"],
             [[s, x.item.qid, x.item.label, x.body.gnd, x.body.name, ", ".join(x.body.place_names),
               ", ".join(p["name"] for p in x.body.superior if p.get("name")), ", ".join(x.how), n]
              for s, x, n in sorted(rows, key=lambda r: (r[0], int(r[1].item.qid[1:])))])
        out[c] = {"ohne_gnd": len(mine), "status": Counter(s for s, _, _ in rows),
                  "files": [p.name for p in files]}
    return out


def run(client, country: str = "Q183") -> dict:
    from . import gnd as g
    from . import gnddates as D
    from . import labels as L
    from . import pipeline
    from . import websites as W
    from .scientists import entities as E
    from .scientists import institutions as I
    from .sources import gnd as gnd_src
    from .sources.wikidata import Wikidata

    if country not in COUNTRIES:
        raise SystemExit(f"forschung: nur {', '.join(COUNTRIES)}.")
    dump = config.gnd_dump_path()
    if not dump or not dump.is_file():
        raise SystemExit("GND-Dump nicht gefunden: GND_DUMP_PATH in .env setzen.")
    date, tag = export.today(), f"forschung_{country}"
    wd = Wikidata(client, patient=True)

    ents = load_pool(client, wd, country)

    def strings(e: dict, prop: str) -> list[str]:
        return [v for v in E.values(e, prop) if isinstance(v, str)]

    item_gnds = {v for e in ents.values() for v in strings(e, "P227")}
    I.ensure_table(dump, item_gnds)
    bodies = {b.gnd: b for b in gnd_src.load_table(I.TABLE)}
    near = {n for x in item_gnds if x in bodies for n in (*bodies[x].predecessors, *bodies[x].successors)}
    if near - set(bodies):
        I.ensure_table(dump, item_gnds | near)
        bodies = {b.gnd: b for b in gnd_src.load_table(I.TABLE)}
    glam = {b.gnd for b in gnd_src.load_table(config.GND_TABLE)}
    research = {x: b for x, b in bodies.items() if x in item_gnds and x not in glam}
    mine = {q: e for q, e in ents.items() if any(x in research for x in strings(e, "P227"))}
    names_e = {q: (e.get("labels") or {}).get("de") or (e.get("labels") or {}).get("mul")
               or (e.get("labels") or {}).get("en") or "" for q, e in ents.items()}
    files = []

    # 1. Gründung/Auflösung aus der GND-Kette
    holders = wd.lookup("P227", item_gnds | near)
    full = pipeline._full_entities(client, set(mine) | {q for x in near for q in holders.get(x, [])})

    def all_labels(e: dict) -> list[str]:
        return [x["value"] for x in e.get("labels", {}).values()] + \
               [a["value"] for xs in e.get("aliases", {}).values() for a in xs]

    ctx = D.Context(holders=holders, labels={q: all_labels(e) for q, e in full.items()}, current_year=int(date[:4]))
    ctx.building_classes = pipeline._building_classes(
        wd, {c for q in mine if q in full for c in D.values(full[q].get("claims", {}), "P31")})
    dprops, gnd_of = [], {}
    for q in sorted(mine, key=lambda x: int(x[1:])):
        claims = (full.get(q) or {}).get("claims", {})
        gnds = [v for v in D.values(claims, "P227") if isinstance(v, str)]
        if set(gnds) & glam:
            continue
        bs = [bodies[x] for x in dict.fromkeys(gnds) if x in bodies]
        if bs:
            gnd_of[q] = ", ".join(b.gnd for b in bs)
            dprops += D.item_proposals(q, claims, bs, ctx)
    kwi = {q for q in mine if I.KWG in D.values((full.get(q) or {}).get("claims", {}), "P749")}
    succ = {q for k in kwi for x in D.values((full.get(k) or {}).get("claims", {}), "P227") if x in bodies
            for n in bodies[x].successors for q in holders.get(n, [])}
    dprops = I.hold_kwi(dprops, kwi, succ)
    deletions = (D.LOESCHEN, D.LOESCHEN_PRUEFEN)
    files += pipeline.write_gnd_date_files([x for x in dprops if x.action not in deletions], names_e, gnd_of, tag, date)
    _csv(export.out_path(date, f"{tag}_gnd_daten", ".csv"),
         ["qid", "label", "property", "wert", "aktion", "regel", "hinweis"],
         [[x.qid, names_e.get(x.qid, ""), x.prop, x.value, x.action, x.rule, x.note] for x in dprops])

    # 2. ROR
    ror_rows, index = [], {}
    if rdump := I.ror_dump():
        index = I.ror_index(rdump)
        by_qid: dict[str, list[str]] = defaultdict(list)
        for rid, r in index.items():
            for q in r["wikidata"]:
                by_qid[q].append(rid)
        cands = {rid for q in ents for rid in by_qid.get(q, [])}
        ror_holders = wd.lookup("P6782", cands) if cands else {}
        for q, e in ents.items():
            ror_rows += [(q, rid, act, note) for act, rid, note in I.ror_check(q, e, index, by_qid, ror_holders)]

        def ror_cmd(q: str, rid: str) -> str:
            return f'{q}\tP6782\t"{rid}"\tS248\t{I.ROR_ITEM}\tS813\t+{date}T00:00:00Z/11'

        files += export.write_qs_groups([[ror_cmd(q, r)] for q, r, a, _ in ror_rows if a == "neu"], "P6782", tag,
                                        "neu", date)
        files += export.write_qs_groups([[f"## {q} „{names_e.get(q, '')}“ – {n}", "#" + ror_cmd(q, r)]
                                         for q, r, a, n in ror_rows if a == "pruefen"], "P6782", tag, "pruefen", date)
        _csv(export.out_path(date, f"{tag}_ror", ".csv"), ["qid", "label", "ror", "aktion", "hinweis"],
             [[q, names_e.get(q, ""), r, a, n] for q, r, a, n in ror_rows if a != "vorhanden"])

    # 3. Labels, Aliase, Beschreibungen
    terms = {q: {"gnd": set(strings(e, "P227")), "human": False, "glam": True,
                 "lde": (e.get("labels") or {}).get("de", ""), "lmul": (e.get("labels") or {}).get("mul", ""),
                 "dde": (e.get("descriptions") or {}).get("de", ""),
                 "aliases": {a for lang in ("de", "mul") for a in (e.get("aliases") or {}).get(lang, [])}}
             for q, e in mine.items()}
    tp = g.term_proposals(terms, research)
    for p in tp:
        current = p.label_now or p.label or names_e.get(p.qid, "")
        p.aliases = trim_aliases(current, p.aliases, [g.de_label(research[x]) for x in p.gnd if x in research])
    # GND-Namen von Forschungseinrichtungen: Verkettungen („Universität. Institut“), fremdsprachige Formen,
    # Schreibfehler → Lde und Ade nur zur Prüfung
    for kind in ("Lde", "Ade"):
        groups = []
        for x in g.term_commands(tp, kind):
            q = x[0].split("\t")[0]
            groups.append([f"## {q} „{names_e.get(q, '')}“"] + ["#" + line for line in x])
        files += export.write_qs_groups(groups, kind, tag, "pruefen", date)
    pool_countries = {q: {"labels": e.get("labels") or {}, "aliases": e.get("aliases") or {}, "countries": [country],
                          "official_en": []} for q, e in ents.items()}
    # ohne Regionalsprachen aus P37 (Österreich: sonst slowenische Fakultätsnamen als mul)
    lp = L.label_proposals(pool_countries, {country: W.COUNTRY_LANGS[country]})
    files += export.write_qs_groups(L.label_commands(lp, "Lmul"), "Lmul", tag, "neu", date)
    files += export.write_qs_groups(L.held_commands(lp), "Lmul", tag, "pruefen", date)
    names = description_names(client, ents, country)
    dde = descriptions(ents, names, country, load_parents(client, wd, country, ents))
    files += export.write_qs_groups([[f'{q}\tDde\t"{t}"'] for q, t in dde], "Dde", tag, "neu", date)

    # 4. Websites aus GND und ROR
    ror_web = defaultdict(list)
    for rid, r in index.items():
        if r["status"] == "active":
            for q in r["wikidata"]:
                ror_web[q] += [W.SourceUrl("ror", rid, u, f"https://ror.org/{rid}", r["name"]) for u in r["websites"]]
    infos = []
    for q, e in ents.items():
        if strings(e, "P856"):
            continue
        labels = e.get("labels") or {}
        info = W.ItemInfo(q, names_e.get(q, ""), names=list(labels.values()), sources=list(ror_web.get(q, [])))
        for x in strings(e, "P227"):
            if b := research.get(x):
                info.names += [b.name, *b.variants]
                info.places += b.place_names
                info.sources += [W.SourceUrl("gnd", x, u, f"https://d-nb.info/gnd/{x}", b.name) for u in b.homepages]
                if b.historical:
                    info.dissolved = "GND: aufgelöst (ohne Nachfolger)"
        if strings(e, "P576") or E.values(e, "P576"):
            info.dissolved = "P576 (aufgelöst) am Item"
        if info.sources:
            infos.append(info)
    log.info("Websites: %d Items ohne P856 mit Quell-Adresse", len(infos))
    wp = W.propose(client, wd, infos, country)
    for status in (W.NEU, W.PRUEFEN):
        files += export.write_qs_groups([W.commands(p, date) for p in wp if p.status == status], "P856", tag, status,
                                        date)
    export.write_website_report(wp, export.out_path(date, f"{tag}_webseiten", ".csv"))

    # 5. Sitz laut GND
    place_gnds = {p["gnd"] for b in research.values() for p in b.places}
    held = wd.lookup("P227", place_gnds) if place_gnds else {}
    place_item = {x: qs[0] for x, qs in held.items() if len(qs) == 1}
    seats = seat_proposals(mine, research, place_item)
    files += export.write_qs_groups(
        [[f'{q}\tP159\t{p}\tS248\t{D.GND_ITEM}\tS227\t"{x}"\tS813\t+{date}T00:00:00Z/11'] for q, p, x in seats],
        "P159", tag, "neu", date)

    # 6. Übersicht
    def missing(prop: str) -> int:
        return sum(1 for e in ents.values() if not E.values(e, prop))

    def lines(path) -> int:
        return sum(1 for x in path.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("## "))

    summary = {
        "date": date, "country": country, "pool": len(ents), "with_research_gnd": len(mine),
        "gaps": {"P227": missing("P227"), "P571": missing("P571"), "P6782": missing("P6782"), "P856": missing("P856"),
                 "Ort (P159/P131/P625)": sum(1 for e in ents.values()
                                             if not any(E.values(e, p) for p in ("P159", "P131", "P625"))),
                 "Dde": sum(1 for e in ents.values() if not (e.get("descriptions") or {}).get("de")),
                 "Lde und Lmul": sum(1 for e in ents.values() if not {"de", "mul"} & set(e.get("labels") or {}))},
        "files": [(p.name, lines(p)) for p in files],
    }
    out = [f"# Universitäten und Forschungsinstitute {COUNTRIES[country]} ({date})", "",
           f"Pool: {summary['pool']} Items, davon {summary['with_research_gnd']} mit GND einer Forschungseinrichtung.",
           "", "| Lücke | Items |", "|---|---:|"]
    out += [f"| {k} | {v} |" for k, v in summary["gaps"].items()]
    out += ["", "| Datei | Zeilen |", "|---|---:|"] + [f"| {n} | {c} |" for n, c in summary["files"]]
    export.out_path(date, tag, ".md").write_text("\n".join(out) + "\n", encoding="utf-8")
    return summary


def _csv(path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(header)
        w.writerows(rows)
