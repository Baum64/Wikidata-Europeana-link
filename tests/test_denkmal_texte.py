"""Denkmale: deutsche Beschreibungen und mul-Labels, ohne Netz."""

from glamsync.denkmal_texte import (
    MClass,
    build_classes,
    class_word,
    description_proposals,
    label_proposals,
    name_status,
    narrower,
    word_index,
)


def place(name, p131=(), gkz=""):
    claims = {"P131": list(p131), "P17": ["Q40"]}
    if gkz:
        claims["P964"] = [gkz]
        claims["P31"] = ["Q667509"]
    return {"labels": {"de": name}, "descriptions": {}, "claims": claims}


PLACES = {
    "Q500": place("Baden", gkz="30604"),
    "Q501": place("Friesach", gkz="20503"),
    "Q502": place("Grafenschlag", ["Q501"]),  # Ortschaft
}

LABELS = {"Q16970": "Kirchengebäude", "Q317557": "Pfarrkirche", "Q108325": "Kapelle", "Q41176": "Gebäude",
          "Q1021106": "Bürgerhaus", "Q3947": "Haus", "Q751876": "Schloss", "Q2065736": "Kulturdenkmal",
          "Q839954": "Archäologische Stätte", "Q14912864": "Naturdenkmal in Oberösterreich", "Q33506": "Museum"}
SUPS = {"Q16970": {"Q41176"}, "Q317557": {"Q16970", "Q41176"}, "Q108325": {"Q16970", "Q41176"},
        "Q41176": set(), "Q1021106": {"Q3947", "Q41176"}, "Q3947": {"Q41176"}, "Q751876": {"Q41176"},
        "Q2065736": set(), "Q839954": set(), "Q14912864": set(), "Q33506": set()}
CLASSES = build_classes(LABELS, SUPS)


def item(desc="", p31=(), p131=("Q500",), label="Hauptplatz", nr="", **labels):
    claims = {"P31": list(p31), "P131": list(p131)}
    if nr:
        claims["P2951"] = [nr]
    return {"labels": {"de": label, **labels}, "descriptions": {"de": desc} if desc else {}, "claims": claims}


def by_qid(items):
    return {p.qid: p for p in description_proposals(items, PLACES, CLASSES, "Q40")}


def test_class_word():
    assert class_word("Archäologische Stätte") == "archäologische Stätte"
    assert class_word("Kommunaler Wohnbau") == "kommunaler Wohnbau"
    assert class_word("Wiener Gemeindebau") == "Wiener Gemeindebau"
    assert class_word("Naturdenkmal in Oberösterreich") == ""
    assert class_word("dauerhaftes Wikimedia-Seitenduplikat") == ""
    assert class_word("Park- oder Gartenanlage gemäß § 1 Abs. 12 DMSG") == ""
    assert CLASSES["Q2065736"].word == ""  # Status, keine Art
    assert CLASSES["Q33506"].glam is False and build_classes({"Q1": "Heimatmuseum"}, {"Q1": {"Q33506"}})["Q1"].glam


def test_narrower():
    idx = word_index(CLASSES)
    assert narrower("Denkmalgeschütztes Objekt", ["Q108325"], CLASSES, idx, "")[0] == "Kapelle"
    assert narrower("Kirche", ["Q317557"], CLASSES, idx, "")[0] == "Pfarrkirche"
    assert narrower("Haus", ["Q1021106"], CLASSES, idx, "")[0] == "Bürgerhaus"
    # keine Unterklasse: kein Tausch
    assert narrower("Kapelle", ["Q751876"], CLASSES, idx, "")[0] == ""
    # Gebäude nur zur Not, nie als Verengung einer Art
    assert narrower("Haus", ["Q41176"], CLASSES, idx, "")[0] == ""
    assert narrower("Baudenkmal", ["Q41176", "Q2065736"], CLASSES, idx, "")[0] == "Gebäude"
    # Oberklasse fällt weg, wenn die Unterklasse auch dasteht
    assert narrower("Objekt", ["Q16970", "Q317557"], CLASSES, idx, "")[0] == "Pfarrkirche"


