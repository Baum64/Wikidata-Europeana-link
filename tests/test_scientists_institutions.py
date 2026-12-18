"""Schritt 5 Institutionen: Zuordnung nur über die GND, P108 je Person, KWI-Zurückstellung (ohne Netz)."""

from glamsync import gnddates as D
from glamsync.scientists import institutions as I
from glamsync.sources import gnd as G
from glamsync.sources.gnd_redirects import Redirect


def inst(name="Kaiser-Wilhelm-Institut für Eisenforschung", root=None, typ=I.KWI, gnd="2015146-9", years=("1930",)):
    i = I.GeprisInst("4013", name, typ, typ, root or name, "Düsseldorf", "Deutschland", gnd, "Q881977")
    i.antraege = [("Q1", "51", f"A{n}", y) for n, y in enumerate(years)]
    return i


def ent(p571=None, p576=None):
    claims = {}
    if p571:
        claims["P571"] = [{"v": {"time": f"+{p571}-00-00T00:00:00Z", "precision": 9}, "rank": "normal"}]
    if p576:
        claims["P576"] = [{"v": {"time": f"+{p576}-00-00T00:00:00Z", "precision": 9}, "rank": "normal"}]
    return {"labels": {}, "claims": claims}


NAMES = {"2015146-9": ["Kaiser-Wilhelm-Institut für Eisenforschung"]}


def test_resolve_only_via_gnd():
    st, q, hint = I.resolve(inst(), {"2015146-9": ["Q107150836"]}, NAMES, {}, {"Q107150836": ent(1917, 1948)})
    assert (st, q) == (I.UEBER_GND, "Q107150836") and "Untereinheit" not in hint
    # keine GND → kein Namensabgleich
    assert I.resolve(inst(gnd=""), {}, {}, {}, {})[0] == I.KEIN_GND
    # GND ohne Item
    assert I.resolve(inst(), {}, NAMES, {}, {})[0] == I.FEHLT
    # mehrere Items
    assert I.resolve(inst(), {"2015146-9": ["Q1", "Q2"]}, NAMES, {}, {})[0] == I.PRUEFEN
    # umgelenkte GND
    red = {"2015146-9": Redirect("2015146-9", "999", "umgelenkt")}
    assert I.resolve(inst(), {"2015146-9": ["Q1"]}, NAMES, red, {})[0] == I.PRUEFEN
    # keine Einrichtung
    assert I.resolve(inst("Einrichtung unbekannt, Prag", typ="Unbekannt"), {}, {}, {}, {})[0] == I.KEIN_INSTITUT


def test_resolve_name_and_period_checks():
    holders = {"2015146-9": ["Q9"]}
    # GND-Satz passt weder zur Einrichtung noch zur Wurzel
    st, q, hint = I.resolve(inst(), holders, {"2015146-9": ["Landesmuseum Hannover"]}, {}, {"Q9": ent()})
    assert st == I.PRUEFEN and q == "Q9" and "passt weder" in hint
    # Untereinheit: GND gehört zur Wurzeleinrichtung
    sub = inst("Geologisch-Mineralogisches Institut", root="Technische Hochschule Karlsruhe", typ="Hochschulen",
               gnd="36167-7")
    st, q, hint = I.resolve(sub, {"36167-7": ["Q114339958"]}, {"36167-7": ["Technische Hochschule Karlsruhe"]}, {},
                            {"Q114339958": ent(1885, 1967)})
    assert st == I.UEBER_GND and "Untereinheit" in hint
    # Item erst nach dem Antrag gegründet (heutiger Nachfolger) → prüfen
    st, _, hint = I.resolve(inst(years=("1930",)), holders, NAMES, {}, {"Q9": ent(2009)})
    assert st == I.PRUEFEN and "Zeitraum" in hint
    # Item vor dem letzten Antrag aufgelöst → prüfen
    assert I.resolve(inst(years=("1930", "1950")), holders, NAMES, {}, {"Q9": ent(1917, 1948)})[0] == I.PRUEFEN


def test_p108_facts_one_per_person():
    i = inst(years=("1930", "1933", "1930"))
    i.antraege.append(("Q2", "52", "B1", "1940"))
    facts = I.p108_facts(i, I.UEBER_GND, "Q107150836", "über GND")
    assert set(facts) == {"Q1", "Q2"}
    f = facts["Q1"][0]
    assert f["v"] == "Q107150836" and "status" not in f and "1930–1933" in f["fundstelle"]
    assert f["quelle"] == "gepris_Q1"
    pr = I.p108_facts(i, I.PRUEFEN, "Q9", "Zeitraum passt nicht")["Q2"][0]
    assert pr["status"] == "pruefen" and pr["v"] == "Q9"


def test_hold_kwi_only_model_dependent():
    props = [D.Proposal("Q48753512", "P227", '"55567-8"', D.PRUEFEN, "P227:nachfolger_fehlt"),
             D.Proposal("Q48753512", "P571", "+1917-00-00T00:00:00Z/9", D.PRUEFEN, "P571:gruendung"),
             D.Proposal("Q48753512", "P227", '"1033537969"', D.QUALIFIZIEREN, "P227:zeitraum"),
             D.Proposal("Q165528", "P227", '"1168504872"', D.PRUEFEN, "P227:nachfolger_fehlt")]
    out = I.hold_kwi(props, {"Q48753512"})
    assert [x.action for x in out] == [D.BERICHT, D.PRUEFEN, D.QUALIFIZIEREN, D.PRUEFEN]
    assert "Modell A" in out[0].note


