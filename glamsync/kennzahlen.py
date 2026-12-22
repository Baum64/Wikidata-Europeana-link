"""Umsatz (P2139) und Mitarbeiterzahl (P1128) aus ESEF-Jahresfinanzberichten (`kennzahlen`). Schreibt nur Dateien.

Quelle: filings.xbrl.org (siehe sources/esef.py) – Berichte börsennotierter Unternehmen, Zuordnung allein über die
LEI (P1278) des Items. Keine deutschen Berichte in der Quelle.

Pool je Land (P17): die Unternehmen aus `unternehmen` (Bezug wissenschaft/technik/glam/kennung) mit genau einer
LEI; mit `--alle` jedes Item des Landes mit genau einer LEI.

Je Item der neueste Jahresbericht (Zwischenberichte werden übersprungen), daraus nur undimensionierte Fakten,
also Konzernwerte (bzw. Werte des Emittenten, wenn er keinen Konzernabschluss aufstellt):
  P2139  ifrs-full:Revenue, sonst RevenueFromContractsWithCustomers; 12-Monats-Zeitraum bis Geschäftsjahresende,
         Einheit = Berichtswährung. Neu, wenn das Item für dieses Jahr keinen Wert und keinen neueren hat.
         Sprung gegenüber dem Vorjahreswert im selben Bericht (Faktor > 5) oder andere Währung als beim
         jüngsten Wert am Item → Prüfdatei (Emittenten zeichnen die Währung teils falsch aus, z. B. Arla 2025:
         EUR-Beträge als DKK).
  P1128  nur, wenn der Bericht eine Mitarbeiterzahl als Zahl trägt (selten; ESRS-/Erweiterungskonzepte) → immer
         Prüfdatei, weil Kopfzahl, Vollzeitstellen und Durchschnitt nicht einheitlich getrennt sind.
Zugehörigkeit: Der Name des Berichtenden im Bericht muss ein Wort mit Label/Alias/P1448 des Items teilen, sonst
Prüfdatei; passt er auch nicht zum GLEIF-Namen der LEI, liegt der Bericht unter fremder LEI (z. B. der des
einreichenden Dienstleisters) → nur Bericht. Deckt sich der Name im Bericht mit der direkten Mutter laut GLEIF
statt mit der LEI selbst, ist es der Konzernbericht der Mutter (SPIE SA unter SPIE Operations) → nur Bericht.
Skalierung (scale_check): Gewinn / Ergebnis je Aktie ergibt die Aktienzahl. Weit über der angegebenen bzw. über
100 Mrd. → Beträge ×1000 (Zest S.p.A.); unter 100.000 bei Umsatz unter 5 Mio. EUR → Beträge /1000 (Ferro, Delko); kleiner Umsatz neben EPS über
100 EUR → uneinheitlich (Brunello Cucinelli). Jeweils Prüfdatei.
Qualifikator P585 = Ende des Geschäftsjahres. Fundstelle: S854 <Bericht bei filings.xbrl.org> + S813.

Vorhandene Werte: gleicher Jahrgang mit gleichem Wert (±0,5 %, gleiche Einheit) → vorhanden; gleicher Jahrgang
mit anderem Wert oder anderer Währung → Bericht; neuerer Jahrgang am Item → Bericht. Hat ein älterer Wert den
Vorzugsrang, steht das im Bericht: QuickStatements setzt keine Ränge, der neue Wert müsste von Hand bevorzugt werden.

Für später vorgemerkt (nicht gebaut): dänische Jahresabschlüsse über Virk (distribution.virk.dk/offentliggoerelser,
offen, XBRL). Die liefern auch für nicht börsennotierte Firmen Umsatz und durchschnittliche Beschäftigtenzahl,
Konzern- und Einzelwerte getrennt (ConsolidatedSoloDimension).
"""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import export
from .sources import esef as X

log = logging.getLogger(__name__)

FIELDS = ("P2139", "P1128")
NEU, PRUEFEN, BERICHT, VORHANDEN = "neu", "pruefen", "bericht", "vorhanden"
TOLERANCE = Decimal("0.005")
JUMP = 5  # Faktor gegenüber dem Vorjahr, ab dem nur die Prüfdatei
ONE = "Q199"  # Einheit „1“ (P1128)

