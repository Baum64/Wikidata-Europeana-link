from glamsync import bayern
from glamsync.sources import blfd


def test_norm_id_and_parse_rows():
    assert bayern.norm_id(" D-2-73-111-89 ") == "D-2-73-111-89"
    assert bayern.norm_id("E-2-73-111-1") == "" and bayern.norm_id("D-2-7137-0352") == ""
    text = """{{Denkmalliste Bayern Tabellenzeile
|Adresse=Babostraße 11
|NS=48.8146
|EW=11.8486
|Bezeichnung=Wohn- und Geschäftshaus
|Nummer=D-2-73-111-14
|Wikidata = Q21027146
|Bild=Babostraße 11 Abensberg.jpg
}}
{{Tabellenzeile Baudenkmal Bayern
|Adresse=Stadtbefestigung
|NS=x
|Bezeichnung=Anlage des Berings
|Nummer=D-2-73-111-89
}}"""
    rows = bayern.parse_rows(text, "Liste der Baudenkmäler in Abensberg")
    assert [(r.id, r.wikidata, r.lat) for r in rows] == [("D-2-73-111-14", "Q21027146", 48.8146),
                                                         ("D-2-73-111-89", "", None)]


def test_blfd_parse_text():
    page = """Regierungsbezirk Niederbayern
Landkreis Kelheim
Stadt Abensberg
Baudenkmäler
D-2-73-111-14 Babostraße 11. Wohn- und Geschäftshaus, aus zwei gestaffelten Giebelbauten des
17./18. Jh. bestehend, Jugendstilfassade von 1909.
nachqualifiziert
D-2-73-111-10 Aventinusplatz. Denkmal, Standfigur, 1861.
nachqualifiziert
D-2-73-111-20 Am St. Georgsplatz 1. Kath. Pfarrkirche St. Georg, Saalbau, 1904-05; mit Aus-
stattung.
nachqualifiziert
Seite 1/2 Baudenkmäler - Stand 10.11.2026© Bayerisches Landesamt für Denkmalpflege
D-2-7137-0352
Siedlung vor- und frühgeschichtlicher Zeitstellung.
nachqualifiziert"""
    es = {e.id: e for e in blfd.parse_text([page], "273111")}
    assert es["D-2-73-111-14"].adresse == "Babostraße 11"
    assert es["D-2-73-111-14"].text.endswith("Jugendstilfassade von 1909.")
    assert es["D-2-73-111-10"].adresse == "" and es["D-2-73-111-10"].text.startswith("Aventinusplatz. Denkmal")
    assert es["D-2-73-111-20"].adresse == "Am St. Georgsplatz 1"
    assert es["D-2-73-111-20"].text.endswith("mit Ausstattung.")
    assert es["D-2-7137-0352"].kind == "boden" and es["D-2-73-111-14"].stand == "2026-11-10"


def test_dating():
    assert bayern.dating("Wohnhaus, zweigeschossiger Walmdachbau, Reformstil, 1914.") == ("1914", "frei")
    assert bayern.dating("Wegkapelle, Satteldachbau, neugotisch, 1906; mit Ausstattung.") == ("1906", "frei")
    assert bayern.dating("Zoll- und Waaghaus, neugotisch, wohl 1907; Wappentafel von 1348.") == ("1907", "pruefen")
    assert bayern.dating("Wohnhaus, Satteldachbau, bez. 1792.") == ("1792", "pruefen")
    assert bayern.dating("Kirche, 2. Hälfte 15. Jh., Turmaufbau barock, 1762; mit Ausstattung.") == ("1762", "pruefen")
    assert bayern.dating("Wohnhaus, Satteldachbau, 18./19. Jh.") == ("", "")
    assert bayern.dating("Wohnhaus, 1904, Anbau 1920.") == ("", "")
    assert bayern.dating("Denkmal für Aventinus (1477-1534), 1877.") == ("1877", "pruefen")


def test_commons_chunks_respect_length():
    from glamsync.sources.wplisten import _chunks
    long = ["File:" + "x" * 300 + str(i) for i in range(40)]
    parts = _chunks(long)
    assert sum(map(len, parts)) == 40 and all(sum(len(t) + 1 for t in p) <= 4000 for p in parts)
    assert _chunks([f"File:{i}" for i in range(120)])[0] == [f"File:{i}" for i in range(50)]
