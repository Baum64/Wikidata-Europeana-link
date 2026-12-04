from glamsync import population as P


def src(date, value, precision=11, **kw):
    return P.SourceValue(date, precision, value, "https://example.org/x", **kw)


def test_nur_fehlende_jahre_und_abweichungen():
    res = P.compare(
        [src("2018-12-31", 100), src("2019-12-31", 101), src("2020-12-31", 102), src("2021-12-31", 103)],
        [P.Statement(100, "2019-09-30", 11), P.Statement(999, "2020-12-31", 11), P.Statement(103, "2021-00-00", 9)])
    assert not res.new and [v.date for v in res.manual] == ["2018-12-31"]
    hints = [h for _, _, h in res.review]
    assert any(h.startswith("Abweichung") for h in hints)
    assert any("Gebietsstand statt Stichtag" in h for h in hints)
    assert len(res.present) == 2


def test_gleicher_wert_wird_nicht_vorgeschlagen():
    # QuickStatements würde P585 an die vorhandene bzw. erste Aussage mit diesem Wert hängen
    res = P.compare([src("2018-12-31", 100), src("2019-12-31", 101), src("2000-12-31", 7), src("2001-12-31", 7)],
                    [P.Statement(100, "2019-09-30", 11)])
    assert [v.date for v in res.new] == ["2000-12-31"]
    assert [v.date for v in res.manual] == ["2001-12-31", "2018-12-31"]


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
            (None, None, "Land", "RB", "Kreis", "VB", "Gem", None, None, "insgesamt", "männlich", "weiblich"), ()]
    rows = [("60", "63", "03", "1", "58", "0037", "037", "Wolfenbüttel, Stadt", 78.74, 52604, 25797, 26807),
            (60, None, "01", None, "01", None, 0, "Test", 1.0, 5, None, None),
            ("40", None, "03", "1", "58", None, None, "Kreis", 1, 2, 1, 1)]
    data = P.parse_gv_rows(head + rows)
    assert data["03158037"] == (52604, 78.74, "Wolfenbüttel, Stadt", 25797, 26807)
    assert data["01001000"] == (5, 1.0, "Test", None, None) and len(data) == 2


def test_neuer_wert_mit_maennern_und_frauen():
    v = src("2024-12-31", 52604, male=25797, female=26807)
    cols = P.qs_line("Q4122", v, "2026-12-01").split("\t")
    assert cols[5:9] == ["P1540", "25797", "P1539", "26807"]
    # Summe passt nicht → keine Qualifikatoren
    assert "P1540" not in P.qs_line("Q4122", src("2024-12-31", 52605, male=25797, female=26807), "2026-12-01")


def test_maenner_frauen_an_vorhandene_aussagen():
    a = src("2000-12-31", 10, male=4, female=6)
    b = src("2001-12-31", 11, male=5, female=6)
    c = src("2002-12-31", 12, male=6, female=6)
    d = src("2003-12-31", 13, male=6, female=7)
    statements = [P.Statement(10, "2000-12-31", 11, urls=("https://example.org/x",)),
                  P.Statement(11, "2001-12-31", 11, male=5, female=6),
                  P.Statement(12, "2002-12-31", 11), P.Statement(12, "2010-12-31", 11),
                  P.Statement(13, "2003-12-31", 11, male=7, female=6)]
    add, review = P.sex_additions(P.compare([a, b, c, d], statements), statements)
    assert [v.date for v, _ in add] == ["2000-12-31"]
    hints = [h for _, _, h in review]
    assert any("mehrfach" in h for h in hints) and any("weichen ab" in h for h in hints)
    line = P.qs_sex_line("Q1", a, add[0][1], "2026-12-01").split("\t")
    assert line == ["#Q1", "P1082", "10", "P1540", "4", "P1539", "6"]  # Fundstelle schon vorhanden
    assert "S854" in P.qs_sex_line("Q1", a, P.Statement(10, "2000-12-31", 11), "2026-12-01")


def test_qualifikatoren_aus_wikidata():
    claim = {"mainsnak": {"datavalue": {"value": {"amount": "+10"}}}, "rank": "normal",
             "qualifiers": {"P585": [{"datavalue": {"value": {"time": "+2000-12-31T00:00:00Z", "precision": 11}}}],
                            "P1540": [{"datavalue": {"value": {"amount": "+4"}}}],
                            "P1539": [{"datavalue": {"value": {"amount": "+6"}}}]},
             "references": [{"snaks": {"P854": [{"datavalue": {"value": "https://example.org/x"}}]}}]}
    st = P.parse_statements([claim])[0]
    assert (st.male, st.female, st.urls) == (4, 6, ("https://example.org/x",))