def test_descriptions():
    items = {
        "Q1": item("Denkmalgeschütztes Objekt in Baden (53258)", ["Q108325"]),
        "Q2": item("Schloss in Österreich", ["Q751876"], label="Schloss Weikersdorf"),
        "Q3": item("", ["Q317557"], label="Pfarrkirche hl. Stephan"),
        "Q4": item("Bürgerhaus in Baden (31358)", ["Q1021106"]),  # schon genau
        "Q5": item("", ["Q2065736"]),  # nur Status
        "Q6": item("Kirche in Baden", ["Q317557", "Q33506"]),  # zugleich Museum
        "Q7": item("Burg in Kärnten", ["Q751876"], p131=["Q500"], label="Burg X"),
        "Q8": item("Baudenkmal", ["Q108325"], p131=["Q502"], label="Ortskapelle Grafenschlag"),
    }
    items["Q6"]["claims"]["P31"] = ["Q317557", "M"]
    classes = dict(CLASSES, M=MClass("Heimatmuseum", {"M", "Q33506"}, True))
    p = {x.qid: x for x in description_proposals(items, PLACES, classes, "Q40")}
    assert p["Q1"].status == "genauer" and p["Q1"].new == "Kapelle in Baden (53258)"
    assert p["Q2"].status == "schaerfen" and p["Q2"].new == "Schloss in Baden, Österreich"
    assert p["Q3"].status == "neu" and p["Q3"].new == "Pfarrkirche in Baden, Österreich"
    assert "Q4" not in p and "Q6" not in p
    assert p["Q5"].status == "kein_typ"
    assert p["Q7"].status == "pruefen" and any("Bundesland passt nicht" in n for n in p["Q7"].notes)
    assert p["Q8"].status == "schaerfen" and p["Q8"].new == "Kapelle in Friesach, Österreich"


def test_collision_gets_number():
    items = {"Q1": item("", ["Q1021106"], label="Bürgerhaus", nr="111"),
             "Q2": item("", ["Q1021106"], label="Bürgerhaus", nr="222"),
             "Q3": item("", ["Q1021106"], label="Bürgerhaus"),
             "Q4": item("", ["Q1021106"], label="Bürgerhaus")}
    p = by_qid(items)
    assert p["Q1"].new == "Bürgerhaus in Baden, Österreich (111)" and p["Q1"].status == "neu"
    assert p["Q3"].status == p["Q4"].status == "pruefen"  # ohne Nummer nicht eindeutig


def test_name_status():
    assert name_status("Schloss Schönbrunn", "Schloss Schönbrunn", set())[0] == "frei"
    assert name_status("Burg Hardegg", "Burg Hardegg (Niederösterreich)", set(), "de")[0] == "frei"
    assert name_status("Stephansdom", "Stephansdom", set())[0] == "frei"
    assert name_status("Ortskapelle Grafenschlag", "", {"Grafenschlag"})[0] == "frei"
    assert name_status("Wohnhaus, ehem. Pfarrhof", "", set())[0] == "beschreibend"
    assert name_status("Kath. Filialkirche hl. Anna", "", set())[0] == "beschreibend"
    assert name_status("Schloss Neudorf mit Marienkapelle", "", set())[0] == "beschreibend"
    assert name_status("Bürgerhaus", "", set())[0] == "einzelwort"
    assert name_status("Altes Rathaus", "", set())[0] == "beschreibend"
    assert name_status("Villa Kastner", "", set())[0] == "pruefen"
    assert name_status("Erlöserkirche", "Erlöserkirche (Wiener Neustadt)", set())[0] == "einzelwort"
    assert name_status("Essermühle im Dorfergraben", "", set())[0] == "beschreibend"
    assert name_status("Widum Kals am Großglockner", "", {"Kals am Großglockner"})[0] == "frei"


def test_label_proposals():
    items = {"Q1": item(label="Ortskapelle Grafenschlag", p131=["Q502"]),
             "Q2": item(label="Bürgerhaus"),
             "Q3": item(label="Pfarrkirche", en="Parish church"),
             "Q4": item(label="Schloss X", fr="Château X")}
    p = {x.qid: x for x in label_proposals(items, PLACES, {}, {"de"})}
    assert p["Q1"].status == "frei" and p["Q2"].status == "einzelwort"
    assert "Q3" not in p and "Q4" not in p  # schon en; de + fr


def test_former_use_goes_to_check():
    items = {"Q1": item("Wohnhaus in Baden (1)", ["Q1021106"], label="Wohnhaus, ehem. Bürgerhaus"),
             "Q2": item("Schloss in Österreich", ["Q751876"], label="Schloss, ehem. Burg")}
    items["Q1"]["descriptions"]["de"] = "Haus in Baden (1)"
    p = by_qid(items)
    assert p["Q1"].status == "pruefen" and "frühere Nutzung" in p["Q1"].notes[0]
    assert p["Q2"].status == "schaerfen"  # Art bleibt, nur der Ort kommt dazu


