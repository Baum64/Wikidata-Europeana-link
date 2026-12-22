"""Einwohnerzahlen (P1082) türkischer Mahalle und Dörfer aus TÜİK-Dateien (`tuerkei-einwohner`). Schreibt nur Dateien.

Quelle: Adrese Dayalı Nüfus Kayıt Sistemi (ADNKS), „favori raporlar“ von TÜİK als Excel-Datei unter
data/einwohner/tr/ (von Hand geladen; MEDAS braucht einen Browser). Laut Yasal Uyarı von TÜİK ist die
Wiederverwendung mit Quellenangabe ohne Genehmigung erlaubt; jede Aussage nennt TÜİK als Herausgeber.

Aufbau je Tabellenblatt: Titelzeile mit Stichtag („31 ARALIK 2021 TARİHLİ …“), Kopfzeile mit „MAHALLE KAYIT NO“
(P12883) bzw. „BELDE/KÖY KAYIT NO“ (P13588), Name, TOPLAM, ERKEK, KADIN.

Zuordnung nur über die Kennung, der Name dient als Gegenprobe. Status:
  neu         kein Wert für das Jahr → QuickStatements
  pruefen     Name passt nicht, Kennung an mehreren Items, mehrere Kennungen am Item oder Sprung
              (> 50 % und > 200 Einwohner gegenüber dem letzten Wert) → auskommentiert
  von_hand    gleicher Wert steht schon am Item: QuickStatements würde die Aussagen zusammenführen → Bericht
  abweichend  Jahr vorhanden, anderer Wert → Bericht
  vorhanden, aufgeloest (P576), nicht_in_datei
"""

from __future__ import annotations

import csv
import datetime as dt
import logging
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from . import config, export
from . import population as P

log = logging.getLogger(__name__)

DIRECTORY = config.DATA_DIR / "einwohner" / "tr"
TUIK = "Q1375058"
URL = "https://biruni.tuik.gov.tr/medas/?kn=95&locale=tr"
TITLE = "Adrese Dayalı Nüfus Kayıt Sistemi Sonuçları"
JUMP, JUMP_MIN = 0.5, 200
# Teil → (Property, Kopf der Kennungsspalte, Kopf der Namensspalte)
KINDS = {"mahalle": ("P12883", "MAHALLE KAYIT NO", "MAHALLE ADI"),
         "doerfer": ("P13588", "BELDE/KÖY KAYIT NO", "KÖY ADI")}
PREFIXES = ("10", "11", "12", "13", "14", "15", "16", "17", "18", "19", *"23456789")
MONTH = {"OCAK": 1, "ARALIK": 12, "ARALİK": 12}


@dataclass
class Entry:
    key: str
    name: str
    district: str
    value: int
    male: int | None
    female: int | None


