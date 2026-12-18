"""Deutsche Beschreibungen „<Art> in <Ort>, Deutschland“, ohne Netz."""

from glamsync.descriptions import (
    ClassInfo,
    chain_names,
    description_commands,
    description_proposals,
    former_form,
    generic_type,
    narrowable,
    specialize,
    isil_places,
    missing_places,
    museofile_places,
    municipalities,
    other_place,
    place_name,
    state_type,
    type_word,
)
from glamsync.locations import Site
from glamsync.typenames import refine
from glamsync.sources.registry import parse_museofile


def place(name, p131=(), ags=False, dissolved=False, successor=()):
    claims = {"P131": list(p131)}
    if ags:
        claims["P439"] = ["01234567"]
    if dissolved:
        claims["P576"] = ["+1970-00-00T00:00:00Z"]
    if successor:
        claims["P1366"] = list(successor)
    return {"labels": {"de": name}, "descriptions": {}, "claims": claims}


PLACES = {
    "Q100": place("Bamberg", ["Q900"], ags=True),
    "Q101": place("Berlin", ags=True),
    "Q102": place("Friedrichshain-Kreuzberg", ["Q101"]),
    "Q103": place("Landkreis Bamberg", ["Q900"]),
    "Q104": place("Altdorf", ["Q103"], ags=True, dissolved=True, successor=["Q105"]),
    "Q105": place("Neudorf", ["Q103"], ags=True),
    "Q106": place("Rathaus", ["Q100"]),
    "Q900": place("Bayern"),
}
CLASSES = {
    "Q33506": ClassInfo("Museum", {"museum"}),
    "Q7075": ClassInfo("Bibliothek", {"library"}),
    "Q166118": ClassInfo("Archiv", {"archive"}),
    "Q1595639": ClassInfo("Heimatmuseum", {"museum"}),
    "Q604177": ClassInfo("Stadt- oder Gemeindearchiv", {"archive"}),
    "Q28564": ClassInfo("öffentliche Bibliothek", {"library"}),
    "Q41176": ClassInfo("Gebäude", structure=True),
    "Q999": ClassInfo("Brauereimuseum", {"museum"}),
    "Q998": ClassInfo("Museum für alles", {"museum"}),
}


def item(label="Haus", p31=("Q33506",), p131=("Q100",), desc="", **claims):
    c = {"P31": list(p31), "P131": list(p131), **claims}
    return {"labels": {"de": label} if label else {}, "descriptions": {"de": desc} if desc else {}, "claims": c}


def one(t):
    ps = description_proposals({"Q1": t}, PLACES, CLASSES)
    return ps[0] if ps else None


def test_new_description():
    p = one(item("Heimatmuseum Bamberg", ("Q33506", "Q1595639")))
    assert (p.status, p.new) == ("neu", "Heimatmuseum in Bamberg, Deutschland")
    assert description_commands([p], "neu") == [['Q1\tDde\t"Heimatmuseum in Bamberg, Deutschland"']]


def test_municipality_via_chain():
    assert municipalities("Q102", PLACES) == {"Q101"}  # Bezirk → Berlin
    assert municipalities("Q104", PLACES) == {"Q105"}  # aufgelöst → Nachfolger
    assert municipalities("Q103", PLACES) == set()  # nur Landkreis
    assert one(item(p131=["Q102"])).new == "Museum in Berlin, Deutschland"
    assert one(item(p131=["Q103"])).status == "kein_ort"
    # ersatzweise P276 (Standort im Gebäude)
    p = one(item(p131=["Q103"], P276=["Q106"]))
    assert (p.place, p.place_prop) == ("Bamberg", "P276")


def test_missing_places():
    items = {"Q1": item(p131=["Q102"])}
    assert missing_places(items, {}) == {"Q102"}
    assert missing_places(items, {"Q102": PLACES["Q102"]}) == {"Q101"}
    assert missing_places(items, {"Q102": PLACES["Q102"], "Q101": PLACES["Q101"]}) == set()
    assert chain_names(items["Q1"], PLACES) == {"Friedrichshain-Kreuzberg", "Berlin"}


def test_two_municipalities():
    p = one(item("Museum X", p131=["Q100", "Q101"]))
    assert p.status == "pruefen" and "mehrere Gemeinden" in p.notes[0]
    assert one(item("Museum Berlin", p131=["Q100", "Q101"])).new == "Museum in Berlin, Deutschland"


