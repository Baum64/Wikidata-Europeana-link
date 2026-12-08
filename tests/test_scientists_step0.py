"""scientists, Schritt 0: Property-/QID-Prüfung, Sperrliste, Staatenliste, Ausgangslage (ohne Netz)."""

from glamsync.scientists import baseline, europe, privacy, profile, props


def _prop(dt="wikibase-item", en="employer", de="Arbeitgeber", claims=None):
    return {"datatype": dt, "labels": {"en": {"value": en}, "de": {"value": de}}, "claims": claims or {}}


def _constraint(ctype, quals=None, rank="normal"):
    q = {p: [{"snaktype": "value", "datavalue": {"value": {"id": v}}} for v in vs] for p, vs in (quals or {}).items()}
    return {"rank": rank, "mainsnak": {"datavalue": {"value": {"id": ctype}}}, "qualifiers": q}


# --- Properties --------------------------------------------------------------------------------
def test_property_ok():
    assert props.check_property("P108", _prop()).status == "ok"


def test_datatype_mismatch_is_fatal():
    pc = props.check_property("P108", _prop(dt="string"))
    assert pc.status == "datentyp_abweichung" and pc.fatal


def test_missing_property_is_fatal():
    assert props.check_property("P108", None).fatal
    assert props.check_property("P108", {"missing": ""}).fatal


def test_label_mismatch_is_reported_not_fatal():
    pc = props.check_property("P108", _prop(en="work place", de="Arbeitsort"))
    assert pc.status == "label_abweichung" and not pc.fatal


def test_confirmed_label_deviations():
    assert props.check_property("P112", _prop(en="founder", de="Gründer")).status == "ok"
    assert props.check_property("P1026", _prop(en="academic thesis")).status == "ok"


def test_label_comparison_ignores_case_and_slash_spacing():
    assert props.check_property("P1037", _prop(en="Director / Manager")).status == "ok"


def test_accepted_label(monkeypatch):
    monkeypatch.setitem(props.ACCEPTED_LABELS, "P108", "work place")
    assert props.check_property("P108", _prop(en="work place")).status == "ok"


def test_allowed_qualifiers_and_plan():
    claims = {"P2302": [_constraint(props.ALLOWED_QUALIFIERS, {"P2306": ["P580", "P1810"]}),
                        _constraint(props.ALLOWED_QUALIFIERS, {"P2306": ["P582"]}, rank="deprecated")]}
    cons = props.parse_constraints(claims)
    assert props.allowed_qualifiers(cons) == {"P580", "P1810"}          # veraltete Constraints zählen nicht
    assert props.qualifier_issues("P108", cons) == ["P582"]
    assert props.qualifier_issues("P108", []) == []                      # ohne Constraint keine Beschränkung


def test_subject_type_constraint_classes():
    cons = props.parse_constraints({"P2302": [_constraint("Q21503250", {"P2308": ["Q5", "Q43229"],
                                                                         "P2309": ["Q21503252"]})]})
    assert cons[0]["classes"] == ["Q5", "Q43229"] and cons[0]["relation"] == ["Q21503252"]


def test_check_qid():
    ent = {"id": "Q18576582", "labels": {"en": {"value": "metallurgist"}, "de": {"value": "Metallurg"}}}
    assert props.check_qid("Q18576582", "metallurgist / Metallurg", ent)[0] == "ok"
    assert props.check_qid("Q18576582", "Metallurg (Hüttenwesen)", ent)[0] == "ok"
    assert props.check_qid("Q18576582", "Mineraloge", ent)[0] == "name_abweichung"
    assert props.check_qid("Q1", "x", None)[0] == "fehlt"
    assert props.check_qid("Q1", "x", {"id": "Q2", "labels": {}})[0] == "weiterleitung"


def test_profile_qids_are_annotated():
    prof = profile.load()
    q = profile.annotated_qids(prof)
    assert q["Q13416354"].startswith("mineralogist")
    assert q["Q43"] == "Türkei"
    assert profile.borderline(prof)["Q399"] == "kaukasus"
    co = profile.cohort(prof, "material")
    assert "Q836328" not in co.occupation_qids(engineering=True)      # Schweißer: keine Unterklassen
    assert "Q27947380" in co.occupation_qids(engineering=True)
    assert "Q27947380" not in co.occupation_qids()


def test_living_cutoff():
    import datetime as dt
    assert profile.living_cutoff_year({"lebend_grenze_jahre": 110}, dt.date(2026, 12, 7)) == 1916


