from glamsync import sachsenanhalt as sa


def test_norm_id():
    assert sa.norm_id("094 06227") == "09406227"
    assert sa.norm_id("094&nbsp;06227") == "09406227"
    assert sa.norm_id("09435418001001") == "09435418001001"
    assert sa.norm_id("–") == "" and sa.norm_id("0947170") == ""


def test_parse_rows_heading_as_ortsteil_and_part_objects():
    text = """== [[Osternienburg]] ==
{{Denkmalliste Sachsen-Anhalt Tabellenzeile
|ID             = 094 71716
|Name           = Kirche
|NS             = 51.79
|EW             = 12.02
|Bild           = u
|Ausweisungsart = Baudenkmal
}}
=== [[Dedeleben (Huy)|Dedeleben]] ===
{{Denkmalliste Sachsen-Anhalt Tabellenzeile
|ID             = 094 00139 001
|Name           = Kapelle
|Ortsteil       = Rendelberg
|Bild           = Kapelle.jpg
|Ausweisungsart = Teilobjekt eines Baudenkmals
}}"""
    rows = sa.parse_rows(text, "Liste der Kulturdenkmale in Osternienburger Land")
    assert [(r.id, r.ortsteil, r.gruppe, r.bild) for r in rows] == [
        ("09471716", "Osternienburg", "", ""), ("09400139001", "Rendelberg", "09400139", "Kapelle.jpg")]
    assert sa.skip(rows[0]) == "" and sa.skip(rows[1]) == "teilobjekt"


def test_heading_place_and_skip():
    assert sa.heading_place("[[Dedeleben (Huy)|Dedeleben]]") == "Dedeleben"
    assert sa.heading_place("[[Hessen (Osterwieck)]]") == "Hessen"
    assert sa.heading_place("Ortsteil Chörau") == "Chörau"
    assert sa.heading_place("Legende") == "" and sa.heading_place("Ehemalige Kulturdenkmale") == ""
    r = sa.parse_rows("{{Denkmalliste Sachsen-Anhalt Tabellenzeile\n|ID = 094 00934\n|Name = Denkmale\n"
                      "|Ausweisungsart = Baudenkmal\n}}", "x")[0]
    assert sa.skip(r) == "sammeleintrag"
