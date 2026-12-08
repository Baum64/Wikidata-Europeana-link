"""Tests der GND-Datumslogik (glamsync/gnddates.py) ohne Netz."""

from glamsync import gnddates as D
from glamsync.sources.gnd import GndBody

DATE = "2026-12-05"
Y = D.year_value


def body(gnd="1", name="Museum X", **kw):
    kw.setdefault("period_raw", f"{kw.get('start_year') or ''}–{kw.get('end_year') or ''}")
    if kw.get("end_year"):
        kw.setdefault("closed", True)
    return GndBody(gnd=gnd, name=name, **kw)


def nb(name, preds=1, succs=1, names=()):
    return {"name": name, "names": list(names), "preds": preds, "succs": succs}


def snak(v):
    if isinstance(v, str) and v.startswith("Q"):
        return {"datavalue": {"value": {"id": v}}}
    if isinstance(v, str) and v[:1] in "+-":
        return {"datavalue": {"value": {"time": v, "precision": 9}}}
    return {"datavalue": {"value": v}}


GND_REF = [{"snaks": {"P248": [snak("Q36578")], "P813": [snak("+2026-11-24T00:00:00Z")]}}]


def st(v, rank="normal", quals=None, refs=None):
    out = {"mainsnak": snak(v), "rank": rank, "references": refs or []}
    if quals:
        out["qualifiers"] = {p: [snak(x) for x in xs] for p, xs in quals.items()}
    return out


def claims(**props):
    return {p: [x if isinstance(x, dict) else st(x) for x in xs] for p, xs in props.items()}


def ctx(holders=None, labels=None, building=()):
    return D.Context(holders=holders or {}, labels=labels or {}, building_classes=set(building), current_year=2026)


# --- Art von Beginn und Ende ------------------------------------------------------------------
def test_start_kind():
    assert D.start_kind(body(start_year=1900)) == D.GRUENDUNG
    assert D.start_kind(body(start_year=2007, predecessors=["2"], neighbors={"2": nb("A")})) == D.UMBENENNUNG
    assert D.start_kind(body(start_year=2007, predecessors=["2", "3"])) == D.FUSION
    assert D.start_kind(body(start_year=2007, predecessors=["2"], neighbors={"2": nb("A", succs=2)})) == D.AUSGLIEDERUNG
    assert D.start_kind(body(established="19XX")) == D.UNGENAU
    assert D.start_kind(body(start_year=1924, period_raw="1924 / 1965–")) == D.MEHRERE


def test_end_kind():
    assert D.end_kind(body(start_year=1900)) == D.OFFEN
    assert D.end_kind(body(end_year=1945)) == D.AUFLOESUNG
    assert D.end_kind(body(end_year=1990, successors=["2"], neighbors={"2": nb("B")})) == D.UMBENENNUNG
    assert D.end_kind(body(end_year=1990, successors=["2"], neighbors={"2": nb("B", preds=3)})) == D.AUFGEGANGEN
    assert D.end_kind(body(end_year=1990, successors=["2", "3"])) == D.TEILUNG
    assert D.end_kind(body(closed=True, period_raw="19XX–19XX")) == D.UNGENAU


def test_history_cue():
    assert D.history_cue(body(history="Gegründet 1850 als Lesegesellschaft"))
    assert D.history_cue(body(history="1972 umbenannt"))
    assert D.history_cue(body(history="Eröffnet 1983"))
    assert not D.history_cue(body(history="Sammlung zur Ortsgeschichte"))


# --- P571 ----------------------------------------------------------------------------------
def test_inception_strict_new():
    c = claims(P227=["1"])
    ps = D.inception("Q1", c, [body(start_year=1983)], ["1"], ctx({"1": ["Q1"]}))
    assert [(p.prop, p.value, p.action) for p in ps] == [("P571", Y(1983), D.NEU)]
    assert ps[0].commands(DATE) == [f'Q1\tP571\t{Y(1983)}\tS248\tQ36578\tS227\t"1"\tS813\t+{DATE}T00:00:00Z/11']


def test_inception_not_strict_review():
    c = claims(P227=["1", "9"])
    p = D.inception("Q1", c, [body(start_year=1983)], ["1", "9"], ctx())[0]
    assert p.action == D.PRUEFEN and "weitere GND (9)" in p.note
    p = D.inception("Q1", claims(), [body(start_year=1983, history="gegründet 1850")], ["1"], ctx())[0]
    assert p.action == D.PRUEFEN and "Freitext" in p.note
    p = D.inception("Q1", claims(), [body(start_year=1983, end_year=1990, successors=["2"])], ["1"], ctx())[0]
    assert p.action == D.PRUEFEN and "Nachfolger" in p.note