# --- Datei --------------------------------------------------------------------------------
def fold(s: str) -> str:
    """Vergleichsform türkischer Namen: ohne Zusatz in Klammern, ohne Gattungswort, ı = i, ohne Akzente."""
    s = re.sub(r"\(.*?\)", " ", str(s or "")).split(",")[0]
    s = s.replace("İ", "i").replace("I", "i").replace("ı", "i").casefold()
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    s = re.sub(r"\b(?:mahallesi|mahalle|mah|koyu)\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)


def _cell(v) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def _int(v) -> int | None:
    if isinstance(v, (int, float)):
        return int(v)
    s = re.sub(r"[.\s]", "", _cell(v))
    return int(s) if s.isdigit() else None


def reference_date(rows: list[tuple]) -> str:
    """Stichtag aus der Titelzeile, sonst Fehler – ein geratenes Jahr wäre schlimmer als keins."""
    for r in rows:
        for v in r:
            m = re.search(r"(\d{1,2})\s+(\w+)\s+(\d{4})", _cell(v).upper())
            if m and m.group(2) in MONTH:
                return dt.date(int(m.group(3)), MONTH[m.group(2)], int(m.group(1))).isoformat()
    raise ValueError("kein Stichtag („31 ARALIK JJJJ“) in den ersten Zeilen")


def parse_sheet(rows: list[tuple], kind: str) -> tuple[str, list[Entry]] | None:
    """(Stichtag, Einträge) oder None, wenn das Blatt die Kennungsspalte nicht hat."""
    _, key_head, name_head = KINDS[kind]
    head = next((i for i, r in enumerate(rows[:15]) if key_head in [_cell(v).upper() for v in r]), None)
    if head is None:
        return None
    # TOPLAM/ERKEK/KADIN können eine Zeile tiefer stehen (verbundene Zellen)
    col: dict[str, int] = {}
    for r in rows[head:head + 2]:
        for i, v in enumerate(r):
            col.setdefault(_cell(v).upper(), i)
    missing = [c for c in (name_head, "TOPLAM") if c not in col]
    if missing:
        raise ValueError(f"Spalten fehlen: {', '.join(missing)}")
    date = reference_date(rows[:head])
    get = lambda r, c: r[col[c]] if c in col and col[c] < len(r) else None  # noqa: E731
    out = []
    for r in rows[head + 1:]:
        key, value = _int(get(r, key_head)), _int(get(r, "TOPLAM"))
        if key is None or value is None:
            continue
        out.append(Entry(str(key), _cell(get(r, name_head)), _cell(get(r, "İLÇE ADI")), value,
                         _int(get(r, "ERKEK")), _int(get(r, "KADIN"))))
    return date, out


def read_file(path: Path, kinds) -> dict[str, tuple[str, list[Entry]]]:
    import openpyxl

    if path.read_bytes()[:2] != b"PK":
        raise SystemExit(f"{path.name}: kein xlsx (altes .xls oder HTML). Bitte in LibreOffice/Excel öffnen und "
                         "als .xlsx speichern.")
    out: dict[str, tuple[str, list[Entry]]] = {}
    with path.open("rb") as fh:  # Dateiobjekt: openpyxl lehnt sonst die Endung .xls ab
        wb = openpyxl.load_workbook(fh, read_only=True, data_only=True)
        for ws in wb.worksheets:
            ws.reset_dimensions()
            rows = None
            for kind in kinds:
                head = list(ws.iter_rows(max_row=15, values_only=True))
                if not any(KINDS[kind][1] in [_cell(v).upper() for v in r] for r in head):
                    continue
                rows = rows or list(ws.iter_rows(values_only=True))
                got = parse_sheet(rows, kind)
                if got and kind in out:
                    raise SystemExit(f"{path.name}: mehrere Blätter mit „{KINDS[kind][1]}“")
                if got:
                    out[kind] = got
    if not out:
        raise SystemExit(f"{path.name}: kein Blatt mit " + " oder ".join(f"„{KINDS[k][1]}“" for k in kinds)
                         + ". Ohne diese Kennung ist keine sichere Zuordnung möglich.")
    return out


# --- Abgleich -----------------------------------------------------------------------------
@dataclass
class Item:
    qid: str
    names: set[str]
    keys: set[str]
    dissolved: bool = False


@dataclass
class Row:
    qid: str
    key: str
    status: str
    value: int | None = None
    entry: Entry | None = None
    note: str = ""


def classify(item: Item, entry: Entry, date: str, statements: list[P.Statement], shared: bool) -> Row:
    row = lambda st, note="": Row(item.qid, entry.key, st, entry.value, entry, note)  # noqa: E731
    if item.dissolved:
        return row("aufgeloest", "P576 am Item")
    src = P.SourceValue(date, 11, entry.value, URL, name=entry.name, male=entry.male, female=entry.female)
    res = P.compare([src], statements)
    if res.manual:
        return row("von_hand", "gleicher Wert steht schon am Item (anderes Jahr)")
    if not res.new:
        other = [f"{s.value} ({s.date})" for v, s, _ in res.review if v and s and s.value != entry.value]
        return row("abweichend", "Wikidata: " + ", ".join(other)) if other else row("vorhanden")
    why = []
    if fold(entry.name) not in {fold(n) for n in item.names}:
        why.append(f"Name in Wikidata: {', '.join(sorted(item.names)) or '–'}")
    if shared:
        why.append("Kennung an mehreren Items")
    if len(item.keys) > 1:
        why.append("Item hat mehrere Kennungen: " + ", ".join(sorted(item.keys)))
    dated = [s for s in statements if s.date and not s.part and s.rank != "deprecated" and s.date < date]
    if dated:
        last = max(dated, key=lambda s: s.date)
        diff = abs(entry.value - last.value)
        if diff > JUMP_MIN and diff > JUMP * max(last.value, 1):
            why.append(f"Sprung: {last.value} ({last.date[:4]}) → {entry.value}")
    return row("pruefen", "; ".join(why)) if why else row("neu")


def command(r: Row, date: str, retrieved: str) -> str:
    cols = [r.qid, "P1082", str(r.value), "P585", f"+{date}T00:00:00Z/11"]
    e = r.entry
    if e.male is not None and e.female is not None and e.male + e.female == e.value:
        cols += [P.MALE, str(e.male), P.FEMALE, str(e.female)]
    cols += ["S123", TUIK, "S1476", f'tr:"{TITLE}, {date[:4]}"', "S854", f'"{URL}"',
             "S813", f"+{retrieved}T00:00:00Z/11"]
    return "\t".join(cols)


# --- Wikidata -----------------------------------------------------------------------------
def load_items(wd, prop: str) -> tuple[dict[str, Item], dict[str, list[P.Statement]]]:
    """Items mit Kennung und ihre P1082-Aussagen, in Teilen nach dem Anfang der Kennung (vermeidet Timeouts).
    Kontrolliert die Zahl der Items: eine abgeschnittene Antwort sähe sonst wie „fehlt“ aus."""
    items: dict[str, Item] = {}
    sts: dict[str, dict[str, P.Statement]] = defaultdict(dict)
    q = lambda r: r["item"].rsplit("/", 1)[-1]  # noqa: E731
    parts = [f'FILTER(STRSTARTS(?k, "{p}"))' for p in PREFIXES] + ['FILTER(?k = "1" || STRSTARTS(?k, "0"))']
    for cond in parts:
        for r in wd.query(f"""SELECT ?item ?k ?l ?end WHERE {{ ?item wdt:{prop} ?k . {cond}
  OPTIONAL {{ ?item rdfs:label|skos:altLabel ?l FILTER(LANG(?l) IN ("tr", "mul")) }}
  OPTIONAL {{ ?item wdt:P576 ?end }} }}"""):
            it = items.setdefault(q(r), Item(q(r), set(), set()))
            it.keys.add(r["k"])
            it.dissolved |= "end" in r
            if r.get("l"):
                it.names.add(r["l"])
        for r in wd.query(f"""SELECT ?item ?st ?v ?d ?prec ?rank ?part WHERE {{ ?item wdt:{prop} ?k . {cond}
  ?item p:P1082 ?st . ?st ps:P1082 ?v ; wikibase:rank ?rank .
  OPTIONAL {{ ?st pqv:P585 [ wikibase:timeValue ?d ; wikibase:timePrecision ?prec ] }}
  OPTIONAL {{ ?st pq:P518 ?part }} }}"""):
            sts[q(r)][f"{r['st']} {r.get('d', '')}"] = P.Statement(
                int(float(r["v"])), r["d"][:10] if r.get("d") else None, int(r["prec"]) if r.get("prec") else None,
                {"DeprecatedRank": "deprecated", "PreferredRank": "preferred"}.get(r["rank"].rsplit("#", 1)[-1], "normal"),
                "part" in r)
    total = int(wd.query(f"SELECT (COUNT(DISTINCT ?item) AS ?n) WHERE {{ ?item wdt:{prop} ?k }}")[0]["n"])
    if len(items) < total * 0.995:
        raise SystemExit(f"{prop}: nur {len(items)} von {total} Items geladen – Lauf abgebrochen.")
    return items, {k: list(v.values()) for k, v in sts.items()}


def newest_file() -> Path:
    files = [p for p in DIRECTORY.glob("*") if p.suffix.lower() in (".xls", ".xlsx") and not p.name.startswith("~")]
    if not files:
        raise SystemExit(f"Keine Excel-Datei unter {DIRECTORY} – TÜİK-Datei dort ablegen oder --file angeben.")
    return max(files, key=lambda p: p.stat().st_mtime)


def run(client, kinds=("mahalle",), path: Path | None = None, out_dir: Path | None = None) -> dict:
    from .sources.wikidata import Wikidata

    if bad := [k for k in kinds if k not in KINDS]:
        raise SystemExit(f"tuerkei-einwohner: unbekannte Teile {', '.join(bad)}; möglich: {', '.join(KINDS)}")
    path = Path(path) if path else newest_file()
    if not path.is_file():
        raise SystemExit(f"Datei fehlt: {path}")
    data = read_file(path, kinds)
    retrieved = dt.date.fromtimestamp(path.stat().st_mtime).isoformat()
    wd = Wikidata(client, patient=True)
    today = export.today()
    summary: dict = {"file": path.name, "files": [], "kinds": {}}
    for kind, (date, entries) in data.items():
        prop = KINDS[kind][0]
        log.info("%s: %d Einträge zum %s", kind, len(entries), date)
        by_key = {e.key: e for e in entries}
        if len(by_key) != len(entries):
            raise SystemExit(f"{path.name}: Kennungen in „{kind}“ mehrfach vergeben")
        items, sts = load_items(wd, prop)
        holders = Counter(k for it in items.values() for k in it.keys)
        rows: list[Row] = []
        for q, it in sorted(items.items(), key=lambda x: int(x[0][1:])):
            hits = sorted(k for k in it.keys if k in by_key)
            if not hits:
                rows.append(Row(q, ", ".join(sorted(it.keys)), "nicht_in_datei"))
            for k in hits:
                rows.append(classify(it, by_key[k], date, sts.get(q, []), holders[k] > 1))
        tag = f"Q43-{kind}_{date[:4]}"
        new = [[command(r, date, retrieved)] for r in rows if r.status == "neu"]
        held = [[f"## {r.qid} ← {prop} {r.key} „{r.entry.name}“ ({r.entry.district}) – {r.note}",
                 "#" + command(r, date, retrieved)] for r in rows if r.status == "pruefen"]
        summary["files"] += [p.name for p in (*export.write_qs_groups(new, "P1082", tag, "neu", today, out_dir),
                                              *export.write_qs_groups(held, "P1082", tag, "pruefen", today, out_dir))]
        report = export.out_path(today, f"einwohner_{tag}", ".csv", prop="P1082", out_dir=out_dir)
        with report.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["status", "qid", "kennung", "name_tuik", "ilce", "wert", "hinweis"])
            for r in rows:
                if r.status != "vorhanden":
                    e = r.entry
                    w.writerow([r.status, r.qid, r.key, e.name if e else "", e.district if e else "", r.value or "", r.note])
            for k in sorted(set(by_key) - set(holders), key=int):
                w.writerow(["ohne_item", "", k, by_key[k].name, by_key[k].district, by_key[k].value, ""])
        summary["files"].append(report.name)
        summary["kinds"][kind] = {"date": date, "register": len(entries), "items": len(items),
                                  "ohne_item": len(set(by_key) - set(holders)), "status": Counter(r.status for r in rows)}
    return summary
