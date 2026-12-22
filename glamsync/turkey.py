"""Museen, Bibliotheken und Archive in der Türkei: mul-Labels, deutsche Beschreibungen; für Museen
auch Betreiber (P137) und Adresse (P6375).

Pool: Items mit P31/P279* Museum (Q33506), Bibliothek (Q7075) oder Archiv (Q166118) und P17 Türkei
(Q43), je Gattung eigene Dateien (KINDS); ein Item zählt zur ersten Gattung in dieser Reihenfolge.
Die Logik oben ist ohne Netzzugriff (testbar); `run` am Ende liest live und schreibt nur Dateien.

  Lmul   Item ohne mul-Label und nicht schon mit de- und fr-Label bzw. Labels in ≥ 3 europäischen Sprachen: das türkische Label (Amtssprache laut P37), wenn es genau einen
         lateinischen Namen in der Landessprache gibt (wie `labels --source wikidata`, dort aber nur
         für Items ohne en-Label). Prüfdatei: Klammer im Namen, mehrteiliger Name ganz in Großbuchstaben, Label
         fehlerhaft. Klammern werden nicht aufgelöst – „Atatürk Evi (Trabzon)“ hieße sonst
         „Atatürk Evi Trabzon“, türkisch steht der Ort vorn.
  Dde    „<Art> in <Ort>, <Provinz>, Türkei“; die Provinz entfällt, wenn sie wie der Ort heißt
         („Museum in Kars, Türkei“, „Museum in Çankaya, Ankara, Türkei“). Art wie in
         descriptions.py (type_word). Ort ist der erste P131-Wert, der Siedlung, Kreis oder Gemeinde
         ist (SETTLEMENT); Mahalle, Viertel und Dörfer (BELOW) werden zum Kreis bzw. zur Stadt
         angehoben. Gemeindeschlüssel wie in DE/AT/FR gibt es nicht: Die Kreise tragen keine
         TÜİK-Kennung (P14366), die Klassen sind uneinheitlich (Stadt, Kreis, Gemeinde,
         Metropolgemeinde).
           neu        keine deutsche Beschreibung
           schaerfen  nur die Art, höchstens mit „in der Türkei“ / „türkisches …“
           provinz    kein Ort, nur genau eine Provinz: „<Art> in der Provinz X, Türkei“
           pruefen    mehrere Orte oder Provinzen, Arten verschiedener Gattungen, Bauwerk,
                      aufgelöst ohne „ehemalig“, Label + Beschreibung nicht eindeutig
  P137   aus der Liste der Privatmuseen des Kulturministeriums (Spalte „Bağlı Olduğu Kurum/Kişi“).
         Museum: Name gleich einem Label (tr/mul/de) oder tr-Alias genau eines Items, Name nur einmal
         in der Liste, Provinz der Liste = Provinz des Items. Träger: genau ein Item mit diesem
         tr-Label (nur Alias → Prüfdatei), P17 Türkei und einer Klasse aus OPERATOR_ROOTS (Hochschule, Behörde,
         Stiftung, Bank, Partei, Unternehmen, Verein) – ein bloßer Namenstreffer reicht nicht
         („Nilüfer Belediyesi“ ist in Wikidata eine Volleyballmannschaft). Gemeinden („… Belediyesi“)
         und Personen bleiben offen. P127 wird nicht gesetzt: Die Liste nennt keinen Eigentümer.
  P6375  aus den Detailseiten von muze.gov.tr (nur die Seiten der Sitemap). Zuordnung über P856 =
         diese Seite oder über gleichen Namen und ≤ 1 km Abstand (P625), jeweils genau ein Item.
         Nur vollständige Adressen (Straße, Hausnummer und PLZ oder „Kreis/Provinz“; die PLZ muss
         mit dem Kfz-Kennzeichen P395 der Provinz beginnen), sonst Prüfdatei. Text wie veröffentlicht
         (nur Leerraum vereinheitlicht), Sprache tr.

Referenz der Aussagen: S854 (Liste bzw. Detailseite) und S813 (Abrufdatum).
"""

from __future__ import annotations

import csv
import html
import logging
import re
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from . import config, export
from . import descriptions as D
from . import labels as L
from .locations import distance_km

log = logging.getLogger(__name__)

COUNTRY = "Q43"
MUSEUM = "Q33506"
TAG = "Q43-museen"  # Dateinamen; „Q43“ allein bleibt `labels`/`descriptions` vorbehalten
# Gattung → (Klasse, Kennzeichen in den Dateinamen); ein Item zählt zur ersten passenden Gattung
KINDS = {"museen": (MUSEUM, TAG), "bibliotheken": ("Q7075", "Q43-bibliotheken"),
         "archive": ("Q166118", "Q43-archive")}