def test_inception_not_when_present_or_shared():
    assert D.inception("Q1", claims(P571=[st("+1900-00-00T00:00:00Z", "deprecated")]), [body(start_year=1983)],
                       ["1"], ctx()) == []
    assert D.inception("Q1", claims(), [body(start_year=1983)], ["1"], ctx({"1": ["Q1", "Q2"]})) == []


def test_inception_rename_only_report():
    b = body(start_year=2007, predecessors=["10192-8"], neighbors={"10192-8": nb("Universitätsbibliothek Innsbruck")})
    p = D.inception("Q1", claims(), [b], ["1"], ctx())[0]
    assert p.action == D.BERICHT and p.rule == "P571:umbenennung" and p.commands(DATE) == []


def test_inception_fusion_needs_verified_items():
    b = body(start_year=2000, predecessors=["2", "3"], neighbors={"2": nb("Stadtarchiv A"), "3": nb("Kreisarchiv B")})
    labels = {"Q2": ["Stadtarchiv A"], "Q3": ["Kreisarchiv B"], "Q9": ["Bibliothek des Ferdinandeums"]}
    ps = D.inception("Q1", claims(), [b], ["1"], ctx({"2": ["Q2"], "3": ["Q3"]}, labels))
    assert [(p.prop, p.value, p.action) for p in ps] == [("P571", Y(2000), D.PRUEFEN), ("P1365", "Q2", D.PRUEFEN),
                                                         ("P1365", "Q3", D.PRUEFEN)]
    ps = D.inception("Q1", claims(), [b], ["1"], ctx({"2": ["Q2"], "3": ["Q9"]}, labels))  # falscher Name
    assert [(p.prop, p.action) for p in ps] == [("P571", D.BERICHT)] and "3" in ps[0].note


def test_inception_split_off():
    b = body(start_year=1995, predecessors=["2"], neighbors={"2": nb("Landesmuseum", succs=2)})
    ps = D.inception("Q1", claims(), [b], ["1"], ctx({"2": ["Q2"]}, {"Q2": ["Landesmuseum"]}))
    assert [(p.prop, p.value) for p in ps] == [("P571", Y(1995)), ("P807", "Q2")]


def test_inception_several_gnd_report():
    bs = [body("1", start_year=1900, end_year=1950, successors=["2"]), body("2", start_year=1950, predecessors=["1"])]
    ps = D.inception("Q1", claims(), bs, ["1", "2"], ctx())
    assert [(p.rule, p.action) for p in ps] == [("P571:mehrere_gnd", D.BERICHT)]


def test_inception_building_gets_p518():
    c = claims(P31=["Q33506"], P1435=["Q1188447"])
    p = D.inception("Q1", c, [body(start_year=1983, types=["museum"])], ["1"], ctx())[0]
    assert p.action == D.NEU and p.qualifiers == "\tP518\tQ33506" and "P1435" in p.note
    assert p.commands(DATE)[0].startswith(f"Q1\tP571\t{Y(1983)}\tP518\tQ33506\tS248")
    p = D.inception("Q1", claims(P31=["Q7075", "Q16560"]), [body(start_year=1900)], ["1"], ctx(building={"Q16560"}))[0]
    assert p.qualifiers == "\tP518\tQ7075"  # Art aus der allgemeinen P31
    assert D.inception("Q1", claims(P31=["Q207694"]), [body(start_year=1900)], ["1"], ctx())[0].qualifiers == ""


# --- P576 ----------------------------------------------------------------------------------
def test_dissolution_new_and_review():
    b = body(start_year=1875, end_year=1945)
    ps = D.dissolution("Q1", claims(P571=["+1875-00-00T00:00:00Z"]), [b], ["1"], ctx())
    assert [(p.prop, p.value, p.action) for p in ps] == [("P576", Y(1945), D.NEU)]
    p = D.dissolution("Q1", claims(P571=["+1908-00-00T00:00:00Z"]), [b], ["1"], ctx())[0]
    assert p.action == D.PRUEFEN and "≠ GND-Beginn 1875" in p.note
    assert D.dissolution("Q1", claims(), [b], ["1"], ctx())[0].action == D.PRUEFEN  # ohne P571
    assert D.dissolution("Q1", claims(P576=["+1950-00-00T00:00:00Z"]), [b], ["1"], ctx()) == []
    assert D.dissolution("Q1", claims(), [body(start_year=1950)], ["1"], ctx()) == []  # offen
    assert D.dissolution("Q1", claims(), [body(start_year=1950, end_year=2030)], ["1"], ctx()) == []  # Zukunft