def test_italian_names():
    assert name_status("Castello di Fénis", "", {"Fénis"})[0] == "frei"
    assert name_status("Resti della villa romana", "", set())[0] == "beschreibend"
    assert name_status("Chiesa di San Pietro e Paolo", "", set())[0] == "beschreibend"
    assert name_status("Palazzo Vecchio", "Palazzo Vecchio", set())[0] == "frei"
    assert name_status("Torre civica", "", set())[0] == "pruefen"


def test_title_in_label_language():
    items = {"Q1": item(label="Ansitz Rottenbuch", p131=["Q500"]), "Q2": item(label="x")}
    items["Q2"]["labels"] = {"it": "Torre Civica Bassano"}
    titles = {"Q1": {"it": "Ansitz Rottenbuch"}, "Q2": {"it": "Torre Civica Bassano"}}
    p = {x.qid: x for x in label_proposals(items, PLACES, titles, {"de", "it"})}
    assert p["Q1"].status == "pruefen"  # Titel nur in der it-Wikipedia, Label deutsch
    assert p["Q2"].status == "frei"


def test_existing_type_contradicts_p31():
    items = {"Q1": item("Kapelle in Österreich", ["Q751876"], label="Schloss X"),
             "Q2": item("Gebäude in Österreich", ["Q751876"], label="Schloss Y")}
    p = by_qid(items)
    assert p["Q1"].status == "pruefen" and "passt nicht zu P31 (Schloss)" in p["Q1"].notes[0]
    assert p["Q2"].status == "schaerfen" and p["Q2"].new.startswith("Schloss in")


def test_pattern_groups():
    from glamsync.denkmal_texte import pattern_group as g
    assert g("chiesa di San Michele", "it") == "patrozinium"
    assert g("chiesa parrocchiale", "it") == "sakral"
    assert g("Villa Ghedini", "it") == "eigenname"
    assert g("villa Riva Berni", "it") == "eigenname"
    assert g("palazzo comunale", "it") == "ohne_eigenname"
    assert g("casa di Giuseppe Maggiolini", "it") == "sonstige"
    assert g("abitato romano Su Bruncu", "it") == "archaeologie"
    assert g("monumento ai caduti", "it") == "denkmal"
    assert g("Ortskapelle Zum Leidenden Heiland", "de") == "patrozinium"
    assert g("Ortskapelle Mannshalm", "de") == "sakral"
    assert g("Gasthof Lamm", "de") == "eigenname"
    assert g("Fundzone Mühlgstätte", "de") == "archaeologie"
    assert g("USFA Wohnhaussiedlung", "de") == "sonstige"
    assert g("Cascina Nuova", "it") == g("villa Comunale", "it") == "ohne_eigenname"
    assert g("Ortskapelle Verklärung Christi", "de") == "patrozinium"
    assert g("Casa Piazza Garibaldi", "it") == "sonstige"
    assert g("Palazzo Castello", "it") == "ohne_eigenname"
    assert g("torre Nord-Est", "it") == g("torre Sud", "it") == "ohne_eigenname"
    assert g("Palazzo San Giorgio", "it") == "eigenname"
    assert g("chiesa di Sant Apollinare", "it") == "patrozinium"


def test_free_group_uncommented():
    from glamsync.denkmal_texte import MonumentLabel, label_commands
    ps = [MonumentLabel("Q1", "Villa Suchy", "pruefen", "x", "eigenname"),
          MonumentLabel("Q2", "Torre civica", "pruefen", "x", "ohne_eigenname")]
    assert label_commands(ps, "pruefen", "eigenname") == [['Q1\tLmul\t"Villa Suchy"']]
    assert label_commands(ps, "pruefen", "ohne_eigenname")[0][1].startswith("#Q2")


def test_polish_names():
    from glamsync.denkmal_texte import pattern_group as g
    assert name_status("kościół pw. św. Anny", "", set())[0] == "pruefen"
    assert g("kościół pw. św. Anny", "pl") == "patrozinium"
    assert name_status("dawny zbór ewangelicki", "", set())[0] == "beschreibend"
    assert name_status("kamienica przy ul. Długiej 5", "", set())[0] == "beschreibend"
    assert name_status("dwór w Kórniku", "", set())[0] == "beschreibend"
    assert g("Pałac Branickich", "pl") == "eigenname"
    assert g("pałac myśliwski", "pl") == "ohne_eigenname"
    assert g("grodzisko Żmigród", "pl") == "archaeologie"
    assert g("Dom II", "pl") == "sonstige"
    assert name_status("Pałac w Oleśnicy", "Pałac w Oleśnicy", set()) == ("pruefen", "Wikipedia-Titel mit Ortsangabe (w/we …)")
    assert g("Pałac w Oleśnicy", "pl") == "titel_mit_ort"
    assert name_status("Ensembles", "Liste der geschützten Ensembles in Terlan", set())[0] != "frei"