# --- Verwaltungsgliederung (Klassen live nachgeschlagen 05.12.2026) ---------------------
PROVINCE = "Q48336"  # Provinz der Türkei
BELOW = frozenset({"Q17051044", "Q123705", "Q2983893", "Q1529096"})  # Mahalle, Wohnviertel, Siedlungsteil, Köy
SETTLEMENT = frozenset({
    "Q1147395",  # Kreis der Türkei
    "Q2460358",  # Belediye (Gemeinde der Türkei)
    "Q815324",  # Belde
    "Q2716259",  # Metropolgemeinde der Türkei
    "Q6024226",  # Metropolgemeinde
    "Q149621",  # Distrikt
    "Q15284",  # Gemeinde
    "Q3957",  # Kleinstadt
    "Q515",  # Stadt
    "Q1549591",  # Großstadt
    "Q129676344",  # große Stadt
    "Q174844",  # Megastadt
    "Q486972",  # Siedlung
})
PLACE_PROPS = ("P131", "P31", "P395")
PLACE_DEPTH = 6
LAND = D.Land("Türkei", r"in der Türkei", r"[Tt]ürkische[sr]?", "")

# Träger aus der Privatmuseen-Liste: nur Items dieser Klassen (P31/P279*) mit P17 Türkei
OPERATOR_ROOTS = {
    "Q38723": "Hochschule", "Q327333": "Behörde", "Q2659904": "staatliche Organisation",
    "Q157031": "Stiftung", "Q22687": "Bank", "Q7278": "politische Partei", "Q4830453": "Unternehmen",
    "Q48204": "Verein",
}

PRIVATE_URL = "https://kvmgm.ktb.gov.tr/TR-135633/ozel-muzeler.html"
SITEMAP_URL = "https://muze.gov.tr/sitemap.xml"
DETAIL_URL = "https://muze.gov.tr/muze-detay?SectionId={section}&DistId={dist}"
NEAR_KM = 1.0


# --- Namen ---------------------------------------------------------------------------
def norm(s: str) -> str:
    """Vergleichsform: türkische i-Formen gleich, ohne Akzente und Satzzeichen („İSTANBUL“ = „Istanbul“)."""
    s = (s or "").replace("İ", "i").replace("I", "ı").replace("ı", "i").casefold()
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", s))


def item_name(labels: dict[str, str]) -> str:
    return next((v for lang in ("de", "mul", "tr", "en") if (v := labels.get(lang))), "")


# --- Lmul ----------------------------------------------------------------------------
def label_proposals(terms: dict[str, dict], langs: set[str]) -> list[L.LabelProposal]:
    """terms: QID → {labels, aliases} (live). langs: Amtssprachen (P37/P424). Items ohne mul-Label
    und nicht schon mit de- und fr-Label bzw. ≥ 3 europäischen Sprachen (labels.skip_lmul): Vorschlag, Prüffall oder Hinweis."""
    out = []
    for q in sorted(terms, key=lambda x: int(x[1:])):
        labels = terms[q]["labels"]
        if "mul" in labels or L.skip_lmul(labels):
            continue
        p = L.LabelProposal(q, [COUNTRY], dict(labels))
        if not labels:
            p.note = "Item ohne Label"
            out.append(p)
            continue
        value, notes = L._native(labels, langs)
        if value and "(" in value:
            p.held, p.held_reason = value, "Klammer im Namen – Ort steht türkisch vorn, von Hand"
        elif value and value.isupper() and " " in value:  # Kurznamen wie „SALT“ bleiben
            p.held, p.held_reason = value, "Name ganz in Großbuchstaben"
        else:
            p.mul = value
        p.note = "; ".join(notes)
        if p.mul or p.held or p.note:
            out.append(p)
    return out


# --- Ort -----------------------------------------------------------------------------
def _classes(place: dict) -> set[str]:
    return set(place.get("claims", {}).get("P31", []))


def missing_places(items: dict[str, dict], places: dict[str, dict]) -> set[str]:
    """Orte, die für Ort und Provinz noch geladen werden müssen."""
    want = {v for t in items.values() for p in ("P131", "P159", "P276") for v in t["claims"].get(p, [])}
    for p in places.values():
        if PROVINCE not in _classes(p):
            want |= set(p.get("claims", {}).get("P131", []))
    return want - set(places)


def settlements(q: str, places: dict[str, dict], seen: frozenset = frozenset()) -> set[str]:
    """Ort(e) zu einem Wert: er selbst, wenn er Siedlung/Kreis/Gemeinde ist, sonst (Mahalle, Dorf,
    Gebäude …) die nächsten darüber. Leer, wenn zuerst eine Provinz kommt."""
    p = places.get(q)
    if p is None or q in seen or len(seen) > PLACE_DEPTH:
        return set()
    cls = _classes(p)
    if PROVINCE in cls:
        return set()
    if cls & SETTLEMENT and not cls & BELOW:
        return {q}
    return {x for par in p["claims"].get("P131", []) for x in settlements(par, places, seen | {q})}


