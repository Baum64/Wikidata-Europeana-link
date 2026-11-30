"""Einwohnerzahlen (P1082) für Gemeinden in Deutschland und Österreich – nur QuickStatements-Entwürfe.

Quellen
  DE  Destatis, Gemeindeverzeichnis, Jahresauszüge (xlsx): Bevölkerung am 31.12. seit 1990,
      Gebietsstand des jeweiligen Jahres; Schlüssel P439 (AGS).
  AT  Statistik Austria (data.statistik.gv.at, CC BY 4.0): Bevölkerung zu Jahresbeginn seit 2002 und
      Volkszählungen 1869–2011, beides auf heutigem Gebietsstand; Schlüssel P964.

Vorgeschlagen werden nur Jahre, zu denen am Item noch keine Aussage steht. Abweichende Werte
kommen in den Prüfbericht. Rechenlogik ohne Netz (getestet), Abrufe in den Klassen unten.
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
GV_FIRST_YEAR = 1990
AT_DATA = "https://data.statistik.gv.at/data/{name}.csv"
AT_META = "https://data.statistik.gv.at/web/meta.jsp?dataset={name}"
AT_YEARLY = "OGD_bevstandjbab2002_BevStand_{year}"
AT_YEARLY_FIRST = 2002
AT_CENSUS = "OGD_f0743_VZ_HIS_GEM_3"
VIENNA = "90001"

Q_UPDATE = "Q52679562"  # statistische Fortschreibung
Q_CENSUS = "Q39825"     # Volkszählung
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

    @property
    def year(self) -> str:
        return self.date[:4]


@dataclass
class Statement:
    value: int
    date: str | None        # JJJJ-MM-TT aus P585
    precision: int | None
    rank: str = "normal"
    part: bool = False      # mit P518: gilt nur für einen Teil

    @property
    def year(self) -> str | None:
        return self.date[:4] if self.date else None


@dataclass
class Comparison:
    new: list[SourceValue] = field(default_factory=list)
    present: list[tuple[SourceValue, Statement]] = field(default_factory=list)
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
    Je Jahr höchstens ein Vorschlag; Stichtagswerte gehen Volkszählungen vor."""
    res = Comparison()
    whole = [s for s in statements if not s.part]
    for s in statements:
        if s.part:
            res.review.append((None, s, "Aussage mit P518 (nur ein Teil) – beim Abgleich nicht gezählt"))
        elif not s.date:
            res.review.append((None, s, "Aussage ohne P585"))
    by_value = {v.value: v for v in source}
    taken: set[str] = set()
    for src in sorted(source, key=lambda v: (-v.precision, v.date)):
        exact = [s for s in whole if s.date and _same_day(s, src)]
        for s in exact:
            if s.value == src.value:
                res.present.append((src, s))
            elif src.precision <= 9 and _turn_of_year(s):  # Volkszählungen liegen nie am Jahreswechsel
                res.present.append((src, s))
                res.review.append((src, s, "anderer Stichtag im selben Jahr; kein Vorschlag"))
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
            res.new.append(src)
    res.new.sort(key=lambda v: v.date)
    return res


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
    return re.split(r"[,(]", name)[0].strip().casefold()


def qs_line(qid: str, v: SourceValue, retrieved: str) -> str:
    """Entwurfszeile: '#' direkt vor der QID; Freigeben heißt, das Zeichen löschen."""
    date = f"+{v.date}T00:00:00Z/11" if v.precision == 11 else f"+{v.year}-00-00T00:00:00Z/9"
    cols = [f"#{qid}", "P1082", str(v.value), "P585", date]
    if v.method:
        cols += ["P459", v.method]
    if v.stated_in:
        cols += ["S248", v.stated_in]
    cols += ["S854", f'"{v.url}"', "S813", f"+{retrieved}T00:00:00Z/11"]
    return "\t".join(cols)


def parse_statements(claims: list[dict]) -> list[Statement]:
    out = []
    for c in claims:
        value = c["mainsnak"].get("datavalue", {}).get("value")
        if not value:
            continue
        quals = c.get("qualifiers", {})
        t = next((q["datavalue"]["value"] for q in quals.get("P585", []) if "datavalue" in q), None)
        out.append(Statement(int(float(value["amount"])), t["time"][1:11] if t else None,
                             t["precision"] if t else None, c.get("rank", "normal"), "P518" in quals))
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


