"""Freigegebene Fachquellen: Kopfzeilen, Felder, Orte, GEPRIS-Anträge (ohne Netz)."""

from glamsync.scientists import quellen as Q

OEBL_TEXT = """Österreichisches Biographisches Lexikon
Home | Print
Redlich, Karl August (1869-1942), Montanist

Redlich Karl August, Montanist. * Brünn (Brno), 3. 10. 1869; † Prag, 10. 11. 1942. Sohn eines Fabrikanten; stud. an den Univ. Wien (1891, 1892–95, 1895 Dr. phil.)
"""


def ent(**claims):
    return {"labels": {}, "claims": {p: [{"v": v, "rank": "normal", "q": {}, "refs": []} for v in vs]
                                     for p, vs in claims.items()}}


def place(*names, lang="de"):
    return {"labels": {lang: names[0]}, "aliases": {lang: list(names[1:])}}


def test_parse_date():
    assert Q.parse_date("3. 10. 1869") == {"time": "+1869-10-03T00:00:00Z", "precision": 11}
    assert Q.parse_date("1869") == {"time": "+1869-00-00T00:00:00Z", "precision": 9}
    for raw in ("um 1869", "1869?", "31. 2. 1869", "10. 1869", "", "ca. 1869", "kolem 1869"):
        assert Q.parse_date(raw) is None, raw


def test_oebl_header():
    ld = Q.oebl_header(OEBL_TEXT)
    assert (ld.geburt_ort, ld.geburt_datum, ld.tod_ort, ld.tod_datum) == ("Brünn (Brno)", "3. 10. 1869", "Prag", "10. 11. 1942")
    ld = Q.oebl_header("X Y, Chemiker. * Wien, 1. 1. 1870; † ebenda, 2. 2. 1940. Sohn")
    assert ld.tod_ort == "Wien"
    assert Q.oebl_header("Home | Print\nkein Artikel") is None
    neu = ("Tornquist Alexander, Geologe. Geb. Hamburg, Freie und Hansestadt (D), 18. 6. 1868; gest. Graz (Stmk.), "
           "1. 11. 1944 (Bombenangriff). Sohn des Kaufmanns A. und von M., geb. Fett (gest. Graz, 1. 11. 1944)")
    ld = Q.oebl_header(neu)
    assert (ld.geburt_ort, ld.geburt_datum, ld.tod_ort, ld.tod_datum) == (
        "Hamburg, Freie und Hansestadt (D)", "18. 6. 1868", "Graz (Stmk.)", "1. 11. 1944")
    assert Q.place_names(ld.geburt_ort) == ["Hamburg"] and Q.place_names(ld.tod_ort) == ["Graz"]
    nur_geb = Q.oebl_header("A B, Chemiker. Geb. Jena (D), 29. 7. 1862; evang. Sohn des C, gest. Wien, 1. 1. 1900")
    assert nur_geb.geburt_datum == "29. 7. 1862" and nur_geb.tod_datum == ""


def test_saebi_fields():
    ld = Q.saebi_fields("X\ngeboren:\n\n03.05.1912 in München\n\ngestorben:\n\n1990 in Hemmingen (bei Hannover)\n\nBeruf:\nIngenieur")
    assert (ld.geburt_datum, ld.geburt_ort) == ("03.05.1912", "München")
    assert (ld.tod_datum, ld.tod_ort) == ("1990", "Hemmingen (bei Hannover)")
    assert Q.parse_date(ld.geburt_datum)["precision"] == 11
    nur_ort = Q.saebi_fields("geboren:\nin Dresden\ngestorben:\nBeruf:\nArzt")
    assert (nur_ort.geburt_datum, nur_ort.geburt_ort, nur_ort.tod_datum) == ("", "Dresden", "")
    assert Q.saebi_fields("nichts") is None