def provinces(q: str, places: dict[str, dict], seen: frozenset = frozenset()) -> set[str]:
    p = places.get(q)
    if p is None or q in seen or len(seen) > PLACE_DEPTH:
        return set()
    if PROVINCE in _classes(p):
        return {q}
    return {x for par in p["claims"].get("P131", []) for x in provinces(par, places, seen | {q})}


def _ancestors(q: str, places: dict[str, dict]) -> set[str]:
    out, todo = set(), list(places.get(q, {}).get("claims", {}).get("P131", []))
    while todo and len(out) < 50:
        x = todo.pop()
        if x not in out:
            out.add(x)
            todo += places.get(x, {}).get("claims", {}).get("P131", [])
    return out


def item_place(item: dict, places: dict[str, dict]) -> tuple[set[str], set[str], str]:
    """(Orte, Provinzen, Property) über P131, sonst P159, sonst P276. Liegt ein Ort in einem
    anderen (Fatih in Istanbul), zählt nur der genauere."""
    for prop in ("P131", "P159", "P276"):
        values = item["claims"].get(prop, [])
        found = {o for v in values for o in settlements(v, places)}
        provs = {x for v in values for x in provinces(v, places)}
        if found or provs:
            found = {o for o in found if not any(o in _ancestors(x, places) for x in found if x != o)}
            return found, provs, prop
    return set(), set(), ""


def place_name(q: str, places: dict[str, dict]) -> str:
    """de-, sonst mul-, sonst tr-Label; ohne Klammerzusatz und vorangestelltes „Landkreis“/„Kreis“
    („Çankaya (ilçe)“ → „Çankaya“, „Landkreis Ortaköy (Çorum)“ → „Ortaköy“)."""
    labels = places.get(q, {}).get("labels", {})
    name = labels.get("de") or labels.get("mul") or labels.get("tr") or ""
    short = re.sub(r"^(?:Land)?[Kk]reis\s+", "", re.sub(r"\s*\([^()]*\)$", "", name))
    return short or name


def province_name(q: str, places: dict[str, dict]) -> str:
    """„Provinz Izmir“ → „Izmir“, „İzmir ili“ → „İzmir“."""
    labels = places.get(q, {}).get("labels", {})
    if v := labels.get("de") or labels.get("mul"):
        return re.sub(r"^Provinz\s+", "", v)
    return re.sub(r"\s+ili$", "", labels.get("tr", ""))


def place_phrase(town: str, province: str, places: dict[str, dict]) -> str:
    t = place_name(town, places)
    p = province_name(province, places) if province else ""
    return t if not p or norm(p) == norm(t) else f"{t}, {p}"


# --- Dde -----------------------------------------------------------------------------
def generic_type(desc: str) -> str:
    """Art aus „Museum“, „Museum in der Türkei“, „türkisches Museum“; sonst leer."""
    m = D._generic_re(LAND).match(" ".join(desc.split()))
    if not m:
        return ""
    kept = re.sub(rf"(?:^|(?<= ))(?:{LAND.demonym}) ", "", m.group("type"))
    return kept[0].lower() + kept[1:] if D._CAPITAL_ADJ.match(kept) else kept