def test_type_word():
    assert type_word(["Q604177"], CLASSES, "Stadtarchiv Worms")[0] == "Stadtarchiv"
    assert type_word(["Q604177"], CLASSES, "Archiv der Gemeinde X")[0] == "Kommunalarchiv"
    assert type_word(["Q28564"], CLASSES, "Gemeindebücherei Olching")[0] == "Gemeindebücherei"
    assert type_word(["Q999", "Q33506"], CLASSES, "x")[0] == "Brauereimuseum"
    assert type_word(["Q998", "Q41176"], CLASSES, "x")[0] == ""
    # zwei Gattungen: der Name entscheidet, sonst Handprüfung
    word, _, note = type_word(["Q33506", "Q28564"], CLASSES, "Stadtbibliothek X")
    assert (word, note) == ("Stadtbibliothek", "")
    assert "verschiedener Gattungen" in type_word(["Q33506", "Q166118"], CLASSES, "Haus X")[2]


def test_generic_type():
    assert generic_type("Museum") == "Museum"
    assert generic_type("Museum in Deutschland") == "Museum"
    assert generic_type("deutsches Museum") == "Museum"
    assert generic_type("öffentliche Bibliothek in Deutschland") == "öffentliche Bibliothek"
    assert generic_type("ehemaliges Heimatmuseum in Deutschland") == "ehemaliges Heimatmuseum"
    for kept in ("Museum in Bamberg", "Bibliothek in Niedersachsen", "Archiv der Stadt Worms",
                 "Gebäude in Deutschland", "virtuelles Museum", "Museum für Kunst"):
        assert generic_type(kept) == "", kept


def test_sharpen_uses_special_type():
    p = one(item("Haus X", ("Q1595639",), desc="Museum in Deutschland"))
    assert (p.status, p.new, p.type_from) == ("schaerfen", "Heimatmuseum in Bamberg, Deutschland", "P31")
    p = one(item("Haus X", desc="Museum in Deutschland"))
    assert (p.status, p.new, p.type_from) == ("schaerfen", "Museum in Bamberg, Deutschland", "")
    assert one(item(desc="Museum in Oberfranken")) is None  # genauere Angabe bleibt
    # Bauwerk stört beim Schärfen nicht, beim neuen Wert schon
    assert one(item(p31=("Q33506", "Q41176"), desc="Museum")).status == "schaerfen"
    assert one(item(p31=("Q33506", "Q41176"))).status == "pruefen"


def test_former():
    assert former_form("Heimatmuseum") == "ehemaliges Heimatmuseum"
    assert former_form("öffentliche Bibliothek") == "ehemalige öffentliche Bibliothek"
    assert former_form("Lapidarium") == "ehemaliges Lapidarium"
    p = one(item(P576=["+2001-00-00T00:00:00Z"]))
    assert (p.status, p.new) == ("neu", "ehemaliges Museum in Bamberg, Deutschland")
    assert one(item(desc="Museum", P576=["+2001-00-00T00:00:00Z"])).status == "pruefen"


def test_online_and_unknown():
    assert one(item(p31=("Q7075", "Q212805"))).status == "online"
    assert one(item(p31=("Q41176",))).status == "kein_typ"


def test_unique_label_and_description():
    items = {"Q1": item("Heimatmuseum"), "Q2": item("Heimatmuseum")}
    ps = description_proposals(items, PLACES, CLASSES)
    assert [p.status for p in ps] == ["pruefen", "pruefen"]
    lines = description_commands(ps, "pruefen")[0]
    assert lines[0].startswith("## ") and lines[1].startswith("#Q1\tDde\t")
    # auch gegen eine vorhandene Beschreibung
    items = {"Q1": item("Heimatmuseum"), "Q2": item("Heimatmuseum", desc="Museum in Bamberg, Deutschland")}
    assert description_proposals(items, PLACES, CLASSES)[0].status == "pruefen"


def test_dissolved_only_since_1900():
    old = place("Waldburg", ags=True)
    old["claims"]["P576"] = ["+1424-01-01T00:00:00Z"]
    assert municipalities("Q1", {"Q1": old}) == {"Q1"}


