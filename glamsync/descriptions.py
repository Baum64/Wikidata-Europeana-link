"""Deutsche Beschreibungen „<Art> in <Ort>, <Land>“ für Museen, Bibliotheken und Archive in
Deutschland, Österreich, der Schweiz, Frankreich, Italien, Belgien und den Niederlanden (ohne
Netzzugriff, damit testbar).

Drei Fälle, die in getrennten Dateien landen:

  neu        Item ohne deutsche Beschreibung: Art aus P31 (TYPE_WORDS), Ort = Gemeinde.
  schaerfen  vorhandene Beschreibung ist nur die Art, höchstens mit dem Staat („Museum“,
             „öffentliche Bibliothek in Österreich“): Die vorhandene Art bleibt, der Ort kommt
             dazu; ein großes Adjektiv am Anfang wird klein.
  bundesland vorhandene Beschreibung ist die Art mit einem Flächenland („Archiv in Bayern“,
             „Bibliothek in der Steiermark“): Der Ort ersetzt das Land. Das Land muss zum
             Gemeindeschlüssel der gefundenen Gemeinde passen. Stadtstaaten („Bibliothek in
             Hamburg“, Wien) und Salzburg gelten schon als Ort; in den übrigen Ländern gibt es den Fall
             nicht.

  genauer    vorhandene Beschreibung nennt mit Ort nur die Gattung oder eine Oberart („Museum in Graz,
             Österreich“) und P31 oder der Name nennen den Spezialfall: Nur das Artwort wird ersetzt.

Alle anderen vorhandenen Beschreibungen bleiben unangetastet. Auch beim Schärfen und beim Land
ersetzt der Spezialfall den Oberbegriff („Archiv in Bayern“ → „Stadtarchiv in …“), siehe typenames.

Ort ist die Gemeinde (Item mit aktuellem Gemeindeschlüssel, siehe MUNICIPALITY_KEYS), erreicht über die P131-Kette
des Items, ersatzweise über P159 oder P276. Stadt- und Ortsteile werden so auf die Gemeinde
angehoben; aufgelöste Gemeinden folgen P1366. Ohne Gemeinde gibt es keinen Vorschlag.

Gegenprobe ist das ISIL-Verzeichnis des Landes, in Frankreich das Museumsregister Muséofile (P539),
für Italien, Belgien und die Niederlande keine:
Liegt der Standort einer ISIL bzw. Muséofile-Nummer, die nur dieses Item trägt, in einer anderen Gemeinde als der gefundenen (und ist diese nicht darin aufgegangen), ist eine der beiden Angaben falsch.

Zweifelsfälle (status `pruefen`) kommen auskommentiert in eine Prüfdatei: mehrere Gemeinden,
Name nennt einen anderen Ort („Marktbücherei X“, „Standort X“), das Register nennt einen
anderen Ort,
Arten verschiedener Gattungen, Bundesland passt nicht, Item zugleich Bauwerk (nur bei neu), aufgelöste Einrichtung mit
vorhandener Beschreibung, Label + Beschreibung nicht eindeutig.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from . import export
from . import locations as L
from . import typenames as N
from .sources.registry import RegistryRecord

TERM_MAX = 250  # Wikidata-Grenze für Beschreibungen
ITEM_PROPS = ("P31", "P131", "P159", "P276", "P576", "P3999")
# Gemeindeschlüssel → Klassen, von denen eine verlangt ist (leer: der Schlüssel genügt). P964 tragen
# auch Wiener Bezirke und Ortschaften, P771 auch aufgehobene Gemeinden und Ortsteile.
MUNICIPALITY_KEYS = {"P439": frozenset(),  # Deutschland
                     "P964": frozenset({"Q667509"}),  # Österreich: Gemeinde
                     "P771": frozenset({"Q70208"}),  # Schweiz: politische Gemeinde
                     # Frankreich: Gemeinde, auch Paris, Französisch-Polynesien, Neukaledonien (P374 tragen
                     # auch die Arrondissements von Paris, Lyon und Marseille)
                     "P374": frozenset({"Q484170", "Q22923920", "Q84598477", "Q84669937"}),
                     "P635": frozenset({"Q747074", "Q954172"}),  # Italien: comune, comune sparso
                     "P1567": frozenset({"Q493522", "Q15273785"}),  # Belgien: Gemeinde (nicht Teilgemeinde)
                     "P382": frozenset({"Q2039348"}),  # Niederlande: Gemeinde
                     # Spanien: Gemeinde (INE-Schlüssel tragen auch Ortsteile), je Region eigene Klassen,
                     # dazu die autonome Stadt Ceuta
                     "P772": frozenset({"Q2074737", "Q33146843", "Q123754112", "Q61763947", "Q2276925",
                                        "Q123680441", "Q123095923", "Q5055981", "Q3284867", "Q16532593"}),
                     # Polen: Ort ist die Stadt oder das Dorf (SIMC P4046, TERYT P1653), nicht die Gmina
                     "P4046": frozenset({"Q515", "Q925381", "Q2616791", "Q1549591", "Q3957", "Q7930989",
                                         "Q3558970", "Q532"}),
                     "P1653": frozenset({"Q515", "Q925381", "Q2616791"}),
                     "P1168": frozenset({"Q2177636"})}  # Dänemark: Kommune
# Länder ohne einheitlichen Gemeindeschlüssel: Gemeinde ist ein Ort mit einer dieser Klassen und P17 = Staat
# (oder ohne P17). Ausgezählt am 07.12.2026 an den P131-Zielen der Museen, Bibliotheken und Archive.
CAPITAL = "Q108178728"  # nationale Hauptstadt (Budapest, Riga, Vilnius … tragen keine Gemeindeklasse)
MUNICIPALITY_CLASSES: dict[str, frozenset] = {
    "Q45": frozenset({"Q13217644", "Q15647906"}),  # Portugal: Município, Stadt
    "Q27": frozenset({"Q515", "Q15284", "Q3957", "Q13455645", "Q1357964", "Q486972", "Q532", "Q179872",
                      "Q85637361"}),  # Irland: Stadt/Ort, sonst Grafschaft
    "Q32": frozenset({"Q2919801"}),
    "Q34": frozenset({"Q127448"}),
    "Q33": frozenset({"Q856076"}),
    "Q191": frozenset({"Q21583365", "Q28122896", "Q11881845"}),
    "Q211": frozenset({"Q109329953", "Q15584664", "Q2577184", "Q3345345", "Q22580836"}),
    "Q37": frozenset({"Q17166803", "Q17301072", "Q515", "Q532"}),
    "Q213": frozenset({"Q5153359", "Q15978299", "Q7841907", "Q7819319", "Q257978"}),
    "Q214": frozenset({"Q6784672"}),
    "Q28": frozenset({"Q13218690", "Q681277", "Q2590631"}),
    "Q215": frozenset({"Q328584", "Q6960199", "Q515", "Q486972"}),
    "Q224": frozenset({"Q15105893", "Q57058"}),
    "Q218": frozenset({"Q640364", "Q16858213", "Q659103", "Q15284", "Q532", "Q515"}),
    "Q219": frozenset({"Q15630849", "Q89487741", "Q1906268"}),
    "Q41": frozenset({"Q1349648"}),
    "Q229": frozenset({"Q29556224", "Q16739079", "Q29414133"}),
    "Q233": frozenset({"Q719592", "Q515", "Q532"}),
    "Q212": frozenset({"Q12131624", "Q7930989", "Q5123999", "Q21672098", "Q4100864", "Q515"}),
}
PLACE_PROPS = ("P131", *MUNICIPALITY_KEYS, "P17", "P31", "P576", "P1366")
PLACE_DEPTH = 6

# Wurzelklassen → Gattung
ROOTS = {"Q33506": "museum", "Q1007870": "museum", "Q7075": "library", "Q166118": "archive"}
STRUCTURE = "Q811979"  # Bauwerk (einschließlich Gebäude)
GENERIC = {"Q33506": "Museum", "Q7075": "Bibliothek", "Q166118": "Archiv"}

# Klassen aus nationalen Verzeichnissen, die nur Träger, Funktion oder Bauform angeben: wie die
# Gattung selbst, jede genauere Art geht vor
VAGUE = {
    "Q124750618": "Bibliothek", "Q124750593": "Bibliothek", "Q124750614": "Bibliothek",  # Italien: Träger
    "Q105763925": "Bibliothek", "Q2208411": "Bibliothek",  # Bewahr-, Erbgutbibliothek
    "Q244904": "Archiv", "Q3621648": "Archiv", "Q3621673": "Archiv",  # Zwischen-, laufendes, historisches
    "Q44796387": "Archiv",  # Abteilung eines italienischen Staatsarchivs
    "Q124830213": "Museum", "Q124830411": "Museum", "Q3867560": "Museum",  # Italien: Träger
    "Q2087181": "Museum", "Q112132522": "Museum", "Q112132542": "Museum",  # Museum im historischen Haus
    "Q118987801": "Spezialmuseum",
}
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
    "Q26958661": "Marinemuseum", "Q65611482": "paläontologisches Museum", "Q1352795": "Kinemathek",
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
    "Q636819": "archäologisches Freilichtmuseum",
    "Q16735822": "historisches Museum", "Q1007870": "Kunstgalerie", "Q614316": "Privatmuseum",
    "Q18411786": "Besucherzentrum", "Q1549731": "Besucherzentrum", "Q123124127": "ehemaliges Museum",
    "Q108860927": "Kunstmuseum", "Q445396": "Kupferstichkabinett",
    "Q97662266": "Kunstmuseum", "Q740437": "Gemäldegalerie", "Q3363945": "archäologischer Park",
    # Archive
    "Q604177": "Kommunalarchiv", "Q118281267": "Kommunalarchiv", "Q130757255": "Kreisarchiv",
    "Q1882512": "Regionalarchiv",  # NL: regionaal historisch centrum, auch als Staatsarchiv geführt
    "Q53131316": "Bezirksarchiv", "Q53130134": "staatliches Gebietsarchiv",  # Tschechien
    "Q52341833": "Staatsarchiv", "Q10501291": "Unternehmensarchiv", "Q27032167": "Wirtschaftsarchiv",
    "Q2877653": "Kirchenarchiv", "Q2496264": "Universitätsarchiv", "Q27032435": "Hochschularchiv",
    "Q355358": "Adelsarchiv", "Q4344572": "Familienarchiv", "Q27032347": "Personenarchiv",
    "Q53251146": "Parlamentsarchiv", "Q56650887": "Pressearchiv", "Q65651503": "Zeitungsausschnittarchiv",
    "Q116809817": "Medienarchiv", "Q726929": "Filmarchiv", "Q28607652": "Literaturarchiv",
    "Q53759838": "Musikarchiv", "Q27032254": "Kunstarchiv", "Q53566456": "Museumsarchiv",
    "Q27030827": "Stiftungsarchiv", "Q27030820": "Verbandsarchiv", "Q27032392": "Regionalarchiv",
    "Q2860456": "Departementarchiv", "Q2860567": "Regionalarchiv",  # Frankreich
    "Q17620767": "Staatsarchiv", "Q1902440": "Staatsarchiv", "Q100994575": "Provinzarchiv",  # IT, NL
    "Q11906839": "Diözesanarchiv", "Q2945282": "Dokumentationszentrum",
    "Q27030766": "audiovisuelles Archiv", "Q635801": "freies Archiv", "Q25504402": "Archivbibliothek", "Q27030941": "Facharchiv",
    # Bibliotheken
    "Q13866185": "Museumsbibliothek", "Q104099048": "Gerichtsbibliothek", "Q2052886": "Parlamentsbibliothek",
    "Q11499278": "Kirchenbibliothek", "Q1386438": "Staatsbibliothek", "Q20057682": "Regionalbibliothek",
    "Q1622062": "Hochschulbibliothek", "Q856234": "wissenschaftliche Bibliothek", "Q1076099": "Schulbibliothek",
    "Q114617264": "Stadtbibliothek", "Q6150991": "medizinische Bibliothek",
    "Q65768699": "Behördenbibliothek", "Q50379845": "theologische Bibliothek",
    "Q1638962": "Tschitalischte",  # Bulgarien: Kultur- und Lesehaus mit Bibliothek
    "Q671735": "Mediathek", "Q385994": "Fachbibliothek", "Q1438040": "Forschungsbibliothek",
    "Q2586205": "wissenschaftliche Bibliothek", "Q2326815": "öffentliche Bibliothek",
    "Q28564": "öffentliche Bibliothek", "Q11396180": "Zweigbibliothek", "Q130382535": "ehemalige Bibliothek",
    # nur die Gattung
    **VAGUE,
    **GENERIC,
}
# Hinweise im französischen, italienischen oder niederländischen Namen auf eine von mehreren Arten
NAME_HINTS = {word: re.compile(rx) for word, rx in (
    ("archäologisches Museum", r"arch[eé]olog"),
    ("Naturkundemuseum", r"natural|naturel|natuur|storia naturale"),
    ("ethnologisches Museum", r"[eé]tnogra|ethnogra|[eé]tnolog"),
    ("Kunstmuseum", r"\barte\b|\bd['’]art\b|beaux[- ]arts|pinacoteca"),
)}
# Genauere Wörter, wenn sie im Namen stehen („Stadtarchiv Worms“ → „Stadtarchiv“)
_ARCHIVE_NAMES = ("Stadtarchiv", "Gemeindearchiv")
BY_NAME = {
    "Q604177": _ARCHIVE_NAMES, "Q118281267": _ARCHIVE_NAMES, "Q166118": _ARCHIVE_NAMES + ("Kreisarchiv",),
    "Q52341833": ("Hauptstaatsarchiv", "Landeshauptarchiv", "Generallandesarchiv", "Landesarchiv"),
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
    kind: str = ""  # neu | schaerfen | bundesland | genauer
    status: str = ""  # kind | pruefen | kein_ort | kein_typ | online
    type_qid: str = ""
    type_from: str = ""  # Quelle eines genaueren Artworts: P31 | Name
    place_qid: str = ""
    place: str = ""
    place_prop: str = ""
    register_check: str = ""  # "" (kein Ort laut Register) | passt | abweichend
    notes: list[str] = field(default_factory=list)


# Originalsprachen, deren Namen als Ersatz bzw. für die Art gelesen werden
LOCAL_LANGS = ("fr", "it", "nl", "es", "ca", "eu", "gl", "pl", "da", "pt", "fi", "sv", "et", "lv", "lt", "cs", "sk",
               "hu", "sl", "hr", "ro", "mt", "lb", "ga")


# --- Ort ------------------------------------------------------------------------------
def _dissolved(claims: dict) -> bool:
    """P576 an einem Ort. Daten vor 1900 sind Ereignisse heutiger Gemeinden (Waldburg: 1424)."""
    return any(not v.startswith("+") or v[1:5] >= "1900" for v in claims.get("P576", []))


def _current(place: dict) -> bool:
    c = place.get("claims", {})
    p31 = set(c.get("P31", []))
    keyed = any(c.get(key) and (not classes or classes & p31) for key, classes in MUNICIPALITY_KEYS.items())
    states = c.get("P17", [])
    classed = any(classes & p31 and (not states or country in states)
                  for country, classes in MUNICIPALITY_CLASSES.items())
    return (keyed or classed) and not _dissolved(c)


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
    """Namen (in den geladenen Sprachen) aller Orte, die vom Item über P131/P159/P276 erreichbar sind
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
    return {n for q in seen for n in places[q].get("labels", {}).values() if n}


