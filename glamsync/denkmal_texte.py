"""Deutsche Beschreibungen (Dde) und mul-Labels (Lmul) für Kulturdenkmale eines Staats
(ohne Netzzugriff, damit testbar; Abruf in pipeline.monument_texts).

Pool: Items mit einem Denkmalstatus (P1435) aus DESIGNATIONS und P17 = Staat. Naturdenkmale,
Schutzgebiete und Welterbe-Listen zählen nicht. Items, die zugleich Museum, Bibliothek oder Archiv
sind, bleiben außen vor (dafür gibt es `descriptions`).

Dde, Form wie bei den Einrichtungen „<Art> in <Ort>, <Land>“; die Art ist das deutsche Label der
genauesten P31-Klasse:
  neu         keine deutsche Beschreibung
  schaerfen   Beschreibung ohne Ort („Schloss“, „Schloss in Österreich“): Ort ergänzen, Art wenn möglich genauer
  bundesland  nur das Bundesland („Burg in Niederösterreich“): ebenso
  genauer     „Denkmalgeschütztes Objekt in Baden (53258)“, „Kirche in Graz“: das Artwort wird durch
              eine genauere P31-Klasse ersetzt („Kapelle in Baden (53258)“, „Pfarrkirche in Graz“), der Rest
              bleibt. Genauer heißt: Unterklasse der Klasse des bisherigen Worts; ein reines Statuswort
              („Denkmalgeschütztes Objekt“, „Baudenkmal“) ersetzt jede Art.
Die Denkmalnummer am Ende vorhandener österreichischer Beschreibungen („… (53258)“) bleibt stehen
(Nutzerentscheidung 23.12.2026): Sie hält Label + Beschreibung eindeutig. Kollidieren Label + neue
Beschreibung im Pool, wird die Nummer auch angehängt, sonst Prüfdatei.

Lmul: Namen aus Denkmallisten beschreiben meist das Objekt („Wohnhaus, ehem. Pfarrhof“, „Bürgerhaus“)
und sind dann kein Name für alle Sprachen. Vorgeschlagen wird das Label in der Landessprache nur, wenn es
ein Eigenname ist:
  frei     gleich dem Titel des Wikipedia-Artikels in der Landessprache, oder „<Art> <Ortsname>“
           mit einem Ort aus der P131-Kette („Ortskapelle Grafenschlag“)
  pruefen  sonst mehrere Wörter ohne Merkmal einer Beschreibung („Altes Rathaus“, „Schloss Neudorf“)
  –        Beschreibungen (Komma, „ehem.“, „sog.“, Abkürzungen, Hausnummern, „und“/„mit“, nur ein Wort):
           kein Vorschlag, nur gezählt
Regeln wie bei allen Lmul: nicht bei de + fr oder ≥ 3 europäischen Sprachen (labels.skip_lmul).
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from . import descriptions as D
from . import export
from . import labels as L

# Kulturdenkmal-Status je Staat (P1435-Werte)
DESIGNATIONS = {
    "Q40": ("Q1188447",  # denkmalgeschütztes Objekt in Österreich
            "Q136339692"),  # Park- oder Gartenanlage gemäß § 1 Abs. 12 DMSG
    "Q36": ("Q29940414",  # zabytek nieruchomy w Polsce
            "Q56337681",  # gminna ewidencja zabytków
            "Q21438156",  # Objekt des polnischen Kulturobjekt-Registers
            "Q25406836",  # wojewódzka ewidencja zabytków
            "Q15981101",  # pomnik historii
            "Q112670032",  # zabytek archeologiczny
            "Q130461661"),  # dobro kultury współczesnej
    "Q213": ("Q385405",  # Kulturdenkmal in Tschechien
             "Q30118385",  # Teil eines Kulturdenkmals
             "Q30118401",  # Teil eines Nationalen Kulturdenkmals
             "Q649434"),  # Nationales Kulturdenkmal
    "Q55": ("Q916333",  # Rijksmonument
            "Q13423591",  # Ensemble von Rijksmonumenten
            "Q17698911",  # voorbeschermd Rijksmonument
            "Q2650048",  # Gemeindliches Denkmal in den Niederlanden
            "Q116051969",  # Gemeentelijk monument van Vlaardingen
            "Q118218633",  # bijzonder grafmonument van Vlaardingen
            "Q2035304",  # provinciaal monument
            "Q15872659"),  # archeologisch monument
    # Belgien: Register der drei Regionen und der DG; ohne bewegliche „topstukken“, Landschaften, Ortsbilder
    "Q31": ("Q12053139",  # beschermd erfgoed (Flandern)
            "Q107314073",  # vastgesteld bouwkundig erfgoed
            "Q125602618",  # bouwkundig erfgoed
            "Q19346745",  # geschütztes Monument
            "Q64364682",  # geschütztes Monument
            "Q2403675",  # Wallonische Kulturdenkmäler
            "Q2218240",  # Herausragendes kulturelles Bauwerk Walloniens
            "Q56304215",  # Inventaire régional du patrimoine en Wallonie
            "Q140964985",  # erfgoedinventaris van het Waals gewest
            "Q3247230",  # biens classés de la Communauté française
            "Q338656",  # Kulturdenkmäler in Belgien
            "Q57393106",  # Geschütztes Denkmal der DG
            "Q57393109",  # Geschütztes Ensemble der DG
            "Q57393110"),  # Geschützte archäologische Stätte der DG
    "Q35": ("Q12312385",  # fredet fortidsminde (meist Hügelgräber)
            "Q21436546"),  # fredet bygning
    # Spanien: BIC und die Register der Autonomen Gemeinschaften; ohne Ortsbilder (Conjunto histórico),
    # öffentliche Kunst Barcelonas, Rote Liste, Bäume, Feste
    "Q29": ("Q23712",  # bien de interés cultural
            "Q26932982",  # BIC (genérico)
            "Q907116",  # Monumento del Patrimonio Histórico Español
            "Q1019352",  # Bé Cultural d'Interès Nacional (Katalonien)
            "Q11910250",  # Bé Cultural d'Interès Local (Katalonien)
            "Q28034408",  # bé integrant del patrimoni cultural català
            "Q112668687",  # bé amb protecció urbanística (Katalonien)
            "Q11910247",  # Bien de Relevancia Local (Valencia)
            "Q41477381",  # Bien inmueble de Etnología (Valencia)
            "Q65553409",  # patrimonio construido vasco destacado
            "Q136344503",  # patrimonio arqueológico vasco destacado
            "Q29024527",  # Bien inventariado del patrimonio cultural vasco
            "Q66087628",  # BIC (Navarra)
            "Q66087645",  # Bien de Relevancia Local (Navarra)
            "Q66087636",  # Bien Inventariado (Navarra)
            "Q66112157",  # Zona arqueológica en Navarra
            "Q48794661",  # zona arqueológica
            "Q98019286",  # Catalogación general del Patrimonio Histórico Andaluz
            "Q55190536",  # BIC de Aragón
            "Q33303106",  # Bien Inventariado (Aragón)
            "Q26934132"),  # Bien Catalogado (Aragón)
    # Slowenien: Register des unbeweglichen Kulturerbes (EŠD, P1587); ohne Welterbe, Ramsar, Geopark
    "Q215": ("Q18363603",  # spomenik državnega pomena
             "Q18363639",  # spomenik lokalnega pomena
             "Q18519893",  # registrirana nepremična kulturna dediščina
             "Q12794452",  # kulturni spomenik Slovenije
             "Q18564289"),  # kraj kulturne dediščine Slovenije
    "Q38": ("Q26971668",  # italienisches Nationalmonument (Wiki Loves Monuments)
            "Q18946666",  # Baudenkmal in Südtirol
            "Q3323404"),  # Monumento Nazionale
}
# Landesteile, die in Beschreibungen statt eines Orts stehen („Burg in der Toskana“), wenn
# descriptions.COUNTRIES keine Bundesländer mit Gemeindeschlüssel-Präfix kennt (Präfix leer: keine Gegenprobe)
REGIONS = {
    "Q36": {f"Woiwodschaft {r}": "" for r in (
        "Niederschlesien", "Kujawien-Pommern", "Lublin", "Lebus", "Łódź", "Lodz", "Kleinpolen", "Masowien",
        "Oppeln", "Karpatenvorland", "Podlachien", "Pommern", "Schlesien", "Heiligkreuz", "Ermland-Masuren",
        "Großpolen", "Westpommern")},
    "Q38": {r: "" for r in ("Abruzzen", "Aostatal", "Apulien", "Basilikata", "Kalabrien", "Kampanien",
                            "Emilia-Romagna", "Friaul-Julisch Venetien", "Friaul", "Latium", "Ligurien",
                            "Lombardei", "Marken", "Molise", "Piemont", "Sardinien", "Sizilien", "Toskana",
                            "Trentino-Südtirol", "Südtirol", "Trentino", "Umbrien", "Venetien")},
    # ohne Groningen und Utrecht: „in Utrecht“ meint fast immer die Stadt
    "Q55": {r: "" for r in ("Drenthe", "Flevoland", "Friesland", "Gelderland", "Limburg", "Brabant",
                            "Nordbrabant", "Nordholland", "Overijssel", "Zeeland", "Südholland")},
    # ohne Antwerpen, Lüttich, Namur, Luxemburg, Brüssel: gleichnamige Städte bzw. Staat
    "Q31": {r: "" for r in ("Flandern", "Wallonien", "Westflandern", "Ostflandern", "Flämisch-Brabant",
                            "Wallonisch-Brabant", "Hennegau", "Limburg", "Provinz Antwerpen",
                            "Provinz Lüttich", "Provinz Namur", "Provinz Luxemburg")},
    # ohne Madrid, Murcia, Valencia: gleichnamige Städte
    "Q29": {r: "" for r in ("Andalusien", "Aragonien", "Asturien", "den Balearischen Inseln", "Balearen", "Baskenland",
                            "dem Baskenland", "Extremadura", "Galicien", "den Kanarischen Inseln", "Kantabrien",
                            "Kastilien-La Mancha", "Kastilien und León", "Katalonien", "Navarra", "La Rioja",
                            "der Region Murcia", "der Autonomen Gemeinschaft Madrid", "der Valencianischen Gemeinschaft")},
    "Q215": {r: "" for r in ("Oberkrain", "Unterkrain", "Innerkrain", "Übermurgebiet", "Küstenland", "Slowenisch-Istrien")},
    "Q35": {r: "" for r in ("Jütland", "Nordjütland", "Seeland", "Fünen", "Region Hovedstaden", "Region Sjælland",
                            "Region Syddanmark", "Region Midtjylland", "Region Nordjylland")},
}
ID_PROP = {"Q40": "P2951", "Q55": "P359", "Q35": "P3596", "Q29": "P808", "Q215": "P1587"}  # SI: EŠD-Nummer  # DK: Fredningsnummer  # Denkmalnummer, hängt an kollidierende Beschreibungen
ITEM_PROPS = ("P31", "P131", "P276", "P576", *sorted(set(ID_PROP.values())))

# P31-Klassen, die keine Art angeben (Status, Verwaltungsartefakte, Sammelbegriffe)
VAGUE = {"Q2065736",  # Kulturdenkmal
         "Q105644486",  # BDA Modellierungsartefakt
         "Q358",  # Kulturerbe
         "Q570116",  # Sehenswürdigkeit
         "Q684740",  # Immobilie (WLM Italien: bene immobile)
         "Q811165",  # Baudenkmal (Polen: zabytek architektury)
         "Q811430",  # Baukonstruktion (Valencia: Inventar ohne Art)
         "Q1188447", "Q136339692", "Q23790", "Q473972", "Q9259", "Q43113623"}  # Status als P31
# P31-Klassen, die nur zur Not als Art dienen (genauer geht jede andere vor)
WEAK = {"Q41176",  # Gebäude
        "Q811979",  # Bauwerk
        "Q4989906",  # Denkmal
        "Q2319498",  # Wahrzeichen
        "Q1497364",  # Ensemble
        "Q19691007"}  # institutioneller Komplex (Polen: zespół)
# Artwort statt des deutschen Klassenlabels, wo das Label ungeschickt ist
CLASS_WORDS = {"Q19691007": "Gebäudekomplex",  # „institutioneller Komplex“
               "Q19860854": "zerstörtes Bauwerk",  # „zerstörtes Gebäude oder Bauwerk“
               "Q1078374": "Mietshaus",  # „Mietskaserne“ (abwertend)
               "Q3395377": "archäologische Stätte",  # „archäologisches Erbe“ (DK-Fortidsminder)
               "Q112793351": "Rathaus",  # „casa consistorial“ (spanisch belassen)
               "Q14723701": "Zisterne",  # „Aljibe“
               "Q56750657": "Einsiedelei",  # „Eremitage-Kapelle“ (ermita)
               "Q2932238": "Trockenmauerhütte",  # „Kraggewölbebauten aus Trockenmauerwerk“
               "Q3317612": "Ensemble"}  # „Conjunto histórico-artístico“
# Feste, Bräuche, Ereignisse mit Denkmalstatus (spanische BIC): keine Bauwerke, werden übergangen
NON_MONUMENT = {"Q132241", "Q1656682", "Q82821", "Q1445650"}
# bisherige Artwörter, die nur den Status nennen: jede Art aus P31 ist genauer
STATUS_WORDS = {"denkmalgeschütztes objekt", "denkmalgeschütztes bauwerk", "denkmalgeschütztes gebäude",
                "objekt", "baudenkmal", "kulturdenkmal", "denkmalschutzobjekt", "geschütztes objekt",
                "nationalmonument", "italienisches nationalmonument", "nationaldenkmal",
                "denkmalgeschütztes objekt in österreich", "unbewegliches denkmal"}
# häufige Artwörter in Beschreibungen, die kein Klassenlabel sind → Klasse
WORD_CLASSES = {"kirche": {"Q16970"}, "haus": {"Q3947"}, "wohnhaus": {"Q11755880"}, "schule": {"Q1244442"},
                "figur": {"Q860861", "Q179700"}, "denkmal": {"Q4989906"}, "gebäude": {"Q41176"},
                "bauwerk": {"Q811979"}, "kapelle": {"Q108325"}, "schloss": {"Q751876"}, "burg": {"Q23413"}}

_ADJ_FIRST = re.compile(r"^(?:[A-ZÄÖÜ][a-zäöüß]*(?:isch|lich|ig|iell|uell|iv|ös|ant|ent|är)|(?:Kommun|Region|Nation|Zentr|Sakr|Lok|Monument|Provinzi)al"
                        r"|(?:Hölz|Stein|Eis|Gold|Silb|Kupf)ern"
                        r"|Alt|Neu|Groß|Klein|Hoch|Nieder|Ober|Unter|Römerzeitlich|Urgeschichtlich)(?:e|er|es|en)$")


@dataclass
class MClass:
    word: str = ""  # brauchbares deutsches Artwort, leer wenn unbrauchbar
    sups: set[str] = field(default_factory=set)  # Oberklassen einschließlich der Klasse
    glam: bool = False  # Museum, Bibliothek, Archiv (siehe `descriptions`) oder kein Bauwerk (NON_MONUMENT): übergehen


def class_word(label: str) -> str:
    """Artwort aus dem deutschen Klassenlabel; leer, wenn es keins ist („Naturdenkmal in Tirol“,
    „Park- oder Gartenanlage gemäß § 1 …“). Großes Adjektiv am Anfang wird klein
    („Archäologische Stätte“ → „archäologische Stätte“)."""
    label = " ".join((label or "").split())
    if (not label or len(label) > 60 or re.search(r"[()§\d\"“”„]", label)
            or re.search(r" (?:in|im|der|des|gemäß|nach|von)\b|Wikimedia", label)):
        return ""
    first, _, rest = label.partition(" ")
    if rest and rest[:1].isupper() and _ADJ_FIRST.match(first):
        label = first[0].lower() + first[1:] + " " + rest
    return label


def build_classes(labels: dict[str, str], sups: dict[str, set[str]]) -> dict[str, MClass]:
    out = {}
    for c, s in sups.items():
        word = "" if c in VAGUE else CLASS_WORDS.get(c) or class_word(labels.get(c, ""))
        out[c] = MClass(word, set(s) | {c}, bool(set(D.ROOTS) & s or NON_MONUMENT & (set(s) | {c})))
    return out


def word_index(classes: dict[str, MClass]) -> dict[str, set[str]]:
    """Artwort (klein) → Klassen mit diesem Label, dazu WORD_CLASSES."""
    idx: dict[str, set[str]] = defaultdict(set)
    for w, cs in WORD_CLASSES.items():
        idx[w] |= cs
    for c, info in classes.items():
        if info.word:
            idx[info.word.casefold()].add(c)
    return idx


def _most_specific(cands: list[str], classes: dict[str, MClass], name: str) -> tuple[str, str, str]:
    """(Wort, Klasse, Hinweis): die genaueste Klasse; Oberklassen anderer Kandidaten fallen weg,
    bei mehreren verschiedenen Arten entscheidet der Name, sonst Hinweis."""
    pool = [c for c in cands if not any(o != c and c in classes[o].sups for o in cands)]
    words: dict[str, list[str]] = defaultdict(list)
    for c in sorted(pool, key=lambda x: int(x[1:])):
        words[classes[c].word].append(c)
    if not words:
        return "", "", ""
    note = ""
    if len(words) > 1:
        n = name.casefold()
        named = [w for w in words if w.casefold() in n]
        if len(named) == 1:
            words = {named[0]: words[named[0]]}
        else:
            note = "mehrere Arten: " + ", ".join(sorted(words))
    word = sorted(words, key=lambda w: int(words[w][0][1:]))[0]
    return word, words[word][0], note


def monument_type(p31: list[str], classes: dict[str, MClass], name: str) -> tuple[str, str, str]:
    """(Artwort, Klasse, Hinweis) aus P31; WEAK nur, wenn es nichts Genaueres gibt."""
    usable = [c for c in dict.fromkeys(p31) if c in classes and classes[c].word]
    strong = [c for c in usable if c not in WEAK]
    return _most_specific(strong or usable, classes, name)


def narrower(word: str, p31: list[str], classes: dict[str, MClass], idx: dict[str, set[str]],
             name: str) -> tuple[str, str, str]:
    """(genaueres Artwort, Klasse, Hinweis) für ein bisheriges Artwort; ("", "", "") wenn es keins gibt
    oder das Wort unbekannt ist."""
    w = word.casefold()
    usable = [c for c in dict.fromkeys(p31) if c in classes and classes[c].word
              and classes[c].word.casefold() != w]
    if w in STATUS_WORDS:
        strong = [c for c in usable if c not in WEAK]
        return _most_specific(strong or usable, classes, name)
    base = idx.get(w)
    if not base:
        return "", "", ""
    cands = [c for c in usable if c not in WEAK and c not in base and classes[c].sups & base]
    return _most_specific(cands, classes, name)


def _mismatch(word: str, p31: list[str], classes: dict[str, MClass], idx: dict[str, set[str]],
              name: str) -> str:
    """Artwort aus P31, wenn das bisherige Wort zu keiner P31-Klasse passt (weder gleich noch Ober-
    oder Unterklasse); sonst leer."""
    base = idx.get(word.casefold(), set())
    strong = [c for c in dict.fromkeys(p31) if c in classes and classes[c].word and c not in WEAK]
    if not base or not strong:
        return ""
    base_sups = set().union(*(classes[b].sups for b in base if b in classes))
    if any(c in base or classes[c].sups & base or c in base_sups for c in strong):
        return ""
    return monument_type(p31, classes, name)[0]


def known_word(word: str, idx: dict[str, set[str]]) -> bool:
    w = word.casefold()
    return w in STATUS_WORDS or w in idx


# --- Beschreibungen ---------------------------------------------------------------------
# Name nennt eine frühere Nutzung („Kindergarten, ehem. Volksschule“): P31 meint oft die alte
_FORMER = re.compile(r"\b(?:ehem|ehemals|ehemalige[mnrs]?|früher|frühere[mnrs]?|einst)\b", re.IGNORECASE)
_HEAD = re.compile(r"^(?P<word>[^,;:()]+?)(?P<tail> (?:in|im) .+?)?\.?$")


def description_proposals(items: dict[str, dict], places: dict[str, dict], classes: dict[str, MClass],
                          country: str) -> list[D.DescProposal]:
    """items: QID → {labels, descriptions, claims} (ITEM_PROPS); places: Ortskette (D.PLACE_PROPS)."""
    land = D.COUNTRIES[country]
    idx = word_index(classes)
    only = re.compile(rf"^ (?:{land.only})$")
    states = land.states or REGIONS.get(country, {})
    state_re = re.compile(rf"^ (?:in der|in den|in|im) (?P<state>{'|'.join(map(re.escape, states))})"
                          rf"(?:, {land.name}| \({land.name}\))?$") if states else None
    out: list[D.DescProposal] = []
    for q in sorted(items, key=lambda x: int(x[1:])):
        t = items[q]
        p31 = t["claims"].get("P31", [])
        if any(classes.get(c, MClass()).glam for c in p31):
            continue  # Museum, Bibliothek, Archiv: siehe `descriptions`
        name = D.item_name(t["labels"])
        label = t["labels"].get("de") or t["labels"].get("mul") or ""
        now = " ".join(t["descriptions"].get("de", "").split())
        word, kind, state = "", "", ""
        if not now:
            kind = "neu"
        else:
            m = _HEAD.match(now)
            if not m or not known_word(m.group("word"), idx):
                continue  # eigene Beschreibung: bleibt
            word, tail = m.group("word"), m.group("tail") or ""
            if not tail or only.match(tail):
                kind = "schaerfen"
            elif state_re and (sm := state_re.match(tail)):
                kind, state = "bundesland", sm.group("state")
            else:  # Ort steht schon da: nur das Artwort genauer
                new, tq, note = narrower(word, p31, classes, idx, name)
                # Staatsname in Landessprache („Haus in Eupen, Belgique“) wird mit ersetzt
                tail = re.sub(r", (?:Belgique|België|Nederland|Italia|Polska|Česko|Česká republika)$", f", {land.name}", tail)
                if new:
                    p = D.DescProposal(q, name, now, new + tail, "genauer", "genauer", tq, "P31")
                    if note:
                        p.notes.append(note)
                    if _FORMER.search(name):
                        p.notes.append("Name nennt frühere Nutzung, Art aus P31 prüfen")
                    _finish(p, label)
                    out.append(p)
                continue
        p = D.DescProposal(q, name, now, kind=kind)
        out.append(p)
        if kind == "neu":
            new, p.type_qid, note = monument_type(p31, classes, name)
        else:
            new, p.type_qid, note = narrower(word, p31, classes, idx, name)
            if new:
                p.type_from = "P31"
            elif word.casefold() not in STATUS_WORDS:
                new = word  # bisherige Art („Schloss“) bleibt
                if clash := _mismatch(word, p31, classes, idx, name):
                    p.notes.append(f"bisherige Art „{word}“ passt nicht zu P31 ({clash})")
        if note:
            p.notes.append(note)
        if new and (kind == "neu" or p.type_from) and _FORMER.search(name):
            p.notes.append("Name nennt frühere Nutzung, Art aus P31 prüfen")
        if not new:
            p.status = "kein_typ"
            continue
        found, p.place_prop = D.item_municipalities(t, places)
        names = {m: D.place_name(m, places) for m in found}
        found = {m for m in found if names[m]
                 and (not (p17 := places[m]["claims"].get("P17")) or country in p17)}
        if not found:
            p.status = "kein_ort"
            continue
        if len(found) > 1:
            named = {m for m in found if names[m].casefold() in name.casefold()}
            if len(named) == 1:
                found = named
            else:
                p.notes.append("mehrere Gemeinden: " + ", ".join(sorted(names[m] for m in found)))
        p.place_qid = sorted(found, key=lambda x: int(x[1:]))[0]
        p.place = re.sub(land.suffix, "", names[p.place_qid]) if land.suffix else names[p.place_qid]
        if state:
            key = places[p.place_qid]["claims"].get(land.key, [""])[0]
            if not key.startswith(states[state]):
                p.notes.append(f"Bundesland passt nicht: bisher {state}, Gemeindeschlüssel {key}")
        if t["claims"].get("P576"):
            p.notes.append("aufgelöst/abgegangen (P576)")
        p.new = f"{new} {D.locative(p.place, land)}, {land.name}"
        _finish(p, label)

    _number_collisions(items, out, ID_PROP.get(country, ""))
    D._check_unique(items, out)
    return [p for p in out if not (p.new and p.new == p.now)]  # keine Änderung: kein Befehl


def _finish(p: D.DescProposal, label: str) -> None:
    if len(p.new) > D.TERM_MAX or not export.qs_safe(p.new) or p.new.casefold() == label.casefold():
        p.notes.append("Wert ungeeignet")
    p.status = "pruefen" if p.notes else p.kind


def _number_collisions(items: dict[str, dict], proposals: list[D.DescProposal], id_prop: str) -> None:
    """Label + neue Beschreibung mehrfach (im Pool): Denkmalnummer anhängen, wenn vorhanden."""
    if not id_prop:
        return
    new = {p.qid: p for p in proposals if p.new and p.kind != "genauer"}
    pairs: dict[tuple[str, str], list[str]] = defaultdict(list)
    for q, t in items.items():
        label = D.item_name(t["labels"])
        desc = new[q].new if q in new else t["descriptions"].get("de", "")
        if label and desc:
            pairs[(label.casefold(), desc.casefold())].append(q)
    for qids in pairs.values():
        if len(qids) < 2:
            continue
        for q in qids:
            ids = items[q]["claims"].get(id_prop, [])
            if q in new and len(ids) == 1:
                new[q].new += f" ({ids[0]})"


def summary_lines(country: str, date: str, items: int, proposals: list[D.DescProposal],
                  counts: dict[str, int]) -> list[str]:
    st = Counter(p.status for p in proposals)
    out = [f"# Denkmale {country}: deutsche Beschreibungen – {date}", "",
           f"{items} Kulturdenkmale im Pool.", "", "| Status | Items |", "|---|---:|"]
    out += [f"| {k} | {v} |" for k, v in st.most_common()]
    out += ["", "Dateien (Befehlsgruppen): " + ", ".join(f"{k} {v}" for k, v in counts.items() if v), ""]
    for status in ("neu", "schaerfen", "bundesland", "genauer", "pruefen"):
        sample = [p for p in proposals if p.status == status][:15]
        if sample:
            out += [f"## {status}", ""]
            out += [f"- {p.qid} „{p.label}“: „{p.now}“ → „{p.new}“" + (f" – {'; '.join(p.notes)}" if p.notes else "")
                    for p in sample]
            out.append("")
    return out


# --- mul-Labels -------------------------------------------------------------------------
_DESCRIPTIVE = re.compile(r"[,;:/()\[\]\d\"“”„]|\b(?:ehem|ehemals|ehemalige[mnrs]?|sog|sogenannte[mnrs]?|vulgo|"
                          r"bzw|heute|jetzt|und|mit|samt|oder|sowie|bei|beim|nächst|neben|hinter|vor"
                          r"|ex|già|detto|detta|resti|ruderi|avanzi|presso|e|ed|con|oggi"
                          r"|dawn[aey]|dawnego|dawnej|obecnie|oraz|i|z|ze|przy|zespół|pozostałości|ruiny"
                          r"|bývalý|bývalá|bývalé|bývalého|zvaný|zvaná|zvané|zbytky|torzo|a|s|se|čp|čo"
                          r"|voormalige?|voorheen|thans|genaamd|resten|restant|en|met|nabij|tegenover"
                          r"|ancien|ancienne|anciens|dit|dite|dits|et|avec|ruines|vestiges|près|actuellement"
                          r"|tidligere|og|kaldet|rester|ved|nord|syd|øst|vest"
                          r"|antiguo|antigua|antic|antiga|y|con|amb|restos|ruinas|restes|runes|llamado|llamada|anomenat|anomenada"
                          r"|actual|actualmente)\b|\.",
                          re.IGNORECASE)


_LOCATIONAL = re.compile(r" (?:im|am|an|auf|ob|unter|über|zum|zur|in|der|des|den|von|vom|bei"
                         r"|w|we|na|pod|nad|koło|obok|od|u|v|ve|za|při|mezi|te|aan|op|bij|achter|onder|à|au|aux|på|ved|en|junto|prop|cerca) ", re.IGNORECASE)
# übliche Abkürzungen in polnischen Kirchennamen („kościół pw. św. Anny“): kein Beschreibungsmerkmal
_NAME_ABBR = re.compile(r"(?<!\S)(?:pw|św|śś|bł|ss|sv|St|H)\.(?=\s)")


def _strip_paren(title: str) -> str:
    return re.sub(r"\s*\([^()]*\)$", "", title)


@dataclass
class MonumentLabel:
    qid: str
    value: str = ""
    status: str = ""  # frei | pruefen | beschreibend | einzelwort | ungeeignet
    reason: str = ""
    group: str = ""  # Muster der Prüffälle (pattern_group)


# Ortsangabe im Lokativ als Titelzusatz (polnisch, tschechisch)
_PL_PLACE = re.compile(r" (?:w|we|v|ve|na|pod|nad|koło|u) [A-ZĄĆČĎĘĚŁŃŇÓŘŚŠŤŮÚŹŻŽ]")
SLAVIC_PLACE_LANGS = {"pl", "cs", "sk"}
# niederländische Straßennamen („Gemaal Haarlemmerweg“, „Winkelblok Steenhoffstraat“): Adresse, kein Name
_NL_STREET = re.compile(r"\w(?:straat|gracht|weg|plein|laan|kade|dijk|steeg|singel|markt|dreef|wal)\b", re.IGNORECASE)
_NL_LOCATIONAL = re.compile(r" (?:aan|te|bij|op|achter|onder|nabij|tegenover) ")


def name_status(value: str, title: str, places: set[str], lang: str = "") -> tuple[str, str]:
    """(Status, Grund) für das Landessprachen-Label eines Denkmals."""
    words = value.split()
    quotes = re.search(r"[\"“”„]", value)
    # Artikeltitel: ein einzelnes Wort nur bei gleichem Titel ohne Klammerzusatz („Erlöserkirche
    # (Wiener Neustadt)“ macht „Erlöserkirche“ nicht zum Namen)
    if title and re.match(r"(?:Liste|Lista|Elenco|List|Seznam)\b", title):
        title = ""  # Listenartikel, kein Name des Objekts
    # Titel gilt nur, wenn das Label selbst nichts Beschreibendes hat („Dům čp. 291“ bleibt Beschreibung,
    # Abkürzungen wie „St.“/„hl.“/„sv.“ zählen nicht); ein Titel mit Klammerzusatz nur bei einem Eigennamen
    # („Burg Hardegg (Niederösterreich)“, nicht „Boží muka (…)“)
    plain = re.sub(r"(?<!\S)(?:St|Sv|sv|hl|Hl|pw|św|śś|bł|ss)\.", "", value)
    if title and _DESCRIPTIVE.search(plain):
        title = ""
    if title and title != value and pattern_group(value, lang) != "eigenname":
        title = ""
    if lang == "nl" and len(words) > 1 and _NL_STREET.search(value) and not _DESCRIPTIVE.search(plain):
        return "pruefen", "Straßenname im Label"
    if title and lang == "nl" and _NL_LOCATIONAL.search(value):
        title = ""  # „Voorwerk aan de Asschatterkade“
    if title and not quotes and "(" not in value and (title == value or len(words) > 1 and _strip_paren(title) == value):
        if _PL_PLACE.search(value) and not re.search(r" (?:in|im|am|an|na|u) [A-ZÄÖÜ][a-zäöüß]", value):  # „Kościół św. Kazimierza w Swobnicy“: Ort im Lokativ als Titelzusatz
            return "pruefen", "Wikipedia-Titel mit Ortsangabe (w/we …)"
        return "frei", "gleich dem Wikipedia-Artikel"
    for place in sorted(places, key=len, reverse=True):
        head = value[:-len(place)].rstrip()
        if (value.endswith(" " + place)
                and re.fullmatch(r"[A-ZÄÖÜ][\wäöüß-]+(?: (?:di|de|del|della|dei|degli|delle|da))?", head)
                and place[:1].isupper() and not _ADJ_FIRST.match(head)):
            return "frei", f"Art + Ort ({place})"
    if _DESCRIPTIVE.search(_NAME_ABBR.sub("", value)) or _LOCATIONAL.search(value):
        return "beschreibend", "Merkmal einer Beschreibung"
    if len(words) == 1:
        return "einzelwort", "nur ein Wort"
    if _ADJ_FIRST.match(words[0]):
        return "beschreibend", "Adjektiv + Art"
    return "pruefen", "mehrere Wörter, kein Wikipedia-Artikel"


# Muster der Lmul-Prüffälle, damit sie gruppenweise freigegeben werden können (Reihenfolge = Vorrang)
# vom Nutzer als Ganzes freigegebene Gruppen (23.12.2026: eigenname) → Datei …_<gruppe>_frei ohne Kommentarzeichen
FREE_GROUPS = ("eigenname",)
GROUPS = ("titel_mit_ort", "flurname", "archaeologie", "denkmal", "patrozinium", "sakral", "eigenname", "ohne_eigenname",
          "sonstige")
# dänische Fortidsminder tragen oft den Flurnamen des Fundorts („Oustrup Skov“, „Vallø Grd.“, „Mølle Mark“)
_DA_FIELD = re.compile(r"(?:skov|mark|marken|mose|hede|plantage|grd\.?|eng|enge|vang|overdrev|bakker?|strand|krat|lund"
                       r"|ager|agre|toft|hegn|fredskov|by|vej|have|kær|dal)$", re.IGNORECASE)
_ARCH = {"abitato", "area", "tomba", "tombe", "domus", "nuraghe", "necropoli", "insediamento", "villaggio",
         "resti", "scavi", "mansio", "fundzone", "fundstelle", "hügelgräberfeld", "hügelgräber", "hügelgrab",
         "hügelgräbergruppe", "gräberfeld", "höhensiedlung", "kreisgrabenanlage", "befestigte", "siedlung",
         "wallanlage", "burgstall", "abri", "grabhügel", "menhir", "dolmen",
         "grodzisko", "cmentarzysko", "osada", "kurhan", "kurhany", "stanowisko", "gród",
         "hradiště", "mohyla", "mohylník", "pohřebiště", "sídliště", "archeologické", "tvrziště", "hrádek",
         "terp", "wierde", "hunebed", "grafheuvel", "motte", "kasteelterrein", "vluchtheuvel",
         "site", "tumulus", "oppidum", "nécropole", "mégalithe",
         "høj", "rundhøj", "langhøj", "gravhøj", "dysse", "langdysse", "runddysse", "jættestue", "røse",
         "voldsted", "bautasten", "skibssætning", "stendysse", "gravplads", "borgbanke", "voldsted", "gravhøje",
         "høje", "stensætning", "helleristning", "skålsten", "voldanlæg", "gravfelt", "dige",
         "yacimiento", "jaciment", "cueva", "cova", "abrigo", "abric", "castro", "necrópolis", "necròpolis", "poblado",
         "poblat", "túmulo", "talayot", "talaiot", "taula", "naveta", "cista", "dolmen", "menhir", "zona"}
_MEMORIAL = {"monumento", "cippo", "lapide", "lapidi", "stele", "statua", "busto", "obelisco", "sacrario",
             "ossario", "mausoleo", "figur", "statue", "persönlichkeitsdenkmal", "kriegerdenkmal", "denkmal",
             "gedenkstein", "gedenktafel", "grabdenkmal", "johannes", "kaiser", "erzherzog", "brunnenfigur",
             "pomnik", "figura", "tablica", "mauzoleum", "grób", "nagrobek",
             "socha", "sousoší", "pomník", "památník", "náhrobek", "hrob", "sloup", "busta", "pamětní", "smírčí",
             "monument", "oorlogsmonument", "standbeeld", "beeld", "gedenkteken", "gedenknaald", "grafmonument",
             "gedenksteen", "gedenkbank", "grafkelder", "praalgraf", "mausoleum", "grafteken",
             "statue", "buste", "stèle", "mémorial", "tombeau", "pierre", "gedenkplaat", "standbeeld",
             "mindesten", "mindesmærke", "runesten", "mindestøtte", "gravsten", "sten",
             "estatua", "estàtua", "escultura", "lápida", "placa", "monumento", "monument"}
_SACRAL = {"chiesa", "chiesetta", "oratorio", "cappella", "santuario", "pieve", "convento", "monastero", "abbazia",
           "basilica", "duomo", "cattedrale", "battistero", "campanile", "canonica", "eremo", "collegiata",
           "propositura", "edicola", "kapelle", "ortskapelle", "wegkapelle", "hofkapelle", "dorfkapelle",
           "kirche", "pfarrkirche", "filialkirche", "wallfahrtskirche", "bildstock", "figurenbildstock",
           "bildsäule", "kreuz", "wegkreuz", "marterl", "kalvarienberg", "kreuzweg", "kloster", "maria", "mariensäule",
           "kościół", "kaplica", "kapliczka", "cerkiew", "klasztor", "synagoga", "dzwonnica", "plebania", "zbór",
           "meczet", "bazylika", "katedra", "krzyż", "kolegiata", "opactwo", "sanktuarium",
           "kostel", "kaple", "kaplička", "boží", "klášter", "fara", "zvonice", "křížek", "kříž", "kalvárie",
           "děkanství", "proboštství", "modlitebna", "hřbitov",
           "kerk", "kapel", "klooster", "abdij", "kerktoren", "toren", "pastorie", "kosterij", "synagoge",
           "begraafplaats", "kerkhof", "basiliek", "kathedraal", "kruis", "calvarie", "kruiswegstatie", "begijnhof",
           "église", "chapelle", "abbaye", "prieuré", "couvent", "cathédrale", "basilique", "collégiale",
           "presbytère", "cure", "béguinage", "temple", "oratoire", "calvaire", "potale", "cimetière", "croix",
           "clocher", "sint", "onze-lieve-vrouwekerk", "kapelletje",
           "kirke", "kirkeruin", "klosterruin", "præstegård", "kirkegård", "kloster", "helligkilde", "kilde",
           "iglesia", "ermita", "capilla", "catedral", "convento", "monasterio", "santuario", "parroquia", "basílica",
           "colegiata", "església", "capella", "convent", "monestir", "santuari", "rectoria", "cementerio", "cementiri",
           "cruz", "creu", "crucero", "cruceiro", "calvario", "humilladero", "igrexa", "capela", "eliza", "baseliza"}
_SAINT = re.compile(r"\b(?:San|Santa|Sant['’]|Santo|Santi|SS|Madonna|Beata|Beato|Maria|Vergine|Immacolata|"
                    r"Annunziata|Assunta|Natività|Sacro|Spirito|Crocifisso|Croce|Trinità|Gesù|Cristo|Rosario|"
                    r"Carmine|Angeli|Ognissanti|Sankt|St|Heilig\w*|Mari(?:a|en)\w*|Pietà|Heiland|Dreifaltigkeit\w*|"
                    r"Nepomuk|Florian|Leonhard|Rochus|Sebastian|Sant|Christ\w*|Jesu\w*|Herz-Jesu\w*|Josef|Joseph|"
                    r"Anna|Antonius|Anton|Michael|Martin|Nikolaus|Georg|Johann\w*|Wendelin|Verklärung|Gnadenstuhl|"
                    r"Schmerzensmann|Kreuzigung\w*|NMP|Matki|Bożej|Najświętsz\w*|Chrystus\w*|Jezus\w*|Trójcy|"
                    r"Panny|Marie|Nejsvětější\w*|Trojice|Krista|Ježíš\w*|svat\w+|Sint|Onze|Lieve|Vrouwe\w*|Heilige|Petrus|"
                    r"Johannes|Nicolaas|Martinus|Lambertus|Pancratius|Bavo|Servaas|Willibrordus|Saint|Sainte|Notre|Dame|"
                    r"Sacré|Sint-\w+|Onze-Lieve-\w+|Señora|Virgen|Santísimo|Santíssim|Mare|Déu|Nostra|Senyora|Salvador)\b"
                    r"|(?<!\S)(?:pw|św|śś|bł|sv|St|H)\.|^(?:San|Sant|Santa)\w*")
# großgeschriebene Adjektive, die keinen Eigennamen machen („Cascina Nuova“, „villa Comunale“)
_NOT_NAME = re.compile(r"^(?:nuov[ao]|vecchi[ao]|grande|piccol[ao]|alt[ao]|bass[ao]|superiore|inferiore|maggiore|"
                       r"minore|nobile|antic[ao]|rossa|bianca|verde|università|nuove|vecchie|"
                       r"nuev[ao]|viej[ao]|real|mayor|menor|nou|nova|vell|vella|gran|alt|baix[ao]|grande|"
                       r"(?:nord|sud)(?:-(?:est|ovest))?|est|ovest|orientale|occidentale|centrale|prima|seconda|terza|\w+(?:ale|ile))$")
_NAMED_TYPES = {"villa", "villino", "palazzo", "palazzina", "palazzetto", "cascina", "casa", "casale", "casino",
                "torre", "torrione", "corte", "masseria", "castello", "mulino", "borgo", "ca'", "cà", "rocca",
                "forte", "teatro", "cinema", "albergo", "hotel", "caffè", "osteria", "locanda", "tenuta", "podere",
                "fattoria", "baglio", "trullo", "ansitz", "gasthof", "gasthaus", "schloss", "burg", "haus",
                "bauernhaus", "bauernhof", "hof", "einhof", "widum", "pfarrhof", "mühle", "palais", "gut",
                "meierhof", "wirtshaus", "schlössl", "edelsitz", "ruine", "burgruine", "turm", "bad", "kino",
                "pałac", "pałacyk", "dwór", "dworek", "willa", "kamienica", "zamek", "folwark", "młyn", "karczma",
                "teatr", "wieża", "browar", "dom", "spichlerz", "oberża", "zajazd",
                "zámek", "zámeček", "hrad", "tvrz", "vila", "dům", "statek", "mlýn", "hospoda", "hostinec",
                "palác", "usedlost", "pivovar", "divadlo", "zřícenina", "rozhledna", "hájovna", "myslivna",
                "molen", "korenmolen", "poldermolen", "windmolen", "watermolen", "zaagmolen", "standerdmolen",
                "stellingmolen", "kasteel", "slot", "huis", "hoeve", "boerderij", "buitenplaats", "havezate",
                "landhuis", "herberg", "fort", "gemaal", "stoomgemaal", "theater", "borg", "state", "burcht",
                "pakhuis", "brouwerij", "villa", "landgoed", "sluis", "brug", "vuurtoren", "station", "huize",
                "watertoren", "schuur", "buitenhuis", "kasteelboerderij", "herenhuis", "landhuisje", "hof",
                "château", "maison", "ferme", "moulin", "hôtel", "manoir", "castel", "donjon", "refuge",
                "brasserie", "cense", "tour", "gård", "gaard", "herregård", "hovedgård", "mølle", "vindmølle",
                "vandmølle", "hus", "kro", "borg", "palæ", "fyr", "tårn", "skanse", "batteri", "slotsruin",
                "borgruin", "købmandsgård", "bondegård", "præstegaard",
                "castillo", "castell", "palacio", "palau", "molino", "molí", "masía", "masia", "mas", "finca", "cortijo",
                "hacienda", "puente", "pont", "pazo", "caserío", "alcázar", "fortaleza", "quinta", "can", "cal",
                "torreón", "casona", "palacete", "fábrica", "fàbrica", "edificio", "edifici", "teatre", "gîte", "pavillon", "kasteelhoeve", "gasthuis", "neerhof"}
_PARTICLE = {"di", "de", "del", "della", "dei", "degli", "delle", "da", "dal", "von", "zu", "van", "la", "le", "lo",
             "den", "der", "het", "'t", "ten", "ter", "op", "aan", "du", "des", "el", "los", "las", "els", "les", "dels"}


_STREET = {"piazza", "piazzetta", "vicolo", "via", "viale", "corso", "contrada", "largo", "strada", "salita",
           "lungomare", "lungarno", "rione", "straße", "gasse", "platz", "hauptplatz", "weg",
           "straat", "gracht", "plein", "laan", "kade", "dijk", "steeg", "singel", "markt",
           "rue", "place", "avenue", "boulevard", "chaussée", "quai", "impasse",
           "calle", "carrer", "plaza", "plaça", "avenida", "avinguda", "paseo", "passeig", "camino", "camí", "rambla"}


def pattern_group(value: str, lang: str) -> str:
    """Gruppe eines Lmul-Prüffalls (GROUPS)."""
    if _PL_PLACE.search(value) and lang in SLAVIC_PLACE_LANGS:
        return "titel_mit_ort"
    words = value.split()
    first = words[0].casefold()
    rest = words[1:]
    if lang == "da" and rest and _DA_FIELD.search(words[-1]):
        return "flurname"
    if first in _ARCH or (lang in ("it", "es", "ca") and re.search(r"\broman[ao]\b|\bromà\b", value.casefold())):
        return "archaeologie"
    if first in _MEMORIAL:
        return "denkmal"
    if first in _SACRAL:
        return "patrozinium" if _SAINT.search(" ".join(rest)) else "sakral"
    if lang == "nl" and _NL_STREET.search(value):
        return "sonstige"  # Adresse: „Gemaal Haarlemmerweg“
    if re.search(r" [IVX]+$", value):
        return "sonstige"  # Zählung („Dom II“, „Budynek gospodarczy IV“)
    if first in _NAMED_TYPES and rest and rest[0].casefold() in _STREET:
        return "sonstige"  # Adresse: „Casa Piazza Garibaldi“
    if first in _NAMED_TYPES and len(rest) == 1 and rest[0].casefold() in _NAMED_TYPES:
        return "ohne_eigenname"  # zwei Arten: „Casa Villa“, „Palazzo Castello“
    # niederländisch beginnt der Name oft mit Artikel/Präposition: „Molen De Hoop“, „Huis ten Bosch“
    # „watertoren Nijmegen“, „château de Lesve“: Wikipedia-Schreibung für Art + Ort (nl, fr)
    if lang in ("nl", "fr", "es", "ca", "gl") and words[0][:1].islower() and first in _NAMED_TYPES:
        return "sonstige"
    # französisch: „Château de Beloeil“, „Ferme de la Tour“, „Maison d'Arenberg“
    if first in _NAMED_TYPES and rest and (lang in ("nl", "fr", "es", "ca", "gl") or rest[0].casefold() not in _PARTICLE) \
            and all(w[:1].isupper() or w.casefold() in _PARTICLE or re.match(r"[dl]['’][A-ZÀ-Ý]", w)
                    for w in rest) \
            and not (lang in ("it", "es", "ca", "gl") and any(_NOT_NAME.match(w.casefold()) for w in rest)):
        return "eigenname"
    if lang != "de" and not any(w[:1].isupper() and not _NOT_NAME.match(w.casefold()) for w in rest):
        return "ohne_eigenname"  # „palazzo comunale“, „Torre civica“: Art + Adjektiv
    return "sonstige"


def label_proposals(items: dict[str, dict], places: dict[str, dict], titles: dict[str, dict[str, str]],
                    langs: set[str], classes: dict[str, MClass] | None = None) -> list[MonumentLabel]:
    """Items ohne mul- und en-Label; titles: QID → {Sprache: Artikeltitel} in den Wikipedias der
    Landessprachen (verglichen wird mit dem Artikel in der Sprache des Labels)."""
    out = []
    for q in sorted(items, key=lambda x: int(x[1:])):
        t = items[q]
        labels = t["labels"]
        if "mul" in labels or "en" in labels or not labels or L.skip_lmul(labels):
            continue
        if classes and any(classes.get(c, MClass()).glam for c in t["claims"].get("P31", [])):
            continue  # Einrichtungen: labels --source wikidata
        value, notes = L._native(labels, langs)
        if not value:
            out.append(MonumentLabel(q, "", "ungeeignet", "; ".join(notes)))
            continue
        lang = next((L._base(k) for k, v in labels.items() if L._clean(v) == value and L._base(k) in langs), "")
        status, reason = name_status(value, titles.get(q, {}).get(lang, ""), D.chain_names(t, places), lang)
        out.append(MonumentLabel(q, value, status, reason,
                                 pattern_group(value, lang) if status == "pruefen" else ""))
    return out


def label_commands(proposals: list[MonumentLabel], status: str, group: str = "") -> list[list[str]]:
    groups = []
    for p in proposals:
        if p.status != status or group and p.group != group:
            continue
        line = f'{p.qid}\tLmul\t"{p.value}"'
        held = status == "pruefen" and p.group not in FREE_GROUPS
        groups.append([f"## „{p.value}“ – {p.reason}", "#" + line] if held else [line])
    return groups