def test_links_from_facts(tmp_path):
    p = tmp_path / "f.yaml"
    p.write_text("""personen:
  Q1:
    aussagen:
      - {p: P108, v: Q155354, quelle: gepris_Q1}
      - {p: P69, quelle: dnb12_x, status: pruefen, hinweis: "Fachschule – kein Item: Schritt 5"}
      - {p: P108, quelle: gepris_Q1, status: pruefen, hinweis: "Einrichtung ohne Wikidata-Item in GEPRIS – kein Item"}
      - {p: P569, v: "+1900-00-00T00:00:00Z/9", quelle: x}
""", encoding="utf-8")
    links, missing = I.links_from_facts([p])
    assert [(l.person, l.prop, l.qid) for l in links] == [("Q1", "P108", "Q155354")]
    assert len(missing) == 1 and missing[0]["prop"] == "P69"   # GEPRIS-Fälle kommen aus den Anträgen


def test_subject_types_custom_roots():
    labels = {"1": "Hochschule", "2": "Universität", "3": "Technische Universität", "4": "Museum", "5": "Sternwarte"}
    parents = {"2": {"1"}, "3": {"2"}}
    roots, types = G.subject_types(labels, parents, {"hochschule": "Hochschule", "sternwarte": "Sternwarte"})
    assert roots == {"hochschule": "1", "sternwarte": "5"}
    assert types["3"] == {"hochschule"} and "4" not in types


def test_parse_body_require_type():
    node = {"@id": "https://d-nb.info/gnd/64295-2", "@type": ["https://d-nb.info/standards/elementset/gnd#CorporateBody"],
            G.GNDO + "preferredNameForTheCorporateBody": [{"@value": "Kaiser-Wilhelm-Institut für Silikatforschung"}],
            G.GNDO + "gndIdentifier": [{"@value": "64295-2"}]}
    assert G.parse_body(node, {}, {}, {}) is None                     # ohne Wurzeltyp: nicht im Filter
    b = G.parse_body(node, {}, {}, {}, require_type=False)            # gezielt angefordert (keep)
    assert b.gnd == "64295-2" and b.types == []


def body(gnd, name, period, start, end, preds=(), succs=(), neighbors=None, place=("Berlin", "Q64"), history=""):
    b = G.GndBody(gnd=gnd, name=name, period_raw=period, established=period.split("–")[0],
                  terminated=period.split("–")[1] if "–" in period else "", start_year=start, end_year=end,
                  predecessors=list(preds), successors=list(succs), places=[{"name": place[0], "qid": place[1]}],
                  history=history)
    b.neighbors = neighbors or {}
    return b


def test_gnd_time():
    assert I.gnd_time("01.07.1934") == "+1934-07-01T00:00:00Z/11"
    assert I.gnd_time("1926") == "+1926-00-00T00:00:00Z/9"
    for raw in ("XX.XX.1922", "ca. 1920", "19XX", ""):
        assert I.gnd_time(raw) == "", raw


def test_kwi_model_a_chain_and_handliste():
    kwi = body("2015146-9", "Kaiser-Wilhelm-Institut für Eisenforschung", "1917–1948", 1917, 1948,
               succs=["2019128-5"], neighbors={"2019128-5": {"name": "Max-Planck-Institut für Eisenforschung",
                                                             "preds": 1, "succs": 1}})
    mpi = body("2019128-5", "Max-Planck-Institut für Eisenforschung", "1948–2024", 1948, 2024)
    holders = {"2015146-9": ["Q107150836"], "2019128-5": ["Q881977"]}
    claims = {"Q881977": {"P571": [{"mainsnak": {"snaktype": "value", "datavalue": {
        "type": "time", "value": {"time": "+1917-00-00T00:00:00Z", "precision": 9}}}, "rank": "normal"}]}}
    r = I.kwi_model_a({"2015146-9"}, {"2015146-9": kwi, "2019128-5": mpi}, holders, claims, {}, {}, "2026-12-08")
    assert ("Q107150836", "P1366", "Q881977", "2015146-9") in r.chain
    assert ("Q881977", "P1365", "Q107150836", "2019128-5") in r.chain
    assert any(q == "Q881977" and "P571 1917" in t for q, t in r.handliste)
    assert not r.creates