def place_name(q: str, places: dict[str, dict]) -> str:
    labels = places.get(q, {}).get("labels", {})
    de = labels.get("de") or labels.get("mul") or ""
    # Namen in Landessprachen sind nur für FR, IT, BE, NL geladen (Land.place_langs): Weicht der deutsche
    # Name nur in Schreibung oder Klammerzusatz ab, gilt der in der Landessprache
    for lang in LOCAL_LANGS:
        if (v := labels.get(lang)) and (not de or _plain(de) == _plain(v) and not _umlaut_lost(de, v)):
            return v
    return de


def _umlaut_lost(de: str, local: str) -> bool:
    """„Brüssel“ ↔ „Brussel“: deutscher Name, keine bloße Schreibvariante."""
    return any(c in de.casefold() and c not in local.casefold() for c in "äöüß")


def _plain(name: str) -> str:
    """Name ohne Klammerzusatz, Akzente, Binde- und Auslassungszeichen („Bouxwiller (Bas-Rhin)“)."""
    base = unicodedata.normalize("NFKD", re.sub(r"\s*\([^()]*\)$", "", name))
    return "".join(c for c in base.casefold() if c.isalnum())


def item_name(labels: dict[str, str]) -> str:
    """Name eines Items: de, mul, sonst in einer Originalsprache, zuletzt englisch."""
    return next((v for lang in ("de", "mul", *LOCAL_LANGS, "en") if (v := labels.get(lang))), "")