def test_stichtag_im_kopf():
    import datetime as dt
    ok = [(), (), (), (), (None, None, "Gebietsstand am 01.01.1988", "am 31.12.1987")]
    assert P.gv_reference_date_ok(ok, 1987) and not P.gv_reference_date_ok(ok, 1988)
    vz = [(), (), (), (), (None, "Gebietsstand am 31.12.1965", dt.datetime(1961, 6, 6))]
    assert not P.gv_reference_date_ok(vz, 1965)
    assert P.gv_reference_date_ok([(), (), (), (), (None, dt.datetime(1953, 12, 31))], 1953)


def test_alte_ags_nur_mit_gleichem_namen():
    g = P.Germany(None, editions={})
    g._years = {1980: {"03158037": (1, 1.0, "Andere Gemeinde", None, None)},
                1985: {"03158037": (2, 1.0, "Wolfenbüttel, Stadt", None, None)},
                2000: {"03158037": (3, 1.0, "Wolfenbüttel, Stadt", None, None)}}
    values, notes = g.series(["03158037"])
    assert [v.year for v in values] == ["1985", "2000"] and any("anderen Namen: 1980" in n for n in notes)


OLD_HEAD = [("Gemeinden in Deutschland am 31.12.1950\nmit Fläche und Bevölkerung zum 13.09.1950",), (),
            ("Satz-art", "Kennziffer", None, None, None, "Gemeindename", "Fläche km2", "Bevölkerung"),
            (None, "Land", "RB", "Kreis", None, None, None, "insgesamt", "je km2"),
            (None, "Gebietsstand am 31.12.1950", None, None, None, None, None, "am 13.09.1950")]


def test_alter_auszug_und_zuordnung():
    rows = [(10, "13", "", "", None, "Niedersachsen", None, None),
            (40, "13", "7", "36", None, "Wolfenbüttel", None, None),
            (60, "13", "7", "36", None, "Wolfenbüttel,\xa0Stadt", 20.5, 30000),
            (60, "13", "7", "36", None, "Neustadt", 3.0, 500),
            (40, "13", "1", "35", None, "Hannover", None, None),
            (60, "13", "1", "35", None, "Neustadt", 4.0, 800),
            (10, "14", "", "", None, "Nordrhein-Westfalen", None, None),
            (40, "14", "1", "11", None, "Düsseldorf, Stadt", None, None),
            (60, "14", "1", "11", None, "Wolfenbüttel", 1.0, 1)]
    tree = P.parse_gv_tree(OLD_HEAD + rows)
    assert len(tree) == 4 and tree[0].kreis == "Wolfenbüttel" and tree[0].name == "Wolfenbüttel, Stadt"
    hit, _ = P.match_old(tree, "Niedersachsen", "Wolfenbüttel", "Wolfenbüttel, Stadt")
    assert hit.numbers[0] == 30000
    hit, _ = P.match_old(tree, "Niedersachsen", "Region Hannover", "Neustadt a. Rbge., Stadt")
    assert hit is None  # anderer Name
    hit, _ = P.match_old(tree, "Niedersachsen", "Region Hannover", "Neustadt, Stadt")
    assert hit.numbers[0] == 800  # gleichnamig → Kreis entscheidet
    assert P.match_old(tree, "Niedersachsen", "Celle", "Neustadt")[1] == "mehrdeutig"
    assert P.gv_old_date_ok(OLD_HEAD, "1950-09-13") and not P.gv_old_date_ok(OLD_HEAD, "1950-12-31")


def test_kontext_aus_neuem_auszug():
    head = [("t",), (), ("Satzart", "T", "ARS", None, None, None, None, "Gemeindename", "Fläche km2", "Bevölkerung"),
            (None, None, "Land", "RB", "Kreis", "VB", "Gem", None, None, "insgesamt"), ()]
    rows = [("10", None, "03", None, None, None, None, "Niedersachsen"),
            ("40", "44", "03", "1", "58", None, None, "Wolfenbüttel"),
            ("60", "63", "03", "1", "58", "0037", "037", "Wolfenbüttel, Stadt", 78.74, 52604)]
    ctx = {}
    P.parse_gv_rows(head + rows, ctx)
    assert ctx == {"03": "Niedersachsen", "03158": "Wolfenbüttel"}