def test_dissolution_rename_never_p576():
    b = body(start_year=1950, end_year=1990, successors=["2"], neighbors={"2": nb("Neues Museum")})
    p = D.dissolution("Q1", claims(), [b], ["1"], ctx())[0]  # Nachfolger-GND an keinem Item
    assert (p.prop, p.value, p.action) == ("P227", '"2"', D.PRUEFEN)
    p = D.dissolution("Q1", claims(), [b], ["1"], ctx({"2": ["Q2"]}, {"Q2": ["Neues Museum"]}))[0]
    assert (p.prop, p.value, p.action) == ("P1366", "Q2", D.PRUEFEN)
    p = D.dissolution("Q1", claims(), [b], ["1"], ctx({"2": ["Q2"]}, {"Q2": ["Etwas anderes"]}))[0]
    assert (p.prop, p.action) == ("P576", D.BERICHT)


def test_dissolution_latest_phase_on_item():
    old = body("1", start_year=1900, end_year=1950, successors=["2"], neighbors={"2": nb("B")})
    new = body("2", start_year=1950, end_year=1999, predecessors=["1"], neighbors={"1": nb("A")})
    ps = D.dissolution("Q1", claims(P571=["+1900-00-00T00:00:00Z"]), [old, new], ["1", "2"], ctx())
    assert [(p.prop, p.value, p.action, p.gnd) for p in ps] == [("P576", Y(1999), D.NEU, "2")]
    open_new = body("2", start_year=1950, predecessors=["1"])
    assert D.dissolution("Q1", claims(), [old, open_new], ["1", "2"], ctx()) == []


def test_dissolution_merged_into():
    b = body(start_year=1900, end_year=2004, successors=["2"], neighbors={"2": nb("Landesarchiv", preds=3)})
    ps = D.dissolution("Q1", claims(), [b], ["1"], ctx({"2": ["Q2"]}, {"Q2": ["Landesarchiv"]}))
    assert [(p.prop, p.value, p.action) for p in ps] == [("P576", Y(2004), D.PRUEFEN), ("P1366", "Q2", D.PRUEFEN)]
    assert D.dissolution("Q1", claims(), [b], ["1"], ctx())[0].action == D.BERICHT


# --- P227-Qualifikatoren --------------------------------------------------------------------
def test_p227_period_and_former_name():
    old = body("1", start_year=1900, end_year=1950, successors=["2"], neighbors={"2": nb("B")})
    new = body("2", start_year=1950, predecessors=["1"], neighbors={"1": nb("A")})
    c = claims(P227=["1", "2"])
    ps = D.p227_qualifiers("Q1", c, [old, new], ctx({"1": ["Q1"], "2": ["Q1"]}))
    assert [p.commands(DATE) for p in ps] == [
        [f'Q1\tP227\t"1"\tP580\t{Y(1900)}\tP582\t{Y(1950)}\tP2868\t{D.FORMER_NAME}'],
        [f'Q1\tP227\t"2"\tP580\t{Y(1950)}']]


def test_p227_former_name_only_for_rename_on_same_item():
    merged = body("1", start_year=1900, end_year=1950, successors=["2"], neighbors={"2": nb("B", preds=2)})
    p = D.p227_qualifiers("Q1", claims(P227=["1", "2"]), [merged], ctx())[0]
    assert "P2868" not in p.qualifiers  # Fusion: keine bloße Namensänderung
    renamed_elsewhere = body("1", start_year=1900, end_year=1950, successors=["2"], neighbors={"2": nb("B")})
    assert "P2868" not in D.p227_qualifiers("Q1", claims(P227=["1"]), [renamed_elsewhere], ctx())[0].qualifiers


def test_p227_qualifiers_skip():
    b = body(start_year=1900, end_year=1950)
    have = claims(P227=[st("1", quals={"P580": ["+1900-00-00T00:00:00Z"], "P582": ["+1950-00-00T00:00:00Z"]})])
    assert D.p227_qualifiers("Q1", have, [b], ctx()) == []
    assert D.p227_qualifiers("Q1", claims(P227=["1", "1"]), [b], ctx()) == []  # zwei Aussagen
    assert D.p227_qualifiers("Q1", claims(P227=["1"]), [b], ctx({"1": ["Q1", "Q2"]})) == []  # an zwei Items
    assert D.p227_qualifiers("Q1", claims(P227=["1"]), [body(start_year=2014, end_year=2012)], ctx()) == []