def description_proposals(items: dict[str, dict], places: dict[str, dict], classes: dict[str, D.ClassInfo],
                          new_mul: dict[str, str] | None = None) -> list[D.DescProposal]:
    """items: QID → {labels, descriptions, claims} (live); places: ebenso mit PLACE_PROPS;
    new_mul: vorgeschlagene mul-Labels (für die Eindeutigkeit von Label + Beschreibung)."""
    out: list[D.DescProposal] = []
    for q in sorted(items, key=lambda x: int(x[1:])):
        t = items[q]
        now = t["descriptions"].get("de", "")
        kept = generic_type(now) if now else ""
        if now and not kept:
            continue  # genauere Beschreibung bleibt
        name = item_name(t["labels"])
        claims = t["claims"]
        p31 = claims.get("P31", [])
        p = D.DescProposal(q, name, now, kind="schaerfen" if now else "neu")
        out.append(p)
        if D.ONLINE & set(p31):
            p.status = "online"
            continue
        word, p.type_qid, type_note = D.type_word(p31, classes, name)
        if now:
            word = kept
        elif not word:
            p.status = "kein_typ"
            continue
        towns, provs, p.place_prop = item_place(t, places)
        towns = {x for x in towns if place_name(x, places)}
        if len(towns) > 1:
            named = {x for x in towns if norm(place_name(x, places)) in norm(name)}
            if len(named) == 1:
                towns = named
            else:
                p.notes.append("mehrere Orte: " + ", ".join(sorted(place_name(x, places) for x in towns)))
        if len(provs) > 1:
            p.notes.append("mehrere Provinzen: " + ", ".join(sorted(province_name(x, places) for x in provs)))
        prov = sorted(provs)[0] if provs else ""
        if towns:
            p.place_qid = sorted(towns, key=lambda x: int(x[1:]))[0]
            p.place = place_phrase(p.place_qid, prov, places)
            where = f"in {p.place}"
            if not prov:  # Kreisnamen kommen mehrfach vor (Yenişehir in Bursa, Diyarbakır, Mersin)
                p.notes.append("keine Provinz über P131")
        elif prov and province_name(prov, places):
            p.kind = "provinz"
            p.place_qid, p.place = prov, province_name(prov, places)
            where = f"in der Provinz {p.place}"
        else:
            p.status = "kein_ort"
            continue
        former = bool(claims.get("P576") or claims.get("P3999") or D.FORMER & set(p31))
        if now:
            if former and "ehemalig" not in word.casefold():
                p.notes.append("Einrichtung aufgelöst (P576/P3999), Beschreibung ohne „ehemalig“")
        else:
            if type_note:
                p.notes.append(type_note)
            if former:
                if f := D.former_form(word):
                    word = f
                else:
                    p.notes.append(f"Einrichtung aufgelöst, „ehemalig…“ zu „{word}“ von Hand")
            if any(classes.get(x) and classes[x].structure and not classes[x].roots for x in p31):
                p.notes.append("Item ist zugleich Bauwerk")
        p.new = f"{word} {where}, {LAND.name}"
        if len(p.new) > D.TERM_MAX or not export.qs_safe(p.new) or p.new.casefold() == name.casefold():
            p.notes.append("Wert ungeeignet")
        p.status = "pruefen" if p.notes else p.kind
    _check_unique(items, out, new_mul or {})
    return out


def _check_unique(items: dict[str, dict], proposals: list[D.DescProposal], new_mul: dict[str, str]) -> None:
    """Label (de, sonst mul – auch das vorgeschlagene) + Beschreibung im Pool doppelt → prüfen."""
    new = {p.qid: p.new for p in proposals if p.new}
    pairs: dict[tuple[str, str], list[str]] = defaultdict(list)
    for q, t in items.items():
        label = t["labels"].get("de") or t["labels"].get("mul") or new_mul.get(q, "")
        desc = new.get(q) or t["descriptions"].get("de", "")
        if label and desc:
            pairs[(label.casefold(), desc.casefold())].append(q)
    by_qid = {p.qid: p for p in proposals}
    for qids in pairs.values():
        for q in qids if len(qids) > 1 else ():
            if q in new:
                by_qid[q].notes.append("Label + Beschreibung nicht eindeutig: " + ", ".join(x for x in sorted(qids) if x != q))
                by_qid[q].status = "pruefen"


# --- Aussagen (P137, P6375) ------------------------------------------------------------
@dataclass
class Statement:
    qid: str
    prop: str
    value: str  # QuickStatements-Wert (Qn bzw. tr:"…")
    source_url: str
    status: str  # neu | pruefen | vorhanden
    label: str = ""
    shown: str = ""  # Wert lesbar
    notes: list[str] = field(default_factory=list)


def statement_commands(statements: list[Statement], status: str, date: str) -> list[list[str]]:
    groups = []
    for s in statements:
        if s.status != status:
            continue
        line = (f"{s.qid}\t{s.prop}\t{s.value}\tS854\t\"{s.source_url}\"\tS813\t+{date}T00:00:00Z/11")
        if status == "pruefen":
            groups.append([f"## „{s.label}“ – {'; '.join(s.notes)}", "#" + line])
        else:
            groups.append([line])
    return groups


def _cells(row: str) -> list[str]:
    return [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split())
            for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)]


@dataclass
class PrivateMuseum:
    name: str
    province: str
    operator: str
    supervisor: str


def parse_private_museums(text: str) -> list[PrivateMuseum]:
    """Tabelle „Özel Müze | Bulunduğu İl | Bağlı Olduğu Kurum/Kişi | Denetleyen Müze“."""
    out = []
    for row in re.findall(r"<tr.*?</tr>", text, re.S | re.I):
        c = _cells(row)
        if len(c) == 4 and c[0] and c[0] != "Özel Müze":
            out.append(PrivateMuseum(*c))
    return out


def item_names(t: dict) -> set[str]:
    """Vergleichsformen der Labels (tr, mul, de) und tr-Aliase."""
    names = [v for lang, v in t["labels"].items() if lang in ("tr", "mul", "de")]
    names += t.get("aliases", {}).get("tr", [])
    return {norm(n) for n in names if n}