# ISO 4217 → Wikidata-Item (häufige Berichtswährungen; andere über P498)
CURRENCY = {"EUR": "Q4916", "USD": "Q4917", "DKK": "Q25417", "SEK": "Q122922", "NOK": "Q132643",
            "GBP": "Q25224", "CHF": "Q25344", "PLN": "Q123213", "CZK": "Q131016", "HUF": "Q47190",
            "ISK": "Q131473", "RON": "Q131645", "BGN": "Q172540", "JPY": "Q8146", "CAD": "Q1104069"}

CODE = {v: k for k, v in CURRENCY.items()}
# grobe Euro-Kurse, nur für die Plausibilität von Umsatz und Ergebnis je Aktie (unbekannte Währung: 1)
EUR_RATE = {"EUR": 1, "USD": 0.9, "DKK": 0.134, "SEK": 0.09, "NOK": 0.085, "GBP": 1.17, "CHF": 1.05, "PLN": 0.23,
            "CZK": 0.04, "HUF": 0.0025, "ISK": 0.0066, "RON": 0.2, "BGN": 0.51, "JPY": 0.006, "CAD": 0.66}


@dataclass
class Row:
    qid: str
    prop: str
    value: str  # Betrag als Dezimalzahl ohne Einheit
    unit: str  # Item der Einheit (Währung, bei P1128 leer)
    end: str  # Geschäftsjahresende YYYY-MM-DD
    action: str
    note: str = ""
    lei: str = ""
    current: str = ""
    url: str = ""


# --- Auswertung (ohne Netz) --------------------------------------------------------------------------------------
def amount(v: str) -> Decimal | None:
    try:
        d = Decimal(v.strip())
    except (InvalidOperation, AttributeError):
        return None
    return d if d.is_finite() else None


def fmt(d: Decimal) -> str:
    """Decimal → QS-Zahl ohne Exponent und ohne überflüssige Nachkommastellen."""
    if d == d.to_integral_value():
        return str(d.quantize(Decimal(1)))
    return format(d.normalize(), "f")


def _lei_ok(f: X.Fact, lei: str) -> bool:
    return not f.entity or f.entity.split(":")[-1].upper() == lei.upper()


def _year_before(end: str, other: str) -> bool:
    from datetime import date
    d = (date.fromisoformat(end) - date.fromisoformat(other)).days
    return 350 <= d <= 380


def pick_revenue(r: X.Report, end: str, lei: str) -> tuple[Decimal, str, str, Decimal | None] | str:
    """(Betrag, ISO-Währung, Konzept, Vorjahr) oder ein Grund, warum nichts genommen wird."""
    for concept in X.REVENUE:
        fs = [f for f in r.facts if f.concept == concept and f.unit.startswith("iso4217:") and _lei_ok(f, lei)
              and f.days and 350 <= f.days <= 380]
        cur = [f for f in fs if f.end == end]
        if not cur:
            continue
        vals = {(amount(f.value), f.unit) for f in cur}
        if len(vals) > 1:
            return f"mehrere Werte für {concept}: " + ", ".join(f"{fmt(v)} {u.split(':')[1]}" for v, u in vals if v is not None)
        (v, unit), = vals
        if v is None or v <= 0:
            return f"kein positiver Wert ({concept})"
        prev = {amount(f.value) for f in fs if f.unit == unit and _year_before(end, f.end)}
        prev = {p for p in prev if p is not None and p > 0}
        return v, unit.split(":", 1)[1].upper(), concept, (prev.pop() if len(prev) == 1 else None)
    return "kein Umsatz (ifrs-full:Revenue) im Bericht"


def pick_employees(r: X.Report, end: str, lei: str) -> tuple[Decimal, str] | str | None:
    fs = [f for f in r.facts if X.EMPLOYEES.search(f.concept.split(":")[-1]) and f.end == end and _lei_ok(f, lei)
          and f.unit in ("", "xbrli:pure") and (f.days is None or 350 <= f.days <= 380)]
    if not fs:
        return None
    vals = {(amount(f.value), f.concept) for f in fs}
    nums = {v for v, _ in vals}
    if len(nums) > 1:
        return "mehrere Mitarbeiterzahlen: " + ", ".join(f"{fmt(v)} ({c})" for v, c in sorted(vals, key=str) if v is not None)
    (v, concept), *_ = sorted(vals, key=str)
    if v is None or v <= 0 or v != v.to_integral_value():
        return f"keine ganze positive Zahl ({concept})"
    return v, concept


