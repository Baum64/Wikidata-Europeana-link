from glamsync import thueringen

TEXT = """{{Denkmalliste Thüringen Tabellenzeile
|ID=
|Name=[[Dorfkirche Wiegendorf|Dorfkirche]]
|Ortsteil=
|Adresse=Kirchgasse 3
Flur 2 / Flurstück(e) 55
|NS=50.9876
|EW=11.3
|Datierung=1712
|Datierung-sort=1712
|Bild=Wiegendorf Kirche.jpg
|Wikidata=Q123
}}
{{Denkmalliste Thüringen Tabellenzeile
|Name=Haus
|Adresse=Rankestraße 2
|NS=
|EW=
}}
"""


def test_parse_rows_without_id():
    rows = thueringen.parse_rows(TEXT, "Liste der Kulturdenkmale in Wiegendorf")
    assert len(rows) == 2
    a, b = rows
    assert a.wikidata == "Q123" and a.artikel == "Dorfkirche Wiegendorf"
    assert a.adresse == "Kirchgasse 3" and a.lat == 50.9876 and a.bild == "Wiegendorf Kirche.jpg"
    assert a.id == "Liste der Kulturdenkmale in Wiegendorf#0" and b.id.endswith("#1")
    assert b.wikidata == "" and b.lat is None


def test_first_line():
    assert thueringen.first_line("Friedensstraße 53\nFlur 2 / Flurstück(e) 55") == "Friedensstraße 53"
    assert thueringen.first_line("Markt 1<br />Markt 2") == "Markt 1"


def test_class_filter_word_boundaries():
    assert not thueringen.NOT_SAME_CLASS.search("Stadttor")
    assert thueringen.NOT_SAME_CLASS.search("Ortsteil")
    assert thueringen.NOT_SAME_CLASS.search("Endbahnhof")
    assert not thueringen.NOT_SAME_CLASS.search("Dorfkirche")
