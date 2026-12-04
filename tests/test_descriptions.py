"""Deutsche Beschreibungen „<Art> in <Ort>, Deutschland“, ohne Netz."""

from glamsync.descriptions import (
    ClassInfo,
    chain_names,
    description_commands,
    description_proposals,
    former_form,
    generic_type,
    isil_places,
    missing_places,
    municipalities,
    other_place,
    state_type,
    type_word,
)
from glamsync.locations import Site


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


def test_sharpen_keeps_type():
    p = one(item("Haus X", ("Q1595639",), desc="Museum in Deutschland"))
    assert (p.status, p.new) == ("schaerfen", "Museum in Bamberg, Deutschland")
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
    assert (p.status, p.isil_check) == ("schaerfen", "passt")
    p = description_proposals(items, PLACES, CLASSES, register={"Q1": {"Q105": ("Neudorf", "DE-2", False)}})[0]
    assert (p.status, p.isil_check) == ("pruefen", "abweichend")
    assert p.notes == ["ISIL-Verzeichnis nennt anderen Ort: Neudorf (DE-2), laut Wikidata Bamberg"]
    # eine passende unter mehreren ISIL genügt
    both = {"Q1": {"Q105": ("Neudorf", "DE-2", False), "Q100": ("Bamberg", "DE-1", False)}}
    assert description_proposals(items, PLACES, CLASSES, register=both)[0].isil_check == "passt"
    assert one(items["Q1"]).isil_check == ""


    # eingemeindet (Q106 liegt in Q100) oder – nur beim Weg über den Namen – gleichnamig
    for seats in ({"Q106": ("Rathaus", "DE-3", False)}, {"Q777": ("Bamberg", "DE-4", True)}):
        assert description_proposals(items, PLACES, CLASSES, register={"Q1": seats})[0].isil_check == "passt"
    other = {"Q1": {"Q777": ("Bamberg", "DE-4", False)}}
    assert description_proposals(items, PLACES, CLASSES, register=other)[0].isil_check == "abweichend"
    assert missing_places({}, PLACES, {"Q777"}) >= {"Q777"}
