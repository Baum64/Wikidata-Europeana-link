"""scientists: Belegstärke und Sichtbarkeitslücke (ohne Netz)."""

from glamsync.scientists import evidence as EV

SOURCES = {
    "fachlexikon": {"kennungen": {"P6194"}, "beschrieben_in": {"Q222784"}, "mitglied_in": set(), "aussagen": set()},
    "akademie": {"kennungen": {"P10299"}, "beschrieben_in": set(), "mitglied_in": {"Q543804"}, "aussagen": set()},
    "professorenkatalog": {"kennungen": set(), "beschrieben_in": set(), "mitglied_in": set(), "aussagen": set()},
    "nachlass": {"kennungen": set(), "beschrieben_in": set(), "mitglied_in": set(), "aussagen": {"P485"}},
    "benennung_klassen": {"Q12089225"},
    "nur_hinweis": {"P7902"},
}
WEIGHTS = {"fachlexikon": {"punkte": 3, "deckel": 2}, "akademie": {"punkte": 3, "deckel": 2},
           "benennung": {"punkte": 3, "deckel": 2}, "preis": {"punkte": 2, "deckel": 2},
           "professorenkatalog": {"punkte": 2, "deckel": 2}, "nachlass": {"punkte": 2, "deckel": 1},
           "gnd_inhalt": {"punkte": 1, "deckel": 1}, "scholarly_autor": {"punkte": 1, "deckel": 1}}
REF = [{"P248": ["Q1"], "P813": [{"time": "+2020"}]}]
WIKI = [{"P143": ["Q48183"]}]


def st(v, refs=None):
    return {"v": v, "rank": "normal", "q": {}, "refs": refs or []}


def ent(**claims):
    return {"labels": {}, "descriptions": {}, "sitelinks": [], "claims": claims}


def test_identifier_and_described_by_count():
    e = ent(P6194=[st("x1")], P1343=[st("Q222784"), st("Q999")], P7902=[st("123")])
    ev = EV.collect(e, SOURCES)
    counted = {(x.cls, x.source) for x in ev if x.counted}
    assert counted == {("fachlexikon", "P6194"), ("fachlexikon", "P1343")}
    assert any(x.cls == "hinweis" and x.source == "P7902" for x in ev)      # Lehre 1: GND-abgeleitet
    pts, per = EV.strength(ev, WEIGHTS)
    assert pts == 6 and per == {"fachlexikon": 2}


def test_membership_needs_reference_and_is_not_double_counted():
    e = ent(P10299=[st("m1")], P463=[st("Q543804", REF)])
    ev = EV.collect(e, SOURCES, subject_of={"P10299": "Q543804"})
    assert EV.strength(ev, WEIGHTS) == (3, {"akademie": 1})                 # Kennung + P463 = eine Akademie
    e2 = ent(P463=[st("Q543804", WIKI)])
    assert EV.strength(EV.collect(e2, SOURCES), WEIGHTS) == (0, {})         # nur Wikipedia-Import


def test_award_named_after_and_caps():
    e = ent(P166=[st("Q10", REF), st("Q11", REF), st("Q12", REF), st("Q13")], P485=[st("Q20")])
    named = [{"item": "Q30", "types": {"Q12089225"}, "real_ref": True},
             {"item": "Q31", "types": {"Q79007"}, "real_ref": True},          # Straße: kein Beleg
             {"item": "Q32", "types": {"Q12089225"}, "real_ref": False}]
    gnd = {"gnd": "1", "types": ["DifferentiatedPerson"], "professions": ["4329065-6"]}
    pts, per = EV.strength(EV.collect(e, SOURCES, named, scholarly=True, gnd=gnd), WEIGHTS)
    assert per == {"preis": 2, "nachlass": 1, "benennung": 1, "gnd_inhalt": 1, "scholarly_autor": 1}
    assert pts == 4 + 2 + 3 + 1 + 1


def test_undifferentiated_gnd_does_not_count():
    gnd = {"gnd": "1", "types": ["UndifferentiatedPerson"], "professions": ["x"]}
    assert EV.strength(EV.collect(ent(), SOURCES, gnd=gnd), WEIGHTS)[0] == 0


GAPW = {"P106": 10, "P101": 8, "P108": 8, "P69": 6, "P569": 6, "P570": 6, "P27": 4, "P19": 2, "P20": 2,
        "kennung": 3, "wirken": 10, "unbelegt_anteil": 10, "label_beschreibung": 2, "keine_sitelinks": 6}


def test_features_and_gap():
    full = ent(**{p: [st("Q1")] for p in EV.GAP_PROPS + EV.ID_PROPS + ("P800",)})
    full.update(labels={"mul": "X"}, descriptions={"de": "a", "en": "b", "pl": "c"}, sitelinks=["dewiki"])
    f = EV.features(full, {"pl"}, False)
    assert all(f.values())
    assert EV.gap(f, {}, GAPW, 0.0)[0] == 0
    empty = EV.features(ent(), {"pl"}, False)
    lu, lb, missing = EV.gap(empty, {}, GAPW, 1.0, fillable={"P569"})
    assert lu == 100 and 0 < lb < 10 and "P569" in missing


def test_gap_weighted_by_cohort_share():
    f = {"P106": True, "id:P7704": False}
    rare = EV.gap(f, {"P106": 1.0, "id:P7704": 0.01}, GAPW, 0.0)[0]
    common = EV.gap(f, {"P106": 1.0, "id:P7704": 1.0}, GAPW, 0.0)[0]
    assert rare < common


def test_landessprache_not_applicable_without_language():
    f = EV.features(ent(), set(), False)
    assert f["label_land"] and f["desc_land"]