def test_czech_names():
    from glamsync.denkmal_texte import pattern_group as g
    assert g("Kostel sv. Václava", "cs") == "patrozinium"
    assert g("Zámek Lednice", "cs") == "eigenname"
    assert g("Kostel svatého Jakuba v Kutné Hoře", "cs") == "titel_mit_ort"
    assert name_status("Kostel svatého Jakuba v Kutné Hoře", "Kostel svatého Jakuba v Kutné Hoře", set())[0] == "pruefen"
    assert name_status("bývalá synagoga", "", set())[0] == "beschreibend"
    assert name_status("Dům čp. 12", "", set())[0] == "beschreibend"
    assert g("Měšťanský dům", "cs") == "ohne_eigenname"
    assert name_status("Pfarrkirche St. Gertraud im Lavanttal", "Pfarrkirche St. Gertraud im Lavanttal", set())[0] == "frei"


def test_title_needs_name():
    assert name_status("Dům čp. 291", "Dům čp. 291 (Kutná Hora)", set(), "cs")[0] == "beschreibend"
    assert name_status("Boží muka", "Boží muka (Litomyšl)", set(), "cs")[0] != "frei"
    assert name_status("Burg Hardegg", "Burg Hardegg (Niederösterreich)", set(), "de")[0] == "frei"
    assert name_status("Pfarrkirche St. Gertraud", "Pfarrkirche St. Gertraud", set(), "de")[0] == "frei"


def test_dutch_names():
    from glamsync.denkmal_texte import pattern_group
    assert pattern_group("Molen De Hoop", "nl") == "eigenname"
    assert pattern_group("Huis ten Bosch", "nl") == "eigenname"
    assert pattern_group("Hervormde kerk", "nl") == "ohne_eigenname"
    assert pattern_group("Standbeeld van Erasmus", "nl") == "denkmal"
    assert name_status("Woonhuis aan de Markt", "", set(), "nl")[0] == "beschreibend"
    assert name_status("Voormalige synagoge", "", set(), "nl")[0] == "beschreibend"
    assert name_status("Herengracht 502", "", set(), "nl")[0] == "beschreibend"
    assert name_status("Gemaal Haarlemmerweg", "Gemaal Haarlemmerweg", set(), "nl")[0] == "pruefen"
    assert name_status("Voorwerk aan de Asschatterkade", "Voorwerk aan de Asschatterkade", set(), "nl")[0] != "frei"
    assert name_status("Villa Flora", "Villa Flora", set(), "nl")[0] == "frei"
    assert pattern_group("watertoren Nijmegen", "nl") == "sonstige"


def test_french_names():
    from glamsync.denkmal_texte import pattern_group
    assert pattern_group("Château de Beloeil", "fr") == "eigenname"
    assert pattern_group("Maison d'Arenberg", "fr") == "eigenname"
    assert pattern_group("Maison de maître", "fr") == "ohne_eigenname"
    assert pattern_group("Église Saint-Martin", "fr") == "patrozinium"
    assert name_status("Ancienne abbaye", "", set(), "fr")[0] == "beschreibend"
    assert pattern_group("château de Lesve", "fr") == "sonstige"


def test_danish_field_names():
    from glamsync.denkmal_texte import pattern_group
    assert pattern_group("Mølle Mark", "da") == "flurname"
    assert pattern_group("Vallø Grd.", "da") == "flurname"
    assert pattern_group("Store Kløvenhøj", "da") != "flurname"


def test_spanish_names():
    from glamsync.denkmal_texte import pattern_group
    assert pattern_group("Castillo de Loarre", "es") == "eigenname"
    assert pattern_group("Can Batlló", "ca") == "eigenname"
    assert pattern_group("Torre Nueva", "es") == "ohne_eigenname"
    assert pattern_group("iglesia de San Pedro", "es") == "patrozinium"
    assert pattern_group("Villa romana de La Olmeda", "es") == "archaeologie"
    assert pattern_group("Villa Flora", "nl") == "eigenname"
