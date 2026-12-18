from glamsync import research as R


def st(*values):
    return [{"v": v, "rank": "normal"} for v in values]


def test_kind_and_description():
    assert R.kind_of(["Universität"]) == "Universität"
    assert R.kind_of(["Forschungsinstitut", "Max-Planck-Institut"]) == "Max-Planck-Institut"
    assert R.kind_of(["Universität", "Kunsthochschule"]) == ""
    assert R.kind_of(["Unternehmen"]) == ""
    assert R.description("Sternwarte", "Wien", "Österreich", True) == "ehemalige Sternwarte in Wien, Österreich"
    assert R.description("Forschungsinstitut", "Bern", "Schweiz", True).startswith("ehemaliges ")


def test_descriptions_unique_and_one_place():
    def item(label, *places):
        return {"labels": {"de": label}, "claims": {"P31": st("Q1"), "P131": st(*places)}}

    items = {"Q10": item("A", "Q2"), "Q11": item("B", "Q2", "Q3"), "Q12": item("C", "Q2"), "Q13": item("C", "Q2")}
    names = {"Q1": "Universität", "Q2": "Wien", "Q3": "Graz"}
    assert R.descriptions(items, names, "Q40") == [("Q10", "Universität in Wien, Österreich")]
    assert R.descriptions({"Q14": item("X-Universität Fachbereich Y", "Q2")}, names, "Q40") == []


def test_seat_proposals():
    class B:
        historical = False
        places = [{"gnd": "40"}]

    items = {"Q1": {"claims": {"P227": st("g")}}, "Q2": {"claims": {"P227": st("g"), "P131": st("Q9")}}}
    assert R.seat_proposals(items, {"g": B()}, {"40": "Q64"}) == [("Q1", "Q64", "g")]


def test_unit_description():
    assert R.genitive("Technische Universität Berlin") == "Technischen Universität Berlin"
    assert R.genitive("Goethe Universität Frankfurt") == "Goethe Universität Frankfurt"
    assert R.genitive("Pädagogische Hochschule Freiburg") == "Pädagogischen Hochschule Freiburg"
    assert R.genitive("ETH Zürich") == "ETH Zürich"
    assert R.genitive("Karlsruher Institut für Technologie") == ""
    assert R.genitive("Université de Genève") == ""
    assert R.genitive("Zentrum der Universität Mainz") == ""
    label = "Universität Mainz Institut für Physik Abteilung Optik"
    assert R.unit_of(label) == "Abteilung"
    assert R.unit_of("Institut für Klinische Chemie") == "Institut"
    assert R.unit_description(label, "Universität Mainz", True) == "ehemalige Abteilung der Universität Mainz"
    assert R.unit_description("Lehrstuhl X", "Freie Universität Berlin", True) == \
        "ehemaliger Lehrstuhl der Freien Universität Berlin"
    assert R.unit_description("Botanischer Garten", "Universität Mainz", False) == ""


def test_parent_universities():
    unis = {"Q1": "Universität Mainz", "Q2": "Universität Bonn"}
    items = {"Q10": {"claims": {"P361": st("Q20")}}, "Q11": {"labels": {"de": "Universität Bonn Seminar X"}},
             "Q12": {"claims": {"P749": st("Q1", "Q2")}}}
    chain = {"Q20": {"claims": {"P749": st("Q1")}}}
    assert R.parent_universities(items, unis, chain) == {"Q10": "Universität Mainz", "Q11": "Universität Bonn"}


# --- strenge Alias-Auswahl --------------------------------------------------------------------------
def test_alias_reason_drops_foreign_abbreviated_and_misspelled():
    from glamsync.research import alias_reason
    label = "Deutsches Elektronen-Synchrotron"
    assert alias_reason("Institut Fédéral des Géosciences", "Bundesanstalt für Geowissenschaften")
    assert alias_reason("Geological Survey Deutschland", "Bundesanstalt für Geowissenschaften")
    assert alias_reason("Rurskij Universitet Bochum", "Ruhr-Universität Bochum")
    assert alias_reason("Bundesanstalt für Geowissenschaften u. Rohstoffe", "Bundesanstalt für Geowissenschaften und Rohstoffe")
    assert alias_reason("Deutsches Elektronensynchrontron Forschungszentrum", label)
    assert alias_reason("Elektronen-Synchrotron", label)                      # nur verkürzt
    assert alias_reason("Bundesinstitut für Berufsbildung Berlin", "Bundesinstitut für Berufsbildung")
    assert alias_reason("Institut für Seerecht Hamburg", "Universität Hamburg Institut für Seerecht")
    assert alias_reason("Academia Hasso-Schauenburgica Rinthelii", "Universität Rinteln")
    assert not alias_reason("Forschungszentrum DESY", label)
    assert not alias_reason("Institut für Seerecht der Universität Hamburg", "Universität Hamburg Institut für Seerecht")
    # Beugung ist keine Schreibvariante, Umlaut im Alias richtiger als im Label
    assert not alias_reason("Institut der Technischen Universität", "Technische Universität Berlin Zentralinstitut")
    assert not alias_reason("Institut für Biochemie der Universität", "Universitat Bonn Institut fur Biochemie")
    assert not alias_reason("Zentrum für Perspektiven in der Elektronik Dresden", "Center for Advancing Electronics Dresden")
    assert alias_reason("Planck-Institut für Biogeochemie Jena", "Max-Planck-Institut für Biogeochemie")
    assert alias_reason("Konstanz, Universität", "Universität Konstanz")
    assert alias_reason("Nordrhein-Westfalen / Hausgerät / Museum", "Miele-Museum")
    assert alias_reason("Deguo-Bolin-Jingji-Yanjiusuo", "Deutsches Institut für Wirtschaftsforschung")


def test_trim_aliases_prefers_main_names_and_caps():
    from glamsync.research import ALIAS_MAX, trim_aliases
    label = "Philipps-Universität Marburg"
    aliases = ["Universität Marburg an der Lahn", "Preußische Universität Marburg",
               "Königlich Preußische Universität Marburg", "Philipps Universitaet Marburg", "AlmaMater Philippina"]
    kept = trim_aliases(label, aliases, ["Königlich Preußische Universität Marburg"])
    assert kept[0] == "Königlich Preußische Universität Marburg"
    assert "Preußische Universität Marburg" not in kept                          # bloße Variante des ersten
    assert "Philipps Universitaet Marburg" not in kept
    assert len(kept) <= ALIAS_MAX


def test_trim_aliases_keeps_one_acronym_besides_name():
    from glamsync.research import trim_aliases
    kept = trim_aliases("Max-Planck-Institut für Biogeochemie", ["MPI-BGC", "Planck-Institut für Biogeochemie Jena",
                                                                  "Institut für Biogeochemie der Max-Planck-Gesellschaft"], [])
    assert kept == ["Institut für Biogeochemie der Max-Planck-Gesellschaft", "MPI-BGC"]


def test_qs_safe_rejects_typographic_quotes():
    from glamsync import export
    from glamsync.labels import _term_ok
    assert not export.qs_safe("Offiziershochschule „Otto Winzer“")
    assert not _term_ok("Galeria „Panorama”")
    assert export.qs_safe("Galeria „Panorama")            # „ allein übernimmt QuickStatements unverändert
