"""ESEF-Jahresfinanzberichte über filings.xbrl.org (XBRL International) – offene API, ohne Schlüssel.

Börsennotierte Unternehmen (Emittenten) in der EU/im EWR legen ihre Jahresfinanzberichte seit dem Geschäftsjahr
2020 im European Single Electronic Format (iXBRL) vor. filings.xbrl.org sammelt sie bei den nationalen Stellen
(OAM) und stellt sie als xBRL-JSON bereit. Abdeckung (Dezember 2026): rund 28.000 Berichte, z. B. DK, SE, FR, FI,
PL, ES, BE, NL – **keine deutschen Berichte** (die liegen nur beim Unternehmensregister).

- Liste aller Berichte (/api/filings, je Seite bis 1000): fxo_id beginnt mit der LEI des Emittenten,
  period_end ist das Ende des Berichtszeitraums. Auch Zwischenberichte (Quartale, Halbjahre) kommen vor.
  Die Liste wird je Kalenderwoche einmal neu geladen.
- Ein Bericht als xBRL-JSON: Fakten mit concept, entity („scheme:<LEI>“), period, unit. Zeiträume sind
  halboffen: „2025-01-01T00:00:00/2026-01-01T00:00:00“ ist das Geschäftsjahr bis 31.12.2025. Gecacht wird nur
  ein Auszug (slim), die Rohdateien sind 1–5 MB groß.

Achtung: Die LEI in fxo_id ist nicht immer die des Emittenten. Manche Berichte tragen die LEI des
Dienstleisters, der sie eingereicht hat (z. B. EVN AG unter der LEI der Herausgebergemeinschaft
Wertpapier-Mitteilungen, ein österreichischer Konzern unter der des Bundesanzeiger Verlags). Deshalb wird der Name
des Berichtenden (NAME, Pflichtangabe) mitgelesen und vom Kommando gegen GLEIF und das Item geprüft. Auch
Muttergesellschaften berichten unter der LEI einer Tochter (SPIE SA unter SPIE Operations).

Manche Berichte sind durchgehend falsch skaliert (Zest S.p.A. 2024/2025: Euro-Beträge als Tausend Euro
ausgezeichnet, also alles ×1000 – auch im Vorjahr). Das Ergebnis je Aktie wandert dabei nicht mit; für große
Umsätze liest das Kommando deshalb Gewinn, EPS und Aktienzahl nach (scale_facts).

Verwertbar ist vor allem der Konzernumsatz (ifrs-full:Revenue bzw. RevenueFromContractsWithCustomers).
Mitarbeiterzahlen stehen fast nie als Zahl im Bericht (nur im Text); ESRS-Konzepte werden mitgelesen,
falls ein Bericht sie schon trägt.

Der Server bricht Verbindungen gelegentlich ab; der Client wiederholt die Anfrage.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from ..http import CachedClient

log = logging.getLogger(__name__)

BASE = "https://filings.xbrl.org"
LIST_FIELDS = "fxo_id,period_end,json_url,report_url,viewer_url,error_count,country"
PAGE = 1000

REVENUE = ("ifrs-full:Revenue", "ifrs-full:RevenueFromContractsWithCustomers")
# Mitarbeiterzahl: nur Zahlen ohne Einheit/„pure“; Konzepte aus ESRS (S1-6) oder Erweiterungen der Emittenten
EMPLOYEES = re.compile(r"(?:NumberOfEmployees|EmployeesHeadCount|NumberOfEmployeesHeadCount"
                       r"|AverageNumberOfEmployees|NumberOfFullTimeEquivalents|EmployeesFTE)", re.I)
PLAIN_KEYS = {"concept", "entity", "period", "unit", "language"}  # alles andere = Dimension (Segment usw.)
NAME = "ifrs-full:NameOfReportingEntityOrOtherMeansOfIdentification"  # Pflichtangabe in jedem ESEF-Bericht
# Skalierungsprüfung: Gewinn / Ergebnis je Aktie = Aktienzahl (das EPS wird bei falschem scale nicht mitverschoben)
PROFIT, EPS = "ifrs-full:ProfitLossAttributableToOwnersOfParent", "ifrs-full:BasicEarningsLossPerShare"
SHARES = ("ifrs-full:WeightedAverageShares", "ifrs-full:NumberOfSharesOutstanding", "ifrs-full:NumberOfSharesIssued")
SCALE = (PROFIT, EPS) + SHARES


@dataclass
class Filing:
    lei: str
    period_end: str  # YYYY-MM-DD (einschließlich)
    json_url: str
    report_url: str
    error_count: int = 0
    country: str = ""

    @property
    def report(self) -> str:
        return BASE + self.report_url if self.report_url else ""


@dataclass
class Fact:
    concept: str
    value: str
    unit: str  # z. B. iso4217:DKK, xbrli:pure oder ""
    start: str  # YYYY-MM-DD oder "" (Stichtag)
    end: str  # YYYY-MM-DD (einschließlich)
    entity: str = ""

    @property
    def days(self) -> int | None:
        if not self.start:
            return None
        return (date.fromisoformat(self.end) - date.fromisoformat(self.start)).days + 1


@dataclass
class Report:
    facts: list[Fact] = field(default_factory=list)
    durations: list[tuple[int, str]] = field(default_factory=list)  # (Tage, Ende) aller undimensionierten ifrs-full-Fakten
    names: list[str] = field(default_factory=list)  # Name des Berichtenden laut Bericht


def _day(ts: str) -> str:
    """xBRL-JSON-Zeitpunkt → Kalendertag. Mitternacht gehört zum Vortag (halboffene Zeiträume)."""
    ts = ts.strip()
    if "T" not in ts:
        return ts[:10]
    d = datetime.fromisoformat(ts.replace("Z", ""))
    if d.hour == d.minute == d.second == 0:
        d -= timedelta(days=1)
    return d.date().isoformat()


def _start(ts: str) -> str:
    return ts.strip()[:10]


def slim(doc: dict) -> dict:
    """Auszug aus einem xBRL-JSON-Bericht (für den Cache): Umsatz-/Mitarbeiterfakten und die Zeiträume."""
    facts, durations, names = [], set(), set()
    for f in (doc.get("facts") or {}).values():
        d = f.get("dimensions") or {}
        if d.get("concept") == NAME and f.get("value"):
            names.add(re.sub(r"<[^>]+>|\s+", " ", str(f["value"])).strip()[:200])
        if set(d) - PLAIN_KEYS or "period" not in d:
            continue
        c, p = d.get("concept", ""), d["period"]
        if "/" in p:
            a, b = p.split("/", 1)
            start, end = _start(a), _day(b)
        else:
            start, end = "", _day(p)
        if start and c.startswith("ifrs-full:"):
            durations.add(((date.fromisoformat(end) - date.fromisoformat(start)).days + 1, end))
        if c in REVENUE or EMPLOYEES.search(c.split(":")[-1]):
            facts.append({"c": c, "v": str(f.get("value", "")), "u": d.get("unit", ""), "s": start, "e": end,
                          "n": d.get("entity", "")})
    return {"facts": facts, "durations": sorted(durations), "names": sorted(names)}


def scale_slim(doc: dict) -> dict:
    """Auszug für die Skalierungsprüfung: Gewinn, Ergebnis je Aktie und Aktienzahlen (undimensioniert)."""
    facts = []
    for f in (doc.get("facts") or {}).values():
        d = f.get("dimensions") or {}
        if set(d) - PLAIN_KEYS or "period" not in d or d.get("concept") not in SCALE:
            continue
        p = d["period"]
        start, end = (_start(p.split("/", 1)[0]), _day(p.split("/", 1)[1])) if "/" in p else ("", _day(p))
        facts.append({"c": d["concept"], "v": str(f.get("value", "")), "u": d.get("unit", ""), "s": start, "e": end,
                      "n": d.get("entity", "")})
    return {"facts": facts}


def report_from(s: dict) -> Report:
    return Report([Fact(x["c"], x["v"], x["u"], x["s"], x["e"], x.get("n", "")) for x in s.get("facts", [])],
                  [tuple(x) for x in s.get("durations", [])], list(s.get("names", [])))


def filings(client: CachedClient, week: str | None = None) -> dict[str, list[Filing]]:
    """Alle Berichte mit xBRL-JSON, je LEI (neueste zuerst). Cache gilt eine Kalenderwoche."""
    if week is None:
        y, w, _ = date.today().isocalendar()
        week = f"{y}-W{w:02d}"
    out: dict[str, list[Filing]] = {}
    page = 1
    while True:
        d = client.get_json(f"{BASE}/api/filings", params={"fields[filing]": LIST_FIELDS, "page[size]": PAGE,
                                                            "page[number]": page},
                            timeout=180, cache_tag=f"list-{week}")
        for x in d.get("data") or []:
            a = x.get("attributes") or {}
            if not a.get("json_url") or not a.get("fxo_id"):
                continue
            lei = a["fxo_id"].split("-", 1)[0]
            out.setdefault(lei, []).append(Filing(lei, a.get("period_end") or "", a["json_url"],
                                                  a.get("report_url") or a.get("viewer_url") or "",
                                                  int(a.get("error_count") or 0), a.get("country") or ""))
        if "next" not in (d.get("links") or {}):
            break
        page += 1
    for fs in out.values():
        fs.sort(key=lambda f: (f.period_end, -f.error_count), reverse=True)
    log.info("ESEF: %d Berichte von %d Emittenten", sum(len(v) for v in out.values()), len(out))
    return out


def report(client: CachedClient, f: Filing) -> Report | None:
    try:
        return report_from(client.get_json(BASE + f.json_url, timeout=180, transform=slim, cache_tag="slim2"))
    except Exception as ex:  # Abbruch, kaputte Datei
        log.warning("ESEF %s %s: %s", f.lei, f.period_end, ex)
        return None


def scale_facts(client: CachedClient, f: Filing) -> list[Fact] | None:
    """Fakten für die Skalierungsprüfung (eigener Cache-Auszug; nur bei großen Umsätzen abgerufen)."""
    try:
        return report_from(client.get_json(BASE + f.json_url, timeout=180, transform=scale_slim,
                                           cache_tag="scale1")).facts
    except Exception as ex:
        log.warning("ESEF %s %s: %s", f.lei, f.period_end, ex)
        return None


def is_annual(r: Report, period_end: str) -> bool:
    """Jahresbericht: ein 12-Monats-Zeitraum endet am Berichtsende, kein Halbjahres- oder 9-Monats-Zeitraum.
    Ein Quartal (4. Quartal) allein spricht nicht dagegen – manche Jahresberichte zeigen es mit; Zwischenberichte
    mit „letzte 12 Monate“ tragen immer auch den Zeitraum seit Jahresbeginn (6 oder 9 Monate)."""
    ends = [d for d, e in r.durations if e == period_end]
    return any(350 <= d <= 380 for d in ends) and not any(150 <= d <= 290 for d in ends)


def annual_report(client: CachedClient, fs: list[Filing], tries: int = 8) -> tuple[Filing, Report] | None:
    """Der neueste Jahresbericht unter den letzten `tries` Berichten (Zwischenberichte werden übersprungen;
    mehrere Fassungen derselben Periode werden alle geprüft)."""
    for f in fs[:tries]:
        r = report(client, f)
        if r and is_annual(r, f.period_end):
            return f, r
    return None