def latest_unit(sts: list[dict]) -> str:
    """Einheit des jüngsten datierten Werts am Item (sonst eines undatierten)."""
    dated = sorted((s for s in sts if s["year"]), key=lambda s: s["year"])
    pool = dated or sts
    return pool[-1]["unit"] if pool else ""


def _words(s: str) -> set[str]:
    from .companies import STOP, norm_name
    return {norm_name(w) for w in re.split(r"\W+", s) if len(w) > 1} - STOP - {""}


def shares(names: list[str], others: list[str]) -> bool:
    other = set().union(*(_words(o) for o in others)) if others else set()
    return any(_words(n) & other for n in names)


def name_check(report_names: list[str], item_names: list[str], gleif_name: str) -> tuple[str, str] | None:
    """Gehört der Bericht dem Item? None = ja; sonst (Aktion, Hinweis).
    Bericht ohne Namen → Prüfdatei; Name passt weder zu GLEIF noch zum Item → Bericht (Bericht unter fremder LEI,
    z. B. der des einreichenden Dienstleisters); passt zu GLEIF, nicht zum Item → Prüfdatei (Umfirmierung oder
    falsche LEI am Item)."""
    if not report_names:
        return PRUEFEN, "Bericht ohne Namen des Berichtenden – Zugehörigkeit prüfen"
    shown = report_names[0][:80]
    if shares(report_names, item_names):
        return None
    if gleif_name and not shares(report_names, [gleif_name]):
        return BERICHT, f"Bericht von „{shown}“, LEI laut GLEIF „{gleif_name}“ – Bericht unter fremder LEI"
    return PRUEFEN, f"Name im Bericht „{shown}“ passt nicht zum Item – Umfirmierung oder falsche LEI am Item?"


def parent_check(report_names: list[str], own: list[str], parent_name: str, parent_lei: str) -> tuple[str, str] | None:
    """Bericht der Muttergesellschaft unter der LEI der Tochter? Der Name im Bericht deckt sich (ohne Rechtsform)
    mit dem GLEIF-Namen der direkten Mutter, nicht mit dem der LEI selbst (z. B. SPIE SA unter SPIE Operations)."""
    if not report_names or not parent_name:
        return None
    rep = [_words(n) for n in report_names]
    mine = [_words(n) for n in own if n]
    par = _words(parent_name)
    if par and par in rep and not any(w in rep for w in mine) and par not in mine:
        return BERICHT, (f"Bericht der Muttergesellschaft „{parent_name}“ (LEI {parent_lei}) unter der LEI der Tochter "
                         f"„{own[0] if own else ''}“ – Konzernwert gehört nicht zum Item")
    return None