def operator_statements(rows: list[PrivateMuseum], items: dict[str, dict], item_provinces: dict[str, set[str]],
                        operators: dict[str, list[str]], operator_labels: dict[str, str],
                        alias_only: set[tuple[str, str]] = frozenset()) -> tuple[list[Statement], Counter]:
    """items: QID → {labels, aliases, claims}; item_provinces: QID → Vergleichsformen der Provinznamen;
    operators: Name aus der Liste → passende Träger-Items (schon nach OPERATOR_ROOTS und P17 gefiltert);
    alias_only: (Name, QID), die nur über einen Alias passen (Aliasse sind oft frühere oder verwandte
    Namen: „İstanbul Üniversitesi Tıp Fakültesi“ ist Alias der Çapa-Fakultät) → Prüfdatei."""
    by_name: dict[str, set[str]] = defaultdict(set)
    for q, t in items.items():
        for n in item_names(t):
            by_name[n].add(q)
    in_list = Counter(norm(r.name) for r in rows)
    out, stats = [], Counter()
    for r in rows:
        qs = by_name.get(norm(r.name), set())
        if not qs:
            stats["kein Item gleichen Namens"] += 1
            continue
        if len(qs) > 1 or in_list[norm(r.name)] > 1:
            stats["Name mehrdeutig"] += 1
            continue
        q = next(iter(qs))
        if norm(r.province) not in item_provinces.get(q, set()):
            stats["Provinz passt nicht"] += 1
            continue
        ops = operators.get(r.operator, [])
        if len(ops) != 1:
            stats["Träger ohne eindeutiges Item" if not ops else "Träger mehrdeutig"] += 1
            continue
        op = ops[0]
        t = items[q]
        s = Statement(q, "P137", op, PRIVATE_URL, "neu", item_name(t["labels"]),
                      f"{operator_labels.get(op, op)} ({op})")
        have = t["claims"].get("P137", [])
        if op in have:
            s.status = "vorhanden"
        elif (r.operator, op) in alias_only:
            s.status = "pruefen"
            s.notes.append(f"Träger „{r.operator}“ nur als Alias von {s.shown}")
        elif have:
            s.status = "pruefen"
            s.notes.append("anderer Betreiber in Wikidata: " + ", ".join(have) + f"; Liste: {r.operator}")
        stats[s.status] += 1
        out.append(s)
    return out, stats


@dataclass
class MuseumPage:
    section: str
    dist: str
    title: str = ""
    address: str = ""
    lat: float | None = None
    lon: float | None = None

    @property
    def url(self) -> str:
        return DETAIL_URL.format(section=self.section, dist=self.dist)


def sitemap_pages(text: str) -> list[tuple[str, str]]:
    """(SectionId, DistId) der Detailseiten aus der Sitemap, ohne Dubletten."""
    found = set()
    for loc in re.findall(r"<loc>([^<]*muze-detay[^<]*)</loc>", text):
        loc = html.unescape(loc)
        s, d = re.search(r"SectionId=(\w+)", loc), re.search(r"DistId=(\w+)", loc)
        if s and d:
            found.add((s.group(1), d.group(1)))
    return sorted(found)


def parse_museum_page(text: str, section: str, dist: str) -> MuseumPage:
    """Name aus <title>, Adresse aus „Adres:“, Koordinaten aus dem Routenlink."""
    page = MuseumPage(section, dist)
    if m := re.search(r"<title>(.*?)</title>", text, re.S):
        page.title = " ".join(html.unescape(m.group(1)).split())
    body = re.sub(r"<script.*?</script>|<style.*?</style>", "", text, flags=re.S)
    flat = re.sub(r"(\s*\|\s*)+", " | ", html.unescape(re.sub(r"<[^>]+>", " | ", body)))
    if m := re.search(r"Adres: \| (.*?) \| (?:E-mail|E-posta|Tel|Faks|Fax)", flat):
        page.address = " ".join(m.group(1).split())
    if m := re.search(r"destination=(-?[\d.]+),(-?[\d.]+)", text):
        page.lat, page.lon = float(m.group(1)), float(m.group(2))
    return page


_STREET = re.compile(r"(?i)(?<!\w)(caddesi|cadde|cad\.|cd\.|sokağı|sokak|sok\.|sk\.|bulvarı|bulvar|blv\.|yolu|meydanı)")
_NUMBER = re.compile(r"(?i)(?<!\w)no\s*[:.]?\s*\d")
_POSTAL = re.compile(r"(?<!\d)(\d{5})(?!\d)")
_TOWN_PROVINCE = re.compile(r"[^\W\d]\s*/\s*[^\W\d]")  # „Ulus / ANKARA“, nicht „No: 2/10“


