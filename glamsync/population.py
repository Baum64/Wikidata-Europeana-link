"""Einwohnerzahlen (P1082) für Gemeinden in Deutschland und Österreich – nur QuickStatements-Entwürfe.

Quellen
  DE  Destatis, Gemeindeverzeichnis, Jahresauszüge (xlsx): Bevölkerung am 31.12. seit 1975 (bis 1989
      früheres Bundesgebiet), Gebietsstand des jeweiligen Jahres; Schlüssel P439 (AGS). Ältere Auszüge
      (1950–1973) haben Schlüssel vor den Gebietsreformen und wiederholen wenige Stände (Volkszählungen
      1950/1961/1970, Fortschreibung 1953/1956): Zuordnung über Land, Gemeindename und Kreis.
  AT  Statistik Austria (data.statistik.gv.at, CC BY 4.0): Bevölkerung zu Jahresbeginn seit 2002 und
      Volkszählungen 1869–2011, beides auf heutigem Gebietsstand; Schlüssel P964.

Vorgeschlagen werden nur Jahre, zu denen am Item noch keine Aussage steht. Abweichende Werte
kommen in den Prüfbericht. Männer/Frauen (wo die Quelle sie führt) stehen als Qualifikatoren P1540/P1539
an der P1082-Aussage – der Hauptwert bleibt die Gesamtzahl; vorhandene Aussagen mit gleichem Wert und
Stichtag bekommen sie in einer eigenen Ergänzungsdatei. Rechenlogik ohne Netz (getestet), Abrufe in den Klassen unten.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import config

log = logging.getLogger(__name__)

GV_URL = ("https://www.destatis.de/DE/Themen/Laender-Regionen/Regionales/Gemeindeverzeichnis/"
          "Administrativ/Archiv/GVAuszugJ/3112{year}_Auszug_GV.xlsx?__blob=publicationFile")
GV_FIRST_YEAR = 1975     # ab hier Stichtag 31.12. des Jahres
GV_SAFE_KEYS_YEAR = 1990 # davor kann eine heutige AGS eine andere Gemeinde meinen → Name muss passen
GV_OLD = {  # Auszug → (Stichtag der Bevölkerung, P459); spätere Auszüge wiederholen diese Stände
    1950: ("1950-09-13", "Q39825"),
    1953: ("1953-12-31", "Q52679562"),
    1956: ("1956-09-25", "Q52679562"),
    1961: ("1961-06-06", "Q39825"),
    1971: ("1970-05-27", "Q39825"),  # Auszüge 1969/1970 fehlen; Gebietsstand 31.12.1971
}
GV_OLD_LAND = {  # abweichender Stand für ein Land: (Auszug, Land) → (Stichtag, P459)
    (1956, "Saarland"): ("1956-12-31", "Q52679562"),  # Kopf: „25.09.1956 / SL 31.12.1956“; Saarland erst ab 1957 BRD
}
OLD_AREA_RATIO = 0.7     # Fläche damals < 70 % der von 1977 → Hinweis „Gebiet deutlich kleiner“
AT_DATA = "https://data.statistik.gv.at/data/{name}.csv"
AT_META = "https://data.statistik.gv.at/web/meta.jsp?dataset={name}"
AT_YEARLY = "OGD_bevstandjbab2002_BevStand_{year}"
AT_YEARLY_FIRST = 2002
AT_CENSUS = "OGD_f0743_VZ_HIS_GEM_3"
VIENNA = "90001"

Q_UPDATE = "Q52679562"  # statistische Fortschreibung
Q_CENSUS = "Q39825"     # Volkszählung
MALE, FEMALE = "P1540", "P1539"
AREA_JUMP = 0.01        # relative Flächenänderung, ab der auf eine Gebietsänderung hingewiesen wird
POPULATION_JUMP = 0.05  # relative Änderung zum Vorjahr, ab der auf einen Sprung hingewiesen wird


@dataclass
class SourceValue:
    date: str               # JJJJ-MM-TT, bei Volkszählungen mit Jahresgenauigkeit JJJJ
    precision: int          # 11 = Tag, 9 = Jahr
    value: int
    url: str
    method: str = ""        # P459
    stated_in: str = ""     # P248
    area: float | None = None
    name: str = ""
    male: int | None = None
    female: int | None = None
    note: str = ""          # Hinweis für die Entwurfsdatei
    by_name: bool = False   # über Land, Gemeindename und Kreis zugeordnet (nicht über die AGS)

    @property
    def year(self) -> str:
        return self.date[:4]

    @property
    def sexes(self) -> tuple[int, int] | None:
        """(Männer, Frauen), nur wenn beide da sind und sich zur Gesamtzahl addieren."""
        if self.male is None or self.female is None or self.male + self.female != self.value:
            return None
        return self.male, self.female


@dataclass
class Statement:
    value: int
    date: str | None        # JJJJ-MM-TT aus P585
    precision: int | None
    rank: str = "normal"
    part: bool = False      # mit P518: gilt nur für einen Teil
    male: int | None = None
    female: int | None = None
    urls: tuple[str, ...] = ()  # P854 der Fundstellen

    @property
    def year(self) -> str | None:
        return self.date[:4] if self.date else None


@dataclass
class Comparison:
    new: list[SourceValue] = field(default_factory=list)
    present: list[tuple[SourceValue, Statement]] = field(default_factory=list)
    manual: list[SourceValue] = field(default_factory=list)  # fehlt, aber per QuickStatements nicht anlegbar
    review: list[tuple[SourceValue | None, Statement | None, str]] = field(default_factory=list)


# --- Abgleich (ohne Netz) ---------------------------------------------------------
def _same_day(st: Statement, src: SourceValue) -> bool:
    if st.precision is None or st.precision <= 9 or src.precision <= 9:
        return st.year == src.year
    try:
        a, b = dt.date.fromisoformat(st.date), dt.date.fromisoformat(src.date)
    except ValueError:  # z. B. 2001-00-00
        return st.year == src.year
    return abs((a - b).days) <= 1


def _turn_of_year(st: Statement) -> bool:
    return (st.precision or 0) > 9 and st.date[5:] in ("01-01", "12-31")


def compare(source: list[SourceValue], statements: list[Statement]) -> Comparison:
    """Ein Jahr gilt als vorhanden, sobald irgendeine Aussage (auch anderer Stichtag) darin liegt.
    Je Jahr höchstens ein Vorschlag; Stichtagswerte gehen Volkszählungen vor.

    QuickStatements V1 legt keine zweite Aussage mit gleichem Wert an, sondern hängt P585 und
    Fundstelle an die vorhandene. Kommt ein Wert schon am Item oder in einem früheren Vorschlag
    vor, steht das Jahr deshalb in `manual` (von Hand anlegen) und nicht in `new`."""
    res = Comparison()
    whole = [s for s in statements if not s.part]
    for s in statements:
        if s.part:
            res.review.append((None, s, "Aussage mit P518 (nur ein Teil) – beim Abgleich nicht gezählt"))
        elif not s.date:
            res.review.append((None, s, "Aussage ohne P585"))
    by_value = {v.value: v for v in source}
    taken: set[str] = set()
    used = {s.value: f"Aussage zum {s.date or 'ohne Datum'}" for s in statements}
    for src in sorted(source, key=lambda v: (-v.precision, v.date)):
        exact = [s for s in whole if s.date and _same_day(s, src)]
        for s in exact:
            if s.value == src.value:
                res.present.append((src, s))
            elif src.precision <= 9 and _turn_of_year(s):  # Volkszählungen liegen nie am Jahreswechsel
                res.present.append((src, s))
                res.review.append((src, s, "anderer Stichtag im selben Jahr; kein Vorschlag"))
            elif (s.precision or 0) <= 9 < src.precision:  # z. B. Zensus 2011 nur als „2011“ eingetragen
                res.present.append((src, s))
                res.review.append((src, s, "anderer Stichtag im selben Jahr (Wikidata nur Jahresangabe, "
                                           "vermutlich Zählung); kein Vorschlag"))
            else:
                res.review.append((src, s, "Abweichung; kein Vorschlag"))
        if exact:
            continue
        other = [s for s in whole if s.year == src.year]
        if other:
            res.present.append((src, other[0]))
            hint = "anderer Stichtag im selben Jahr; kein Vorschlag"
            twin = by_value.get(other[0].value)
            if twin and twin.date != src.date:
                hint += f"; Wert = Quelle zum {twin.date} – Datum vermutlich Gebietsstand statt Stichtag"
            res.review.append((src, other[0], hint))
        elif src.year not in taken:
            taken.add(src.year)
            if src.value in used:
                res.manual.append(src)
                res.review.append((src, None, f"fehlt, gleicher Wert wie {used[src.value]}: QuickStatements "
                                              "würde zusammenführen – von Hand anlegen"))
            else:
                used[src.value] = f"Vorschlag zum {src.date}"
                res.new.append(src)
    res.new.sort(key=lambda v: v.date)
    res.manual.sort(key=lambda v: v.date)
    return res


def sex_additions(res: Comparison, statements: list[Statement]) -> tuple[list[tuple[SourceValue, Statement]],
                                                                       list[tuple[SourceValue, Statement, str]]]:
    """Vorhandene Aussagen (gleicher Wert, gleicher Stichtag), denen P1540/P1539 fehlen.

    QuickStatements V1 hängt Qualifikatoren an die erste Aussage mit gleichem Wert; deshalb nur, wenn der
    Wert am Item genau einmal vorkommt. Abweichende vorhandene Qualifikatoren kommen in den Prüfbericht."""
    count: dict[int, int] = {}
    for s in statements:
        count[s.value] = count.get(s.value, 0) + 1
    add, review, seen = [], [], set()
    for src, st in res.present:
        sexes = src.sexes
        if not sexes or st.value != src.value or not st.date or not _same_day(st, src) or id(st) in seen:
            continue
        seen.add(id(st))
        if st.male is not None or st.female is not None:
            if (st.male, st.female) != sexes:
                review.append((src, st, f"Männer/Frauen weichen ab: Wikidata {st.male}/{st.female}, "
                                        f"Quelle {sexes[0]}/{sexes[1]}"))
        elif count[st.value] > 1:
            review.append((src, st, "Männer/Frauen fehlen, Wert kommt mehrfach vor – von Hand ergänzen"))
        else:
            add.append((src, st))
    add.sort(key=lambda x: x[0].date)
    return add, review


def spread(new: list[SourceValue], statements: list[Statement], gap: int
           ) -> tuple[list[SourceValue], list[SourceValue]]:
    """Nur Jahre mit mindestens `gap` Jahren Abstand zu allen Einträgen – vorhandenen Aussagen und schon
    gewählten Vorschlägen –, chronologisch von vorn. Rückgabe (vorschlagen, zurückgestellt)."""
    taken = {int(s.year) for s in statements if s.year and s.rank != "deprecated"}
    keep, later = [], []
    for v in sorted(new, key=lambda v: v.date):
        if all(abs(int(v.year) - t) >= gap for t in taken):
            keep.append(v)
            taken.add(int(v.year))
        else:
            later.append(v)
    return keep, later


def jumps(source: list[SourceValue]) -> list[str]:
    """Hinweise auf Gebietsänderungen (Fläche) und Sprünge in den Stichtagswerten."""
    out: list[str] = []
    prev = None
    for v in sorted((v for v in source if v.precision == 11), key=lambda v: v.date):
        if prev:
            notes = []
            if v.area and prev.area and abs(v.area - prev.area) / prev.area > AREA_JUMP:
                notes.append(f"Fläche {prev.area} → {v.area} km² (Gebietsänderung)")
            if prev.value and abs(v.value - prev.value) / prev.value > POPULATION_JUMP:
                notes.append(f"Einwohner {prev.value} → {v.value}")
            if prev.name and v.name and _plain(prev.name) != _plain(v.name):
                notes.append(f"Name {prev.name!r} → {v.name!r}")
            if notes:
                out.append(f"{prev.year} → {v.year}: " + "; ".join(notes))
        prev = v
    return out


def _plain(name: str) -> str:
    """Name ohne Zusätze; ältere Verzeichnisse schreiben „Harzburg, Bad, Stadt“ für „Bad Harzburg“."""
    name = re.sub(r"\s+", " ", str(name).replace("\xa0", " ")).strip()
    m = re.match(r"([^,]+), Bad\b", name)
    if m:
        name = "Bad " + m.group(1)
    part = re.search(r"\((West|Ost)\)", name)  # Berlin (West) ist nicht Berlin
    name = re.split(r"[,(]", name)[0].strip().casefold()
    name = re.sub(r"^st\. ?", "sankt ", name)
    return f"{name} ({part.group(1).casefold()})" if part else name


def name_variants(name: str) -> list[str]:
    """Heutiger Name und frühere Formen ohne Kurort-/Unterscheidungszusatz
    (Bad Fallingbostel → Fallingbostel, Hann. Münden → Münden, Dissen am Teutoburger Wald → Dissen)."""
    base = _plain(name)
    out = [base]
    short = re.sub(r"^(bad|hann\.|hannoversch) ", "", base)
    short = re.sub(r"(/.*| (am|an der|in der|in|im|bei|ob der) .*)$", "", short)
    if short != base and short:
        out.append(short)
    return out


def qs_line(qid: str, v: SourceValue, retrieved: str) -> str:
    """Entwurfszeile: '#' direkt vor der QID; Freigeben heißt, das Zeichen löschen."""
    date = f"+{v.date}T00:00:00Z/11" if v.precision == 11 else f"+{v.year}-00-00T00:00:00Z/9"
    cols = [f"#{qid}", "P1082", str(v.value), "P585", date]
    if v.method:
        cols += ["P459", v.method]
    if v.sexes:
        cols += [MALE, str(v.sexes[0]), FEMALE, str(v.sexes[1])]
    if v.stated_in:
        cols += ["S248", v.stated_in]
    cols += ["S854", f'"{v.url}"', "S813", f"+{retrieved}T00:00:00Z/11"]
    return "\t".join(cols)


def qs_sex_line(qid: str, v: SourceValue, st: Statement, retrieved: str) -> str:
    """Ergänzt P1540/P1539 an der vorhandenen Aussage mit dem Wert v.value (QuickStatements V1 sucht sie
    über den Wert). Die Fundstelle kommt nur dazu, wenn die Aussage sie noch nicht trägt."""
    cols = [f"#{qid}", "P1082", str(v.value), MALE, str(v.sexes[0]), FEMALE, str(v.sexes[1])]
    if v.url not in st.urls:
        if v.stated_in:
            cols += ["S248", v.stated_in]
        cols += ["S854", f'"{v.url}"', "S813", f"+{retrieved}T00:00:00Z/11"]
    return "\t".join(cols)


def _amount(quals: dict, prop: str) -> int | None:
    return next((int(float(q["datavalue"]["value"]["amount"])) for q in quals.get(prop, []) if "datavalue" in q),
                None)


def released_lines(paths) -> set[tuple[str, int, str]]:
    """Freigegebene Zeilen (ohne '#') aus frei-Dateien → {(QID, Wert, Stichtag JJJJ-MM-TT oder '')}.
    Ohne P585 (Ergänzung Männer/Frauen) ist der Stichtag ''."""
    out = set()
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            cols = line.split("\t")
            if len(cols) < 3 or not cols[0].startswith("Q") or cols[1] != "P1082":
                continue
            date = ""
            if "P585" in cols[3:]:
                t = cols[cols.index("P585", 3) + 1]
                date = t[1:11] if t.endswith("/11") else t[1:5]
            out.add((cols[0], int(cols[2]), date))
    return out


def parse_statements(claims: list[dict]) -> list[Statement]:
    out = []
    for c in claims:
        value = c["mainsnak"].get("datavalue", {}).get("value")
        if not value:
            continue
        quals = c.get("qualifiers", {})
        t = next((q["datavalue"]["value"] for q in quals.get("P585", []) if "datavalue" in q), None)
        urls = tuple(s["datavalue"]["value"] for ref in c.get("references", [])
                     for s in ref.get("snaks", {}).get("P854", []) if "datavalue" in s)
        out.append(Statement(int(float(value["amount"])), t["time"][1:11] if t else None,
                             t["precision"] if t else None, c.get("rank", "normal"), "P518" in quals,
                             _amount(quals, MALE), _amount(quals, FEMALE), urls))
    return out


# --- Quellen ----------------------------------------------------------------------
def download(session, url: str, path: Path, refresh: bool = False) -> Path | None:
    """Lädt eine Datei nach `path` (vorhandene wird behalten); None bei HTTP 404."""
    if path.is_file() and not refresh:
        return path
    for attempt in range(3):
        time.sleep(0.5 + 5 * attempt)
        try:
            r = session.get(url, timeout=300)
        except OSError as exc:  # requests-Fehler sind OSError
            if attempt == 2:
                raise
            log.warning("%s: %s – neuer Versuch", url, exc.__class__.__name__)
            continue
        if r.status_code == 404:
            return None
        r.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.with_suffix(path.suffix + ".tmp").write_bytes(r.content)
        path.with_suffix(path.suffix + ".tmp").replace(path)
        return path
    return None


def gv_reference_date_ok(head: list[tuple], year: int) -> bool:
    """Steht im Kopf (Zeile 5) der Bevölkerungsstand zum 31.12. des Jahres? (Ältere Auszüge führen
    Volkszählungsstände, 1987 mit irreführendem Titel.)"""
    want = f"31.12.{year}"
    return any(want in str(x) or (isinstance(x, dt.datetime) and x.date() == dt.date(year, 12, 31))
               for x in head[4][1:] if x is not None and "Gebietsstand" not in str(x))


def gv_old_date_ok(head: list[tuple], date: str) -> bool:
    """Steht der Stichtag (JJJJ-MM-TT) im Titel oder im Kopf eines älteren Auszugs?"""
    d = dt.date.fromisoformat(date)
    want = d.strftime("%d.%m.%Y")
    title = str(head[0][0] or "")
    cells = [title.split("Bevölkerung", 1)[1]] if "Bevölkerung" in title else []
    cells += [x for x in head[4] if x is not None and "Gebietsstand" not in str(x)]
    return any(want in str(x) or (isinstance(x, dt.datetime) and x.date() == d) for x in cells)


def _clean(x) -> str:
    return re.sub(r"\s+", " ", str(x or "").replace("\xa0", " ")).strip()


def _kreis_plain(name: str) -> str:
    return _plain(re.sub(r"^(Landkreis|Kreis|Region|Stadtkreis)\s+", "", _clean(name)))


def _gv_layout(head: list[tuple]) -> dict:
    titles = [_clean(x) for x in head[2]]
    sub = [_clean(x) for x in head[3]]
    people = sub.index("insgesamt")
    return {"sub": sub, "people": people,
            "male": people + 1 if sub[people + 1:people + 2] == ["männlich"] else None,
            "female": people + 2 if sub[people + 2:people + 3] == ["weiblich"] else None,
            "area": next(i for i, x in enumerate(titles) if x.startswith("Fläche")),
            "name": next(i for i, x in enumerate(titles) if x.startswith("Gemeindename"))}


def _gv_numbers(r: tuple, lay: dict) -> tuple[int, float | None, str, int | None, int | None]:
    sexes = [int(r[i]) if i is not None and isinstance(r[i], (int, float)) else None
             for i in (lay["male"], lay["female"])]
    area = r[lay["area"]]
    return int(r[lay["people"]]), area if isinstance(area, (int, float)) else None, _clean(r[lay["name"]]), *sexes


def parse_gv_rows(rows, context: dict[str, str] | None = None
                  ) -> dict[str, tuple[int, float | None, str, int | None, int | None]]:
    """Zeilen eines Jahresauszugs → {AGS: (Einwohner, Fläche km², Name, Männer, Frauen)} der Gemeinden
    (Satzart 60). Männer/Frauen stehen in den Spalten rechts neben „insgesamt“. `context` bekommt die
    Namen der Länder (Satzart 10, Schlüssel 2-stellig) und Kreise (Satzart 40, 5-stellig)."""
    rows = iter(rows)
    head = [next(rows) for _ in range(5)]
    lay = _gv_layout(head)
    sub = lay["sub"]
    col = {k: sub.index(k) for k in ("Land", "RB", "Kreis")}
    col["Gem"] = sub.index("Gem") if "Gem" in sub else sub.index("Gemeinde")
    widths = {"Land": 2, "RB": 1, "Kreis": 2, "Gem": 3}

    def key(r, parts):
        return "".join(str(r[col[k]] if r[col[k]] not in (None, "") else 0).strip().zfill(widths[k]) for k in parts)

    out = {}
    for r in rows:
        kind = str(r[0]).strip()
        if context is not None and kind == "10":
            context[key(r, ["Land"])] = _clean(r[lay["name"]])
        elif context is not None and kind == "40":
            context[key(r, ["Land", "RB", "Kreis"])] = _clean(r[lay["name"]])
        if kind != "60" or not isinstance(r[lay["people"]], (int, float)):
            continue
        out[key(r, widths)] = _gv_numbers(r, lay)
    return out


@dataclass
class OldRow:
    land: str
    kreis: str
    numbers: tuple[int, float | None, str, int | None, int | None]

    @property
    def name(self) -> str:
        return self.numbers[2]


def parse_gv_tree(rows) -> list[OldRow]:
    """Älterer Auszug → Gemeinden mit Land- und Kreisnamen (die Schlüssel von damals sind wertlos)."""
    rows = iter(rows)
    lay = _gv_layout([next(rows) for _ in range(5)])
    land = kreis = ""
    out = []
    for r in rows:
        kind = str(r[0]).strip()
        if kind == "10":
            land = _clean(r[lay["name"]])
        elif kind == "40":
            kreis = _clean(r[lay["name"]])
        elif kind == "60" and isinstance(r[lay["people"]], (int, float)):
            out.append(OldRow(land, kreis, _gv_numbers(r, lay)))
    return out


def match_old(rows: list[OldRow], land: str, kreis: str, name: str) -> tuple[OldRow | None, str]:
    """Gemeinde gleichen Namens im selben Land (ohne gemeindefreie Gebiete); bei mehreren entscheidet
    der Kreis (heutiger Kreis oder gleichnamiger Stadtkreis), sonst der Zusatz („Stadt“) hinter dem Komma.
    Rückgabe (Treffer, Grund wenn keiner)."""
    for target in name_variants(name):
        hits = [r for r in rows if r.land == land and target in (_plain(r.name), _plain(r.name).split("/")[0])
                and "gemfr" not in r.name]
        if hits:
            break
    if len(hits) > 1:
        by_kreis = [r for r in hits if _kreis_plain(r.kreis) in (_kreis_plain(kreis), target)]
        by_suffix = [r for r in hits if _suffix(r.name) == _suffix(name)]
        hits = by_kreis if len(by_kreis) == 1 else by_suffix
        if len(hits) != 1:
            return None, "mehrdeutig"
    return (hits[0], "") if hits else (None, "nicht gefunden")


def _suffix(name: str) -> str:
    """„Lehrte, Stadt“ → „stadt“; „Hannover, Landeshauptstadt“ → „landeshauptstadt“."""
    suffix = _clean(name).split(",", 1)[1].strip().casefold() if "," in name else ""
    return "stadt" if "stadt" in suffix else suffix  # Kreisstadt, Landeshauptstadt, Stadt


class Germany:
    def __init__(self, session, directory: Path | None = None, refresh: bool = False,
                 editions: dict[int, str] | None = None) -> None:
        self.session = session
        self.dir = directory or config.DATA_DIR / "einwohner" / "gv"
        self.refresh = refresh
        self.editions = editions or {}  # Jahr → Item der Ausgabe (P248)
        self._years: dict[int, dict] | None = None
        self._context: dict[int, dict[str, str]] = {}
        self._old: dict[int, list[OldRow]] | None = None
        self._trees: dict[int, list[OldRow]] = {}

    def _rows(self, year: int) -> list[tuple] | None:
        import openpyxl
        path = download(self.session, GV_URL.format(year=year), self.dir / f"3112{year}_Auszug_GV.xlsx",
                        self.refresh)
        if not path:
            log.info("Gemeindeverzeichnis %d nicht vorhanden", year)
            return None
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)  # 1987: Formeln
        rows = list(wb[wb.sheetnames[1]].iter_rows(values_only=True))
        wb.close()
        return rows

    def old(self) -> dict[int, list[OldRow]]:
        if self._old is None:
            self._old = {}
            for year, (date, _) in GV_OLD.items():
                rows = self._rows(year)
                if rows is None:
                    continue
                if not gv_old_date_ok(rows[:5], date):
                    log.warning("Gemeindeverzeichnis %d: Stichtag %s nicht im Kopf – übergangen", year, date)
                    continue
                self._old[year] = parse_gv_tree(rows)
                log.info("Gemeindeverzeichnis %d (Stand %s): %d Gemeinden", year, date, len(self._old[year]))
        return self._old

    def _old_series(self, keys: list[str], values: list[SourceValue], notes: list[str]) -> list[SourceValue]:
        """Werte über Land, Namen und Kreis der heutigen Gemeinde: aus den Auszügen 1950–1971 und aus
        späteren Jahren, in denen die heutige AGS fehlt (z. B. Region Hannover vor 2001)."""
        years = self.years()
        latest = next(((y, k) for y in sorted(years, reverse=True) for k in keys if k in years[y]), None)
        if not latest:
            return []
        year, ags = latest
        ctx = self._context.get(year, {})
        land, kreis, name = ctx.get(ags[:2], ""), ctx.get(ags[:5], ""), years[year][ags][2]
        ref_area = next((v.area for v in sorted(values, key=lambda v: v.date) if v.area), None)
        out, failed = [], []
        have = {v.year for v in values}
        sources = [(y, *GV_OLD[y], rows) for y, rows in self.old().items()]
        sources += [(y, f"{y}-12-31", Q_UPDATE, self._trees[y]) for y in years
                    if str(y) not in have and y in self._trees]
        for file_year, date, method, rows in sorted(sources):
            if not any(r.land == land for r in rows):
                continue  # Land nicht im Auszug (Saarland vor 1956)
            hit, why = match_old(rows, land, kreis, name)
            if not hit:
                failed.append(f"{date[:4]} {why}")
                continue
            date, method = GV_OLD_LAND.get((file_year, hit.land), (date, method))
            people, area, old_name, male, female = hit.numbers
            hints = []
            if _plain(old_name) != _plain(name):
                hints.append(f"Name damals {old_name}")
            if _kreis_plain(hit.kreis) not in (_kreis_plain(kreis), _plain(name)):
                hints.append(f"Kreis damals {hit.kreis}")
            if area and ref_area and area / ref_area < OLD_AREA_RATIO:
                hints.append(f"Fläche damals {area} km² (erster Jahreswert {ref_area} km²) – Gebiet deutlich kleiner")
            if file_year == 1971:
                hints.append("Gebietsstand 31.12.1971")
            if file_year >= GV_FIRST_YEAR:
                hints.insert(0, "AGS damals anders")
            out.append(SourceValue(date, 11, people, GV_URL.format(year=file_year), method,
                                   self.editions.get(file_year, ""), area, old_name, male, female,
                                   note="; ".join(hints), by_name=True))
        if failed:
            notes.append("über Kreis und Namen nicht zugeordnet: " + ", ".join(failed))
        return out

    def years(self) -> dict[int, dict]:
        if self._years is None:
            try:
                import openpyxl
            except ImportError as exc:
                raise SystemExit("Für Deutschland wird openpyxl gebraucht: pip install openpyxl") from exc
            self._years = {}
            for year in range(GV_FIRST_YEAR, dt.date.today().year):
                rows = self._rows(year)
                if rows is None:
                    continue
                if not gv_reference_date_ok(rows[:5], year):
                    log.warning("Gemeindeverzeichnis %d: Bevölkerung nicht zum 31.12.%d – übergangen", year, year)
                    continue
                self._context[year] = {}
                self._years[year] = parse_gv_rows(rows, self._context[year])
                self._trees[year] = parse_gv_tree(rows)
                log.info("Gemeindeverzeichnis %d: %d Gemeinden", year, len(self._years[year]))
        return self._years

    def series(self, keys: list[str]) -> tuple[list[SourceValue], list[str]]:
        values, missing, ambiguous, renamed = [], [], [], []
        years = self.years()
        recent = next((years[y][k][2] for y in sorted(years, reverse=True) for k in keys if k in years[y]), None)
        for year, table in sorted(years.items()):
            hits = [table[k] for k in keys if k in table]
            if len(hits) != 1:
                (ambiguous if hits else missing).append(year)
                continue
            people, area, name, male, female = hits[0]
            if year < GV_SAFE_KEYS_YEAR and recent and _plain(name) not in name_variants(recent):
                renamed.append(year)
                continue
            values.append(SourceValue(f"{year}-12-31", 11, people, GV_URL.format(year=year), Q_UPDATE,
                                      self.editions.get(year, ""), area, name, male, female))
        notes = []
        early = [y for y in missing if y < GV_SAFE_KEYS_YEAR]
        if early:
            notes.append(f"AGS vor 1990 nicht im Gemeindeverzeichnis (Schlüssel vor der Gebietsreform): "
                         f"{year_ranges(early)}")
        if len(early) < len(missing):
            notes.append(f"AGS nicht im Gemeindeverzeichnis: {year_ranges([y for y in missing if y >= GV_SAFE_KEYS_YEAR])}")
        values += self._old_series(keys, values, notes)
        if renamed:
            notes.append(f"vor 1990 trägt die AGS einen anderen Namen: {year_ranges(renamed)} – übersprungen")
        if ambiguous:
            notes.append(f"mehrere AGS am Item treffen zugleich: {year_ranges(ambiguous)} – übersprungen")
        have = {v.year for v in values}
        if {"1986", "1987"} <= have:
            notes.append("1986 → 1987: neue Berechnungsgrundlage (Volkszählung 1987)")
        if {"2011", "2012"} <= have:
            notes.append("2011 → 2012: neue Berechnungsgrundlage (Zensus 2011), Sprung ohne Gebietsänderung möglich")
        if {"2023", "2024"} <= have:  # Auszüge 2022/2023 noch auf Basis Zensus 2011
            notes.append("2023 → 2024: neue Berechnungsgrundlage (Zensus 2022)")
        return values, notes


class Austria:
    def __init__(self, session, directory: Path | None = None, refresh: bool = False) -> None:
        self.session = session
        self.dir = directory or config.DATA_DIR / "einwohner" / "at"
        self.refresh = refresh
        self._yearly: dict[int, dict[str, list[int]]] | None = None  # Jahr → GKZ → [Männer, Frauen]
        self._census: list[tuple[str, str, int]] | None = None  # (GKZ, Jahr, Wert)

    def _csv(self, name: str):
        path = download(self.session, AT_DATA.format(name=name), self.dir / f"{name}.csv", self.refresh)
        if not path:
            return None
        return csv.reader(io.StringIO(path.read_text(encoding="utf-8-sig")), delimiter=";")

    def yearly(self) -> dict[int, dict[str, list[int]]]:
        if self._yearly is None:
            self._yearly = {}
            for year in range(AT_YEARLY_FIRST, dt.date.today().year + 1):
                rows = self._csv(AT_YEARLY.format(year=year))
                if rows is None:
                    continue
                totals: dict[str, list[int]] = {}
                head = next(rows)
                key, count, sex = head.index("C-GRGEMAKT-0"), head.index("F-ISIS-1"), head.index("C-C11-0")
                for r in rows:
                    gkz = r[key].rsplit("-", 1)[1]
                    pair = totals.setdefault(gkz, [0, 0])
                    pair[{"C11-1": 0, "C11-2": 1}[r[sex]]] += int(r[count])  # 1 = männlich, 2 = weiblich
                self._yearly[year] = totals
                log.info("Statistik Austria %d: %d Gemeinden/Bezirke", year, len(totals))
        return self._yearly

    def census(self) -> list[tuple[str, str, int]]:
        if self._census is None:
            labels = {r[0]: r[1] for r in self._csv(AT_CENSUS + "_C-H88-0") if len(r) > 1}
            rows = self._csv(AT_CENSUS)
            next(rows)
            self._census = [(r[0].rsplit("-", 1)[1], labels[r[1]][:4], int(r[2])) for r in rows]
        return self._census

    def series(self, keys: list[str]) -> tuple[list[SourceValue], list[str]]:
        def match(code: str) -> bool:
            # Wien ist in den Daten nach Gemeindebezirken (9xxxx) geführt
            return code in keys or (VIENNA in keys and code.startswith("9"))

        values = []
        for year, totals in sorted(self.yearly().items()):
            hit = [pair for code, pair in totals.items() if match(code)]
            if hit:
                name = AT_YEARLY.format(year=year)
                male, female = sum(p[0] for p in hit), sum(p[1] for p in hit)
                values.append(SourceValue(f"{year}-01-01", 11, male + female, AT_META.format(name=name),
                                          male=male, female=female))
        census: dict[str, int] = {}
        for code, year, n in self.census():
            if match(code):
                census[year] = census.get(year, 0) + n
        values += [SourceValue(year, 9, n, AT_META.format(name=AT_CENSUS), Q_CENSUS)
                   for year, n in sorted(census.items())]
        notes = ["Statistik Austria rechnet alle Jahre auf den heutigen Gebietsstand um: Gebietsreformen "
                 "sind nicht als Sprung sichtbar; ältere Werte gelten nicht für das damalige Gemeindegebiet"
                 ] if values else ["GKZ nicht in den Daten"]
        return values, notes


def year_ranges(years: list[int]) -> str:
    out: list[list[int]] = []
    for y in sorted(years):
        if out and y == out[-1][1] + 1:
            out[-1][1] = y
        else:
            out.append([y, y])
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in out)