_NAMED_AFTER = re.compile(r"(?:^(?:Stadt|Gemeinde|Markt)(?:archiv|bibliothek|bücherei)|\bStandort) "
                          r"([A-ZÄÖÜ][\wäöüß-]+)")
_NAMED_AFTER_FR = re.compile(r"^(?i:archives|bibliothèque|médiathèque) (?i:municipales?|communales?) "
                             r"(?:de |d'|d’)([\w'’-]+)")


_NAMED_AFTER_IT = re.compile(r"^(?i:biblioteca (?:comunale|civica|municipale)|archivio (?:storico )?comunale|"
                             r"archivio storico (?:del comune|civico)) (?i:di |d'|d’)(?i:(?:località|frazione) )?"
                             r"((?:(?:San|Santa|Santo|Pieve|Piano|Villa|Castel|Borgo|Monte) )?[\w'’-]+)")
_NAMED_AFTER_NL = re.compile(r"^(?i:gemeentearchief|stadsarchief) ([\w'’-]+)")
_NAMED_AFTER_ES = re.compile(r"^(?i:(?:archivo|arxiu) (?:hist[oó]ric[oa]? )?municipal|biblioteca (?:p[uú]blica )?"
                             r"municipal) (?i:de |d'|d’)((?:(?:San|Santa|Santo|Sant|Villa|La|Las|Los|El) )?[\w'’-]+)")