def address_defect(address: str, plates: set[str]) -> str:
    """Grund, warum eine Adresse nicht vollständig ist; sonst ''. plates: Kfz-Kennzeichen der Provinz."""
    if not address:
        return "keine Adresse"
    if address.rstrip().endswith("-"):
        return "Adresse bricht ab"
    if not _STREET.search(address):
        return "keine Straße"
    if not _NUMBER.search(address):
        return "keine Hausnummer"
    postal = _POSTAL.findall(address)
    if postal and plates and not any(c[:2] in plates for c in postal):
        return f"PLZ {postal[0]} passt nicht zur Provinz (Kennzeichen {', '.join(sorted(plates))})"
    if not postal and not _TOWN_PROVINCE.search(address):
        return "weder PLZ noch „Kreis/Provinz“"
    return ""


def page_items(pages: list[MuseumPage], items: dict[str, dict]) -> dict[str, tuple[str, str]]:
    """SectionId → (QID, Weg): über P856 = Detailseite, sonst gleicher Name und ≤ NEAR_KM (je genau ein Item)."""
    by_url: dict[str, set[str]] = defaultdict(set)
    for q, t in items.items():
        for url in t["claims"].get("P856", []):
            if "muze.gov.tr" in url and (m := re.search(r"SectionId=(\w+)", url, re.I)):
                by_url[m.group(1).upper()].add(q)
    out = {}
    for pg in pages:
        qs = by_url.get(pg.section.upper(), set())
        if len(qs) == 1:
            out[pg.section] = (next(iter(qs)), "P856")
            continue
        if qs or not pg.title or pg.lat is None:
            continue
        near = set()
        for q, t in items.items():
            if norm(pg.title) not in item_names(t):
                continue
            for c in t["claims"].get("P625", []):
                if isinstance(c, dict) and distance_km((c["latitude"], c["longitude"]), (pg.lat, pg.lon)) <= NEAR_KM:
                    near.add(q)
        if len(near) == 1:
            out[pg.section] = (next(iter(near)), "Name + Koordinaten")
    return out


def address_statements(pages: list[MuseumPage], items: dict[str, dict],
                       plates_of: dict[str, set[str]]) -> tuple[list[Statement], Counter]:
    """plates_of: QID → Kfz-Kennzeichen (P395) seiner Provinz(en)."""
    matched = page_items(pages, items)
    out, stats = [], Counter()
    for pg in pages:
        if pg.section not in matched:
            stats["kein eindeutiges Item"] += 1
            continue
        q, how = matched[pg.section]
        t = items[q]
        s = Statement(q, "P6375", 'tr:"' + pg.address.replace('"', "'") + '"', pg.url, "neu",
                      item_name(t["labels"]), pg.address, [] if how == "P856" else [f"zugeordnet über {how}"])
        if t["claims"].get("P6375"):
            s.status = "vorhanden"
        elif defect := address_defect(pg.address, plates_of.get(q, set())):
            s.status = "pruefen"
            s.notes.insert(0, defect)
            if not pg.address:
                stats["Seite ohne Adresse"] += 1
                continue
        stats[s.status] += 1
        out.append(s)
    return out, stats


# --- Abruf und Ausgabe -------------------------------------------------------------------
def _fetch_html(client, url: str, path: Path, max_age_days: int = 7) -> str:
    """HTML-Seite (türkisch) mit Ablage unter data/tuerkei/; höchstens eine Abfrage je Sekunde."""
    if path.is_file() and time.time() - path.stat().st_mtime < max_age_days * 86400:
        return path.read_text(encoding="utf-8")
    time.sleep(1.0)
    resp = client.session.get(url, timeout=60, headers={"Accept-Language": "tr-TR,tr;q=0.9"})
    resp.raise_for_status()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(resp.text, encoding="utf-8")
    return resp.text


def write_statement_report(statements: list[Statement], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["qid", "label", "property", "wert", "status", "quelle", "hinweis"])
        for s in statements:
            w.writerow([s.qid, s.label, s.prop, s.shown, s.status, s.source_url, "; ".join(s.notes)])


