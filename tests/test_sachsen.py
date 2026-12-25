from glamsync import sachsen

TEXT = """{{Denkmalliste Sachsen Tabellenzeile
|ID             =09217030
|Name           =[[Brücke über den Gutebornbach]]
|Adresse        = (Moritzburg-Pillnitzer Weg Forstabteilung 74)
|NS             =51.0685817
|EW             =13.8036571
|Datierung      = 1876 (Brücke)
|Datierung-sort = 1876 - 1876
|Bild           = Bogenbrücke Gutebornbach Südseite.JPG
|Wikidata=Q49457706
}}
"""


def test_parse_rows():
    (r,) = sachsen.parse_rows(TEXT, "Liste der Kulturdenkmale in der Albertstadt")
    assert (r.id, r.name, r.wikidata, r.lat) == ("09217030", "Brücke über den Gutebornbach", "Q49457706", 51.0685817)
    assert not sachsen.address_ok(r.adresse)
    assert sachsen.address_ok("Hauptstraße 5")


def test_year_of():
    assert sachsen.year_of("1876 (Brücke)", "1876 - 1876") == ("1876", "frei")
    assert sachsen.year_of("bezeichnet 1876", "1876 - 1876") == ("1876", "pruefen")
    assert sachsen.year_of("1888–1890", "1888 - 1890") == ("1888", "pruefen")
    assert sachsen.year_of("um 1900", "") == ("1900", "pruefen")


def test_year_of_part_only():
    assert sachsen.year_of("1887 (ältere Gebäude)", "1887 - 1887") == ("1887", "pruefen")


def test_short_name():
    from glamsync.sachsen import short_name
    assert short_name("Burgker Rathaus (ehem.)") == "Burgker Rathaus"
    assert short_name("Kirche mit Kirchenausstattung, Leichenhaus") == "Kirche"
    assert short_name("Schloss und Schlosspark Pillnitz: Alte Schlosswache; Militärwache") == "Alte Schlosswache"
    assert short_name("Verwaltungsgebäude der Ortskrankenkasse in geschlossener Bebauung und in Ecklage") \
        == "Verwaltungsgebäude der Ortskrankenkasse"
    assert short_name("Plastik „Stehender mit Kind, Bronze“, 1960") == "Plastik „Stehender mit Kind, Bronze“"


def test_descriptive():
    from glamsync.sachsen import descriptive
    assert descriptive("Denkmal für die Gefallenen des Ersten Weltkrieges")
    assert descriptive("Zwei Seitengebäude und Pächterwohnhaus")
    assert descriptive("Vierseitige Hofanlage")
    assert not descriptive("Fliegerdenkmal Zeunitz")


def test_title_variants():
    from glamsync.sachsen import _title_variants
    assert _title_variants("Liste der Kulturdenkmale in der Altstadt (Meißen) (A–I)") == \
        ["Altstadt (Meißen) (A–I)", "Altstadt (Meißen)", "Altstadt"]
    assert _title_variants("Liste der Kulturdenkmale in Chemnitz-Zentrum, A–M") == ["Chemnitz-Zentrum", "Chemnitz-Zentrum (Gemeinde)"]


def test_parse_rows_article_and_group():
    from glamsync.sachsen import parse_rows
    text = """{{Denkmalliste Sachsen Tabellenzeile
|ID=09265173
|Name=[[Villa Wollner|Wollner-Villa]] (Einzeldenkmal der Sachgesamtheit 9300878)
|Commonscat=Villa Wollner
|ehemalig=
}}
{{Denkmalliste Sachsen Tabellenzeile
|ID=09265174
|Name=Brücke ([[Liste der Kulturdenkmale in Glauchau#09306181|09306181]])
|ehemalig=1
}}"""
    a, b = parse_rows(text, "Liste")
    assert (a.artikel, a.gruppe, a.commonscat, a.ehemalig) == ("Villa Wollner", "09300878", "Villa Wollner", False)
    assert (b.artikel, b.ehemalig) == ("", True)


def test_year_of_plain_sort():
    from glamsync.sachsen import year_of
    assert year_of("1960", "1960") == ("1960", "frei")
    assert year_of("1875", "1875 – 1875") == ("1875", "frei")
    assert year_of("Bezeichnet mit 1886", "1886") == ("1886", "pruefen")
    assert year_of("Nach 1918", "1922") == ("1922", "pruefen")


def test_descriptive_more():
    from glamsync.sachsen import descriptive
    for n in ("Plastik und Mauer", "Kapelle im Jugendstil", "Portal und Inschrifttafel an einem Wohnhaus",
              "Denkmal für Gefallene im Ersten Weltkrieg", "Hofanlage zwischen Klosterkirche St. Heinrich"):
        assert descriptive(n), n
    assert not descriptive("Engels- und Teufelsbrücke über den Heiligenborn")


def test_title_variants_subpages_and_municipalities():
    from glamsync.sachsen import _title_variants
    assert "Halle (Saale)" in _title_variants("Liste der Kulturdenkmale in Halle (Saale)/Altstadt")
    assert _title_variants("Liste der Kulturdenkmale in Huy") == ["Huy", "Huy (Gemeinde)"]
    assert _title_variants("Liste der Kulturdenkmale im Stadtteil Werder")[0] == "Werder"
    assert _title_variants("Breite Straße (Wernigerode)")[0] == "Wernigerode"