def test_freigegebene_zeilen(tmp_path):
    f = tmp_path / "x_frei_part01.txt"
    f.write_text("Q1\tP1082\t10\tP585\t+2000-12-31T00:00:00Z/11\tS854\t\"u\"\n"
                 "Q1\tP1082\t11\tP1540\t5\tP1539\t6\n#Q2\tP1082\t3\n# Kommentar\n", encoding="utf-8")
    assert P.released_lines([f]) == {("Q1", 10, "2000-12-31"), ("Q1", 11, "")}


def test_zuordnung_ueber_stadtzusatz():
    rows = [P.OldRow("Niedersachsen", "Burgdorf", (21257, 9.0, "Lehrte, Stadt", None, None)),
            P.OldRow("Niedersachsen", "Meppen", (358, 3.0, "Lehrte", None, None)),
            P.OldRow("Niedersachsen", "Blankenburg", (56, 3.0, "Braunlage, Forst, gemfr. Gebiet", None, None)),
            P.OldRow("Niedersachsen", "Blankenburg", (5723, 3.0, "Braunlage, Stadt", None, None))]
    assert P.match_old(rows, "Niedersachsen", "Region Hannover", "Lehrte, Stadt")[0].numbers[0] == 21257
    assert P.match_old(rows, "Niedersachsen", "Goslar", "Braunlage, Stadt")[0].numbers[0] == 5723


def test_namensformen_sh_saar():
    assert P._plain("St. Ingbert, Stadt") == P._plain("Sankt Ingbert, Stadt") == "sankt ingbert"
    assert P.name_variants("Neustadt in Holstein, Stadt")[-1] == "neustadt"
    assert P.name_variants("Lauenburg/Elbe, Stadt")[-1] == "lauenburg"
    rows = [P.OldRow("Saarland", "Ottweiler", (45625, 3.0, "Neunkirchen/Saar, Stadt", None, None)),
            P.OldRow("Saarland", "Sankt Wendel", (508, 3.0, "Neunkirchen/Nahe", None, None))]
    assert P.match_old(rows, "Saarland", "Neunkirchen", "Neunkirchen, Stadt")[0].numbers[0] == 45625
    rows = [P.OldRow("Schleswig-Holstein", "Oldenburg (Holstein)", (14466, 3.0, "Neustadt (Holstein), Stadt", None, None))]
    assert P.match_old(rows, "Schleswig-Holstein", "Ostholstein", "Neustadt in Holstein, Stadt")[0]


def test_saarland_1956_stichtag():
    assert P.GV_OLD_LAND[(1956, "Saarland")][0] == "1956-12-31"


def test_berlin_west_ist_nicht_berlin():
    assert P._plain("Berlin (West), Stadt") != P._plain("Berlin, Stadt")
    g = P.Germany(None, editions={})
    g._years = {1985: {"11000000": (1860084, 480.0, "Berlin (West), Stadt", None, None)},
                2000: {"11000000": (3382169, 891.0, "Berlin, Stadt", None, None)}}
    g._old = {}
    values, _ = g.series(["11000000"])
    assert [v.year for v in values] == ["2000"]


def test_wikidata_nur_jahr_ist_keine_abweichung():
    res = P.compare([src("1987-12-31", 556302)], [P.Statement(551904, "1987-00-00", 9)])
    assert not res.new and "Jahresangabe" in res.review[0][2] and len(res.present) == 1


def test_spread_keeps_two_year_gap_to_existing_and_chosen():
    new = [P.SourceValue(f"{y}-01-01", 11, 1000 + y, "u") for y in range(2002, 2027)]
    have = [P.Statement(1, "2016-01-01", 11), P.Statement(2, "2018-01-01", 11),
            P.Statement(3, "2017-01-01", 11, rank="deprecated")]
    keep, later = P.spread(new, have, 2)
    assert [v.year for v in keep] == ["2002", "2004", "2006", "2008", "2010", "2012", "2014",
                                      "2020", "2022", "2024", "2026"]
    assert len(keep) + len(later) == len(new)


def test_spread_census_year_precision():
    new = [P.SourceValue("2001", 9, 5, "u"), P.SourceValue("2002-01-01", 11, 6, "u"),
           P.SourceValue("2003-01-01", 11, 7, "u")]
    keep, _ = P.spread(new, [], 2)
    assert [v.date for v in keep] == ["2001", "2003-01-01"]
