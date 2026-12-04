"""Tests des Ortsabgleichs (glamsync/locations.py) ohne Netz."""

from glamsync import locations as L
from glamsync.sources.registry import _isil_record


def site(isil="DE-MUS-1", **kw):
    base = dict(name="Museum X", street="Pontstr. 13", postal_code="52062", city="Aachen",
                state="Nordrhein-Westfalen", lat=50.77725, lon=6.0828, ags="05334002")
    return L.Site(isil, **{**base, **kw})


def st(value, rank="normal"):
    return {"value": value, "rank": rank}


def coord(lat, lon):
    return {"latitude": lat, "longitude": lon}


def by_prop(ps):
    return {p.prop: p for p in ps}


# --- Register --------------------------------------------------------------------------
def test_isil_record_uses_site_address_and_parent():
    m = {"identifier": "DE-6-005", "name": "Chemiebibliothek", "data": {
        "032P": [[{"a": "Postfach 1"}, {"b": "Münster"}, {"e": "48001"}, {"2": "P"}],
                 [{"a": "Corrensstr. 36"}, {"b": "Münster"}, {"d": "DE"}, {"e": "48149"}, {"f": "Nordrhein-Westfalen"},
                  {"k": "7.6"}, {"l": "51.96"}, {"n": "05515000"}, {"2": "S"}]],
        "029R": [[{"7": "Tw"}, {"a": "ULB Münster"}, {"e": "DE-6"}]]}}
    r = _isil_record(m)
    assert (r.street, r.postal_code, r.site_city, r.ags, r.parent) == ("Corrensstr. 36", "48149", "Münster", "05515000", "DE-6")
    assert (r.lat, r.lon) == (51.96, 7.6)
    assert L.site_from_record(r).address == "Corrensstraße 36, 48149 Münster"


def test_sub_unit_at_parent_location():
    parent = site("DE-7", street="Platz der Göttinger Sieben 1", postal_code="37073", lat=51.54, lon=9.93)
    same = site("DE-7-050", street="Platz der Göttinger Sieben 1", postal_code="37073", lat=51.5401, lon=9.9301)
    own = site("DE-7-141", street="Waldweg 26", postal_code="37073", lat=51.55, lon=9.95)
    via_029r = site("DE-Hen2", parent="DE-7", street="Platz der Göttinger Sieben 1", postal_code="37073")
    sites = {s.isil: s for s in (parent, same, own, via_029r)}
    assert L.is_sub_at_parent(same, sites) and L.is_sub_at_parent(via_029r, sites)
    assert not L.is_sub_at_parent(own, sites) and not L.is_sub_at_parent(parent, sites)
    assert L.parent_of(site("DE-MUS-123456"), sites) is None  # DE-MUS ist kein Eintrag


def test_same_site_street_spelling():
    assert L.same_site(site(street="Pontstraße 13", lat=None, lon=None), site(street="Pontstr. 13", lat=None, lon=None))


def test_municipality_by_ags_then_name():
    ags_map = {"05334002": [("Q1017", False)], "09999001": [("Q5", True)]}
    names = {("05", "aachen"): {"Q1017"}, ("09", "neustadt"): {"Q7", "Q8"}}
    assert L.municipality(site(), ags_map, names) == ("Q1017", "AGS")
    assert L.municipality(site(ags=""), ags_map, names) == ("Q1017", "Ortsname")
    assert L.municipality(site(ags="", city="Neustadt", state="Bayern"), ags_map, names)[0] is None
    assert "aufgelöst" in L.municipality(site(ags="09999001", city="Neustadt", state="Bayern"), ags_map, names)[1]


# --- Klassifikation ---------------------------------------------------------------------
def test_all_missing_gives_four_new():
    ps = by_prop(L.classify("Q1", {}, site(), "Q1017", "AGS", {}))
    assert {p: x.status for p, x in ps.items()} == {"P625": L.NEU, "P131": L.NEU, "P6375": L.NEU, "P281": L.NEU}
    assert ps["P625"].value == "@50.77725/6.0828" and ps["P131"].value == "Q1017"
    assert ps["P6375"].value == 'de:"Pontstraße 13, 52062 Aachen"' and ps["P281"].value == '"52062"'
    assert L.qs_line(ps["P281"], "2026-11-28") == \
        'Q1|P281|"52062"|S248|Q28657655|S791|"DE-MUS-1"|S813|+2026-11-28T00:00:00Z/11'


def test_held_name_turns_new_into_pruefen():
    ps = L.classify("Q1", {}, site(), "Q1017", "AGS", {}, held=True)
    assert {p.status for p in ps} == {L.PRUEFEN}