def scale_check(facts: list[X.Fact], end: str, revenue_eur: Decimal | None = None, rate: Decimal = Decimal(1)
                ) -> str | None:
    """Ganzer Bericht falsch skaliert? Gewinn / Ergebnis je Aktie ergibt die Aktienzahl (das EPS wandert bei falschem
    scale nicht mit).
    Zu groß (×1000, Zest 2025: Euro als Tausend Euro): ≥ 100-mal die angegebene Aktienzahl und über 10 Mrd.;
      ohne Angabe über 100 Mrd. (OMV Petrom hat wirklich 62 Mrd. Aktien). Eine viel zu kleine Angabe allein ist
      eher eine falsch ausgezeichnete Aktienzahl (Vivendi 2025: 1.029.918 statt rund 1 Mrd.).
    Zu klein (Tausend als Einheiten, Ferro/Delko 2022): unter 100.000 Aktien bei einem Umsatz unter 5 Mio. EUR. Bei
      größerem Umsatz ist eher das EPS falsch ausgezeichnet (Mercator 2020, Lentex; SPIE 2021: 106 statt 1,06) – das
      stört den Umsatz nicht.
    Kleiner Umsatz (unter 5 Mio. EUR) neben einem EPS über 100 EUR passt nicht zusammen (Brunello Cucinelli 2025:
      Umsatz 188.000, EPS 1.986,5) – der Bericht ist uneinheitlich ausgezeichnet."""
    def annual(c: str) -> list[Decimal]:
        return [v for f in facts if f.concept == c and f.end == end and f.days and 350 <= f.days <= 380
                and (v := amount(f.value)) is not None]
    profit, eps = annual(X.PROFIT), annual(X.EPS)
    if eps and eps[0] and revenue_eur is not None and revenue_eur < 5 * 10 ** 6 and abs(eps[0]) * rate >= 100:
        return (f"Umsatz unter 5 Mio. EUR, aber Ergebnis je Aktie {_de(abs(eps[0]))} – Bericht uneinheitlich "
                "ausgezeichnet, Größenordnung prüfen")
    if not profit or not eps or not eps[0] or not profit[0]:
        return None
    implied = abs(profit[0] / eps[0])
    if implied < 100_000 and revenue_eur is not None and revenue_eur < 5 * 10 ** 6:
        return (f"Gewinn/Ergebnis je Aktie ergibt nur {_de(implied)} Aktien – Beträge vermutlich um Faktor 1.000 zu "
                "klein ausgezeichnet (Tausend als Einheiten)")
    shares = [v for f in facts if f.concept in X.SHARES and f.end == end and (v := amount(f.value))]
    if shares:
        stated = max(shares)
        if implied >= 100 * stated and implied >= 10 ** 10:
            return (f"Gewinn/Ergebnis je Aktie ergibt {_de(implied / 10 ** 9)} Mrd. Aktien, der Bericht nennt "
                    f"{_de(stated / 10 ** 6)} Mio. – Beträge vermutlich um Faktor {_de(implied / stated)} zu groß "
                    "ausgezeichnet")
        return None
    if implied >= 10 ** 11:
        return (f"Gewinn/Ergebnis je Aktie ergibt {_de(implied / 10 ** 9)} Mrd. Aktien – Beträge vermutlich "
                "zu groß ausgezeichnet (z. B. Euro als Tausend Euro)")
    return None


def _de(d: Decimal) -> str:
    """Ganze Zahl mit deutschem Tausenderpunkt."""
    return f"{d:,.0f}".replace(",", ".")


def item_names(e: dict) -> list[str]:
    out = list((e.get("labels") or {}).values())
    out += [a for xs in (e.get("aliases") or {}).values() for a in xs]
    out += [c["v"].split(":", 1)[-1] for c in (e.get("claims") or {}).get("P1448", []) if isinstance(c.get("v"), str)]
    return out


def existing_text(sts: list[dict]) -> str:
    return "; ".join(f"{fmt(s['amount'])} {s['unit']}@{s['year'] or '?'}{'*' if s['preferred'] else ''}" for s in sts)


def decide(qid: str, prop: str, v: Decimal, unit: str, end: str, sts: list[dict], lei: str, url: str,
           action: str = NEU, note: str = "") -> list[Row]:
    """Vergleich mit den Aussagen am Item (amount, unit, year, preferred) → Zeilen."""
    year = end[:4]
    cur = existing_text(sts)
    row = Row(qid, prop, fmt(v), unit if prop != "P1128" else "", end, action, note, lei, cur, url)
    same = [s for s in sts if s["year"] == year]
    if same:
        for s in same:
            if (prop == "P1128" or s["unit"] == unit) and abs(s["amount"] - v) <= TOLERANCE * v:
                row.action, row.note = VORHANDEN, "gleicher Wert am Item"
                return [row]
        row.action, row.note = BERICHT, f"anderer Wert für {year} am Item"
        return [row]
    newer = sorted({s["year"] for s in sts if s["year"] and s["year"] > year})
    if newer:
        row.action, row.note = BERICHT, f"neuerer Jahrgang am Item ({', '.join(newer)})"
        return [row]
    out = [row]
    old_pref = [s for s in sts if s["preferred"]]
    if old_pref:
        out.append(Row(qid, prop, fmt(v), row.unit, end, BERICHT,
                       "Vorzugsrang an älterem Wert – nach dem Einspielen von Hand auf den neuen Wert setzen",
                       lei, cur, url))
    return out


