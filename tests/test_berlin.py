from glamsync import berlin

TEXT = """== Baudenkmale ==
{| class="wikitable"
! Nr.
|-
| id="LDL09066256" | {{LDLBerlin|09066256|09066256}}
| Niedstraße 18<br /><small>({{Coordinate|simple=y|type=landmark|name=x|NS=52.472678|EW=13.330577|dim=50|region=DE-BE}})</small>
| Landhaus
| 1885 von Max Nagel, 1898 erweitert
| [[Datei:Niedstraße 18 (Friedenau).jpg|140x140px|zentriert]]
|-
|rowspan="2" id="LDL09066178" | {{LDLBerlin|09066178|09066178}}
|rowspan="2"| Bundesallee 76–76a<br /><small>Goßlerstraße 30</small>
|rowspan="2"| Pfarrhaus
|Bundesallee, 1911–1913 von Hans Altmann
| [[Datei:X.jpg|140px]]
|-
| id="LDL09066208" | {{LDLBerlin|09066208|09066208}} – Hähnelstraße 9, Mietshaus, um 1910
| [[Datei:Y.jpg|140px]]
|}
"""


def test_parse_rows():
    rows = berlin.parse_rows(TEXT, "Liste der Kulturdenkmale in Berlin-Friedenau")
    assert [r.id for r in rows] == ["09066256", "09066178"]
    a, b = rows
    assert (a.lage, a.name, a.bild, a.lat, a.teile) == ("Niedstraße 18", "Landhaus", "Niedstraße 18 (Friedenau).jpg",
                                                         52.472678, False)
    assert b.lage == "Bundesallee 76–76a" and b.teile and berlin.kind(b.section) == "Baudenkmal"


def test_year_of():
    assert berlin.year_of("1885 von Max Nagel") == ("1885", "frei")
    assert berlin.year_of("1888–1890") == ("1888", "pruefen")
    assert berlin.year_of("um 1910") == ("1910", "pruefen")
    assert berlin.year_of("Landhaus, 1893") == ("", "")
