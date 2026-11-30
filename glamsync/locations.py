"""Ort (P625, P131, P6375, P281) für Items mit deutscher ISIL – aus der Standortadresse des
ISIL-Verzeichnisses (Staatsbibliothek zu Berlin, CC0). Ohne Netz und getestet.

Zuordnung nur über die ISIL am Item (exakter Schlüssel, kein Namensabgleich). Vorhandene Werte werden
geprüft (nur Bericht), fehlende ergänzt (QuickStatements mit S248 ISIL-Verzeichnis + S791 ISIL + S813).

Item-Status (überspringt alle vier Properties):
  teileinrichtung    Teileinrichtung (029R $e bzw. ISIL-Form DE-7-050 → DE-7) am Standort der
                     Haupteinrichtung (gleiche Straße + PLZ oder < 50 m) – auf Nutzerwunsch nicht übernommen
  isil_mehrdeutig    die ISIL steht an mehreren Items
  mehrere_isil       das Item hat mehrere ISIL mit verschiedenen Standorten
  nicht_im_register  keine der ISIL ist (aktiv) im Verzeichnis
  ohne_adresse       Registereintrag ohne Standortadresse
  nicht_physisch     alle Klassen (P31) sind nicht physisch (Unterklasse von VIRTUAL_ROOTS: Datenbank,
                     Normdatei, Katalog, Website, virtuelle Bibliothek, Projekt …), z. B. GND Q36578
  sitz_p159          das Item hat P159 (Sitz) mit Ortsangaben als Qualifikator (P625, P6375, P281;
                     z. B. Q27302 mit zwei Standorten) – auf Nutzerwunsch kein Ort nachgetragen

Sitz (P159) befüllen (auf Nutzerwunsch, nur bei verlässlicher Angabe):
  - P159 ohne Ortsqualifikator: Liegt genau eine (nicht beendete) P159-Aussage in der Gemeinde des
    Standorts (Wert = Gemeinde oder darin, z. B. Gebäude, Ortsteil), bekommt sie P625/P6375/P281 als
    Qualifikator; die Hauptaussagen werden dann nicht ergänzt (Status `am_sitz`), wie bei Q27302.
    Sonst (P159 = Land, Landkreis, anderer Ort) bleibt es bei den Hauptaussagen.
  - mehrere ISIL mit verschiedenen Standorten: je Standort eine P159-Aussage (Gemeinde + Qualifikatoren),
    immer auskommentiert (`pruefen`). Zwei Standorte in derselben Gemeinde legt QuickStatements an
    eine Aussage zusammen – Hinweis, von Hand anlegen.
Nur ein Teil der Klassen nicht physisch (z. B. Bibliotheksverbund + Verbundkatalog, Archiv + Datenbank):
Vorschläge nur auskommentiert. Name des Items passt kaum zum Registernamen (Ähnlichkeit < 0,5, wie `vorhanden_pruefen` im
Registerabgleich): Vorschläge nur auskommentiert (`pruefen`).

Ortsprobe (die Registerkoordinaten sind geokodiert und vereinzelt um Hunderte km falsch, z. B. ein
gleichnamiger Ort in einem anderen Land; der Ortsname kann eine gleichnamige Gemeinde treffen,
„Auerbach“ statt „Auerbach in der Oberpfalz“): Bezugspunkt ist die Gemeinde (sonst die vorhandene
P131 des Items). Liegt der Registerpunkt mehr als 25 km davon entfernt, wird eine neue P625 nur
auskommentiert vorgeschlagen; eine neue P131 über den Ortsnamen braucht einen passenden Registerpunkt
(über den AGS ist sie eindeutig und bleibt direkt).

Property-Status:
  neu / pruefen      fehlt in Wikidata → QuickStatement (pruefen: auskommentiert, Name passt kaum)
  vorhanden          stimmt (P625 < 1 km; P131 gleich oder feiner, z. B. Ortsteil der Gemeinde)
  abweichend         P625 1–10 km; P131 andere Gemeinde; P281/PLZ in P6375 anders → Bericht
  weit               P625 > 10 km → Bericht (wahrscheinlich falsch)
  groeber            P131 ist eine übergeordnete Einheit der Gemeinde (z. B. Landkreis) → Bericht
  abgelehnt          derselbe Wert steht in Wikidata mit Rang „veraltet“ → Bericht
  ungeklaert         P131: Gemeinde nicht eindeutig bestimmbar
  keine_quelle       das Register hat keinen Wert
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field

PROPS = ("P625", "P131", "P6375", "P281")
NEAR_KM, FAR_KM, SAME_SITE_KM = 1.0, 10.0, 0.05
PLAUSIBLE_KM = 25.0  # Registerpunkt höchstens so weit vom Gemeindepunkt (Wikidata P625), sonst Handprüfung
NAME_MIN = 0.5
SOURCE_ITEM = "Q28657655"  # ISIL Datei und Sigelverzeichnis

# Item-Status
TEIL, ISIL_MEHRDEUTIG, MEHRERE_ISIL = "teileinrichtung", "isil_mehrdeutig", "mehrere_isil"
NICHT_IM_REGISTER, OHNE_ADRESSE, BEARBEITET = "nicht_im_register", "ohne_adresse", "bearbeitet"
SITZ = "sitz_p159"
NICHT_PHYSISCH = "nicht_physisch"
# Klassen ohne physischen Ort: Items, deren P31 nur aus Unterklassen davon besteht, bekommen keinen Ort
VIRTUAL_ROOTS = (
    "Q1172284",   # Datensatz (Datenbank, Normdatei, Katalog, Thesaurus …)
    "Q8513",      # Datenbank
    "Q36524",     # Normdatei
    "Q2352616",   # Katalog
    "Q35127",     # Website
    "Q186165",    # Webportal
    "Q1224870",   # virtuelle Bibliothek
    "Q212805",    # digitale Bibliothek
    "Q1225034",   # virtuelles Museum
    "Q60474998",  # digitalisierte Sammlung
    "Q116485604",  # Fachinformationsdienst
    "Q170584",    # Projekt
    "Q7397",      # Software
)
SEAT_QUALIFIERS = ("P625", "P6375", "P281")
# Property-Status
NEU, PRUEFEN, VORHANDEN, ABWEICHEND, WEIT = "neu", "pruefen", "vorhanden", "abweichend", "weit"
GROEBER, ABGELEHNT, UNGEKLAERT, KEINE_QUELLE = "groeber", "abgelehnt", "ungeklaert", "keine_quelle"
AM_SITZ = "am_sitz"  # fehlt als Hauptaussage, wird als Qualifikator an P159 ergänzt

# Bundesland (ISIL 032P $f) → Länderschlüssel = erste zwei Ziffern des AGS
LAND_CODES = {
    "Schleswig-Holstein": "01", "Hamburg": "02", "Niedersachsen": "03", "Bremen": "04",
    "Nordrhein-Westfalen": "05", "Hessen": "06", "Rheinland-Pfalz": "07", "Baden-Württemberg": "08",
    "Bayern": "09", "Saarland": "10", "Berlin": "11", "Brandenburg": "12", "Mecklenburg-Vorpommern": "13",
    "Sachsen": "14", "Sachsen-Anhalt": "15", "Thüringen": "16",
}


@dataclass
class Site:
    """Standort laut ISIL-Verzeichnis."""

    isil: str
    name: str
    alt_names: list[str] = field(default_factory=list)
    street: str = ""
    postal_code: str = ""
    city: str = ""
    state: str = ""
    lat: float | None = None
    lon: float | None = None
    ags: str = ""
    parent: str = ""

    @property
    def address(self) -> str:
        """P6375-Text 'Straße Nr., PLZ Ort' nach der Konvention in Wikidata (siehe norm_address), sonst ''."""
        if not (self.street and self.postal_code and self.city):
            return ""
        return f"{norm_address(self.street)}, {self.postal_code} {self.city.strip()}"


def norm_address(street: str) -> str:
    """Schreibweise wie bei den vorhandenen P6375 deutscher Einrichtungen (28.11.2026: 93 % „Straße Nr.,
    PLZ Ort“, Straßennamen fast immer ausgeschrieben): 'Pontstr.13' → 'Pontstraße 13',
    'Königin-Luise-Str. 6-8' → 'Königin-Luise-Straße 6-8', 'Marktpl. 1' → 'Marktplatz 1'.
    Sonst bleibt die Schreibweise des Registers (z. B. 'Schloßstraße', '2b')."""
    s = re.sub(r"(?<=[a-zäöüß])str\.", "straße", street)
    s = re.sub(r"\bStr\.", "Straße", s)
    s = re.sub(r"(?<=[a-zäöüß])pl\.", "platz", s)
    s = re.sub(r"\bPl\.", "Platz", s)
    s = re.sub(r"(straße|Straße|platz|Platz)(?=\d)", r"\1 ", s)
    return re.sub(r"\s+", " ", s).strip()


def site_from_record(r) -> Site:
    return Site(r.value, r.name, list(r.alt_names), r.street, r.postal_code, r.site_city or r.city, r.state,
                r.lat, r.lon, r.ags if re.fullmatch(r"\d{8}", r.ags or "") else "", r.parent)


# --- Hilfen -----------------------------------------------------------------------------
def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Großkreisabstand zweier (lat, lon) in km."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(h)))


def norm_street(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").casefold().replace("ß", "ss"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"strasse\b|str\b\.?", "str", s)
    return re.sub(r"[^a-z0-9]", "", s)


def norm_place(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").casefold().replace("ß", "ss"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s)).strip()


def physical_check(claims: dict, virtual: set[str]) -> tuple[str, str]:
    """(Item-Status oder '', Hinweis): nicht_physisch, wenn alle Klassen virtuell sind; Hinweis, wenn
    nur ein Teil – dann nur auskommentiert. `virtual`: Klassen, die Unterklasse von VIRTUAL_ROOTS sind."""
    classes = [s["value"] for s in claims.get("P31", []) if s.get("rank") != "deprecated" and isinstance(s.get("value"), str)]
    virt = [c for c in classes if c in virtual]
    if not virt:
        return "", ""
    note = "Klasse nicht physisch: " + ", ".join(virt)
    return (NICHT_PHYSISCH, note) if len(virt) == len(classes) else ("", f"teils {note} – Vorschläge nur auskommentiert")


def seat_with_location(claims: dict) -> str:
    """Hinweis, wenn P159 (Sitz) Ortsangaben als Qualifikator trägt, sonst ''."""
    seats = [f"{st['value']} ({', '.join(x for x in st.get('qual_props', []) if x in SEAT_QUALIFIERS)})"
             for st in claims.get("P159", []) if st.get("rank") != "deprecated"
             and any(x in SEAT_QUALIFIERS for x in st.get("qual_props", []))]
    return "Ort am Sitz P159: " + "; ".join(seats) if seats else ""


def same_site(a: Site, b: Site) -> bool:
    if a.street and b.street and a.postal_code and a.postal_code == b.postal_code \
            and norm_street(a.street) == norm_street(b.street):
        return True
    if None not in (a.lat, a.lon, b.lat, b.lon):
        return distance_km((a.lat, a.lon), (b.lat, b.lon)) < SAME_SITE_KM
    return False


def parent_of(site: Site, sites: dict[str, Site]) -> Site | None:
    """Haupteinrichtung: 029R $e, sonst ISIL-Form '<Präfix>-<n>-<Teil>' → '<Präfix>-<n>' (wenn im Register)."""
    if site.parent and site.parent.upper() != site.isil.upper():
        return sites.get(site.parent.upper())
    m = re.fullmatch(r"(DE-[A-Za-z0-9]+)-[A-Za-z0-9]+", site.isil)
    return sites.get(m.group(1).upper()) if m else None


def is_sub_at_parent(site: Site, sites: dict[str, Site]) -> bool:
    p = parent_of(site, sites)
    return p is not None and same_site(site, p)


def municipality(site: Site, ags_map: dict[str, list[tuple[str, bool]]],
                 name_index: dict[tuple[str, str], set[str]]) -> tuple[str | None, str]:
    """(Gemeinde-QID, Weg) über AGS → P439, sonst Ortsname im Bundesland (nur eindeutig).
    `ags_map`: AGS → [(QID, aufgelöst)], `name_index`: (Länderschlüssel, Name) → QIDs bestehender Gemeinden."""
    if site.ags:
        hits = ags_map.get(site.ags, [])
        current = [q for q, gone in hits if not gone]
        if len(current) == 1:
            return current[0], "AGS"
        if hits and not current:
            return None, f"Gemeinde zum AGS {site.ags} aufgelöst"
        if len(current) > 1:
            return None, f"AGS {site.ags} an mehreren Items"
    code = LAND_CODES.get(site.state)
    if code and site.city:
        hits = name_index.get((code, norm_place(site.city)), set())
        if len(hits) == 1:
            return next(iter(hits)), "Ortsname"
        if len(hits) > 1:
            return None, f"Ortsname „{site.city}“ mehrdeutig"
    return None, "Gemeinde nicht bestimmbar"


# --- Klassifikation ---------------------------------------------------------------------
@dataclass
class Proposal:
    qid: str
    isil: str
    prop: str
    status: str
    value: str = ""  # QuickStatements-Wert (@lat/lon, Qn, de:"…", "…")
    register: str = ""  # Registerwert lesbar
    wikidata: str = ""  # vorhandene Werte lesbar
    note: str = ""
    km: float | None = None


def _coords(v) -> tuple[float, float] | None:
    if isinstance(v, dict) and "latitude" in v and "longitude" in v:
        return float(v["latitude"]), float(v["longitude"])
    return None


def _text(v) -> str:
    return v.get("text", "") if isinstance(v, dict) else str(v or "")


def _split(sts: list[dict]) -> tuple[list, list]:
    return [s["value"] for s in sts if s.get("rank") != "deprecated"], [s["value"] for s in sts if s.get("rank") == "deprecated"]


def _gap(claims: dict, site: Site, muni: str | None, points: dict) -> tuple[float | None, str]:
    """Ortsprobe: Abstand Registerpunkt ↔ Gemeinde (sonst vorhandene P131) und Hinweis, wenn zu weit."""
    reg = (site.lat, site.lon) if None not in (site.lat, site.lon) else None
    wd131 = [s["value"] for s in claims.get("P131", []) if s.get("rank") != "deprecated"]
    refs = [points[muni]] if muni in points else [points[v] for v in wd131 if isinstance(v, str) and v in points]
    gap = min(distance_km(reg, r) for r in refs) if reg and refs else None
    return gap, (f"Registerpunkt {gap:.0f} km von der Gemeinde entfernt" if gap is not None and gap > PLAUSIBLE_KM else "")


def classify(qid: str, claims: dict[str, list[dict]], site: Site, muni: str | None, muni_note: str,
             ancestors: dict[str, set[str]], held: bool = False,
             points: dict[str, tuple[float, float]] | None = None) -> list[Proposal]:
    """Vier Befunde (P625, P131, P6375, P281) für ein Item und seinen Standort.
    `points`: Koordinaten (Wikidata P625) von Gemeinden und vorhandenen P131-Werten für die Ortsprobe."""
    out = []
    points = points or {}

    def add(prop, status, value="", register="", wikidata="", note="", km=None, hold=""):
        if status == NEU and (held or hold):
            status = PRUEFEN
            note = "; ".join(x for x in (note, hold) if x)
        out.append(Proposal(qid, site.isil, prop, status, value, register, wikidata, note, km))

    reg = (site.lat, site.lon) if None not in (site.lat, site.lon) else None
    gap, suspect_note = _gap(claims, site, muni, points)
    suspect = bool(suspect_note)

    # P625
    cur, dep = _split(claims.get("P625", []))
    pts = [c for c in map(_coords, cur) if c]
    reg_txt = f"{reg[0]:.5f},{reg[1]:.5f}" if reg else ""
    wd_txt = "; ".join(f"{a:.5f},{b:.5f}" for a, b in pts)
    if not pts:
        if not reg:
            add("P625", KEINE_QUELLE)
        elif any(distance_km(reg, c) < SAME_SITE_KM for c in map(_coords, dep) if c):
            add("P625", ABGELEHNT, register=reg_txt, note="Koordinaten stehen mit Rang „veraltet“")
        else:
            add("P625", NEU, f"@{reg[0]}/{reg[1]}", reg_txt, hold=suspect_note)
    elif reg:
        km = min(distance_km(reg, c) for c in pts)
        status = VORHANDEN if km < NEAR_KM else ABWEICHEND if km <= FAR_KM else WEIT
        add("P625", status, register=reg_txt, wikidata=wd_txt, km=round(km, 3),
            note=suspect_note and f"{suspect_note} – Register vermutlich falsch")
    else:
        add("P625", KEINE_QUELLE, wikidata=wd_txt)

    # P131
    cur, dep = _split(claims.get("P131", []))
    if not cur:
        if not muni:
            add("P131", UNGEKLAERT, note=muni_note)
        elif muni in dep:
            add("P131", ABGELEHNT, register=muni, note="Gemeinde steht mit Rang „veraltet“")
        else:
            hold = ""
            if muni_note == "Ortsname":
                hold = (suspect_note and f"{suspect_note} – gleichnamige Gemeinde?") if gap is not None \
                    else "Ortsname ohne Ortsprobe (keine Koordinaten)"
            add("P131", NEU, muni, muni, note=f"über {muni_note}", hold=hold)
    elif not muni:
        add("P131", UNGEKLAERT, wikidata=", ".join(cur), note=muni_note)
    elif muni in cur or any(muni in ancestors.get(w, set()) for w in cur):
        add("P131", VORHANDEN, register=muni, wikidata=", ".join(cur),
            note="" if muni in cur else "Wikidata feiner (z. B. Ortsteil)")
    elif any(w in ancestors.get(muni, set()) for w in cur):
        add("P131", GROEBER, register=muni, wikidata=", ".join(cur), note=f"über {muni_note}")
    else:
        add("P131", ABWEICHEND, register=muni, wikidata=", ".join(cur), note=f"über {muni_note}")

    # P6375
    cur, dep = _split(claims.get("P6375", []))
    texts = [_text(v) for v in cur]
    if not texts:
        if not site.address:
            add("P6375", KEINE_QUELLE)
        elif any(norm_street(_text(v)) == norm_street(site.address) for v in dep):
            add("P6375", ABGELEHNT, register=site.address, note="Adresse steht mit Rang „veraltet“")
        else:
            add("P6375", NEU, f'de:"{site.address}"', site.address)
    elif site.postal_code and not any(site.postal_code in t for t in texts) and \
            any(re.search(r"\b\d{5}\b", t) for t in texts):
        add("P6375", ABWEICHEND, register=site.address, wikidata=" | ".join(texts), note="PLZ abweichend")
    else:
        add("P6375", VORHANDEN if site.address else KEINE_QUELLE, register=site.address, wikidata=" | ".join(texts))

    # P281
    cur, dep = _split(claims.get("P281", []))
    codes = [str(v).strip() for v in cur]
    if not codes:
        if not re.fullmatch(r"\d{5}", site.postal_code):
            add("P281", KEINE_QUELLE)
        elif site.postal_code in [str(v).strip() for v in dep]:
            add("P281", ABGELEHNT, register=site.postal_code, note="PLZ steht mit Rang „veraltet“")
        else:
            add("P281", NEU, f'"{site.postal_code}"', site.postal_code)
    elif site.postal_code:
        add("P281", VORHANDEN if site.postal_code in codes else ABWEICHEND,
            register=site.postal_code, wikidata=", ".join(codes))
    else:
        add("P281", KEINE_QUELLE, wikidata=", ".join(codes))
    return out


def seat_qualifiers(site: Site) -> str:
    """Ortsangaben des Standorts als QuickStatements-Qualifikatoren (P625, P6375, P281)."""
    parts = []
    if None not in (site.lat, site.lon):
        parts += ["P625", f"@{site.lat}/{site.lon}"]
    if site.address:
        parts += ["P6375", f'de:"{site.address}"']
    if re.fullmatch(r"\d{5}", site.postal_code or ""):
        parts += ["P281", f'"{site.postal_code}"']
    return "|".join(parts)


def _open_seats(claims: dict) -> list[dict]:
    return [s for s in claims.get("P159", []) if s.get("rank") != "deprecated"
            and "P582" not in s.get("qual_props", []) and isinstance(s.get("value"), str)]


def seat_fill(qid: str, claims: dict, site: Site, muni: str | None, muni_note: str,
              ancestors: dict[str, set[str]], held: bool = False,
              points: dict[str, tuple[float, float]] | None = None) -> Proposal | None:
    """P159 ohne Ortsqualifikator (Fall sitz_p159 vorher ausgeschlossen): Qualifikatoren an die eine
    Aussage, deren Wert die Gemeinde des Standorts ist oder darin liegt. None ohne P159."""
    seats = _open_seats(claims)
    if not seats:
        return None
    vals = [s["value"] for s in seats]
    wd = ", ".join(vals)
    quals = seat_qualifiers(site)
    if not quals:
        return Proposal(qid, site.isil, "P159", KEINE_QUELLE, wikidata=wd)
    if not muni:
        return Proposal(qid, site.isil, "P159", UNGEKLAERT, wikidata=wd, note=muni_note)
    match = sorted({v for v in vals if v == muni or muni in ancestors.get(v, set())})
    if len(match) != 1 or vals.count(match[0]) > 1:
        note = "mehrere passende P159-Aussagen" if match else "kein P159-Wert in der Gemeinde (z. B. Land, Kreis)"
        return Proposal(qid, site.isil, "P159", ABWEICHEND, register=muni, wikidata=wd, note=note)
    _, suspect = _gap(claims, site, muni, points or {})
    status = PRUEFEN if held or suspect else NEU
    note = "; ".join(x for x in ("" if match[0] == muni else "P159 feiner als die Gemeinde", suspect) if x)
    return Proposal(qid, site.isil, "P159", status, f"{match[0]}|{quals}", quals.replace("|", " "), wd, note)


def seat_new(qid: str, claims: dict, located: list[tuple[Site, str | None, str]],
             points: dict[str, tuple[float, float]] | None = None) -> list[Proposal]:
    """Mehrere Standorte (verschiedene ISIL): je Standort eine P159-Aussage, immer auskommentiert.
    `located`: (Standort, Gemeinde, Weg) je ISIL."""
    wd = ", ".join(s["value"] for s in _open_seats(claims))
    out = []
    for site, muni, muni_note in located:
        quals = seat_qualifiers(site)
        if not muni:
            out.append(Proposal(qid, site.isil, "P159", UNGEKLAERT, wikidata=wd, note=muni_note))
            continue
        if not quals:
            out.append(Proposal(qid, site.isil, "P159", KEINE_QUELLE, register=muni, wikidata=wd))
            continue
        others = [o.isil for o, m, _ in located if m == muni and o is not site]
        notes = [f"mehrere Standorte ({', '.join(o.isil for o, _, _ in located)})", _gap(claims, site, muni, points or {})[1]]
        if others:
            notes.append(f"gleiche Gemeinde wie {', '.join(others)} – QuickStatements legt beide an eine Aussage, von Hand anlegen")
        if wd:
            notes.append(f"P159 vorhanden: {wd}")
        out.append(Proposal(qid, site.isil, "P159", PRUEFEN, f"{muni}|{quals}", f"{muni} {quals.replace('|', ' ')}",
                            wd, "; ".join(x for x in notes if x)))
    return out


def _qs_value(dv: dict) -> str | None:
    v, t = dv.get("value"), dv.get("type")
    if t == "wikibase-entityid":
        return v.get("id")
    if t == "string":
        return f'"{v}"' if '"' not in v else None
    if t == "monolingualtext":
        return f'{v["language"]}:"{v["text"]}"' if '"' not in v["text"] else None
    if t == "globecoordinate":
        return f"@{v['latitude']}/{v['longitude']}"
    return None


def _is_own_ref(ref: dict) -> bool:
    """Fundstelle wie von qs_line geschrieben: S248 ISIL-Verzeichnis + S791 ISIL."""
    snaks = ref.get("snaks", {})
    return "P791" in snaks and any(x.get("datavalue", {}).get("value", {}).get("id") == SOURCE_ITEM
                                   for x in snaks.get("P248", []))


def own_statements(entity: dict) -> list[tuple[str, str, str]]:
    """Ortsaussagen (PROPS), deren einzige Fundstelle die eigene ist, als (Property, QS-Wert, Text) –
    zum Löschen, z. B. an nicht physischen Items. Aussagen mit weiteren Fundstellen bleiben."""
    out = []
    for prop in PROPS:
        for st in entity.get("claims", {}).get(prop, []):
            refs = st.get("references", [])
            if len(refs) == 1 and _is_own_ref(refs[0]) and not st.get("qualifiers"):
                v = _qs_value(st["mainsnak"].get("datavalue", {}))
                if v:
                    out.append((prop, v, refs[0]["snaks"]["P791"][0]["datavalue"]["value"]))
    return out


def qs_line(p: Proposal, date: str) -> str:
    return (f'{p.qid}|{p.prop}|{p.value}|S248|{SOURCE_ITEM}|S791|"{p.isil}"'
            f"|S813|+{date}T00:00:00Z/11")