def test_name_mentions_other_place():
    assert other_place("Marktbücherei Tittling", "Witzmannsberg", set()) == "Tittling"
    assert other_place("Hochschule Harz, Bibliothek, Standort Wernigerode", "Nordharz", set()) == "Wernigerode"
    for label, ort, chain in (("Stadtarchiv Endingen", "Endingen am Kaiserstuhl", set()),
                              ("Stadtbibliothek Berlin-Mitte", "Berlin", set()),
                              ("Gemeindearchiv Berne", "Hamburg", {"Berne"}),
                              ("Stadtmuseum Fembohaus", "Nürnberg", set()),
                              ("Stadtarchiv St. Ingbert", "St. Ingbert", set())):
        assert other_place(label, ort, chain) == "", label
    p = one(item("Stadtarchiv Worms", ("Q604177",)))
    assert p.status == "pruefen" and p.notes[0].startswith("Name nennt anderen Ort: Worms")


def test_state_description():
    assert state_type("Archiv in Bayern") == ("Archiv", "Bayern")
    assert state_type("Bibliothek im Saarland") == ("Bibliothek", "Saarland")
    assert state_type("Museum in Sachsen-Anhalt, Deutschland") == ("Museum", "Sachsen-Anhalt")
    for kept in ("Bibliothek in Hamburg", "Archiv in Bamberg, Bayern", "Gebäude in Bayern", "Archiv der Stadt in Bayern"):
        assert state_type(kept) == ("", ""), kept
    p = one(item(desc="Archiv in Bayern"))  # PLACES: Gemeindeschlüssel 01… = Schleswig-Holstein
    assert p.status == "pruefen" and p.notes[0].startswith("Bundesland passt nicht")
    p = one(item(desc="Archiv in Schleswig-Holstein"))
    assert (p.status, p.new) == ("bundesland", "Archiv in Bamberg, Deutschland")
    assert description_commands([p], "bundesland") == [['Q1\tDde\t"Archiv in Bamberg, Deutschland"']]


def test_isil_places():
    sites = {"DE-1": Site("DE-1", "a", ags="01000001"), "DE-2": Site("DE-2", "b", ags="01000002"),
             "DE-3": Site("DE-3", "c", city="Neudorf", state="Schleswig-Holstein")}
    ags = {"01000001": [("Q100", False)], "01000002": [("Q104", True)]}
    index = {("01", "neudorf"): {"Q105"}}
    holders = {"DE-1": {"Q1"}, "DE-2": {"Q2"}, "DE-3": {"Q3", "Q4"}, "DE-9": {"Q5"}}
    got = isil_places({"Q1": ["DE-1"], "Q2": ["DE-2"], "Q3": ["DE-3"], "Q5": ["DE-9"]}, holders, sites, ags,
                      index, {"Q100": "Bamberg"})
    # aufgelöste Gemeinde, geteilte ISIL und ISIL ohne Registersatz liefern nichts
    assert got == {"Q1": {"Q100": ("Bamberg", "DE-1", False)}}
    holders["DE-3"] = {"Q3"}
    assert isil_places({"Q3": ["DE-3"]}, holders, sites, ags, index, {}) == {"Q3": {"Q105": ("Q105", "DE-3", True)}}


def test_isil_register_disagrees():
    items = {"Q1": item("Haus X", desc="Museum")}
    p = description_proposals(items, PLACES, CLASSES, register={"Q1": {"Q100": ("Bamberg", "DE-1", False)}})[0]
    assert (p.status, p.register_check) == ("schaerfen", "passt")
    p = description_proposals(items, PLACES, CLASSES, register={"Q1": {"Q105": ("Neudorf", "DE-2", False)}})[0]
    assert (p.status, p.register_check) == ("pruefen", "abweichend")
    assert p.notes == ["ISIL-Verzeichnis nennt anderen Ort: Neudorf (DE-2), laut Wikidata Bamberg"]
    # eine passende unter mehreren ISIL genügt
    both = {"Q1": {"Q105": ("Neudorf", "DE-2", False), "Q100": ("Bamberg", "DE-1", False)}}
    assert description_proposals(items, PLACES, CLASSES, register=both)[0].register_check == "passt"
    assert one(items["Q1"]).register_check == ""


    # eingemeindet (Q106 liegt in Q100) oder – nur beim Weg über den Namen – gleichnamig
    for seats in ({"Q106": ("Rathaus", "DE-3", False)}, {"Q777": ("Bamberg", "DE-4", True)}):
        assert description_proposals(items, PLACES, CLASSES, register={"Q1": seats})[0].register_check == "passt"
    other = {"Q1": {"Q777": ("Bamberg", "DE-4", False)}}
    assert description_proposals(items, PLACES, CLASSES, register=other)[0].register_check == "abweichend"
    assert missing_places({}, PLACES, {"Q777"}) >= {"Q777"}