def other_place(label: str, place: str, chain: set[str]) -> str:
    """Ort, den ein Name wie „Marktbücherei Tittling“ oder „…, Standort Wernigerode“ nennt, wenn
    weder er noch die gefundene Gemeinde zusammenpassen (dann ist P131 zu prüfen); sonst leer."""
    m = next((m for rx in (_NAMED_AFTER, _NAMED_AFTER_FR, _NAMED_AFTER_IT, _NAMED_AFTER_NL,
                               _NAMED_AFTER_ES)
              if (m := rx.search(label))), None)
    if not m or not m.group(1)[0].isupper():
        return ""
    name = _unaccented(label)  # „Archives municipales d'Epernay“ ↔ Épernay
    if any(_unaccented(w) in name for w in re.split(r"[\s\-/().]+", place) if len(w) > 2):
        return ""
    x = m.group(1)
    word = re.compile(rf"(?<!\w){re.escape(_unaccented(x))}(?!\w)")  # „Delft“ ist nicht „Midden-Delfland“
    return "" if any(word.search(_unaccented(n)) for n in (place, *chain)) else x


def _unaccented(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(c))


def isil_places(isils_of: dict[str, list[str]], holders: dict[str, set[str]], sites: dict[str, L.Site],
                ags_map: dict[str, list[tuple[str, bool]]], name_index: dict[tuple[str, str], set[str]],
                names: dict[str, str],
                city_index: dict[str, set[str]] | None = None) -> dict[str, dict[str, tuple[str, str, bool]]]:
    """QID → {Gemeinde laut ISIL-Verzeichnis: (Name, ISIL, nur über den Ortsnamen bestimmt)}. Gemeinde wie bei `locations` (AGS, sonst
    eindeutiger Ortsname im Bundesland). ISIL, die auch ein anderes Item trägt, zählen nicht."""
    out: dict[str, dict[str, tuple[str, str]]] = {}
    for q, isils in isils_of.items():
        for isil in isils:
            if len(holders.get(isil, ())) > 1 or isil not in sites:
                continue
            if city_index is None:
                muni, way = L.municipality(sites[isil], ags_map, name_index)
            else:  # AT/CH: Verzeichnis ohne Gemeindeschlüssel → nur eindeutiger Ortsname im Land
                hits = city_index.get(L.norm_place(sites[isil].city), set())
                muni, way = (next(iter(hits)), "Ortsname") if len(hits) == 1 else (None, "")
            if muni:
                out.setdefault(q, {}).setdefault(muni, (names.get(muni) or muni, sites[isil].isil, way == "Ortsname"))
    return out


def departments(postal_code: str) -> tuple[str, ...]:
    """Département (Anfang des INSEE-Codes) zur französischen Postleitzahl."""
    if postal_code.startswith("20"):
        return "2A", "2B"  # Korsika
    return (postal_code[:3] if postal_code[:2] in ("97", "98") else postal_code[:2],)


def register_cities(city: str) -> list[str]:
    """Ortsnamen aus dem Muséofile-Feld („Fourmies / Trélon“, „Cannes (Île Sainte-Marguerite)“)."""
    parts = (re.sub(r"\([^()]*\)|[()]|(?i:\bcedex\b.*)", "", x) for x in city.split("/"))
    return [" ".join(x.split()).replace("’", "'") for x in parts if x.strip()]


def museofile_places(ids_of: dict[str, list[str]], holders: dict[str, set[str]], records: dict[str, RegistryRecord],
                     communes: dict[str, set[tuple[str, str]]]) -> dict[str, dict[str, tuple[str, str, bool]]]:
    """Wie isil_places, aus Muséofile. communes: Ortsname (norm_place) → {(QID, INSEE-Code)}, auch
    aufgelöste Gemeinden. Es zählen die gleichnamigen Gemeinden im Département der Postleitzahl,
    sonst nur ein landesweit eindeutiger Name. Nummern an mehreren Items zählen nicht."""
    out: dict[str, dict[str, tuple[str, str, bool]]] = {}
    for q, keys in ids_of.items():
        for key in keys:
            if len(holders.get(key, ())) > 1 or key not in records:
                continue
            r = records[key]
            for city in register_cities(r.city):
                hits = communes.get(L.norm_place(city), set())
                near = {m for m, code in hits if code.startswith(departments(r.postal_code))}
                if not near and len({m for m, _ in hits}) == 1:
                    near = {m for m, _ in hits}
                for m in sorted(near):
                    out.setdefault(q, {}).setdefault(m, (city, key, True))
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
    words = {"museum": ("museum", "museen", "musée", "museo", "musei", "pinacoteca", "museu", "muzeum"),
             "library": ("bibliothek", "bücherei", "bibliothèque", "médiathèque", "biblioteca", "mediateca",
                         "bibliotheek", "bibliotek", "liburutegi"),
             "archive": ("archiv", "archief", "arxiu", "archiwum", "artxibo", "arkiv")}
    return {root for root, ws in words.items() if any(w in n for w in ws)}


def type_word(p31: list[str], classes: dict[str, ClassInfo], name: str,
              accept: Callable[[str, str], bool] | None = None) -> tuple[str, str, str]:
    """(Artwort, Klasse, Hinweis). Leeres Artwort, wenn keine Art bekannt ist; ein Hinweis, wenn
    Arten verschiedener Gattungen in Frage kommen und der Name nicht entscheidet. accept(Wort,
    Gattung) schränkt die Kandidaten ein."""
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
        if accept and not accept(word, root):
            continue
        cands.append((order.get(q, order["Q614316"] - 1), q, word, root))
    if not cands:
        return "", "", ""
    plain = GENERIC.keys() | VAGUE.keys()
    specific = [c for c in cands if c[1] not in plain]
    # eine allgemeine Gattung neben einer genaueren Art einer anderen Gattung bleibt ein Widerspruch
    pool = specific + [c for c in cands if c[1] in plain and c[3] not in {s[3] for s in specific}]
    note = ""
    if len({c[3] for c in pool}) > 1:
        named = _root_in_name(name)
        matching = [c for c in pool if c[3] in named]
        if len({c[3] for c in matching}) == 1:
            pool = matching
        else:
            note = "Arten verschiedener Gattungen: " + ", ".join(sorted({c[2] for c in pool}))
    n = name.casefold()
    pool.sort(key=lambda c: (c[1] in plain, not (c[2] in NAME_HINTS and NAME_HINTS[c[2]].search(n)),
                             c[2].split()[-1].casefold() not in n, c[0], c[1]))
    _, q, word, _ = pool[0]
    word = next((w for w in BY_NAME.get(q, ()) if w.casefold() in n), word)
    return word, q, note