def test_kwi_model_a_create_only_with_persons():
    sil = body("64295-2", "Kaiser-Wilhelm-Institut für Silikatforschung", "1926–1947", 1926, 1947)
    g = inst("Kaiser-Wilhelm-Institut für Silikatforschung", gnd="64295-2", years=("1930",))
    r = I.kwi_model_a({"64295-2"}, {"64295-2": sil}, {}, {}, {"1076": g}, {}, "2026-12-08")
    assert len(r.creates) == 1
    lines = r.creates[0]
    assert lines[0].startswith("## ") and all(l.startswith("#") for l in lines)
    assert any(l.startswith('#LAST\tP227\t"64295-2"\tP580\t+1926-00-00T00:00:00Z/9\tP582\t+1947-00-00T00:00:00Z/9')
               for l in lines)
    assert any(l.startswith("#LAST\tP131\tQ64") for l in lines)
    assert r.later == [("P108", "1 Personen", "<neu: Kaiser-Wilhelm-Institut für Silikatforschung>", "64295-2")]
    # ohne Person mit Antrag in dieser Phase: kein Entwurf, nur Handliste
    r = I.kwi_model_a({"64295-2"}, {"64295-2": sil}, {}, {}, {}, {}, "2026-12-08")
    assert not r.creates and "kein CREATE-Entwurf" in r.handliste[0][1]


def test_kwi_model_a_standort_to_predecessor_item():
    berlin = body("39761-1", "Kaiser-Wilhelm-Institut für Metallforschung", "1922–30.09.1933", 1922, 1933,
                  succs=["16000956-X"])
    stg = body("16000956-X", "Kaiser-Wilhelm-Institut für Metallforschung (Stuttgart)", "01.07.1934–31.12.1948",
               1934, 1948, preds=["39761-1"], neighbors={"39761-1": {"name": "KWI Metallforschung", "preds": 0,
                                                                      "succs": 1}}, place=("Stuttgart", "Q1022"))
    g = inst("Standort Berlin (1921-1934)", root="Kaiser-Wilhelm-Institut für Metallforschung", gnd="16000956-X",
             years=("1924", "1930"))
    r = I.kwi_model_a({"16000956-X"}, {"39761-1": berlin, "16000956-X": stg}, {"39761-1": ["Q107150837"]}, {},
                      {"20903": g}, {}, "2026-12-08")
    assert r.p108["20903"][0] == "Q107150837"
    assert not r.creates                                    # Stuttgarter Phase ohne Person → kein Entwurf


def ror_ent(qid_ror=(), p571=None, p576=None):
    e = ent(p571, p576)
    if qid_ror:
        e["claims"]["P6782"] = [{"v": v, "rank": "normal"} for v in qid_ror]
    return e


ROR = {"05abc": {"status": "active", "established": 1917, "wikidata": ["Q1"], "name": "MPI X", "successors": []},
       "06def": {"status": "withdrawn", "established": None, "wikidata": ["Q2"], "name": "Dublette", "successors": []},
       "07ghi": {"status": "active", "established": 1950, "wikidata": ["Q3"], "name": "Inst Y", "successors": []}}
BY_QID = {"Q1": ["05abc"], "Q2": ["06def"], "Q3": ["07ghi"]}


def test_ror_check_only_via_wikidata_id():
    assert I.ror_check("Q1", ror_ent(p571=1917), ROR, BY_QID, {}) == [("neu", "05abc", "ROR „MPI X“ (active, gegründet 1917)")]
    assert I.ror_check("Q9", ror_ent(), ROR, BY_QID, {}) == []                   # kein Namensabgleich
    assert I.ror_check("Q2", ror_ent(), ROR, BY_QID, {}) == []                   # withdrawn zählt nicht
    assert I.ror_check("Q1", ror_ent(), ROR, BY_QID, {"05abc": ["Q7"]})[0][0] == "pruefen"   # schon an anderem Item


def test_ror_check_historical_items():
    # aufgelöstes Item, aktiver ROR-Satz → Nachfolger-Datensatz nicht übernehmen
    act, _, note = I.ror_check("Q1", ror_ent(p571=1917, p576=1948), ROR, BY_QID, {})[0]
    assert act == "bericht" and "Nachfolger" in note
    # Gründungsjahr weicht ab → prüfen
    assert I.ror_check("Q3", ror_ent(p571=1917), ROR, BY_QID, {})[0][0] == "pruefen"


def test_ror_check_existing_values():
    assert I.ror_check("Q1", ror_ent(["05abc"]), ROR, BY_QID, {}) == [("vorhanden", "05abc", "")]
    assert I.ror_check("Q5", ror_ent(["05abc"]), ROR, BY_QID, {})[0][0] == "bericht"   # ROR nennt anderes Item
    assert I.ror_check("Q5", ror_ent(["99zzz"]), ROR, BY_QID, {})[0] == ("bericht", "99zzz", "ROR-ID nicht im Dump")


def test_hold_kwi_no_deletions_of_kwi_dates():
    props = [D.Proposal("Q142411364", "P576", "+1947-00-00T00:00:00Z/9", D.LOESCHEN, "P576:umbenennung"),
             D.Proposal("Q881977", "P571", "+1948-00-00T00:00:00Z/9", D.LOESCHEN, "P571:umbenennung"),
             D.Proposal("Q1", "P576", "+1947-00-00T00:00:00Z/9", D.LOESCHEN, "P576:umbenennung")]
    out = I.hold_kwi(props, {"Q142411364"}, {"Q881977"})
    assert [x.action for x in out] == [D.BERICHT, D.BERICHT, D.LOESCHEN]