# --- Nachprüfung eigener Aussagen ---------------------------------------------------------------
def test_review_deletes_own_rename_year():
    b = body(start_year=2007, predecessors=["10192-8"], neighbors={"10192-8": nb("UB Innsbruck")})
    own = st("+2007-00-00T00:00:00Z", refs=GND_REF)
    ps = D.review("Q1347881", claims(P571=[own]), [b], ctx())
    assert [p.commands(DATE) for p in ps] == [[f"-Q1347881\tP571\t{Y(2007)}"]]
    other = st("+2007-00-00T00:00:00Z", refs=[{"snaks": {"P248": [snak("Q9")]}}])
    assert D.review("Q1", claims(P571=[other]), [b], ctx()) == []  # nicht unsere
    assert D.review("Q1", claims(P571=[own, other]), [b], ctx()) == []  # zwei Aussagen gleichen Werts


def test_review_adds_p518_to_own_inception():
    own = st("+1983-00-00T00:00:00Z", refs=GND_REF)
    c = claims(P571=[own], P84=["Q75958909"], P31=["Q33506"])
    ps = D.review("Q1", c, [body(start_year=1983)], ctx())
    assert [p.commands(DATE) for p in ps] == [[f"Q1\tP571\t{Y(1983)}\tP518\tQ33506"]]
    done = st("+1983-00-00T00:00:00Z", refs=GND_REF, quals={"P518": ["Q33506"]})
    assert D.review("Q1", claims(P571=[done], P84=["Q75958909"]), [body(start_year=1983)], ctx()) == []


def test_review_deletes_own_p576_at_rename():
    b = body(start_year=1950, end_year=1990, successors=["2"], neighbors={"2": nb("B")})
    ps = D.review("Q1", claims(P576=[st("+1990-00-00T00:00:00Z", refs=GND_REF)]), [b], ctx())
    assert [(p.prop, p.action) for p in ps] == [("P576", D.LOESCHEN)]


def test_item_proposals_move_only_report():
    b = body(start_year=1983, history="1995 Umzug in das ehemalige Zeughaus")
    ps = D.item_proposals("Q1", claims(P227=["1"]), [b], ctx())
    assert ("ort:umzug", D.BERICHT) in [(p.rule, p.action) for p in ps]


# --- Korrekturen nach dem ersten Lauf (05.12.2026) -------------------------------------------------
def test_cue_same_year_confirms():
    assert not D.history_cue(body(start_year=1975, history="Gegründet 1975"))
    assert D.history_cue(body(start_year=2001, history="Gegr. 2002"))
    p = D.inception("Q1", claims(), [body(start_year=1975, history="Gegründet 1975")], ["1"], ctx())[0]
    assert p.action == D.NEU


def test_inception_not_in_future():
    assert D.inception("Q1", claims(), [body(start_year=2030)], ["1"], ctx()) == []


def test_dissolution_own_p571_is_no_evidence():
    """Biodiversitätsmuseum Göttingen: P571 1818 stammt selbst aus der GND (1818–1880) → nur Prüfung."""
    b = body(start_year=1818, end_year=1880)
    own = st("+1818-00-00T00:00:00Z", refs=GND_REF)
    p = D.dissolution("Q116201155", claims(P571=[own]), [b], ["1"], ctx())[0]
    assert p.action == D.PRUEFEN and "anderer Quelle" in p.note


def test_review_fusion_only_commented_delete():
    b = body(start_year=2005, predecessors=["2", "3"], neighbors={"2": nb("A"), "3": nb("B")})
    ps = D.review("Q875587", claims(P571=[st("+2005-00-00T00:00:00Z", refs=GND_REF)]), [b], ctx())
    assert [(p.action, p.commands(DATE)) for p in ps] == [(D.LOESCHEN_PRUEFEN, [f"-Q875587\tP571\t{Y(2005)}"])]


def test_review_keeps_year_of_founding_record():
    old = body("1", start_year=1900, end_year=1950, successors=["2"], neighbors={"2": nb("B")})
    new = body("2", start_year=1900, predecessors=["9"], neighbors={"9": nb("X")})  # gleiches Jahr, Umbenennung
    assert D.review("Q1", claims(P571=[st("+1900-00-00T00:00:00Z", refs=GND_REF)]), [old, new], ctx()) == []