def former_form(word: str) -> str:
    """„Museum“ → „ehemaliges Museum“; leer, wenn das Geschlecht nicht aus der Endung folgt."""
    if word.startswith("ehemalig"):
        return word
    last = word.split()[-1].casefold()
    for endings, adj in ((("museum", "archiv", "werk", "schiff", "haus", "zentrum", "center", "lapidarium",
                          "tschitalischte"), "ehemaliges"),
                         (("bibliothek", "bücherei", "galerie", "mediathek", "kinemathek", "halle", "bahn"), "ehemalige"),
                         (("garten", "hafen"), "ehemaliger")):
        if last.endswith(endings):
            return f"{adj} {word}"
    return ""


# --- Spezialfall statt Oberbegriff ----------------------------------------------------
_ENDINGS = {"museum": ("museum",), "archive": ("archiv",), "library": ("bibliothek", "bücherei", "mediathek")}


def _special(genus: str) -> Callable[[str, str], bool]:
    """Filter für type_word: nur Wörter, die den Oberbegriff der Gattung verengen."""
    return lambda word, root: (root == genus and word not in N.PLAIN and not word.startswith("ehemalig")
                               and word.casefold().endswith(_ENDINGS[genus]))


def specialize(word: str, p31: list[str], classes: dict[str, ClassInfo],
               names: list[str]) -> tuple[str, str, str]:
    """(Artwort, Quelle „P31“ | „Name“ | „“, Klasse): ersetzt einen Oberbegriff („Archiv“) oder eine
    Oberart („Kommunalarchiv“) durch den Spezialfall aus P31 oder dem Namen („Landesarchiv“)."""
    former = re.match(r"^ehemalige[sr]? ", word)
    base = word[former.end():] if former else word
    new, source, q = base, "", ""
    genus = N.GENUS.get(base) or next((g for g, ends in _ENDINGS.items() if base.casefold().endswith(ends)), "")
    if rank := N.official(names, genus):
        if rank != base:
            new, source = rank, "Name"
    else:
        if base in N.PLAIN:
            cand, cq, _ = type_word(p31, classes, names[0] if names else "", _special(N.PLAIN[base]))
            if cand:
                new, source, q = cand, "P31", cq
        named = N.refine(new, names)
        if named != new:
            new, source, q = named, "Name", ""
    if new == base:
        return word, "", ""
    if former:
        new = former_form(new)
        if not new:
            return word, "", ""
    return new, source, q


def item_names(labels: dict[str, str]) -> list[str]:
    """Namen eines Items in den Sprachen, deren Wörter typenames kennt."""
    return [v for lang in ("de", "mul", *LOCAL_LANGS) if (v := labels.get(lang))]


_FOREIGN_COUNTRY = re.compile(r"^ in (?:der |den )?(?:Deutschland|Österreich|Schweiz|Frankreich|Italien|Belgien|"
                              r"Niederlanden|Spanien|Polen|Dänemark|Europa|Ukraine|Russland|Litauen|Lettland|"
                              r"Estland|Belarus|Weißrussland|Tschechien|Slowakei|Ungarn|Rumänien|Bulgarien|"
                              r"Griechenland|Portugal|Schweden|Norwegen|Finnland|Slowenien|Kroatien|Serbien|"
                              r"Großbritannien|Türkei|Luxemburg|Liechtenstein|Irland|USA|Tschechischen Republik|Zypern|Malta|"
                              r"Moldau|Republik Moldau)\.?$")


def narrowable(desc: str, country: str = "Q183") -> tuple[str, str]:
    """(Artwort, Rest) aus „Museum in Graz, Österreich“, wenn das Artwort noch verengt werden kann;
    sonst ("", "")."""
    land = COUNTRIES[country]
    types = "|".join(sorted(N.GENUS, key=len, reverse=True)).replace("öffentliche", "[Öö]ffentliche")
    # Ort, ggf. mit Land/Kanton/Bundesland: „in Tauberbischofsheim, Baden-Württemberg, Deutschland“,
    # „in Dresden (Sachsen)“ – der Rest bleibt unverändert, nur das Artwort wird genauer
    region = "|".join(map(re.escape, (*land.states, "Berlin", "Hamburg", "Bremen", "Wien")))
    m = re.match(rf"^(?P<type>(?:ehemalige[sr]? )?(?:{types}))(?P<tail> in (?:der |den )?[A-ZÀ-ÝŒ'’‘]"
                 rf"[^,;()0-9]{{1,50}}(?:, (?:{region})| \((?:{region})\))?"
                 rf"(?:, {land.name}| \({land.name}\))?)\.?$", " ".join(desc.split()))
    if not m or _FOREIGN_COUNTRY.match(m.group("tail")):
        return "", ""  # nur ein anderer Staat als Ort: die Beschreibung stimmt wohl nicht
    word = m.group("type").replace("Öffentliche", "öffentliche")
    return word, m.group("tail").rstrip(".")


# --- vorhandene Beschreibung -----------------------------------------------------------
_ADJ = (r"(?:[Öö]ffentliche|[Ww]issenschaftliche|[Kk]ommunale|[Kk]irchliche|[Ss]tädtische|[Pp]rivate[sr]?|"
        r"[Hh]istorische[sr]?|[Aa]rchäologische[sr]?|[Ee]thnologische[sr]?|[Kk]ulturhistorische[sr]?|"
        r"[Nn]aturkundliche[sr]?|[Ee]hemalige[sr]?|{demonym}|Stadt- oder)")
_CAPITAL_ADJ = re.compile("^" + _ADJ.replace("|{demonym}|Stadt- oder", "") + " ")


