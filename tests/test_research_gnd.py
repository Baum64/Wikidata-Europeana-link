from glamsync import research_gnd as G


class Body:
    def __init__(self, gnd, places=(), historical=False, start=None):
        self.gnd, self.name, self.place_names = gnd, "N", list(places)
        self.historical, self.start_year, self.predecessors = historical, start, []
        self.superior, self.period_raw = [], ""


def item(qid="Q1", names=("Institut für Physik der Universität Mainz",), places=("mainz",), **kw):
    return G.Item(qid, names[0], list(names), set(places), **kw)


def test_index_word_order_and_ids():
    idx = G.Index([item(viaf={"7"}, urls={"x.de/ip"})])
    assert idx.match(["Universität Mainz. Institut für Physik"], [], [], []) == {"Q1": ["Vorzugsname (andere Wortfolge)"]}
    assert idx.match(["Anders", "Institut für Physik der Universität Mainz"], [], [], []) == {"Q1": ["Namensvariante"]}
    assert idx.match(["Anders"], ["7"], [], ["https://www.x.de/ip/"]) == {"Q1": ["VIAF", "Website"]}
    assert idx.match(["Institut für Physik"], [], [], []) == {}
    assert G.name_keys("IFW") == ("", frozenset())


def test_classify():
    it = item()
    good = G.Candidate(it, Body("1", ["Mainz"]), ["Vorzugsname"], place="gleich")
    other = G.Candidate(it, Body("2", ["Bonn"]), ["Vorzugsname"], place="verschieden")
    assert [(s, c.body.gnd) for s, c, _ in G.classify([good, other], {})] == [("stark", "1")]
    assert [s for s, _, _ in G.classify([other], {})] == ["ort_widerspricht"]
    assert [s for s, _, _ in G.classify([good], {"1": ["Q9"]})] == ["gnd_vergeben"]
    twin = G.Candidate(it, Body("3", ["Mainz"]), ["Vorzugsname"], place="gleich")
    assert [s for s, _, _ in G.classify([good, twin], {})] == ["mehrdeutig"]
    variant = G.Candidate(it, Body("4"), ["Namensvariante"])
    assert [s for s, _, _ in G.classify([variant], {})] == ["pruefen"]
    second = G.Candidate(item("Q2"), good.body, ["Vorzugsname"], place="gleich")
    assert [s for s, _, _ in G.classify([good, second], {})] == ["mehrdeutig", "mehrdeutig"]


def test_place_check_and_commands():
    assert G.place_check(item(), Body("1", ["Mainz"])) == "gleich"
    assert G.place_check(item(), Body("1", ["Bonn"])) == "verschieden"
    assert G.place_check(item(places=()), Body("1", ["Bonn"])) == ""
    c = G.Candidate(item(), Body("1", ["Mainz"]), ["Vorzugsname"], place="gleich")
    lines = G.commands([("stark", c, "")], "stark", "2026-01-01")[0]
    assert lines[0].startswith("## Q1 ") and lines[1].startswith('#Q1\tP227\t"1"')


def test_strong_rules():
    body = Body("1", ["Mainz"])
    body.superior = [{"name": "Universität Mainz. Fachbereich Physik"}]

    def status(how, place="gleich", **kw):
        return G.classify([G.Candidate(item(**kw), body, how, place=place)], {})[0][0]

    assert status(["Vorzugsname (andere Wortfolge)"]) == "stark"
    assert status(["Website"]) == "pruefen"
    assert status(["VIAF"], place="verschieden") == "pruefen"
    assert status(["Vorzugsname"], parents=["Universität Mainz"]) == "stark"
    assert status(["Vorzugsname"], parents=["Hochschule Worms"]) == "pruefen"
