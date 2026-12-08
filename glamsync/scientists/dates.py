"""Lebensdaten aus der GND (Personen) und aus Wikidata vergleichen (ohne Netz).

GND-Formen (Erkundung 07.12.2026, Personen-Dump 13.10.2026):
    1872 | 1872-09 | 1872-09-06 | -0050                       → Jahr/Monat/Tag (Genauigkeit 9/10/11)
    [1872] | [06.09.1872]                                       → ermittelt, sonst wie oben
    [18XX] | [19. Jh.]                                          → Jahrhundert (/7, Jahr 1850: nicht auf 00)
    [187X]                                                      → Jahrzehnt (/8)
    [XXXX]                                                      → unbekannt
    [1872?] | [1872/1873] | [um 1872] | [ca. 1872] | [nach 1872] | [vor 1872] | [fl. 1872] → zu_pruefen

Nie raten: Was nicht eindeutig ist, bleibt `zu_pruefen` und wird nicht als Wert vorgeschlagen.
Tagesgenaue Daten aus Staaten mit julianischem Kalender (Profil `kalender`) vor der Umstellung → zu_pruefen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

OK, CHECK, UNKNOWN, UNREADABLE = "ok", "zu_pruefen", "unbekannt", "unlesbar"


@dataclass(frozen=True)
class GndDate:
    raw: str
    status: str
    year: int | None = None
    month: int = 0
    day: int = 0
    precision: int = 0          # Wikidata: 7 Jahrhundert, 8 Jahrzehnt, 9 Jahr, 10 Monat, 11 Tag
    note: str = ""

    @property
    def usable(self) -> bool:
        return self.status == OK and self.year is not None

    def qs_time(self) -> str:
        """QuickStatements-Zeitwert, z. B. +1872-09-06T00:00:00Z/11."""
        sign = "-" if (self.year or 0) < 0 else "+"
        return f"{sign}{abs(self.year or 0):04d}-{self.month:02d}-{self.day:02d}T00:00:00Z/{self.precision}"

    def text(self) -> str:
        if self.year is None:
            return ""
        if self.precision == 7:
            return f"{(self.year - 1) // 100 + 1}. Jh."
        if self.precision == 8:
            return f"{self.year}er"
        if self.precision == 11:
            return f"{self.year:04d}-{self.month:02d}-{self.day:02d}"
        if self.precision == 10:
            return f"{self.year:04d}-{self.month:02d}"
        return str(self.year)


_ISO = re.compile(r"^(-?)(\d{1,4})(?:-(\d{2})(?:-(\d{2}))?)?$")
_DOTTED = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{3,4})$")
_UNCERTAIN = re.compile(r"\?|/|\b(um|ca\.?|circa|nach|vor|fl\.?|zwischen|oder|bis|ab)\b", re.I)


def _day_ok(m: int, d: int) -> bool:
    return 1 <= m <= 12 and 1 <= d <= 31


def parse_gnd(raw: str) -> GndDate:
    s = (raw or "").strip()
    if not s:
        return GndDate(raw, UNKNOWN)
    bracket = s.startswith("[") and s.endswith("]")
    core = s[1:-1].strip() if bracket else s
    if re.fullmatch(r"[Xx]{4}", core):
        return GndDate(raw, UNKNOWN)
    if _UNCERTAIN.search(core):
        y = re.search(r"\d{3,4}", core)
        return GndDate(raw, CHECK, int(y.group()) if y else None, note="unsicher/Zeitraum")
    if m := re.fullmatch(r"(\d{2})[Xx]{2}", core):
        return GndDate(raw, OK, int(m.group(1)) * 100 + 50, precision=7, note="Jahrhundert")
    if m := re.fullmatch(r"(\d{3})[Xx]", core):
        return GndDate(raw, OK, int(m.group(1)) * 10, precision=8, note="Jahrzehnt")
    if m := re.fullmatch(r"(\d{1,2})\.\s*Jh\.?", core):
        return GndDate(raw, OK, (int(m.group(1)) - 1) * 100 + 50, precision=7, note="Jahrhundert")
    if m := _DOTTED.fullmatch(core):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if not _day_ok(mo, d):
            return GndDate(raw, UNREADABLE)
        return GndDate(raw, OK, y, mo, d, 11, note="ermittelt" if bracket else "")
    if m := _ISO.fullmatch(core):
        y = int(m.group(2)) * (-1 if m.group(1) else 1)
        mo, d = int(m.group(3) or 0), int(m.group(4) or 0)
        if (mo and not 1 <= mo <= 12) or (d and not _day_ok(mo, d)):
            return GndDate(raw, UNREADABLE)
        prec = 11 if d else 10 if mo else 9
        return GndDate(raw, OK, y, mo, d, prec, note="ermittelt" if bracket else "")
    return GndDate(raw, UNREADABLE)


def calendar_check(date: GndDate, countries, julian_until: dict[str, int]) -> GndDate:
    """Tagesgenaues Datum in einem Staat mit julianischem Kalender vor der Umstellung → zu_pruefen."""
    if not date.usable or date.precision < 11:
        return date
    hits = [q for q in countries if q in julian_until and date.year <= julian_until[q]]
    if not hits:
        return date
    return GndDate(date.raw, CHECK, date.year, date.month, date.day, date.precision,
                   note=f"julianischer Kalender möglich ({', '.join(sorted(hits))})")


# --- Wikidata-Zeitwerte ------------------------------------------------------------------------------
def wd_parts(v: dict) -> tuple[int, int, int, int] | None:
    """{"time": "+1872-09-06T00:00:00Z", "precision": 11} → (Jahr, Monat, Tag, Genauigkeit)."""
    if not isinstance(v, dict) or "time" not in v:
        return None
    m = re.match(r"^([+-])(\d+)-(\d{2})-(\d{2})", v["time"])
    if not m:
        return None
    y = int(m.group(2)) * (-1 if m.group(1) == "-" else 1)
    return y, int(m.group(3)), int(m.group(4)), int(v.get("precision", 9))


def same(wd_value: dict, g: GndDate) -> bool | None:
    """Stimmen Wikidata-Wert und GND-Datum bei gemeinsamer Genauigkeit überein? None = nicht vergleichbar."""
    p = wd_parts(wd_value)
    if p is None or not g.usable:
        return None
    y, mo, d, prec = p
    common = min(prec, g.precision)
    if common <= 7:
        return (y - 1) // 100 == (g.year - 1) // 100
    if common == 8:
        return y // 10 == g.year // 10
    if y != g.year:
        return False
    if common >= 10 and mo != g.month:
        return False
    if common >= 11 and d != g.day:
        return False
    return True


def compare(wd_values: list, g: GndDate) -> str:
    """identisch | konflikt | fehlt_in_wikidata | kein_treffer (GND ohne verwertbares Datum)."""
    if not g.usable:
        return "kein_treffer"
    vals = [v for v in wd_values if wd_parts(v)]
    if not vals:
        return "fehlt_in_wikidata"
    return "identisch" if any(same(v, g) for v in vals) else "konflikt"