def test_austria():
    assert generic_type("Öffentliche Bibliothek in Österreich", "Q40") == "öffentliche Bibliothek"
    assert generic_type("österreichisches Museum", "Q40") == "Museum"
    assert generic_type("Museum in Deutschland", "Q40") == ""
    assert generic_type("Museum in der Schweiz", "Q39") == "Museum"
    assert generic_type("Schweizer Museum", "Q39") == "Museum"
    assert state_type("Öffentliche Bibliothek in der Steiermark (Österreich)", "Q40") == ("öffentliche Bibliothek", "Steiermark")
    assert state_type("Museum im Burgenland", "Q40") == ("Museum", "Burgenland")
    for kept in ("Museum in Wien", "Museum in Salzburg"):
        assert state_type(kept, "Q40") == ("", ""), kept
    assert state_type("Museum in Zürich (Schweiz)", "Q39") == ("", "")
    places = {"Q100": {"labels": {"de": "Kalwang"}, "descriptions": {}, "claims": {"P964": ["61110"], "P31": ["Q667509"]}},
              # Wiener Bezirk mit P964: keine Gemeinde, führt zur Stadt
              "Q101": {"labels": {"de": "Währing"}, "descriptions": {}, "claims": {"P964": ["91801"], "P31": ["Q261023"], "P131": ["Q102"]}},
              "Q102": {"labels": {"de": "Wien"}, "descriptions": {}, "claims": {"P964": ["90001"], "P31": ["Q667509"]}}}
    assert municipalities("Q101", places) == {"Q102"}
    p = description_proposals({"Q1": item(desc="Öffentliche Bibliothek in der Steiermark (Österreich)")}, places, CLASSES, "Q40")[0]
    assert (p.status, p.new) == ("bundesland", "öffentliche Bibliothek in Kalwang, Österreich")
    p = description_proposals({"Q1": item(p131=["Q101"], desc="Museum in Tirol")}, places, CLASSES, "Q40")[0]
    assert p.status == "pruefen" and p.notes[0].startswith("Bundesland passt nicht")


def test_isil_city_index():
    sites = {"CH-1": Site("CH-1", "a", city="Aarau"), "CH-2": Site("CH-2", "b", city="Weiler")}
    got = isil_places({"Q1": ["CH-1", "CH-2"]}, {"CH-1": {"Q1"}, "CH-2": {"Q1"}}, sites, {}, {}, {"Q14274": "Aarau"},
                      {"aarau": {"Q14274"}})
    assert got == {"Q1": {"Q14274": ("Aarau", "CH-1", True)}}


def test_switzerland():
    places = {"Q100": {"labels": {"de": "Koblenz AG"}, "descriptions": {}, "claims": {"P771": ["4313"], "P31": ["Q70208"]}},
              "Q101": {"labels": {"de": "Altdorf"}, "descriptions": {}, "claims": {"P771": ["9999"], "P31": ["Q685309"], "P131": ["Q100"]}}}
    assert municipalities("Q101", places) == {"Q100"}  # aufgehobene Gemeinde
    t = {"labels": {"fr": "Musée X"}, "descriptions": {"de": "Museum in der Schweiz"}, "claims": {"P31": ["Q33506"], "P131": ["Q100"]}}
    p = description_proposals({"Q1": t}, places, CLASSES, "Q39")[0]
    assert (p.label, p.new) == ("Musée X", "Museum in Koblenz, Schweiz")


