from glamsync import population as P


def src(date, value, precision=11, **kw):
    return P.SourceValue(date, precision, value, "https://example.org/x", **kw)


def test_nur_fehlende_jahre_und_abweichungen():
    res = P.compare(
        [src("2018-12-31", 100), src("2019-12-31", 101), src("2020-12-31", 102), src("2021-12-31", 103)],
        [P.Statement(100, "2019-09-30", 11), P.Statement(999, "2020-12-31", 11), P.Statement(103, "2021-00-00", 9)])
    assert [v.date for v in res.new] == ["2018-12-31"]
    hints = [h for _, _, h in res.review]
    assert any(h.startswith("Abweichung") for h in hints)
    assert any("Gebietsstand statt Stichtag" in h for h in hints)
    assert len(res.present) == 2


def test_stichtag_geht_volkszaehlung_vor():
    res = P.compare([src("2011", 5, 9), src("2011-01-01", 4), src("1869", 1, 9)], [])
    assert [v.date for v in res.new] == ["1869", "2011-01-01"]


def test_volkszaehlung_gegen_jahreswechsel_ist_keine_abweichung():
    res = P.compare([src("2011", 5, 9)], [P.Statement(6, "2011-01-01", 11)])
    assert not res.new and res.review[0][2].startswith("anderer Stichtag")
    res = P.compare([src("1981", 5, 9)], [P.Statement(6, "1981-05-12", 11)])
    assert res.review[0][2].startswith("Abweichung")


def test_teilaussage_zaehlt_nicht():
    res = P.compare([src("2020-12-31", 5)], [P.Statement(1, "2020-12-31", 11, part=True)])
    assert len(res.new) == 1 and "P518" in res.review[0][2]


def test_qs_zeile():
    v = src("2023-12-31", 52000, method=P.Q_UPDATE, stated_in="Q1")
    assert P.qs_line("Q4122", v, "2026-11-30").split("\t") == [
        "#Q4122", "P1082", "52000", "P585", "+2023-12-31T00:00:00Z/11", "P459", "Q52679562", "S248", "Q1",
        "S854", '"https://example.org/x"', "S813", "+2026-11-30T00:00:00Z/11"]
    assert "+1869-00-00T00:00:00Z/9" in P.qs_line("Q1", src("1869", 3, 9), "2026-11-30")


def test_spruenge_und_jahresbereiche():
    notes = P.jumps([src("2000-12-31", 100, area=10.0), src("2001-12-31", 130, area=12.0)])
    assert "Gebietsänderung" in notes[0]
    assert P.year_ranges([1990, 1991, 1992, 2000]) == "1990–1992, 2000"


def test_gemeindeverzeichnis_zeilen():
    head = [("t",), (), ("Satzart", "T", "ARS", None, None, None, None, "Gemeindename", "Fläche km2", "Bevölkerung"),
            (None, None, "Land", "RB", "Kreis", "VB", "Gem", None, None, "insgesamt"), ()]
    rows = [("60", "63", "03", "1", "58", "0037", "037", "Wolfenbüttel, Stadt", 78.74, 52604),
            (60, None, "01", None, "01", None, 0, "Test", 1.0, 5), ("40", None, "03", "1", "58", None, None, "Kreis", 1, 2)]
    data = P.parse_gv_rows(head + rows)
    assert data["03158037"] == (52604, 78.74, "Wolfenbüttel, Stadt") and "01001000" in data and len(data) == 2