def test_bscz_fields():
    text = "Karl REDLICH\nDatum narození\n3. 10. 1869\nMísto narození\nBrno\nDatum úmrtí\n10. 11. 1942\nMísto úmrtí\nMerano\nPovolání\nGeolog"
    ld = Q.bscz_fields(text)
    assert (ld.geburt_ort, ld.geburt_datum, ld.tod_ort, ld.tod_datum) == ("Brno", "3. 10. 1869", "Merano", "10. 11. 1942")
    assert Q.bscz_fields("nichts") is None
    leer = Q.bscz_fields("LENZ\nDatum narození\n13. 4. 1848\nMísto narození\nDatum úmrtí\n1. 3. 1925\nMísto úmrtí\nPovolání\nGeolog")
    assert (leer.geburt_ort, leer.tod_ort, leer.tod_datum) == ("", "", "1. 3. 1925")


def test_place_only_confirms_existing_value():
    assert Q.place_fact_kind("Brünn (Brno)", {"Q14960": place("Brünn", "Brno")}) == ("bestaetigt", "Q14960")
    assert Q.place_fact_kind("Brno", {"Q14960": place("Brno", lang="cs")})[0] == "bestaetigt"
    assert Q.place_fact_kind("Prag", {"Q13375": place("Meran")})[0] == "widerspruch"
    assert Q.place_fact_kind("Prag", {})[0] == "fehlt"                    # kein Item wählen (Lehre 2)
    assert Q.place_fact_kind("bei Sheffield", {"Q1": place("Sheffield")})[0] == "unklar"


def test_life_facts():
    e = ent(P569=[{"time": "+1869-10-03T00:00:00Z", "precision": 11}], P19=["Q14960"],
            P570=[{"time": "+1942-11-11T00:00:00Z", "precision": 11}], P20=["Q13375"])
    ld = Q.oebl_header(OEBL_TEXT)
    facts = Q.life_facts(e, ld, "oebl_Q1", {"Q14960": place("Brünn", "Brno"), "Q13375": place("Meran")}, {})
    by = {f["p"]: f for f in facts}
    assert by["P569"]["v"] == "+1869-10-03T00:00:00Z/11" and "status" not in by["P569"]   # → korrektur
    assert by["P570"]["v"] == "+1942-11-10T00:00:00Z/11"     # Widerspruch entscheidet statements.classify
    assert by["P19"]["v"] == "Q14960"
    assert by["P20"]["status"] == "pruefen" and "v" not in by["P20"]


def test_life_facts_year_only_and_julian():
    e = ent(P569=[{"time": "+1869-10-03T00:00:00Z", "precision": 11}], P27=["Q34266"])
    ld = Q.Lebensdaten(geburt_datum="1869", tod_datum="5. 3. 1900")
    facts = Q.life_facts(e, ld, "k", {}, {"Q34266": 1918})
    assert [f["p"] for f in facts] == ["P570"]                 # Jahr passt zu genauerem Wert → nichts
    assert facts[0]["status"] == "pruefen" and "julianisch" in facts[0]["hinweis"]


def test_gepris_facts():
    a = [Q.Antrag("100010", "01.02.1930", "Sachbeihilfe", "Universität Marburg", "Marburg", "Q155354", "BArch"),
         Q.Antrag("100011", "01.02.1933", "Geräte", "Universität Marburg", "Marburg", "Q155354", "BArch"),
         Q.Antrag("100012", "01.02.1935", "Sachbeihilfe", "Privatlabor X", "Berlin", "", "BArch")]
    facts = Q.gepris_facts("Q1", "51", a, "Q1", "gepris_Q1")
    assert facts[0]["v"] == "Q155354" and "1930–1933" in facts[0]["hinweis"]
    assert facts[1]["status"] == "pruefen" and "v" not in facts[1]
    other = Q.gepris_facts("Q1", "51", a, "Q2", "gepris_Q1")
    assert len(other) == 1 and "Identität" in other[0]["hinweis"]
