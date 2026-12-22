"""ESEF-Auszug und Kennzahlen-Vorschläge (ohne Netz)."""

from decimal import Decimal

from glamsync import kennzahlen as K
from glamsync.sources import esef as X

LEI = "W9NG6WMZIYEU8VEDOG48"


def fact(concept, value, period, unit="iso4217:DKK", **dims):
    return {"value": value, "dimensions": {"concept": concept, "entity": f"scheme:{LEI}", "period": period,
                                           **({"unit": unit} if unit else {}), **dims}}


def doc(*facts):
    return {"facts": {str(i): f for i, f in enumerate(facts)}}


FY25 = "2025-01-01T00:00:00/2026-01-01T00:00:00"
FY24 = "2024-01-01T00:00:00/2025-01-01T00:00:00"


def annual():
    return X.report_from(X.slim(doc(
        fact("ifrs-full:Revenue", "73244000000.0", FY25),
        fact("ifrs-full:Revenue", "71034000000.0", FY24),
        fact("ifrs-full:Revenue", "1000.0", FY25, **{"ifrs-full:SegmentsAxis": "x:Wind"}),  # Segment → weg
        fact("ifrs-full:ProfitLoss", "5.0", FY25),
        fact("esrs:NumberOfEmployeesHeadCount", "8400", "2026-01-01T00:00:00", unit="xbrli:pure"),
    )))


def test_periods_are_half_open():
    r = annual()
    rev = [f for f in r.facts if f.concept == "ifrs-full:Revenue"]
    assert {(f.start, f.end, f.days) for f in rev} == {("2025-01-01", "2025-12-31", 365),
                                                      ("2024-01-01", "2024-12-31", 366)}
    assert all(f.value != "1000.0" for f in rev)  # dimensionierte Fakten fallen weg
    assert X.is_annual(r, "2025-12-31")


def test_interim_report_is_not_annual():
    r = X.report_from(X.slim(doc(
        fact("ifrs-full:Revenue", "32066000000", "2025-10-01T00:00:00/2026-10-01T00:00:00"),  # letzte 12 Monate
        fact("ifrs-full:Revenue", "24000000000", "2026-01-01T00:00:00/2026-10-01T00:00:00"),  # 9 Monate
    )))
    assert not X.is_annual(r, "2026-09-30")


def test_pick_revenue_with_previous_year():
    v, cur, concept, prev = K.pick_revenue(annual(), "2025-12-31", LEI)
    assert (v, cur, concept, prev) == (Decimal("73244000000.0"), "DKK", "ifrs-full:Revenue", Decimal("71034000000.0"))
    assert K.fmt(v) == "73244000000"


def test_pick_revenue_other_entity_or_missing():
    r = X.report_from(X.slim(doc(fact("ifrs-full:Revenue", "5", FY25))))
    assert isinstance(K.pick_revenue(r, "2025-12-31", "529900AAAAAAAAAAAA00"), str)
    assert isinstance(K.pick_revenue(X.Report(), "2025-12-31", LEI), str)


def test_pick_employees():
    assert K.pick_employees(annual(), "2025-12-31", LEI) == (Decimal("8400"), "esrs:NumberOfEmployeesHeadCount")


def st(amount, unit="Q25417", year="", preferred=False):
    return {"amount": Decimal(amount), "unit": unit, "year": year, "preferred": preferred}


def test_decide():
    v = Decimal("73244000000")
    new = K.decide("Q1", "P2139", v, "Q25417", "2025-12-31", [], LEI, "https://x")
    assert [r.action for r in new] == ["neu"]
    same = K.decide("Q1", "P2139", v, "Q25417", "2025-12-31", [st("73200000000", year="2025")], LEI, "u")
    assert same[0].action == "vorhanden"  # ±0,5 %
    other = K.decide("Q1", "P2139", v, "Q25417", "2025-12-31", [st("9800000000", "Q4916", "2025")], LEI, "u")
    assert other[0].action == "bericht"  # gleicher Jahrgang, andere Währung
    newer = K.decide("Q1", "P2139", v, "Q25417", "2025-12-31", [st("1", year="2026")], LEI, "u")
    assert newer[0].action == "bericht"
    pref = K.decide("Q1", "P2139", v, "Q25417", "2025-12-31", [st("1", year="2022", preferred=True)], LEI, "u")
    assert [r.action for r in pref] == ["neu", "bericht"] and pref[1].note.startswith("Vorzugsrang")


def test_command():
    r = K.Row("Q1241260", "P2139", "73244000000", "Q25417", "2025-12-31", "neu", url="https://filings.xbrl.org/a.xhtml")
    assert K.command(r, "2026-12-19") == ("Q1241260\tP2139\t73244000000U25417\tP585\t+2025-12-31T00:00:00Z/11"
                                          '\tS854\t"https://filings.xbrl.org/a.xhtml"\tS813\t+2026-12-19T00:00:00Z/11')
    e = K.Row("Q1", "P1128", "8400", "", "2025-12-31", "pruefen", url="https://x")
    assert K.command(e, "2026-12-19").startswith("Q1\tP1128\t8400\tP585")