def command(r: Row, date: str) -> str | None:
    if not export.qs_safe(r.url):
        return None
    value = r.value + (f"U{r.unit[1:]}" if r.unit else "")
    return (f"{r.qid}\t{r.prop}\t{value}\tP585\t+{r.end}T00:00:00Z/11"
            f'\tS854\t"{r.url}"\tS813\t+{date}T00:00:00Z/11')


def groups(rows: list[Row], action: str, date: str, labels: dict[str, str]) -> list[list[str]]:
    out = []
    for r in rows:
        if r.action != action or (cmd := command(r, date)) is None:
            continue
        if action == NEU:
            out.append([cmd])
        else:
            out.append([f"## {r.qid} „{labels.get(r.qid, '')}“ (LEI {r.lei}) – {r.note}".replace("\n", " "),
                        "#" + cmd])
    return out


# --- Wikidata ---------------------------------------------------------------------------------------------------
def _q(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def pool_leis(wd, country: str, qids: list[str] | None) -> tuple[dict[str, list[str]], dict[str, str]]:
    """QID → LEIs und QID → Label; ohne qids alle Items des Landes mit LEI."""
    from .sources.wikidata import _chunks

    leis: dict[str, set[str]] = defaultdict(set)
    labels: dict[str, str] = {}
    label = 'SERVICE wikibase:label { bd:serviceParam wikibase:language "de,mul,en". }'
    if qids is None:
        blocks = [f"?item wdt:P17 wd:{country} ; wdt:P1278 ?lei ."]
    else:
        blocks = [f"VALUES ?item {{ {' '.join('wd:' + q for q in chunk)} }} ?item wdt:P1278 ?lei ."
                  for chunk in _chunks(sorted(qids), 300)]
    for b in blocks:
        for r in wd.query(f"SELECT ?item ?itemLabel ?lei WHERE {{ {b} {label} }}"):
            q = _q(r["item"])
            leis[q].add(r["lei"].strip().upper())
            labels[q] = r.get("itemLabel", "")
    return {q: sorted(v) for q, v in leis.items()}, labels


def statements(wd, qids: list[str], prop: str) -> dict[str, list[dict]]:
    """QID → [{amount, unit, year, preferred}] (ohne deprecated)."""
    from .sources.wikidata import _chunks

    out: dict[str, list[dict]] = defaultdict(list)
    for chunk in _chunks(sorted(qids), 200):
        rows = wd.query(f"""
SELECT ?item ?st ?amount ?unit ?t ?rank WHERE {{ VALUES ?item {{ {" ".join("wd:" + q for q in chunk)} }}
  ?item p:{prop} ?st . ?st psv:{prop} [ wikibase:quantityAmount ?amount ; wikibase:quantityUnit ?unit ] ;
      wikibase:rank ?rank . FILTER(?rank != wikibase:DeprecatedRank) OPTIONAL {{ ?st pq:P585 ?t }} }}""")
        seen = set()
        for r in rows:
            if r["st"] in seen:  # mehrere P585 an einer Aussage: nur der erste
                continue
            seen.add(r["st"])
            out[_q(r["item"])].append({"amount": Decimal(r["amount"]), "unit": _q(r["unit"]),
                                       "year": (r.get("t") or "")[:4], "preferred": r["rank"].endswith("PreferredRank")})
    return out


def currency_items(wd, codes: set[str]) -> dict[str, str]:
    out = {c: CURRENCY[c] for c in codes if c in CURRENCY}
    rest = codes - set(out)
    if rest:
        for code, qs in wd.lookup("P498", rest).items():
            if len(qs) == 1:
                out[code] = qs[0]
    return out


# --- Lauf -------------------------------------------------------------------------------------------------------
def run(client, country: str = "Q35", fields: tuple[str, ...] = FIELDS, bezug: tuple[str, ...] | None = None,
        alle: bool = False, limit: int | None = None) -> dict:
    from . import companies
    from .sources.wikidata import Wikidata

    unknown = set(fields) - set(FIELDS)
    if unknown:
        raise SystemExit(f"kennzahlen: unbekannte Felder {', '.join(sorted(unknown))}; möglich: {', '.join(FIELDS)}")
    date, tag = export.today(), f"kennzahlen_{country}"
    wd = Wikidata(client, patient=True)

    if alle:
        leis, labels = pool_leis(wd, country, None)
    else:
        why = companies.pool(wd, country, bezug or companies.BEZUG)
        leis, labels = pool_leis(wd, country, list(why))
    rows: list[Row] = [Row(q, "P1278", "", "", "", BERICHT, "mehrere LEIs – übersprungen", ", ".join(v))
                       for q, v in leis.items() if len(v) > 1]
    one = {q: v[0] for q, v in leis.items() if len(v) == 1}
    by_lei: dict[str, list[str]] = defaultdict(list)
    for q, lei in one.items():
        by_lei[lei].append(q)
    for lei, qs in by_lei.items():
        if len(qs) > 1:
            rows += [Row(q, "P1278", "", "", "", BERICHT, f"LEI auch an {', '.join(x for x in qs if x != q)} – übersprungen",
                         lei) for q in qs]
    one = {q: lei for q, lei in one.items() if len(by_lei[lei]) == 1}

    fil = X.filings(client)
    todo = sorted((q for q, lei in one.items() if lei in fil), key=lambda q: int(q[1:]))
    if limit:
        todo = todo[:limit]
    log.info("Pool %s: %d Items mit genau einer LEI, %d mit ESEF-Berichten", country, len(one), len(todo))

    found: dict[str, tuple[X.Filing, X.Report]] = {}
    for i, q in enumerate(todo, 1):
        got = X.annual_report(client, fil[one[q]])
        if got:
            found[q] = got
        else:
            rows.append(Row(q, "P2139", "", "", "", BERICHT, "kein Jahresbericht unter den letzten Berichten", one[q]))
        if i % 25 == 0:
            log.info("ESEF-Berichte: %d/%d", i, len(todo))

    picked: dict[str, dict[str, tuple]] = defaultdict(dict)
    for q, (f, r) in found.items():
        if "P2139" in fields:
            rev = pick_revenue(r, f.period_end, f.lei)
            if isinstance(rev, str):
                rows.append(Row(q, "P2139", "", "", f.period_end, BERICHT, rev, f.lei, url=f.report))
            else:
                picked[q]["P2139"] = rev
        if "P1128" in fields:
            emp = pick_employees(r, f.period_end, f.lei)
            if isinstance(emp, str):
                rows.append(Row(q, "P1128", "", "", f.period_end, BERICHT, emp, f.lei, url=f.report))
            elif emp:
                picked[q]["P1128"] = emp

    units = currency_items(wd, {v[1] for d in picked.values() for k, v in d.items() if k == "P2139"})
    have = {p: statements(wd, list(picked), p) for p in fields}
    for q, d in picked.items():
        f = found[q][0]
        if "P2139" in d:
            v, cur, concept, prev = d["P2139"]
            if cur not in units:
                rows.append(Row(q, "P2139", fmt(v), "", f.period_end, BERICHT, f"Währung {cur} ohne Item", f.lei,
                                url=f.report))
            else:
                action, note = NEU, ""
                last = latest_unit(have["P2139"].get(q, []))
                if prev and (v / prev > JUMP or prev / v > JUMP):
                    action, note = PRUEFEN, f"Sprung gegenüber Vorjahr ({fmt(prev)} {cur}) – Größenordnung prüfen"
                elif last and last != units[cur]:
                    action, note = PRUEFEN, (f"Währung {cur} anders als beim letzten Wert am Item "
                                             f"({ {v: k for k, v in units.items()}.get(last) or CODE.get(last, last)}) – "
                                             "Wechsel der Berichtswährung oder falsche Auszeichnung im Bericht?")
                rate = Decimal(str(EUR_RATE.get(cur, 1)))
                sf = X.scale_facts(client, f)
                if sf and (why := scale_check(sf, f.period_end, v * rate, rate)):
                    action, note = PRUEFEN, why + (f"; {note}" if note else "")
                rows += decide(q, "P2139", v, units[cur], f.period_end, have["P2139"].get(q, []), f.lei, f.report,
                               action, note)
        if "P1128" in d:
            v, concept = d["P1128"]
            rows += decide(q, "P1128", v, ONE, f.period_end, have["P1128"].get(q, []), f.lei, f.report,
                           PRUEFEN, f"Mitarbeiterzahl laut {concept} – Kopfzahl/Vollzeit/Durchschnitt prüfen")
    # Gehört der Bericht dem Item? (Name im Bericht ↔ Item ↔ GLEIF)
    from .scientists import entities as E
    from .sources import gleif as G

    ents = E.fetch(client, list(picked)) if picked else {}
    grecs = G.fetch_many(client, {found[q][0].lei for q in picked})
    for q in picked:
        f, rep = found[q]
        rec = grecs.get(f.lei)
        verdict = name_check(rep.names, item_names(ents.get(q, {})), rec.legal_name if rec else "")
        if not verdict and rec:
            own = [rec.legal_name] + list(rec.previous_names)
            if not any(_words(n) == _words(o) for n in rep.names for o in own):  # sonst keine Abfrage der Mutter
                full = G.fetch(client, f.lei)
                if full and full.parent_lei:
                    verdict = parent_check(rep.names, own, full.parent_name, full.parent_lei)
        if not verdict:
            continue
        for r in rows:
            if r.qid == q and r.prop in FIELDS and r.action in (NEU, PRUEFEN):
                action, note = verdict
                r.action, r.note = action, note + (f"; {r.note}" if r.note else "")
    for r in rows:
        if r.action in (NEU, PRUEFEN) and not export.qs_safe(r.url):
            r.action, r.note = BERICHT, "Berichts-URL mit Zeichen, die QuickStatements verfälscht"

    files: list[Path] = []
    for p in fields:
        rs = [r for r in rows if r.prop == p]
        for action in (NEU, PRUEFEN):
            files += export.write_qs_groups(groups(rs, action, date, labels), p, tag, action, date)
    report = export.out_path(date, f"{tag}_bericht", ".csv")
    with report.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["qid", "label", "lei", "property", "wert_wikidata", "wert_esef", "einheit", "stichtag", "aktion",
                    "hinweis", "bericht"])
        for r in sorted(rows, key=lambda r: (r.prop, r.action, int(r.qid[1:]))):
            w.writerow([r.qid, labels.get(r.qid, ""), r.lei, r.prop, r.current, r.value, r.unit, r.end, r.action,
                        r.note, r.url])

    stats = Counter((r.prop, r.action) for r in rows if r.prop in FIELDS
                    and not r.note.startswith("Vorzugsrang"))
    summary = {"date": date, "country": country, "pool": len(leis), "mit_lei": len(one), "mit_esef": len(todo),
               "jahresbericht": len(found), "stats": stats,
               "vorzugsrang": sum(1 for r in rows if r.note.startswith("Vorzugsrang")),
               "files": [p.name for p in files] + [report.name], "alle": alle}
    write_summary(summary, export.out_path(date, tag, ".md"))
    return summary


def write_summary(s: dict, path: Path) -> None:
    actions = [NEU, PRUEFEN, BERICHT, VORHANDEN]
    out = [f"# Kennzahlen aus ESEF {s['country']} ({s['date']})", "",
           f"Pool: {s['pool']} Items mit LEI ({'alle Items des Landes' if s['alle'] else 'Unternehmen-Pool'}), "
           f"davon mit genau einer LEI: {s['mit_lei']}, mit ESEF-Berichten: {s['mit_esef']}, "
           f"Jahresbericht gefunden: {s['jahresbericht']}.", "",
           "| Eigenschaft | " + " | ".join(actions) + " |", "|---|" + "---:|" * len(actions)]
    for p in FIELDS:
        out.append(f"| {p} | " + " | ".join(str(s["stats"].get((p, a), 0)) for a in actions) + " |")
    if s["vorzugsrang"]:
        out += ["", f"{s['vorzugsrang']} neue Werte an Items, deren älterer Wert den Vorzugsrang hat "
                    "(nach dem Einspielen von Hand umstellen, siehe Bericht)."]
    out += ["", "Dateien:", ""] + [f"- `{f}`" for f in s["files"]]
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