def parse_gv_rows(rows) -> dict[str, tuple[int, float | None, str]]:
    """Zeilen eines Jahresauszugs → {AGS: (Einwohner, Fläche km², Name)} der Gemeinden (Satzart 60)."""
    rows = iter(rows)
    head = [next(rows) for _ in range(5)]
    titles = [str(x or "").strip() for x in head[2]]
    sub = [str(x or "").strip() for x in head[3]]
    col = {k: sub.index(k) for k in ("Land", "RB", "Kreis")}
    col["Gem"] = sub.index("Gem") if "Gem" in sub else sub.index("Gemeinde")
    people = sub.index("insgesamt")
    area = next(i for i, x in enumerate(titles) if x.startswith("Fläche"))
    name = next(i for i, x in enumerate(titles) if x.startswith("Gemeindename"))
    widths = {"Land": 2, "RB": 1, "Kreis": 2, "Gem": 3}
    out = {}
    for r in rows:
        if str(r[0]).strip() != "60" or not isinstance(r[people], (int, float)):
            continue
        ags = "".join(str(r[col[k]] if r[col[k]] not in (None, "") else 0).strip().zfill(w)
                      for k, w in widths.items())
        out[ags] = (int(r[people]), r[area] if isinstance(r[area], (int, float)) else None, str(r[name]))
    return out


class Germany:
    def __init__(self, session, directory: Path | None = None, refresh: bool = False,
                 editions: dict[int, str] | None = None) -> None:
        self.session = session
        self.dir = directory or config.DATA_DIR / "einwohner" / "gv"
        self.refresh = refresh
        self.editions = editions or {}  # Jahr → Item der Ausgabe (P248)
        self._years: dict[int, dict] | None = None

    def years(self) -> dict[int, dict]:
        if self._years is None:
            try:
                import openpyxl
            except ImportError as exc:
                raise SystemExit("Für Deutschland wird openpyxl gebraucht: pip install openpyxl") from exc
            self._years = {}
            for year in range(GV_FIRST_YEAR, dt.date.today().year):
                path = download(self.session, GV_URL.format(year=year),
                                self.dir / f"3112{year}_Auszug_GV.xlsx", self.refresh)
                if not path:
                    log.info("Gemeindeverzeichnis %d noch nicht vorhanden", year)
                    continue
                wb = openpyxl.load_workbook(path, read_only=True)
                self._years[year] = parse_gv_rows(wb[wb.sheetnames[1]].iter_rows(values_only=True))
                wb.close()
                log.info("Gemeindeverzeichnis %d: %d Gemeinden", year, len(self._years[year]))
        return self._years

    def series(self, keys: list[str]) -> tuple[list[SourceValue], list[str]]:
        values, missing, ambiguous = [], [], []
        for year, table in sorted(self.years().items()):
            hits = [table[k] for k in keys if k in table]
            if len(hits) != 1:
                (ambiguous if hits else missing).append(year)
                continue
            people, area, name = hits[0]
            values.append(SourceValue(f"{year}-12-31", 11, people, GV_URL.format(year=year), Q_UPDATE,
                                      self.editions.get(year, ""), area, name))
        notes = []
        if missing:
            notes.append(f"AGS nicht im Gemeindeverzeichnis: {year_ranges(missing)}")
        if ambiguous:
            notes.append(f"mehrere AGS am Item treffen zugleich: {year_ranges(ambiguous)} – übersprungen")
        have = {v.year for v in values}
        if {"2011", "2012"} <= have:
            notes.append("2011 → 2012: neue Berechnungsgrundlage (Zensus 2011), Sprung ohne Gebietsänderung möglich")
        if {"2021", "2022"} <= have:
            notes.append("2021 → 2022: neue Berechnungsgrundlage (Zensus 2022)")
        return values, notes


class Austria:
    def __init__(self, session, directory: Path | None = None, refresh: bool = False) -> None:
        self.session = session
        self.dir = directory or config.DATA_DIR / "einwohner" / "at"
        self.refresh = refresh
        self._yearly: dict[int, dict[str, int]] | None = None
        self._census: list[tuple[str, str, int]] | None = None  # (GKZ, Jahr, Wert)

    def _csv(self, name: str):
        path = download(self.session, AT_DATA.format(name=name), self.dir / f"{name}.csv", self.refresh)
        if not path:
            return None
        return csv.reader(io.StringIO(path.read_text(encoding="utf-8-sig")), delimiter=";")

    def yearly(self) -> dict[int, dict[str, int]]:
        if self._yearly is None:
            self._yearly = {}
            for year in range(AT_YEARLY_FIRST, dt.date.today().year + 1):
                rows = self._csv(AT_YEARLY.format(year=year))
                if rows is None:
                    continue
                totals: dict[str, int] = {}
                head = next(rows)
                key, count = head.index("C-GRGEMAKT-0"), head.index("F-ISIS-1")
                for r in rows:
                    gkz = r[key].rsplit("-", 1)[1]
                    totals[gkz] = totals.get(gkz, 0) + int(r[count])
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
            hit = [n for code, n in totals.items() if match(code)]
            if hit:
                name = AT_YEARLY.format(year=year)
                values.append(SourceValue(f"{year}-01-01", 11, sum(hit), AT_META.format(name=name)))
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