def test_annual_report_may_show_fourth_quarter():
    r = X.report_from(X.slim(doc(
        fact("ifrs-full:Revenue", "6000", "2025-10-01T00:00:00/2026-10-01T00:00:00"),
        fact("ifrs-full:Revenue", "1600", "2026-07-01T00:00:00/2026-10-01T00:00:00"),  # 4. Quartal
    )))
    assert X.is_annual(r, "2026-09-30")


def test_latest_unit():
    assert K.latest_unit([st("1", "Q4916", "2021"), st("2", "Q25417", "")]) == "Q4916"
    assert K.latest_unit([st("2", "Q25417", "")]) == "Q25417"
    assert K.latest_unit([]) == ""


def test_report_name_is_read():
    r = X.report_from(X.slim(doc({"value": "Ørsted A/S", "dimensions": {"concept": X.NAME, "entity": f"scheme:{LEI}",
                                                                      "period": FY25}})))
    assert r.names == ["Ørsted A/S"]


def test_name_check():
    assert K.name_check(["Ørsted A/S"], ["Ørsted", "Orsted"], "Ørsted A/S") is None
    # EVN-Bericht unter der LEI der Herausgebergemeinschaft Wertpapier-Mitteilungen
    a, n = K.name_check(["EVN AG"], ["Herausgebergemeinschaft Wertpapier-Mitteilungen"],
                        "Herausgebergemeinschaft Wertpapier-Mitteilungen Keppler, Lehmann GmbH & Co. KG")
    assert a == "bericht" and "fremder LEI" in n
    # Umfirmierung: Bericht und GLEIF neu, Item alt
    a, n = K.name_check(["Quadient S.A."], ["Neopost"], "QUADIENT S.A.")
    assert a == "pruefen"
    assert K.name_check([], ["X"], "X")[0] == "pruefen"


def test_parent_check():
    # SPIE SA berichtet unter der LEI der Tochter SPIE Operations
    a, n = K.parent_check(["SPIE SA"], ["SPIE OPERATIONS"], "SPIE SA", "969500TJNS5GSFWJ8X85")
    assert a == "bericht" and "Muttergesellschaft" in n
    assert K.parent_check(["SPIE Operations"], ["SPIE OPERATIONS"], "SPIE SA", "969500TJNS5GSFWJ8X85") is None
    assert K.parent_check(["SPIE SA"], ["SPIE OPERATIONS"], "", "") is None


def scale_report(profit, eps, shares=None):
    fy = "2025-01-01T00:00:00/2026-01-01T00:00:00"
    fs = [fact(X.PROFIT, profit, fy, "iso4217:EUR"), fact(X.EPS, eps, fy, "iso4217:EUR/xbrli:shares")]
    if shares:
        fs.append(fact("ifrs-full:WeightedAverageShares", shares, fy, "xbrli:shares"))
    return X.report_from(X.scale_slim(doc(*fs))).facts


def test_scale_check():
    # Zest 2025: Euro als Tausend Euro ausgezeichnet, keine Aktienzahl
    assert "zu groß" in K.scale_check(scale_report("-1157728000.0", "-0.006"), "2025-12-31")
    # mit Aktienzahl: 7,6 Mrd / 0,057 = 134 Mrd gegenüber 134,6 Mio
    assert "Faktor" in K.scale_check(scale_report("7610326000", "0.057", "134597143"), "2025-12-31")
    # SPIE 2021: EPS falsch (106 statt 1,06), Beträge richtig
    assert K.scale_check(scale_report("169099000", "106", "160139776"), "2025-12-31") is None
    # Vivendi 2025: Aktienzahl falsch ausgezeichnet (1.029.918 statt ~1 Mrd.), Beträge richtig
    assert K.scale_check(scale_report("-307000000", "-0.307", "1029918"), "2025-12-31") is None
    # OMV Petrom: wirklich rund 62 Mrd. Aktien
    assert K.scale_check(scale_report("8000000000", "0.13"), "2025-12-31") is None
    # Ferro 2022: Tausend als Einheiten (21.241 Aktien errechnet)
    assert "zu klein" in K.scale_check(scale_report("65423", "3.08"), "2025-12-31", Decimal(210000))
    # Mercator 2020: Umsatz 2,1 Mrd. richtig, nur das EPS falsch ausgezeichnet
    assert K.scale_check(scale_report("12000000", "1985"), "2025-12-31", Decimal(2127256000)) is None
    # Brunello Cucinelli 2025: Umsatz 188.000, EPS 1.986,5
    assert "uneinheitlich" in K.scale_check(scale_report("135000", "1986.5"), "2025-12-31", Decimal(188000))
    assert K.scale_check(scale_report("-2288000", "-0.01"), "2025-12-31", Decimal(1353000)) is None
    # normal
    assert K.scale_check(scale_report("169099000", "1.06", "160139776"), "2025-12-31") is None
    assert K.scale_check(scale_report("169099000", "1.06"), "2025-12-31") is None