@dataclass(frozen=True)
class Land:
    name: str
    only: str  # Ortsangabe, die nur den Staat nennt
    demonym: str  # Adjektiv zum Staat, wird gestrichen
    key: str  # Gemeindeschlüssel
    states: dict[str, str] = field(default_factory=dict)  # Flächenland → Anfang des Gemeindeschlüssels
    suffix: str = ""  # Zusatz am Gemeindenamen, der nicht in die Beschreibung gehört
    place_langs: str = "de|mul"  # Sprachen der Ortsnamen (Frankreich: französischer Name als Ersatz)
    register: str = "ISIL-Verzeichnis"  # Gegenprobe des Orts
    areas: frozenset = frozenset()  # Gemeindenamen, die keine Orte sind: „in der Kommune Lolland“
    islands: frozenset = frozenset()  # „auf Gotland“
    area_word: str = "Kommune"  # Wort vor einem Namen aus `areas`
    latin_en: int = 0  # Ort ohne deutschen Namen: 1 = englischer Name als Ersatz mit Hinweis, 2 = ohne Hinweis


COUNTRIES = {
    "Q183": Land("Deutschland", r"in (?:Deutschland|der Bundesrepublik Deutschland)", r"[Dd]eutsche[sr]?", "P439",
                 {"Schleswig-Holstein": "01", "Niedersachsen": "03", "Nordrhein-Westfalen": "05", "Hessen": "06",
                  "Rheinland-Pfalz": "07", "Baden-Württemberg": "08", "Bayern": "09", "Saarland": "10",
                  "Brandenburg": "12", "Mecklenburg-Vorpommern": "13", "Sachsen": "14", "Sachsen-Anhalt": "15",
                  "Thüringen": "16"}),
    "Q40": Land("Österreich", r"in Österreich", r"[Öö]sterreichische[sr]?", "P964",
                {"Burgenland": "1", "Kärnten": "2", "Niederösterreich": "3", "Oberösterreich": "4",
                 "Steiermark": "6", "Tirol": "7", "Vorarlberg": "8"}),
    "Q39": Land("Schweiz", r"in der Schweiz", r"[Ss]chweizerische[sr]?|Schweizer", "P771",
                suffix=r" [A-Z]{2}$"),  # Kantonskürzel („Koblenz AG“)
    "Q142": Land("Frankreich", r"in Frankreich", r"[Ff]ranzösische[sr]?", "P374", place_langs="de|mul|fr",
                 register="Muséofile"),
    "Q38": Land("Italien", r"in Italien", r"[Ii]talienische[sr]?", "P635", place_langs="de|mul|it", register=""),
    "Q31": Land("Belgien", r"in Belgien", r"[Bb]elgische[sr]?", "P1567", place_langs="de|mul|fr|nl", register="",
                suffix=r"/[^/]+$"),  # Brüsseler Gemeinden zweisprachig („Uccle/Ukkel“): französischer Name wie in de.wikipedia
    "Q55": Land("Niederlande", r"in den Niederlanden", r"[Nn]iederländische[sr]?|[Hh]olländische[sr]?", "P382",
                place_langs="de|mul|nl", register=""),
    "Q29": Land("Spanien", r"in Spanien", r"[Ss]panische[sr]?", "P772", place_langs="de|mul|es|ca|eu|gl",
                register=""),
    "Q36": Land("Polen", r"in Polen", r"[Pp]olnische[sr]?", "P4046", suffix=r" (?:\([^()]*\)|\[[^\[\]]*\])$",
                place_langs="de|mul|pl", register=""),
    # Kommunenamen ohne „Kommune“; Inseln, Landschaften und Kunstnamen behalten das Wort davor
    "Q35": Land("Dänemark", r"in Dänemark", r"[Dd]änische[sr]?", "P1168",
                suffix=r"^Kommune |s Regionskommune$|(?<=Nordfyn)s Kommune$|(?<=Vesthimmerland)s Kommune$| Kommune$",
                place_langs="de|mul|da", register="",
                areas=frozenset({"Bornholm", "Lolland", "Langeland", "Ærø", "Samsø", "Læsø", "Fanø", "Morsø",
                                 "Vesthimmerland", "Norddjurs", "Syddjurs", "Jammerbugt", "Mariagerfjord",
                                 "Odsherred", "Guldborgsund", "Faaborg-Midtfyn", "Nordfyn", "Stevns", "Gribskov",
                                 "Halsnæs", "Favrskov", "Egedal", "Furesø", "Rudersdal", "Rebild",
                                 "Ikast-Brande", "Ringkøbing-Skjern"})),
    "Q45": Land("Portugal", r"in Portugal", r"[Pp]ortugiesische[sr]?", "", place_langs="de|mul|en|pt", register="", latin_en=1),
    "Q27": Land("Irland", r"in Irland", r"[Ii]rische[sr]?", "", place_langs="de|mul|en|ga", register="", latin_en=2),
    "Q32": Land("Luxemburg", r"in Luxemburg", r"[Ll]uxemburgische[sr]?", "", place_langs="de|mul|en|fr|lb", register="", latin_en=1),
    "Q34": Land("Schweden", r"in Schweden", r"[Ss]chwedische[sr]?", "", place_langs="de|mul|en|sv", register="", latin_en=1,
                 suffix=r"^(?:Gemeinde|Region) | Municipality$", islands=frozenset({"Gotland"}), area_word="Gemeinde",
                 areas=frozenset({"Ale", "Berg", "Botkyrka", "Burlöv", "Dals-Ed", "Eda", "Essunga", "Håbo",
                                  "Hammarö", "Haninge", "Härjedalen", "Härryda", "Hylte", "Järfälla", "Kinda",
                                  "Mark", "Nordanstig", "Orust", "Österåker", "Östra Göinge", "Sotenäs",
                                  "Tanum", "Tjörn", "Upplands-Bro", "Värmdö", "Ydre"})),
    "Q33": Land("Finnland", r"in Finnland", r"[Ff]innische[sr]?", "", place_langs="de|mul|en|fi|sv", register="", latin_en=1),
    "Q191": Land("Estland", r"in Estland", r"[Ee]stnische[sr]?", "", place_langs="de|mul|en|et", register="", latin_en=1,
                 suffix=r"^Stadtgemeinde ", area_word="Gemeinde", areas=frozenset({"Järva", "Saaremaa"})),
    "Q211": Land("Lettland", r"in Lettland", r"[Ll]ettische[sr]?", "", place_langs="de|mul|en|lv", register="", latin_en=1,
                 suffix=r"^(?:Stadtgemeinde|Bezirksgemeinde) "),
    "Q37": Land("Litauen", r"in Litauen", r"[Ll]itauische[sr]?", "", place_langs="de|mul|en|lt", register="", latin_en=1,
                 suffix=r"^Stadtgemeinde "),
    "Q213": Land("Tschechien", r"in (?:Tschechien|der Tschechischen Republik)", r"[Tt]schechische[sr]?", "", place_langs="de|mul|en|cs", register="", latin_en=1,
                 suffix=r"^Obec |^[^/]+ / "),
    "Q214": Land("Slowakei", r"in der Slowakei", r"[Ss]lowakische[sr]?", "", place_langs="de|mul|en|sk", register="", latin_en=1),
    "Q28": Land("Ungarn", r"in Ungarn", r"[Uu]ngarische[sr]?", "", place_langs="de|mul|en|hu", register="", latin_en=1),
    "Q215": Land("Slowenien", r"in Slowenien", r"[Ss]lowenische[sr]?", "", place_langs="de|mul|en|sl", register="", latin_en=1,
                 suffix=r"^(?:Stadtgemeinde|Gemeinde) ", area_word="Gemeinde", areas=frozenset({"Bohinj"})),
    "Q224": Land("Kroatien", r"in Kroatien", r"[Kk]roatische[sr]?", "", place_langs="de|mul|en|hr", register="", latin_en=1),
    "Q218": Land("Rumänien", r"in Rumänien", r"[Rr]umänische[sr]?", "", place_langs="de|mul|en|ro", register="", latin_en=1),
    "Q219": Land("Bulgarien", r"in Bulgarien", r"[Bb]ulgarische[sr]?", "", place_langs="de|mul|en", register="", latin_en=1,
                 suffix=r"^Hauptstadtgemeinde "),
    "Q41": Land("Griechenland", r"in Griechenland", r"[Gg]riechische[sr]?", "", place_langs="de|mul|en", register="", latin_en=1,
                 suffix=r"^(?:Gemeinde (?:von |des antiken )?|Verwaltungsgliederung von )| (?:\([^()]*\)|Gemeinde|Mnisipalität|Stadt)$",
                 area_word="Gemeinde",
                 islands=frozenset({"Analfi", "Andros", "Astypalea", "Chios", "Ikaria", "Karpathos", "Kos",
                                    "Kythira", "Lefkada", "Limnos", "Megisti", "Paxi", "Poros", "Salamis",
                                    "Samothraki", "Spetses", "Thira"}),
                 areas=frozenset({"Aktio-Vonitsa", "Amfiklia-Elatia", "Andritsena-Krestena", "Archanes-Asterousia",
                                  "Argos-Mykene", "Dafni-Ymittos", "Dion-Olymbos", "Dirfys-Messapia",
                                  "Distomo-Arachova-Andikyra", "Dytiki Lesvos", "Dytiki Mani", "East Mani",
                                  "Filadelfia-Chalkidona", "Filothei-Psychiko", "Istiea-Edipsos",
                                  "Korfu-Mitte und Inseln", "Korfu-Nord", "Loutraki-Perachora-Agii Theodori",
                                  "Minoa Pediada", "Moschato-Tavros", "Naxos und Kleine Kykladen",
                                  "Nikea-Agios Ioannis Rendis", "Notio Pilio", "Pylos - Nestor",
                                  "Voria Kynouria", "Voria Tzoumerka", "Zagora-Mouresi"})),
    "Q229": Land("Zypern", r"in Zypern", r"[Zz]ypriotische[sr]?", "", place_langs="de|mul|en", register="", latin_en=1,
                 suffix=r" \([^()]*\)$"),
    "Q233": Land("Malta", r"in Malta", r"[Mm]altesische[sr]?", "", place_langs="de|mul|en|mt", register="", latin_en=2),
    "Q212": Land("Ukraine", r"in der Ukraine", r"[Uu]krainische[sr]?", "", place_langs="de|mul|en", register="", latin_en=1,
                 suffix=r" \([^()]*\)$"),
}