def test_existing_values_checked():
    claims = {"P625": [st(coord(50.78, 6.09))], "P131": [st("Q99")], "P6375": [st({"text": "Pontstr. 13, 52064 Aachen", "language": "de"})],
              "P281": [st("52062")]}
    ps = by_prop(L.classify("Q1", claims, site(), "Q1017", "AGS", {"Q99": {"Q1017", "Q7926"}}))
    assert ps["P625"].status == L.VORHANDEN and ps["P625"].km < 1
    assert ps["P131"].status == L.VORHANDEN and "feiner" in ps["P131"].note  # Ortsteil von Aachen
    assert ps["P6375"].status == L.ABWEICHEND and ps["P281"].status == L.VORHANDEN


def test_distance_classes_and_coarser_p131():
    far = by_prop(L.classify("Q1", {"P625": [st(coord(52.52, 13.40))], "P131": [st("Q7926")]}, site(),
                             "Q1017", "AGS", {"Q1017": {"Q7926"}}))
    assert far["P625"].status == L.WEIT and far["P131"].status == L.GROEBER
    mid = by_prop(L.classify("Q1", {"P625": [st(coord(50.80, 6.05))]}, site(), None, "x", {}))
    assert mid["P625"].status == L.ABWEICHEND


def test_deprecated_same_value_is_not_new():
    claims = {"P625": [st(coord(50.77725, 6.0828), "deprecated")], "P281": [st("52062", "deprecated")]}
    ps = by_prop(L.classify("Q1", claims, site(), None, "Gemeinde nicht bestimmbar", {}))
    assert ps["P625"].status == ps["P281"].status == L.ABGELEHNT
    assert ps["P131"].status == L.UNGEKLAERT


def test_no_source_values():
    ps = by_prop(L.classify("Q1", {}, site(street="", postal_code="", lat=None, lon=None), None, "x", {}))
    assert ps["P625"].status == ps["P6375"].status == ps["P281"].status == L.KEINE_QUELLE


# --- Ortsprobe ---------------------------------------------------------------------------
def test_register_point_far_from_municipality_holds_p625():
    points = {"Q1017": (50.776, 6.084)}
    ok = by_prop(L.classify("Q1", {}, site(), "Q1017", "AGS", {}, points=points))
    assert ok["P625"].status == L.NEU
    bad = by_prop(L.classify("Q1", {}, site(lat=49.05, lon=10.22), "Q1017", "AGS", {}, points=points))
    assert bad["P625"].status == L.PRUEFEN and "km von der Gemeinde" in bad["P625"].note
    assert bad["P131"].status == L.NEU  # über AGS eindeutig


def test_p131_by_name_needs_matching_point():
    points = {"Q170162": (48.75, 13.11)}  # Auerbach (Lkr. Deggendorf)
    oberpfalz = site(lat=49.69, lon=11.63, ags="")  # Auerbach in der Oberpfalz
    ps = by_prop(L.classify("Q1", {}, oberpfalz, "Q170162", "Ortsname", {}, points=points))
    assert ps["P131"].status == L.PRUEFEN and "gleichnamige Gemeinde" in ps["P131"].note
    ps = by_prop(L.classify("Q1", {}, site(lat=None, lon=None, ags=""), "Q170162", "Ortsname", {}, points=points))
    assert ps["P131"].status == L.PRUEFEN and "ohne Ortsprobe" in ps["P131"].note
    near = site(lat=48.76, lon=13.12, ags="")
    assert by_prop(L.classify("Q1", {}, near, "Q170162", "Ortsname", {}, points=points))["P131"].status == L.NEU


def test_existing_far_point_marks_register_suspect():
    claims = {"P625": [st(coord(53.37, 10.55))], "P131": [st("Q30")]}
    ps = by_prop(L.classify("Q1", claims, site(lat=50.86, lon=11.73), None, "x", {}, points={"Q30": (53.37, 10.55)}))
    assert ps["P625"].status == L.WEIT and "Register vermutlich falsch" in ps["P625"].note


def test_address_spelling_convention():
    assert L.norm_address("Pontstr.13") == "Pontstraße 13"
    assert L.norm_address("Königin-Luise-Str. 6-8") == "Königin-Luise-Straße 6-8"
    assert L.norm_address("Str. des 17. Juni 135") == "Straße des 17. Juni 135"
    assert L.norm_address("Marktpl. 1") == "Marktplatz 1"
    assert L.norm_address("Schloßstraße  3") == "Schloßstraße 3"
    assert L.norm_address("Am Pl. 2") == "Am Platz 2"
    assert site(street="Pontstr. 13").address == "Pontstraße 13, 52062 Aachen"


def test_seat_with_location_qualifiers():
    claims = {"P159": [{"value": "Q1794", "rank": "normal", "qual_props": ["P281", "P6375", "P625", "P669"]},
                       {"value": "Q2079", "rank": "normal", "qual_props": ["P625"]}]}
    note = L.seat_with_location(claims)
    assert "Q1794 (P281, P6375, P625)" in note and "Q2079 (P625)" in note
    assert L.seat_with_location({"P159": [{"value": "Q1794", "rank": "normal", "qual_props": []}]}) == ""
    assert L.seat_with_location({"P159": [{"value": "Q1", "rank": "deprecated", "qual_props": ["P625"]}]}) == ""
    assert L.seat_with_location({}) == ""