def test_france():
    def commune(name, cls, key="", lang="de", p131=()):
        return {"labels": {lang: name}, "descriptions": {},
                "claims": {"P374": [key], "P31": [cls], "P131": list(p131)}}

    places = {"Q1": commune("Saint-Étienne", "Q484170", "42218"),
              "Q2": commune("Pessac", "Q484170", "33318", lang="fr"),
              "Q3": commune("1. Arrondissement", "Q702842", "75101", p131=["Q90"]),
              "Q90": commune("Paris", "Q22923920", "75056")}
    items = {"Q10": {"labels": {"fr": "Musée d'Art"}, "descriptions": {"de": "französisches Museum"},
                     "claims": {"P31": ["Q33506"], "P131": ["Q2"]}},
             "Q11": item("Musée Carnavalet", p131=("Q3",), desc="Museum in Frankreich"),
             "Q12": {"labels": {"fr": "Archives municipales de Lyon"}, "descriptions": {},
                     "claims": {"P31": ["Q166118"], "P131": ["Q1"]}}}
    got = {p.qid: p for p in description_proposals(items, places, CLASSES, "Q142")}
    assert (got["Q10"].status, got["Q10"].new) == ("schaerfen", "Kunstmuseum in Pessac, Frankreich")
    assert got["Q11"].new == "Museum in Paris, Frankreich"
    assert got["Q12"].status == "pruefen" and "Name nennt anderen Ort: Lyon" in got["Q12"].notes[0]
    assert other_place("bibliothèque municipale d'Arras", "Auxerre", set()) == "Arras"
    assert other_place("archives municipales d'Epernay", "Épernay", set()) == ""
    places["Q2"]["labels"] = {"de": "Bouxwiller (Bas-Rhin)", "fr": "Bouxwiller"}
    places["Q1"]["labels"] = {"de": "Straßburg", "fr": "Strasbourg"}
    assert (place_name("Q2", places), place_name("Q1", places)) == ("Bouxwiller", "Straßburg")
    assert other_place("Archives municipales de Saint-Étienne", "Saint-Étienne", set()) == ""
    assert other_place("Bibliothèque municipale de la Part-Dieu", "Lyon", set()) == ""


def test_museofile_places():
    text = ("Identifiant|Nom_officiel|Ville|Code_postal\n"
            "M0001|musée A|Saint-Denis|97400\n"
            "M0002|musée B|Fourmies / Trélon|59610\n"
            "M0003|musée C|Bastia Cedex|20200\n"
            "M0004|musée D|Lyon|69001\n")
    records = {r.value: r for r in parse_museofile(text)}
    communes = {"saint denis": {("Q1", "93066"), ("Q2", "97411")}, "fourmies": {("Q3", "59249")},
                "trelon": {("Q4", "59601")}, "bastia": {("Q5", "2B033")}, "lyon": {("Q6", "69123")}}
    ids = {"Q10": ["M0001"], "Q11": ["M0002"], "Q12": ["M0003"], "Q13": ["M0004"], "Q14": ["M9999"]}
    got = museofile_places(ids, {"M0004": {"Q13", "Q99"}}, records, communes)
    assert got["Q10"] == {"Q2": ("Saint-Denis", "M0001", True)}  # Département aus der PLZ
    assert set(got["Q11"]) == {"Q3", "Q4"} and set(got["Q12"]) == {"Q5"}
    assert set(got) == {"Q10", "Q11", "Q12"}  # Nummer an zwei Items bzw. unbekannt


def test_italy_belgium_netherlands():
    def commune(cls, key, **labels):
        return {"labels": labels, "descriptions": {}, "claims": {key: ["1"], "P31": [cls]}}

    places = {"Q1": commune("Q747074", "P635", de="L’Aquila", it="L'Aquila"),
              "Q2": commune("Q747074", "P635", de="Mailand", it="Milano"),
              "Q3": commune("Q493522", "P1567", de="Löwen", nl="Leuven", fr="Louvain"),
              "Q4": commune("Q2039348", "P382", de="Beverw\u0133k", nl="Beverwijk"),
              "Q5": {"labels": {"nl": "Lunteren"}, "descriptions": {}, "claims": {"P131": ["Q4"]}}}
    assert [place_name(q, places) for q in ("Q1", "Q2", "Q3", "Q4")] == ["L'Aquila", "Mailand", "Löwen", "Beverwijk"]
    assert municipalities("Q5", places) == {"Q4"}
    it = {"Q10": {"labels": {"it": "Biblioteca comunale di Monza"}, "descriptions": {"de": "italienische Bibliothek"},
                  "claims": {"P31": ["Q7075"], "P131": ["Q2"]}}}
    p = description_proposals(it, places, CLASSES, "Q38")[0]
    assert (p.status, p.new) == ("pruefen", "öffentliche Bibliothek in Mailand, Italien")
    assert "Name nennt anderen Ort: Monza" in p.notes[0]
    nl = {"Q11": {"labels": {"nl": "Museum X"}, "descriptions": {"de": "Museum in den Niederlanden"},
                  "claims": {"P31": ["Q33506"], "P131": ["Q5"]}}}
    assert description_proposals(nl, places, CLASSES, "Q55")[0].new == "Museum in Beverwijk, Niederlande"
    assert other_place("Biblioteca civica d'Alba", "Alba", set()) == ""
    assert other_place("Stadsarchief Gent", "Löwen", set()) == "Gent"