def _generic_re(land: Land) -> re.Pattern:
    adj = _ADJ.replace("{demonym}", land.demonym)
    return re.compile(
        rf"^(?P<type>(?:{adj} ){{0,2}}(?:[A-ZÄÖÜ][\wäöüß-]*(?:museum|bibliothek|bücherei|archiv|galerie|mediathek)"
        r"|Museum|Bibliothek|Bücherei|Archiv|Galerie|Mediathek))"
        rf"(?: {land.only})?\.?$")


def generic_type(desc: str, country: str = "Q183") -> str:
    """Art aus einer nur generischen Beschreibung („Öffentliche Bibliothek in Österreich“ →
    „öffentliche Bibliothek“, „deutsches Museum“ → „Museum“); sonst leer."""
    land = COUNTRIES[country]
    m = _generic_re(land).match(" ".join(desc.split()))
    if not m:
        return ""
    kept = re.sub(rf"(?:^|(?<= ))(?:{land.demonym}) ", "", m.group("type"))
    return kept[0].lower() + kept[1:] if _CAPITAL_ADJ.match(kept) else kept


def state_type(desc: str, country: str = "Q183") -> tuple[str, str]:
    """(Art, Flächenland) aus „Archiv in Bayern“; sonst ("", "")."""
    land = COUNTRIES[country]
    if not land.states:
        return "", ""
    m = re.match(rf"^(?P<type>.+?) (?:in der|in|im) (?P<state>{'|'.join(land.states)})"
                 rf"(?:, {land.name}| \({land.name}\))?\.?$", " ".join(desc.split()))
    kept = generic_type(m.group("type"), country) if m else ""
    return (kept, m.group("state")) if kept else ("", "")


