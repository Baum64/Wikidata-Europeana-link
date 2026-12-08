"""scientists: Aussagen aus Fachquellen einordnen und als QuickStatements schreiben (ohne Netz)."""

from glamsync.scientists import statements as S

SRC = {"oebl": S.Source("oebl", "Q25666", "P6194", "R/Muster_1869"),
       "dnb": S.Source("dnb", "Q19044468", url="https://en.wikisource.org/wiki/X")}
DATE = "2026-12-07"


def st(v, refs=None, q=None, rank="normal"):
    return {"v": v, "rank": rank, "q": q or {}, "refs": refs or []}


def ent(**claims):
    return {"labels": {}, "descriptions": {}, "claims": claims}


def fact(p, v, src="oebl", **kw):
    return S.Fact("Q5", p, v, source=src, **kw)


def test_new_statement_with_reference_line():
    f = S.classify(fact("P108", "Q674568", qualifiers={"P580": "+1895-00-00T00:00:00Z/9"}), ent(), SRC, {})
    assert f.art == "neu"
    assert S.line(f, SRC["oebl"], DATE) == ("Q5\tP108\tQ674568\tP580\t+1895-00-00T00:00:00Z/9\tS248\tQ25666"
                                            "\tS6194\t\"R/Muster_1869\"\tS813\t+2026-12-07T00:00:00Z/11")
    assert "S854\t\"https://en.wikisource.org/wiki/X\"" in S.line(fact("P19", "Q1", "dnb"), SRC["dnb"], DATE)


def test_existing_value_gets_reference():
    e = ent(P463=[st("Q123885")])
    assert S.classify(fact("P463", "Q123885"), e, SRC, {}).art == "korrektur"
    e2 = ent(P463=[st("Q123885", refs=[{"P248": ["Q25666"]}])])
    assert S.classify(fact("P463", "Q123885"), e2, SRC, {}).art == "vorhanden"
    # Qualifikator fehlt noch → korrektur, obwohl die Quelle schon zitiert ist
    f = fact("P463", "Q123885", qualifiers={"P580": "+1888-00-00T00:00:00Z/9"})
    assert S.classify(f, e2, SRC, {}).art == "korrektur"


def test_dates_compare_exactly_and_conflict():
    e = ent(P570=[st({"time": "+1906-02-17T00:00:00Z", "precision": 11})])
    assert S.classify(fact("P570", "+1906-02-17T00:00:00Z/11"), e, SRC, {}).art == "korrektur"
    f = S.classify(fact("P570", "+1906-02-18T00:00:00Z/11"), e, SRC, {})
    assert f.art == "pruefen" and "1906-02-17" in f.note
    assert S.classify(fact("P20", "Q1085"), ent(P20=[st("Q131605")]), SRC, {}).art == "pruefen"
    assert S.classify(fact("P108", "Q2"), ent(P108=[st("Q1")]), SRC, {}).art == "neu"     # mehrwertig


def test_unplanned_qualifier_and_blocked_property():
    f = S.classify(fact("P166", "Q11415564", qualifiers={"P1810": "x"}), ent(), SRC, {})
    assert f.art == "pruefen" and "P1810" in f.note
    # P1027 „verliehen von“ ist an P166 geplant (Constraint geprüft 07.12.)
    assert S.classify(fact("P166", "Q11415564", qualifiers={"P1027": "Q185246"}), ent(), SRC, {}).art == "neu"
    assert S.classify(fact("P140", "Q1"), ent(), SRC, {}).art == "pruefen"
    assert S.classify(fact("P19", "Q1", src="fehlt"), ent(), SRC, {}).art == "pruefen"


def test_descriptions_never_overwrite():
    e = {"labels": {}, "descriptions": {"de": "Geologe"}, "claims": {}}
    assert S.classify(S.Fact("Q5", "Dde", "Geologe"), e, SRC, {}).art == "vorhanden"
    assert S.classify(S.Fact("Q5", "Dde", "österreichischer Geologe"), e, SRC, {}).art == "pruefen"
    assert S.classify(S.Fact("Q5", "Den", "geologist"), e, SRC, {}).art == "neu"
    assert S.line(S.Fact("Q5", "Den", "geologist (1869–1942)"), None, DATE) == 'Q5\tDen\t"geologist (1869–1942)"'


def test_marked_uncertain_stays_commented():
    f = S.classify(fact("P20", "", status="pruefen", hint="near Sheffield"), ent(), SRC, {})
    assert f.art == "pruefen"
    assert S.commands([f], SRC, DATE, {}) == {}                         # ohne Wert keine Zeile, nur Bericht
    g = S.classify(fact("P570", "+1906-02-18T00:00:00Z/11"),
                   ent(P570=[st({"time": "+1906-02-17T00:00:00Z", "precision": 11})]), SRC, {"Q5": "X"})
    cmds = S.commands([g], SRC, DATE, {"Q5": "Max"})
    head, cmd = cmds[("P570", "pruefen")][0]
    assert head.startswith("## Max (Q5) P570: Widerspruch") and cmd.startswith("#Q5\tP570")