def run(client, parts: list[str], kinds: list[str] | None = None) -> dict:
    """parts: lmul, dde, p137, p6375; kinds: museen, bibliotheken, archive (Standard alle).
    Lmul und Dde für alle gewählten Gattungen, P137/P6375 nur für Museen. Schreibt QuickStatements und
    Berichte nach out/<datum>/, je Gattung mit eigenem Kennzeichen (Q43-museen, Q43-bibliotheken, Q43-archive)."""
    from .sources.wikidata import Wikidata

    wd = Wikidata(client, patient=True)
    date = export.today()
    files: list[Path] = []
    summary: dict = {"date": date}
    kinds = [k for k in KINDS if k in (kinds or KINDS)]
    kind_of: dict[str, str] = {}  # QID → erste Gattung (Museum vor Bibliothek vor Archiv)
    for kind in kinds:
        got = wd.base_set(COUNTRY, KINDS[kind][0], subclasses=True)
        new = [q for q in got if q not in kind_of]
        kind_of.update({q: kind for q in new})
        summary[f"pool {kind}"] = f"{len(new)}" + (f" (+{len(got) - len(new)} schon in anderer Gattung)"
                                                   if len(got) > len(new) else "")
        log.info("%s in der Türkei: %d Items, davon %d neu", kind, len(got), len(new))
    pool = sorted(kind_of, key=lambda x: int(x[1:]))
    museums = [q for q in pool if kind_of[q] == "museen"]
    terms = wd.terms(pool)

    labels_new: list[L.LabelProposal] = []
    if "lmul" in parts or "dde" in parts:
        langs = set().union(*wd.country_languages([COUNTRY]).values()) or {"tr"}
        labels_new = label_proposals(terms, langs)
    if "lmul" in parts:
        for kind in kinds:
            tag, sel = KINDS[kind][1], [p for p in labels_new if kind_of[p.qid] == kind]
            report = export.out_path(date, f"bezeichnungen_{tag}", ".csv", prop="Lmul")
            export.write_label_report(sel, report, {COUNTRY: "Türkei"})
            files += [report]
            files += export.write_qs_groups(L.label_commands(sel, "Lmul"), "Lmul", tag, "neu", date)
            files += export.write_qs_groups(L.held_commands(sel), "Lmul", tag, "pruefen", date)
            summary[f"Lmul {kind}"] = Counter("neu" if p.mul else "pruefen" if p.held else "nur Hinweis" for p in sel)
            summary[f"Lmul {kind} de+fr oder ≥3 europ. Sprachen"] = sum(1 for q, t in terms.items() if kind_of.get(q) == kind
                                                          and "mul" not in t["labels"] and L.skip_lmul(t["labels"]))

    if not museums:
        parts = [x for x in parts if x not in ("p137", "p6375")]
    need_places = {"dde", "p137", "p6375"} & set(parts)
    items, places = {}, {}
    if need_places:
        items = wd.entities(pool if "dde" in parts else museums,
                            (*D.ITEM_PROPS, "P137", "P127", "P749", "P856", "P625", "P6375"),
                            languages="de|mul|tr|en")
        for q, t in terms.items():
            if q in items:
                items[q]["aliases"] = t.get("aliases", {})
        for _ in range(PLACE_DEPTH):
            todo = missing_places(items, places)
            if not todo:
                break
            got = wd.entities(todo, PLACE_PROPS, languages="de|mul|tr")
            places.update({q: got.get(q, {"labels": {}, "descriptions": {}, "claims": {}}) for q in todo})

    if "dde" in parts:
        p31 = {c for t in items.values() for c in t["claims"].get("P31", [])}
        names = wd.labels_of(p31, "de")
        classes = {c: D.ClassInfo(names.get(c, "")) for c in p31}
        for root, kind in D.ROOTS.items():
            for c in wd.subclasses_of(p31, root):
                classes[c].roots.add(kind)
        for c in wd.subclasses_of(p31, D.STRUCTURE):
            classes[c].structure = True
        # alle Gattungen zusammen, damit Label + Beschreibung über die Gattungen hinweg eindeutig bleiben
        proposals = description_proposals(items, places, classes, {p.qid: p.mul for p in labels_new if p.mul})
        for kind in kinds:
            tag, sel = KINDS[kind][1], [p for p in proposals if kind_of[p.qid] == kind]
            report = export.out_path(date, f"beschreibungen_{tag}", ".csv", prop="Dde")
            export.write_description_report(sel, report)
            files += [report]
            for status in ("neu", "schaerfen", "provinz", "pruefen"):
                files += export.write_qs_groups(D.description_commands(sel, status), "Dde", tag, status, date)
            summary[f"Dde {kind}"] = Counter(p.status for p in sel)
            summary[f"Dde {kind} unverändert"] = sum(1 for q in items if kind_of[q] == kind) - len(sel)
        items = {q: t for q, t in items.items() if kind_of[q] == "museen"}

    if "p137" in parts:
        rows = parse_private_museums(_fetch_html(client, PRIVATE_URL, config.DATA_DIR / "tuerkei" / "ozel_muzeler.html"))
        item_provinces = {q: {norm(province_name(x, places)) for v in t["claims"].get("P131", [])
                              for x in provinces(v, places)}
                          | {norm(places.get(x, {}).get("labels", {}).get("tr", "")) for v in t["claims"].get("P131", [])
                             for x in provinces(v, places)}
                          for q, t in items.items()}
        operators, op_labels, alias_only = _operators(wd, sorted({r.operator for r in rows}))
        st, stats = operator_statements(rows, items, item_provinces, operators, op_labels, alias_only)
        summary["P137"] = {"liste": len(rows), **stats}
        files += _write_statements(st, "P137", date)

    if "p6375" in parts:
        sitemap = _fetch_html(client, SITEMAP_URL, config.DATA_DIR / "tuerkei" / "muze_sitemap.xml")
        pages = []
        for section, dist in sitemap_pages(sitemap):
            path = config.DATA_DIR / "tuerkei" / "muze" / f"{section}_{dist}.html"
            try:
                text = _fetch_html(client, DETAIL_URL.format(section=section, dist=dist), path)
            except Exception as exc:  # einzelne Seite nicht erreichbar
                log.warning("muze.gov.tr %s: %s", section, exc)
                continue
            pages.append(parse_museum_page(text, section, dist))
        # Wikidata.entities liefert keine Koordinaten (Globus-Werte haben weder id noch time noch text)
        for q, coords in _coordinates(wd, items).items():
            items[q]["claims"]["P625"] = coords
        plates_of = {q: {pl for v in t["claims"].get("P131", []) for x in provinces(v, places)
                         for pl in places[x]["claims"].get("P395", [])} for q, t in items.items()}
        st, stats = address_statements(pages, items, plates_of)
        summary["P6375"] = {"seiten": len(pages), **stats}
        files += _write_statements(st, "P6375", date)

    summary["files"] = [p.name for p in files]
    return summary