# --- Sperrliste ------------------------------------------------------------------------------
BLOCK = {"properties": {"P569": {"label": "date of birth", "klassen": ["Q44601380"]},
                        "P140": {"label": "religion or worldview", "klassen": ["Q44597997"]}},
         "nie_erzeugen": ["P91", "P102", "P140", "P172"]}


def test_never_generated_even_for_dead():
    for p in ("P172", "P140", "P91", "P102"):
        assert privacy.allowed(p, living=False, blocklist={})[0] is False


def test_living_needs_open_source():
    assert privacy.allowed("P569", living=True, blocklist=BLOCK)[0] is False
    assert privacy.allowed("P569", living=True, blocklist=BLOCK, source_kind="institution")[0] is True
    assert privacy.allowed("P569", living=True, blocklist=BLOCK, source_kind="datenbank")[0] is False
    assert privacy.allowed("P569", living=False, blocklist=BLOCK)[0] is True
    assert privacy.allowed("P108", living=True, blocklist=BLOCK)[0] is True


# --- Staatenliste ----------------------------------------------------------------------------
STATES = {"heutig": {"Q183": {"name": "Deutschland", "grenzfall": ""}, "Q43": {"name": "Türkei", "grenzfall": "TR"}},
          "historisch": {"Q43287": {"name": "Deutsches Kaiserreich", "bis": 1918, "grenzfall": ""},
                         "Q12548": {"name": "Heiliges Römisches Reich", "bis": 1806, "grenzfall": ""},
                         "Q12560": {"name": "Osmanisches Reich", "bis": 1922, "grenzfall": "TR"}}}


def test_state_set_filters_by_end_year():
    s = europe.state_set(STATES, 1850)
    assert "Q43287" in s and "Q12548" not in s and s["Q12560"] == "TR"
    assert "Q12548" in europe.state_set(STATES)


def test_year_parsing():
    assert europe._year("1871-01-18T00:00:00Z") == 1871
    assert europe._year("-0050-01-01T00:00:00Z") == -50
    assert baseline._year("+1880-00-00T00:00:00Z") == 1880
    assert baseline._year("http://www.wikidata.org/.well-known/genid/abc") is None


# --- Ausgangslage ----------------------------------------------------------------------------
EU = {"Q183": "", "Q43287": "", "Q43": "TR"}


def _p(births=(), deaths=(), work=(), cit=()):
    return baseline.Person("Q1", births=set(births), deaths=set(deaths), work_countries=set(work),
                           citizenship=set(cit))


def test_classify_cohort():
    c = baseline.classify(_p([1870], [1940], work=["Q43287"]), 1800, 1945, 1916, EU)
    assert c["period"] == "im_zeitraum" and c["status"] == "historisch" and c["europa"] == "wirken"
    assert baseline.in_cohort(c)


def test_classify_living_and_unproven_death():
    assert baseline.classify(_p([1930]), 1800, 1945, 1916, EU)["status"] == "lebend"
    assert baseline.classify(_p([1900]), 1800, 1945, 1916, EU)["status"] == "historisch_tod_unbelegt"
    assert baseline.classify(_p(), 1800, 1945, 1916, EU)["period"] == "ohne_geburtsjahr"


def test_classify_europe_and_borderline():
    assert baseline.classify(_p([1870], [1940], cit=["Q183"]), 1800, 1945, 1916, EU)["europa"] == "nur_p27"
    assert baseline.classify(_p([1870], [1940], work=["Q30"]), 1800, 1945, 1916, EU)["europa"] == "nicht_europa"
    c = baseline.classify(_p([1890], [1960], work=["Q43", "Q30"]), 1800, 1945, 1916, EU)
    assert c["europa"] == "wirken" and c["grenzfall"] == "TR"


def test_birth_conflict_uses_earliest():
    c = baseline.classify(_p([1871, 1870], [1940]), 1800, 1945, 1916, EU)
    assert c["birth"] == 1870 and c["birth_conflict"]


def test_summarize_shares():
    a = _p([1870], [1940], work=["Q183"])
    a.qid, a.flags, a.sitelinks = "Q1", {"P108": True, "label_de": True}, 3
    b = _p([1880], [1950], cit=["Q183"])
    b.qid, b.flags = "Q2", {"P108": False}
    c = _p([1990], work=["Q183"])
    c.qid = "Q3"
    r = baseline.summarize({"Q1": a, "Q2": b, "Q3": c}, 1800, 1945, 1916, EU, {"Q183": "Deutschland"})
    s = r["summary"]
    assert s["kohorte"] == 2 and s["anteile"]["P108"] == (1, 50.0) and s["anteile"]["sitelinks"] == (1, 50.0)
    assert s["p27_land"] == {"Deutschland": 1}