def seat(value, quals=(), rank="normal"):
    return {"value": value, "rank": rank, "qual_props": list(quals)}


def test_seat_fill_on_matching_p159():
    p = L.seat_fill("Q1", {"P159": [seat("Q1017")]}, site(), "Q1017", "AGS", {})
    assert p.status == L.NEU
    assert L.qs_line(p, "2026-11-28") == ('Q1|P159|Q1017|P625|@50.77725/6.0828|P6375|de:"Pontstraße 13, 52062 Aachen"'
                                          '|P281|"52062"|S248|Q28657655|S791|"DE-MUS-1"|S813|+2026-11-28T00:00:00Z/11')
    building = L.seat_fill("Q1", {"P159": [seat("Q99")]}, site(), "Q1017", "AGS", {"Q99": {"Q1017"}})
    assert building.status == L.NEU and building.value.startswith("Q99|P625")
    assert L.seat_fill("Q1", {}, site(), "Q1017", "AGS", {}) is None


def test_seat_fill_refuses_unreliable():
    land = L.seat_fill("Q1", {"P159": [seat("Q980"), seat("Q10562")]}, site(), "Q1017", "AGS", {"Q1017": {"Q980"}})
    assert land.status == L.ABWEICHEND
    ended = L.seat_fill("Q1", {"P159": [seat("Q1017", ["P582"])]}, site(), "Q1017", "AGS", {})
    assert ended is None
    twice = L.seat_fill("Q1", {"P159": [seat("Q1017"), seat("Q1017", ["P580"])]}, site(), "Q1017", "AGS", {})
    assert twice.status == L.ABWEICHEND
    assert L.seat_fill("Q1", {"P159": [seat("Q1017")]}, site(), "Q1017", "AGS", {}, held=True).status == L.PRUEFEN
    far = L.seat_fill("Q1", {"P159": [seat("Q1017")]}, site(lat=49.05, lon=10.22), "Q1017", "AGS", {},
                      points={"Q1017": (50.776, 6.084)})
    assert far.status == L.PRUEFEN and "km von der Gemeinde" in far.note


def test_seat_new_for_several_sites():
    a = site("DE-1", street="Unter den Linden 8", postal_code="10117", city="Berlin")
    b = site("DE-1a", street="Potsdamer Str. 33", postal_code="10785", city="Berlin")
    c = site("DE-2", city="Potsdam", postal_code="14467")
    ps = L.seat_new("Q1", {}, [(a, "Q64", "AGS"), (b, "Q64", "AGS"), (c, "Q1711", "AGS")])
    assert {p.status for p in ps} == {L.PRUEFEN}
    assert "von Hand anlegen" in ps[0].note and "von Hand" not in ps[2].note
    assert ps[1].value.startswith('Q64|P625|') and 'de:"Potsdamer Straße 33, 10785 Berlin"' in ps[1].value


def test_physical_check():
    virtual = {"Q36524", "Q1172284", "Q526334"}
    gnd = {"P31": [st("Q36524"), st("Q1172284")]}
    assert L.physical_check(gnd, virtual)[0] == L.NICHT_PHYSISCH
    verbund = {"P31": [st("Q26271642"), st("Q526334")]}
    status, note = L.physical_check(verbund, virtual)
    assert status == "" and "auskommentiert" in note
    assert L.physical_check({"P31": [st("Q33506")]}, virtual) == ("", "")
    assert L.physical_check({}, virtual) == ("", "")


def _ref(*snaks):
    return {"snaks": {p: [{"datavalue": {"value": v}}] for p, v in snaks}}


def test_own_statements_only_with_own_single_reference():
    own = _ref(("P248", {"id": "Q28657655"}), ("P791", "DE-588"), ("P813", {"time": "+2026-11-28T00:00:00Z"}))
    mono = {"type": "monolingualtext", "value": {"language": "de", "text": "Adickesallee 1, 60322 Frankfurt/Main"}}
    entity = {"claims": {
        "P6375": [{"mainsnak": {"datavalue": mono}, "references": [own]}],
        "P281": [{"mainsnak": {"datavalue": {"type": "string", "value": "60322"}}, "references": [own, _ref(("P143", {"id": "Q48183"}))]}],
        "P131": [{"mainsnak": {"datavalue": {"type": "wikibase-entityid", "value": {"id": "Q1794"}}}, "references": []}],
        "P625": [{"mainsnak": {"datavalue": {"type": "globecoordinate", "value": {"latitude": 50.1, "longitude": 8.6}}},
                  "references": [own]}]}}
    assert L.own_statements(entity) == [("P625", "@50.1/8.6", "DE-588"),
                                        ("P6375", 'de:"Adickesallee 1, 60322 Frankfurt/Main"', "DE-588")]
    only_p248 = {"claims": {"P6375": [{"mainsnak": {"datavalue": mono}, "references": [_ref(("P248", {"id": "Q28657655"}))]}]}}
    assert L.own_statements(only_p248) == []
