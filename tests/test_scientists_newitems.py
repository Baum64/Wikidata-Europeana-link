from glamsync.scientists import newitems as N

REC = {"gnd": "1", "preferredNameForThePerson": ["Muster, Erika"], "dateOfBirth": ["1880-05-02"],
       "dateOfDeath": ["1950"], "viaf": ["77"], "gender": ["https://d-nb.info/standards/vocab/gnd/gender#female"],
       "placeOfBirth": ["https://d-nb.info/gnd/40"], "geographicAreaCode": ["x#XA-DE"]}
OCC = [{"qid": "Q1", "de": "Mineraloge", "de_f": "Mineralogin", "en": "mineralogist", "pilot": True}]


def human(year):
    return {"claims": {"P31": [{"v": "Q5", "rank": "normal"}],
                       "P569": [{"v": {"time": f"+{year}-00-00T00:00:00Z", "precision": 9}, "rank": "normal"}]}}


def test_names_and_thin():
    assert N.natural_name("Muster, Erika von") == "Erika von Muster"
    assert N.search_names({"preferredNameForThePerson": ["Muster, E. F."]}) == []
    assert N.is_thin(REC) == ""
    assert N.is_thin({"preferredNameForThePerson": ["Muster, Erika"], "dateOfBirth": ["1880"]})


def test_duplicate():
    assert N.duplicate(REC, {"1": ["Q9"]}, {}, {}, {}) == (N.VORHANDEN, ["Q9"])
    assert N.duplicate(REC, {}, {"77": ["Q8"]}, {}, {}) == (N.VIAF_TREFFER, ["Q8"])
    hits = {"Erika Muster": {"Q5a", "Q6"}}
    assert N.duplicate(REC, {}, {}, hits, {"Q5a": human(1881), "Q6": human(1700)}) == (N.DUBLETTE, ["Q5a"])
    assert N.duplicate(REC, {}, {}, hits, {"Q6": human(1700)}) == ("", [])
    ohne = {"claims": {"P31": [{"v": "Q5", "rank": "normal"}]}}
    assert N.duplicate(REC, {}, {}, hits, {"Q6": ohne}) == ("", ["Q6"])


def test_build():
    d = N.build(REC, OCC, {}, "2026-01-01")
    assert all(x.startswith("#") for x in d.lines) and d.lines[0] == "#CREATE"
    text = "\n".join(d.lines)
    assert 'Dde\t"Mineralogin (1880–1950)"' in text and "P21\tQ6581072" in text
    assert "+1880-05-02T00:00:00Z/11" in text and "P19" not in text and d.notes
    ru = dict(REC, geographicAreaCode=["x#XA-RU"], gender=[])
    d = N.build(ru, OCC, {"40": "Q64"}, "2026-01-01")
    text = "\n".join(d.lines)
    assert "P569" not in text and "P21\t" not in text and "Dde" not in text and "P19\tQ64" in text


def test_build_gnd_relations():
    rec = dict(REC, affiliation=["https://d-nb.info/gnd/2"], placeOfActivity=["https://d-nb.info/gnd/40"],
               variantNameForThePerson=["Muster, E.", "Muster, Erika Maria", "Мустер, Эрика"])
    text = "\n".join(N.build(rec, OCC, {"40": "Q64"}, "2026-01-01", {"2": "Q99"}).lines)
    assert 'Amul\t"Erika Maria Muster"' in text and text.count("Amul") == 1
    assert "P937\tQ64" in text and "P1416\tQ99" in text and "P108" not in text
