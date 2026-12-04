"""Tests des Dubletten-Abgleichs (glamsync/duplicates.py) ohne Netz."""

from glamsync import duplicates as D


def ent(label, p31=("Q33506",), coord=None, wikis=(), aliases=(), **claims):
    c = {"P31": [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"id": x}}}} for x in p31]}
    if coord:
        c["P625"] = [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"latitude": coord[0], "longitude": coord[1]}}}}]
    for p, vs in claims.items():
        c[p] = [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"id": v} if v.startswith("Q") else v}}} for v in vs]
    return {"labels": {"de": {"value": label}}, "aliases": {"de": [{"value": a} for a in aliases]},
            "claims": c, "sitelinks": {w: {} for w in wikis}}


ORGS = {"Q33506", "Q43229", "Q166118"}
BUILDINGS = {"Q41176"}


def test_report_hints_from_notes_and_values():
    rows = [{"source": "ddb", "source_id": "ABC", "qid": "Q10", "match_via": "DDB-ID",
             "note": "ISIL zeigt auf Q20; GND zeigt auf Q30", "P791_hinweis": "", "P791_quelle": ""},
            {"source": "isil", "source_id": "DE-1", "qid": "Q5", "match_via": "ISIL", "note": "",
             "P227_hinweis": "Wert bereits an Q7", "P227_quelle": "123-4"},
            {"source": "isil", "source_id": "DE-2", "qid": "", "match_via": "", "note": "ISIL passt auf mehrere QIDs: Q1, Q2"}]
    h = D.report_hints(rows)
    assert set(h) == {("Q10", "Q20"), ("Q10", "Q30"), ("Q5", "Q7"), ("Q1", "Q2")}
    assert "DDB-ID → Q10, ISIL → Q20" in h[("Q10", "Q20")][0]
    assert "P227 123-4" in h[("Q5", "Q7")][0]


def test_value_hints_and_pair_order():
    h = D.value_hints({"P791": [("Q100", "DE-1"), ("Q9", "de-1"), ("Q5", "DE-2")]})
    assert list(h) == [("Q9", "Q100")] and "P791 DE-1" in h[("Q9", "Q100")][0]


def test_assess_duplicate():
    a = ent("Stadtarchiv Musterstadt", ("Q166118",), (50.0, 8.0))
    b = ent("Stadtarchiv Musterstadt", ("Q166118",), (50.001, 8.001), wikis=("dewiki",))
    assert D.assess("Q1", a, "Q2", b, BUILDINGS, ORGS).status == D.DUBLETTE
    lines = D.merge_lines("Q1", a, "Q2", b, ["wert: P791 DE-1 an beiden"], D.assess("Q1", a, "Q2", b, BUILDINGS, ORGS))
    assert lines[0].startswith("## Q1 „Stadtarchiv Musterstadt“ ↔ Q2") and lines[1] == "#MERGE|Q1|Q2"


def test_assess_blockers_in_order():
    a, b = ent("Museum X"), ent("Museum X")
    assert D.assess("Q1", ent("Museum X", P1889=["Q2"]), "Q2", b, BUILDINGS, ORGS).status == D.VERSCHIEDEN
    rel = D.assess("Q1", ent("Museum X", P749=["Q2"]), "Q2", b, BUILDINGS, ORGS)
    assert rel.status == D.VERKNUEPFT and "P749" in rel.relation
    assert D.assess("Q1", ent("Museum X", ("Q41176",)), "Q2", b, BUILDINGS, ORGS).status == D.GEBAEUDE
    assert D.assess("Q1", ent("Museum X", wikis=("dewiki",)), "Q2", ent("Museum X", wikis=("dewiki", "commonswiki")),
                    BUILDINGS, ORGS).status == D.ZWEI_ARTIKEL
    assert D.assess("Q1", ent("Museum X", coord=(50, 8)), "Q2", ent("Museum X", coord=(51, 8)), BUILDINGS, ORGS).status == D.ANDERER_ORT
    assert D.assess("Q1", ent("Museum X", P576=["+1990-00-00T00:00:00Z"]), "Q2", b, BUILDINGS, ORGS).status == D.VORGAENGER


def test_assess_part_and_unclear():
    a = ent("Universität Musterstadt", ("Q43229",))
    b = ent("Universität Musterstadt Universitätsarchiv", ("Q166118",))
    assert D.assess("Q1", a, "Q2", b, BUILDINGS, ORGS).status == D.TEIL
    assert D.assess("Q1", ent("Kunsthalle Nord"), "Q2", ent("Heimatstube Süd"), BUILDINGS, ORGS).status == D.UNKLAR


def test_similar_name_needs_common_class():
    a = ent("Universitätsbibliothek Freiberg", ("Q7075",))
    b = ent("Universitätsarchiv Freiberg", ("Q2496264",))
    r = D.assess("Q1", a, "Q2", b, BUILDINGS, ORGS)
    assert r.status != D.DUBLETTE and "Klassen verschieden" in r.note
    same = D.assess("Q1", ent("Archiv X", ("Q166118",)), "Q2", ent("Archiv X", ("Q163740",)), BUILDINGS, ORGS)
    assert same.status == D.DUBLETTE and "Klassen verschieden" in same.note