def locative(place: str, land: Land) -> str:
    """„in Graz“; Gebiete und Verwaltungsnamen mit Artikel („in der Gemeinde Amata“, „im County Cork“)."""
    if place.startswith("County "):  # Irland: nur die Grafschaft bekannt
        return f"im {place}"
    if place in land.islands:
        return f"auf {place}"
    if place.startswith(("Gemeinde ", "Landgemeinde ", "Rajongemeinde ")):
        return f"in der {place}"
    if place.endswith(" vald"):  # Estland: Landgemeinde, oft namensgleich mit einer Stadt
        return f"in der Gemeinde {place.removesuffix(' vald')}"
    if place in land.areas:
        return f"in der {land.area_word} {place}"
    return f"in {place}"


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
        kept, state = generic_type(now, country) if now else "", ""
        if now and not kept:
            kept, state = state_type(now, country)
            if not kept:
                if p := _narrowed(q, items[q], classes, country):
                    out.append(p)
                elif now[:1].isupper() and _CAPITAL_ADJ.match(now) and export.qs_safe(now):   # „Öffentliche …“ → klein
                    new = now[0].lower() + now[1:]
                    out.append(DescProposal(q, item_name(t["labels"]), now, new, "klein", "klein"))
                continue  # sonst bleibt die Beschreibung
        label = t["labels"].get("de") or t["labels"].get("mul") or ""
        name = item_name(t["labels"])
        claims = t["claims"]
        p31 = claims.get("P31", [])
        p = DescProposal(q, name, now, kind="bundesland" if state else "schaerfen" if now else "neu")
        out.append(p)
        if ONLINE & set(p31):
            p.status = "online"
            continue
        word, p.type_qid, type_note = type_word(p31, classes, name)
        names_of = item_names(t["labels"])
        if now:
            word, p.type_from, narrower_qid = specialize(kept, p31, classes, names_of)
            p.type_qid = narrower_qid or p.type_qid
        else:
            if not word:  # keine bekannte Klasse: Art aus dem Namen, wenn die Gattung feststeht
                roots = {r for c in p31 if c in classes for r in classes[c].roots}
                if len(roots) == 1 and (word := N.named_type(names_of, next(iter(roots)))):
                    p.type_from = "Name"
            else:
                word, source, narrower_qid = specialize(word, p31, classes, names_of)
                p.type_from, p.type_qid = source, narrower_qid or p.type_qid
        if not now and not word:
            p.status = "kein_typ"
            continue
        found, p.place_prop = item_municipalities(t, places)
        names = {m: place_name(m, places) for m in found}
        en_only = set()
        if land.latin_en:  # Ort ohne deutsches Label: englischer Name (Umschrift weicht oft ab, „Kolomyia“)
            for m in found:
                if not names[m] and (en := places[m].get("labels", {}).get("en")):
                    names[m] = en
                    if land.latin_en == 1:
                        en_only.add(m)
        found = {m for m in found if names[m]}
        # polnisches Institut in Rom: Der Ort liegt nicht im Staat, „in Rom, Polen“ wäre falsch
        abroad = {m for m in found if (states := places[m]["claims"].get("P17")) and country not in states}
        found -= abroad
        if not found:
            p.status = "kein_ort"
            if abroad:
                p.notes.append(f"Ort außerhalb von {land.name}: " + ", ".join(sorted(names[m] for m in abroad)))
            continue
        # bei mehreren Gemeinden: die im Namen genannte
        if len(found) > 1:
            named = {m for m in found if names[m].casefold() in name.casefold()}
            if len(named) == 1:
                found = named
            # „Sofia“ und „Hauptstadtgemeinde Sofia“ ergeben denselben Ortsnamen: kein Zweifelsfall
            elif not land.suffix or len({re.sub(land.suffix, "", names[m]) for m in found}) > 1:
                p.notes.append("mehrere Gemeinden: " + ", ".join(sorted(names[m] for m in found)))
        p.place_qid = sorted(found, key=lambda x: int(x[1:]))[0]
        p.place = re.sub(land.suffix, "", names[p.place_qid]) if land.suffix else names[p.place_qid]
        if p.place[:1].islower():  # „la Seu d'Urgell“: im Deutschen groß
            p.place = p.place[0].upper() + p.place[1:]
        if p.place_qid in en_only:
            p.notes.append(f"Ort ohne deutschen Namen, englischer übernommen: {p.place}")
        if seats := (register or {}).get(q):
            ok = any(same_municipality(m, n, by_name, p.place_qid, p.place, places)
                     for m, (n, _, by_name) in seats.items())
            p.register_check = "passt" if ok else "abweichend"
            if not ok:
                where = ", ".join(dict.fromkeys(f"{n} ({key})" for n, key, _ in seats.values()))
                p.notes.append(f"{land.register} nennt anderen Ort: {where}, laut Wikidata {p.place}")
        if state:
            ags = places[p.place_qid]["claims"].get(land.key, [""])[0]
            if not ags.startswith(land.states[state]):
                p.notes.append(f"Bundesland passt nicht: bisher {state}, Gemeindeschlüssel {ags}")
        if x := other_place(name, p.place, chain_names(t, places)):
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
        p.new = f"{word} {locative(p.place, land)}, {land.name}"
        if len(p.new) > TERM_MAX or not export.qs_safe(p.new) or p.new.casefold() == label.casefold():
            p.notes.append("Wert ungeeignet")
        p.status = "pruefen" if p.notes else p.kind

    _check_unique(items, out)
    return out


def _narrowed(q: str, t: dict, classes: dict[str, ClassInfo], country: str) -> DescProposal | None:
    """Vorschlag `genauer`: In „<Gattung> in <Ort>…“ wird nur das Artwort durch den Spezialfall ersetzt."""
    now = t["descriptions"].get("de", "")
    word, tail = narrowable(now, country)
    p31 = t["claims"].get("P31", [])
    if not word or ONLINE & set(p31):
        return None
    new, source, type_qid = specialize(word, p31, classes, item_names(t["labels"]))
    if new == word:
        return None
    label = t["labels"].get("de") or t["labels"].get("mul") or ""
    p = DescProposal(q, item_name(t["labels"]), now, new + tail, "genauer", "genauer", type_qid, source)
    if len(p.new) > TERM_MAX or not export.qs_safe(p.new) or p.new.casefold() == label.casefold():
        p.notes.append("Wert ungeeignet")
        p.status = "pruefen"
    return p


def _check_unique(items: dict[str, dict], proposals: list[DescProposal]) -> None:
    """Wikidata verlangt Label + Beschreibung je Sprache eindeutig: Kollisionen im Pool → prüfen."""
    new = {p.qid: p.new for p in proposals if p.new}
    pairs: dict[tuple[str, str], list[str]] = defaultdict(list)
    for q, t in items.items():
        label = item_name(t["labels"])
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
