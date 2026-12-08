"""scientists: GND-Lebensdaten lesen und mit Wikidata vergleichen (ohne Netz)."""

from glamsync.scientists import dates as D


def test_iso_forms():
    assert D.parse_gnd("1872").precision == 9
    g = D.parse_gnd("1872-09-06")
    assert (g.year, g.month, g.day, g.precision, g.status) == (1872, 9, 6, 11, "ok")
    assert g.qs_time() == "+1872-09-06T00:00:00Z/11"
    assert D.parse_gnd("1872-09").precision == 10
    assert D.parse_gnd("-0050").year == -50


def test_brackets_determined():
    g = D.parse_gnd("[06.09.1872]")
    assert g.usable and g.precision == 11 and g.note == "ermittelt"
    assert D.parse_gnd("[1872]").usable


def test_century_and_decade():
    c = D.parse_gnd("[18XX]")
    assert (c.year, c.precision) == (1850, 7) and c.year % 100 != 0
    assert D.parse_gnd("[19. Jh.]").year == 1850
    assert D.parse_gnd("[187X]").precision == 8
    assert D.parse_gnd("[XXXX]").status == "unbekannt"


def test_uncertain_forms_are_never_values():
    for raw in ("[1872?]", "[1872/1873]", "[um 1872]", "[ca. 1872]", "[nach 1872]", "[vor 1872]", "[fl. 1872]"):
        g = D.parse_gnd(raw)
        assert g.status == "zu_pruefen" and not g.usable, raw


def test_unreadable():
    assert D.parse_gnd("1872-13").status == "unlesbar"
    assert D.parse_gnd("irgendwann").status == "unlesbar"


def test_julian_calendar_check():
    g = D.parse_gnd("1872-09-06")
    assert D.calendar_check(g, ["Q34266"], {"Q34266": 1918}).status == "zu_pruefen"
    assert D.calendar_check(g, ["Q183"], {"Q34266": 1918}).usable
    assert D.calendar_check(D.parse_gnd("1872"), ["Q34266"], {"Q34266": 1918}).usable   # nur Tagesdaten


def test_compare_with_wikidata():
    g = D.parse_gnd("1872-09-06")
    assert D.compare([{"time": "+1872-09-06T00:00:00Z", "precision": 11}], g) == "identisch"
    assert D.compare([{"time": "+1872-00-00T00:00:00Z", "precision": 9}], g) == "identisch"
    assert D.compare([{"time": "+1873-00-00T00:00:00Z", "precision": 9}], g) == "konflikt"
    assert D.compare([{"time": "+1872-08-25T00:00:00Z", "precision": 11}], g) == "konflikt"
    assert D.compare([], g) == "fehlt_in_wikidata"
    assert D.compare([{"time": "+1872-00-00T00:00:00Z", "precision": 9}], D.parse_gnd("[um 1872]")) == "kein_treffer"
    assert D.compare([{"time": "+1801-00-00T00:00:00Z", "precision": 7}], D.parse_gnd("[18XX]")) is not None
