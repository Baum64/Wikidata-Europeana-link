"""scientists: Longlist/Shortlist, GND-Zuordnung, belegbare Lücken, Dossier (ohne Netz)."""

from glamsync.scientists import baseline, longlist as LL, profile, report
from glamsync.scientists.evidence import Evidence

OCC = {"4329065-6": {"name": "Mineraloge", "p106": "Q13416354"}}


def st(v, refs=None):
    return {"v": v, "rank": "normal", "q": {}, "refs": refs or []}


def t(y, m=0, d=0, prec=9):
    return {"time": f"+{y:04d}-{m:02d}-{d:02d}T00:00:00Z", "precision": prec, "calendar": "Q1985727"}


def test_gnd_for_prefers_p227_and_differentiated():
    by_id = {"1": {"gnd": "1", "types": ["UndifferentiatedPerson"]},
             "2": {"gnd": "2", "types": ["DifferentiatedPerson"]}}
    rec, note = LL.gnd_for("Q5", {"claims": {"P227": [st("1"), st("2")]}}, by_id, {})
    assert rec["gnd"] == "2" and note == ""                 # undifferenzierter Satz konkurriert nicht
    by_id["3"] = {"gnd": "3", "types": ["DifferentiatedPerson"]}
    _, note = LL.gnd_for("Q5", {"claims": {"P227": [st("2"), st("3")]}}, by_id, {})
    assert "mehrere" in note
    rec, _ = LL.gnd_for("Q5", {"claims": {}}, by_id, {"Q5": ["2"]})
    assert rec["gnd"] == "2"
    assert LL.gnd_for("Q5", {"claims": {}}, by_id, {}) == (None, "")


def test_fillable_and_conflicts():
    e = {"claims": {"P569": [st(t(1872))], "P570": [st(t(1930))], "P106": [st("Q13416354")]},
         "labels": {}, "descriptions": {}}
    rec = {"gnd": "9", "wikidata": ["Q5"], "dateOfBirth": ["1872-09-06"], "dateOfDeath": ["1931"],
           "placeOfBirth": ["https://d-nb.info/gnd/4"], "professions": ["4329065-6"], "viaf": ["1"],
           "preferredNameForThePerson": ["Muster, Max"]}
    r = LL.Row("Q5", birth="1872", death="1930")
    p = baseline.Person("Q5", work_countries={"Q183"})
    fill, unref = LL.fillable(r, e, rec, p, OCC, {})
    assert {"P19", "P106", "id:P227", "id:P214", "label_de", "desc_de"} <= fill
    assert "P569" not in fill                              # vorhanden und gleich → nur Referenz belegbar
    assert unref == 2                                      # P569 (Jahr gleich) + P106 (GND-Beruf gleich)
    assert [c["property"] for c in r.conflicts] == ["P570"]


def test_julian_dates_are_not_fillable():
    e = {"claims": {}, "labels": {}, "descriptions": {}}
    rec = {"gnd": "9", "dateOfBirth": ["1872-09-06"]}
    r = LL.Row("Q5")
    fill, _ = LL.fillable(r, e, rec, baseline.Person("Q5", citizenship={"Q34266"}), OCC, {"Q34266": 1918})
    assert "P569" not in fill and r.conflicts[0]["gnd_status"] == "zu_pruefen"
    e2 = {"claims": {"P569": [st(t(1872, 9, 18, 11))]}, "labels": {}, "descriptions": {}}
    r2 = LL.Row("Q5")
    LL.fillable(r2, e2, rec, baseline.Person("Q5", citizenship={"Q34266"}), OCC, {"Q34266": 1918})
    assert r2.conflicts == []                              # gleiches Jahr: kein Widerspruch, nur unsicher


def test_shortlist_filters_and_sorts():
    prof = {"shortlist": {"min_belegstaerke": 5, "min_quellenklassen": 2}}
    a = LL.Row("Q1", status="historisch", strength=9, per_class={"fachlexikon": 2, "akademie": 1},
               gap=50, gap_fillable=20)
    b = LL.Row("Q2", status="historisch", strength=9, per_class={"fachlexikon": 2, "akademie": 1},
               gap=60, gap_fillable=30)
    c = LL.Row("Q3", status="historisch", strength=12, per_class={"fachlexikon": 2}, gap=90, gap_fillable=80)
    d = LL.Row("Q4", status="lebend", strength=12, per_class={"fachlexikon": 2, "akademie": 2}, gap_fillable=90)
    assert [r.qid for r in LL.shortlist([a, b, c, d], prof, 30)] == ["Q2", "Q1"]


def test_missing_rows_exclude_possibly_living():
    co = profile.Cohort("m", "", "historisch", 1800, 1945, 1850, 1970, {}, {})
    recs = [{"gnd": "1", "dateOfBirth": ["1880"], "dateOfDeath": ["1950"], "geographicAreaCode": ["#XA-DE"]},
            {"gnd": "2", "dateOfBirth": ["1930"]},                                          # evtl. lebend
            {"gnd": "3", "dateOfBirth": ["1880"], "geographicAreaCode": ["#XD-US"]},
            {"gnd": "4"}]
    out, why = LL.missing_rows(recs, co, 1916)
    assert [r["gnd"] for r in out] == ["1"]
    assert why["lebend_moeglich"] == 1 and why["nicht_europa_laut_gnd"] == 1 and why["ohne_geburtsjahr"] == 1


def test_dossier_has_sources():
    r = LL.Row("Q5", label="Max Muster", birth="1872", death="1930", gnd="9", strength=6,
               per_class={"fachlexikon": 2}, missing=["P108", "P19"], fillable=["P19"])
    r.evidence = [Evidence("fachlexikon", "P6194", "P6194", "M_123", True),
                  Evidence("hinweis", "P463", "Q543804", "Q543804", False, "akademie: P463 ohne Referenz")]
    r.gnd_hints = {"biographicalOrHistoricalInformation": ["Mineraloge in Wien"]}
    text = report.dossier(r, 1, "2026-12-07", "material", {"P6194": "ÖBL", "Q543804": "Leopoldina"},
                          {"P6194": "https://example.org/$1"}, {}, {})
    assert "https://example.org/M_123" in text and "nur Hinweis" in text
    assert "Geburtsort (P19) – Wert aus GND" in text
    assert "Arbeitgeber (P108) – keine Quelle zur Hand" in text
    assert len(text.splitlines()) < 60                     # höchstens eine Seite