def test_place_name_keeps_german_umlaut():
    places = {"Q1": {"labels": {"de": "Brüssel", "nl": "Brussel", "fr": "Bruxelles"}},
              "Q2": {"labels": {"de": "Orleans", "fr": "Orléans"}}}
    assert place_name("Q1", places) == "Brüssel"
    assert place_name("Q2", places) == "Orléans"


def test_vague_register_classes_yield_to_specific_ones():
    classes = {q: ClassInfo(roots={"archive"}) for q in ("Q244904", "Q3621673", "Q11906839")}
    classes |= {q: ClassInfo(roots={"museum"}) for q in ("Q124830213", "Q1970365", "Q3329412", "Q207694")}
    assert type_word(["Q244904", "Q3621673"], classes, "Archivio parrocchiale")[0] == "Archiv"
    assert type_word(["Q244904", "Q11906839"], classes, "Archivio diocesano")[0] == "Diözesanarchiv"
    assert type_word(["Q124830213", "Q207694"], classes, "Kunstmuseum X")[0] == "Kunstmuseum"
    assert type_word(["Q1970365", "Q3329412"], classes, "Civico museo archeologico")[0] == "archäologisches Museum"
    assert type_word(["Q1970365", "Q3329412"], classes, "Museo civico")[0] == "Naturkundemuseum"


def test_italian_frazione_in_name():
    assert other_place("Biblioteca Civica di San Salvatore", "Cogorno", {"Cogorno"}) == "San Salvatore"
    assert other_place("Biblioteca Civica di Località Gabutti", "Camerana", {"Camerana"}) == "Gabutti"


def test_special_type_from_name():
    assert one(item("Landesarchiv Beispiel", ("Q166118",))).new == "Landesarchiv in Bamberg, Deutschland"
    assert refine("Staatsarchiv", ["Hauptstaatsarchiv X"]) == "Hauptstaatsarchiv"
    assert refine("Bibliothek", ["Universitäts- und Landesbibliothek Bonn"]) == "Universitäts- und Landesbibliothek"
    assert refine("öffentliche Bibliothek", ["Gemeindebücherei X"]) == "Gemeindebücherei"
    assert refine("Archiv", ["Parrocchia di S. Michele"]) == "Pfarrarchiv"
    assert refine("Archiv", ["Comune di Lago, Lago (CS)"]) == "Kommunalarchiv"
    assert refine("Kommunalarchiv", ["Stadsarchief Gent"]) == "Stadtarchiv"
    # anderes Wort, andere Gattung, Eigenname oder zwei Museumsarten: bleibt
    assert refine("Archiv", ["Bibliothek im Stadtmuseum"]) == "Archiv"
    assert refine("Museum", ["Goethemuseum"]) == "Museum"
    assert refine("Museum", ["Förderverein des Stadtarchivs"]) == "Museum"
    assert refine("Museum", ["musée des beaux-arts et d'archéologie"]) == "Museum"
    assert refine("Museum", ["musée d'art et d'histoire"]) == "Museum"
    assert refine("Fachbibliothek", ["Stadtbibliothek"]) == "Fachbibliothek"