def _operators(wd, names: list[str]) -> tuple[dict[str, list[str]], dict[str, str], set[tuple[str, str]]]:
    """Name → Items mit diesem tr-Label/-Alias, P17 Türkei und einer Klasse aus OPERATOR_ROOTS;
    dazu die Paare (Name, QID), die nur über einen Alias passen. Zwei Schritte (Namen, dann Klassen),
    weil eine einzige Abfrage bei WDQS in Zeitüberschreitungen lief."""
    hits: dict[str, set[str]] = defaultdict(set)
    by_label: set[tuple[str, str]] = set()
    labels: dict[str, str] = {}
    for i in range(0, len(names), 40):
        values = " ".join('"%s"@tr' % n.replace("\\", "").replace('"', "") for n in names[i:i + 40])
        for how, pred in (("label", "rdfs:label"), ("alias", "skos:altLabel")):
            for r in wd.query(f"""SELECT ?l ?o ?ol WHERE {{ VALUES ?l {{ {values} }} ?o {pred} ?l ; wdt:P17 wd:{COUNTRY} .
  OPTIONAL {{ ?o rdfs:label ?ol FILTER(LANG(?ol) = "tr") }} }}"""):
                q = r["o"].rsplit("/", 1)[-1]
                hits[r["l"]].add(q)
                labels[q] = r.get("ol", q)
                if how == "label":
                    by_label.add((r["l"], q))
    candidates = sorted({q for qs in hits.values() for q in qs})
    allowed: set[str] = set()
    roots = " ".join(f"wd:{q}" for q in OPERATOR_ROOTS)
    for i in range(0, len(candidates), 100):
        values = " ".join(f"wd:{q}" for q in candidates[i:i + 100])
        for r in wd.query(f"""SELECT DISTINCT ?o WHERE {{ VALUES ?o {{ {values} }} VALUES ?root {{ {roots} }}
  ?o wdt:P31/wdt:P279* ?root . }}"""):
            allowed.add(r["o"].rsplit("/", 1)[-1])
    found = {n: sorted(qs & allowed) for n, qs in hits.items() if qs & allowed}
    alias_only = {(n, q) for n, qs in found.items() for q in qs} - by_label
    return found, labels, alias_only


def _coordinates(wd, qids) -> dict[str, list[dict]]:
    """QID → [{latitude, longitude}] (P625, beste Ränge)."""
    out: dict[str, list[dict]] = defaultdict(list)
    qids = sorted(qids)
    for i in range(0, len(qids), 300):
        values = " ".join(f"wd:{q}" for q in qids[i:i + 300])
        for r in wd.query(f"""SELECT ?item ?lat ?lon WHERE {{ VALUES ?item {{ {values} }}
  ?item p:P625 ?st . ?st a wikibase:BestRank ; psv:P625 [ wikibase:geoLatitude ?lat ; wikibase:geoLongitude ?lon ] }}"""):
            out[r["item"].rsplit("/", 1)[-1]].append({"latitude": float(r["lat"]), "longitude": float(r["lon"])})
    return dict(out)


def _write_statements(statements: list[Statement], prop: str, date: str) -> list[Path]:
    report = export.out_path(date, f"aussagen_{TAG}", ".csv", prop=prop)
    write_statement_report(statements, report)
    files = [report]
    for status in ("neu", "pruefen"):
        files += export.write_qs_groups(statement_commands(statements, status, date), prop, TAG, status, date)
    return files