def test_narrow_existing_description():
    assert narrowable("Museum in Graz, Österreich", "Q40") == ("Museum", " in Graz, Österreich")
    assert narrowable("Öffentliche Bibliothek in Hamburg") == ("öffentliche Bibliothek", " in Hamburg")
    assert narrowable("Museum in einem Schloss") == ("", "")
    assert narrowable("Museum für Kunst in Bonn") == ("", "")
    p = one(item("Heimatmuseum X", desc="Museum in Friedensau"))
    assert (p.kind, p.status, p.new) == ("genauer", "genauer", "Heimatmuseum in Friedensau")
    p = one(item("Haus X", ("Q1595639",), desc="ehemaliges Museum in Bamberg, Deutschland"))
    assert p.new == "ehemaliges Heimatmuseum in Bamberg, Deutschland"
    assert one(item("Haus X", desc="Museum in Bamberg")) is None
    lines = description_commands([one(item("Heimatmuseum X", desc="Museum in Friedensau"))], "genauer")
    assert lines == [['Q1\tDde\t"Heimatmuseum in Friedensau"']]
    assert narrowable("Museum in Belgien", "Q55") == ("", "")
    assert other_place("Stadsarchief Delft", "Midden-Delfland", {"Midden-Delfland"}) == "Delft"


def test_special_type_from_holder():
    assert refine("Archiv", ["Istituto comprensivo Mariti, Pisa (PI)"]) == "Schularchiv"
    assert refine("Archiv", ["Artigianelli spa (numero REA 1585 Bs), Brescia (BS)"]) == "Unternehmensarchiv"
    assert refine("Archiv", ["Club alpino italiano, sezione di Como"]) == "Vereinsarchiv"
    assert refine("Bibliothek", ["Biblioteca del Tribunale di Bari"]) == "Gerichtsbibliothek"
    assert refine("Museum", ["Natuurhistorisch Museum"]) == "Naturkundemuseum"
    assert refine("Museum", ["Museo di arte contemporanea"]) == "Kunstmuseum"
    assert refine("Archiv", ["Scuola Grande di San Rocco"]) == "Archiv"
    assert refine("Bibliothek", ["Biblioteca dell'Istituto superiore di sanità"]) == "Bibliothek"


def test_official_rank_and_holder_in_name():
    classes = {"Q166118": ClassInfo("Archiv", {"archive"}), "Q7075": ClassInfo("Bibliothek", {"library"})}
    assert specialize("Regionalbibliothek", [], classes, ["Saarländische Universitäts- und Landesbibliothek"])[0] \
        == "Universitäts- und Landesbibliothek"
    assert specialize("ehemaliges Staatsarchiv", [], classes, ["Landesarchiv NRW"])[0] == "ehemaliges Landesarchiv"
    assert specialize("Archiv", [], classes, ["Im Landesarchiv Hessen - Familienarchiv"])[0] == "Familienarchiv"
    assert refine("Bibliothek", ["Katholische Öffentliche Bücherei St. Michael"]) == "katholische öffentliche Bücherei"
    assert refine("Bibliothek", ["Öffentliche Bücherei Marsberg"]) == "öffentliche Bibliothek"


def test_spain_poland_denmark():
    from glamsync.descriptions import COUNTRIES
    assert {"Q29", "Q36", "Q35"} <= set(COUNTRIES)
    places = {"Q1": {"labels": {"de": "Aarhus Kommune"}, "claims": {"P1168": ["751"], "P31": ["Q2177636"]}},
              "Q2": {"labels": {"de": "Lolland Kommune"}, "claims": {"P1168": ["360"], "P31": ["Q2177636"]}},
              "Q3": {"labels": {"de": "Śródmieście"}, "claims": {"P131": ["Q4"], "P4046": ["1"], "P31": ["Q123705"]}},
              "Q4": {"labels": {"de": "Warschau", "pl": "Warszawa"}, "claims": {"P4046": ["2"], "P31": ["Q515"]}}}
    for place, country, new in (("Q1", "Q35", "Museum in Aarhus, Dänemark"),
                                ("Q2", "Q35", "Museum in der Kommune Lolland, Dänemark"),
                                ("Q3", "Q36", "Museum in Warschau, Polen")):
        items = {"Q10": {"labels": {"de": "Haus X"}, "descriptions": {}, "claims": {"P31": ["Q33506"], "P131": [place]}}}
        assert description_proposals(items, places, CLASSES, country)[0].new == new
    assert refine("Bibliothek", ["Miejska Biblioteka Publiczna w Kole"]) == "Stadtbibliothek"
    assert refine("Archiv", ["Archivo Histórico Provincial de Soria"]) == "Provinzarchiv"
    assert refine("Museum", ["Museu Arqueològic de Banyoles"]) == "archäologisches Museum"
    assert refine("Museum", ["Museo de Historia Natural"]) == "Naturkundemuseum"
    assert refine("Archiv", ["Lokalarkivet i Them"]) == "Lokalarchiv"
    assert other_place("Archivo Municipal de Lorca", "Murcia", {"Murcia"}) == "Lorca"
    assert other_place("Biblioteca Pública Municipal de Los Cristianos", "Arona", {"Arona"}) == "Los Cristianos"
    assert type_word(["Q1549731"], CLASSES, "Centro X")[0] == "Besucherzentrum"
    assert former_form("Kinemathek") == "ehemalige Kinemathek"
    assert specialize("Museum", ["Q33506"], CLASSES, ["Nationalmuseum in Krakau"])[0] == "Nationalmuseum"
    assert narrowable("Museum in der Ukraine", "Q36") == ("", "")


def test_place_abroad_and_lowercase_article():
    places = {"Q1": {"labels": {"de": "Rom"}, "claims": {"P635": ["058091"], "P17": ["Q38"]}},
              "Q2": {"labels": {"ca": "la Seu d'Urgell"}, "claims": {"P772": ["25203"], "P31": ["Q33146843"], "P17": ["Q29"]}}}
    for place, country, status, new in (("Q1", "Q36", "kein_ort", ""),
                                        ("Q2", "Q29", "neu", "Museum in La Seu d'Urgell, Spanien")):
        items = {"Q10": {"labels": {"de": "Haus X"}, "descriptions": {}, "claims": {"P31": ["Q33506"], "P131": [place]}}}
        p = description_proposals(items, places, CLASSES, country)[0]
        assert (p.status, p.new) == (status, new)


def test_place_by_class_and_locative():
    places = {"Q1": {"labels": {"de": "Gemeinde Stockholm"}, "claims": {"P31": ["Q127448"], "P17": ["Q34"]}},
              "Q2": {"labels": {"de": "Gemeinde Botkyrka"}, "claims": {"P31": ["Q127448"], "P17": ["Q34"]}},
              "Q3": {"labels": {"de": "Viljandi vald"}, "claims": {"P31": ["Q28122896"], "P17": ["Q191"]}},
              "Q4": {"labels": {"de": "Rajongemeinde Kelmė"}, "claims": {"P31": ["Q17301072"], "P17": ["Q37"]}},
              "Q5": {"labels": {"en": "Kalush"}, "claims": {"P31": ["Q12131624"], "P17": ["Q212"]}}}
    for place, country, status, new in (
            ("Q1", "Q34", "neu", "Museum in Stockholm, Schweden"),
            ("Q2", "Q34", "neu", "Museum in der Gemeinde Botkyrka, Schweden"),
            ("Q3", "Q191", "neu", "Museum in der Gemeinde Viljandi, Estland"),
            ("Q4", "Q37", "neu", "Museum in der Rajongemeinde Kelmė, Litauen"),
            ("Q5", "Q212", "pruefen", "Museum in Kalush, Ukraine")):
        items = {"Q10": {"labels": {"de": "Haus X"}, "descriptions": {}, "claims": {"P31": ["Q33506"], "P131": [place]}}}
        p = description_proposals(items, places, CLASSES, country)[0]
        assert (p.status, p.new) == (status, new)


def test_bulgarian_and_czech_classes():
    classes = {"Q1638962": ClassInfo("Tschitalischte", {"library"}), "Q7075": ClassInfo("Bibliothek", {"library"}),
               "Q53131316": ClassInfo("Bezirksarchiv (Tschechien)", {"archive"})}
    assert type_word(["Q7075", "Q1638962"], classes, "Читалище")[0] == "Tschitalischte"
    assert type_word(["Q53131316"], classes, "SOkA Kolín")[0] == "Bezirksarchiv"
    assert former_form("Tschitalischte") == "ehemaliges Tschitalischte"


def test_narrowable_keeps_state_in_tail():
    from glamsync.descriptions import narrowable
    assert narrowable("Bibliothek in Tauberbischofsheim, Baden-Württemberg, Deutschland") == \
        ("Bibliothek", " in Tauberbischofsheim, Baden-Württemberg, Deutschland")
    assert narrowable("Bibliothek in Dresden (Sachsen)") == ("Bibliothek", " in Dresden (Sachsen)")
    assert narrowable("Öffentliche Bibliothek in Graz, Österreich", "Q40") == \
        ("öffentliche Bibliothek", " in Graz, Österreich")
