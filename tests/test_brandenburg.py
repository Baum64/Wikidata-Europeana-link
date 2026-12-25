from glamsync import brandenburg
from glamsync.sources import bldam

HEAD = ("   Ort                   Gemeinde               Adresse                       Bezeichnung"
        "                                                         ID-Nummer\n"
        "                                                                                         "
        "                                                         (MIDAS-Obj.Nr.)\n\n")


def _line(ort="", gem="", adr="", bez="", nr=""):
    return f"   {ort:<22}{gem:<23}{adr:<30}{bez:<68}{nr}".rstrip()


def test_parse_text_basic_and_continuations():
    page = ("Denkmalliste des Landes Brandenburg\nLandkreis Teltow-Fläming\nStand: 01.01.2026\n\n"
            "D) Denkmale übriger Gattungen (Bau- und Kunstdenkmale)\n" + HEAD + "\n".join([
                _line("Baruth/Mark", "Baruth/Mark", "Hauptstraße 73", "Wohnhaus", "09105820"),
                _line("Baruth/Mark", "Baruth/Mark", "Rudolf-Breitscheid-", "Wohnhaus", "09105850"),
                _line("", "", "Straße 2"),
                "",
                _line("Blankenfelde", "Blankenfelde-", "Blankenfelder", "Dorfschmiede mit Inventar", "09105266"),
                _line("", "Mahlow", "Dorfstraße 14"),
                _line("Dahlwitz-", "Hoppegarten", "", "Reste der Gedenk-", "09180001"),
                _line("Hoppegarten", "", "", "stätte"),
            ]))
    es = {e.id: e for e in bldam.parse_text([page], "TF")}
    assert es["09105820"].adresse == "Hauptstraße 73" and es["09105820"].stand == "2026-01-01"
    assert es["09105850"].adresse == "Rudolf-Breitscheid-Straße 2"
    assert es["09105266"].gemeinde == "Blankenfelde-Mahlow"
    assert es["09105266"].adresse == "Blankenfelder Dorfstraße 14"
    assert es["09180001"].ort == "Dahlwitz-Hoppegarten" and es["09180001"].bezeichnung == "Reste der Gedenkstätte"


def test_parse_text_id_below_and_entries_without_id():
    page = ("D) Denkmale übriger Gattungen (Bau- und Kunstdenkmale)\n" + HEAD + "\n".join([
        _line("", "", "", "Königlich-Preußische-Militäreisenbahn"),
        _line("", "", "", "mit den Bahnhöfen", "09105929"),
        "",
        _line("Cottbus", "Cottbus", "", "Hammergraben (siehe auch", "--------------"),
        _line("", "", "", "Landkreis Spree-Neiße)"),
        "",
        _line("", "", "", "Alle Windmühlen", "09140487"),
        _line("", "", "", "Alle Grenzsteine", "09140488"),
    ]))
    es = {e.id: e for e in bldam.parse_text([page], "CB")}
    assert set(es) == {"09105929", "09140487", "09140488"}
    assert es["09105929"].bezeichnung == "Königlich-Preußische-Militäreisenbahn mit den Bahnhöfen"
    assert es["09140488"].bezeichnung == "Alle Grenzsteine"


def test_parse_text_skips_parts_a_to_c_and_city_header():
    page = ("C) Durch Satzung geschützte Denkmalbereiche\n"
            "  Ort        Gemeinde     Bezeichnung        Veröffentlicht      ID-Nummer\n"
            "  Luckau     Luckau       Satzung            Amtsblatt           09140192\n"
            "D) Denkmale übriger Gattungen (Bau- und Kunstdenkmale)\n" + HEAD
            + _line("Potsdam", "Potsdam", "Alt Nowawes 47", "Kolonistenhaus", "09155846") + "\n")
    page2 = "Denkmalliste des Landes Brandenburg\nStadt Potsdam\nStand: 01.01.2026\n" + HEAD \
        + _line("Potsdam", "Potsdam", "Alt Nowawes 48", "Kolonistenhaus", "09155847")
    es = bldam.parse_text([page, page2], "P")
    assert [e.id for e in es] == ["09155846", "09155847"]
    assert es[1].ort == "Potsdam"


def test_once():
    assert bldam._once("Lübben (Spreewald) Lübben (Spreewald) Lübben (Spreewald)") == "Lübben (Spreewald)"
    assert bldam._once("Falkenberg/Elster Elsterwerda") == "Falkenberg/Elster Elsterwerda"


def test_parse_rows_main_and_part_objects():
    text = """{{Denkmalliste Brandenburg Tabellenzeile
| Id = 09105929
| Adresse =
| NS = 52.017668
| EW = 13.124306
| Bezeichnung = Königlich Preußische Militär-Eisenbahn<ref name="KME" />
| Bild = JüterbogMilitärbahnhofGleise.JPG
}}
{{Denkmalliste Brandenburg Tabellenzeile
| Id = 09105929
| Id-Anzeige = 09107116
| Artikel = Bahnhof Jüterbog#Militärbahnhof
| NS = 52.004619
| EW = 13.06077
| Bezeichnung = Bahnhofsempfangsgebäude
| Wikidata = Q123
}}"""
    rows = brandenburg.parse_rows(text, "Liste der Baudenkmale in Jüterbog")
    assert [(r.id, r.gruppe) for r in rows] == [("09105929", ""), ("09107116", "09105929")]
    assert rows[0].name == "Königlich Preußische Militär-Eisenbahn" and rows[0].lat == 52.017668
    assert rows[1].artikel == "" and rows[1].wikidata == "Q123"  # Abschnittslink ist kein Artikel
    assert brandenburg._main_rows(rows) == rows[:1]


def test_address_of():
    e = bldam.Entry("09105820", "TF", ort="Baruth/Mark", gemeinde="Baruth/Mark", adresse="Hauptstraße 73")
    assert brandenburg.address_of(e) == "Hauptstraße 73, Baruth/Mark"
    for a in ("Schloss Baruth 40, 41", "Kirchstraße", "Am Bahnhof, Bahnhofstraße 3-5", "Dorfstraße 1 und 2",
              "Hauptstraße 5 (Flurstück 2)"):
        e.adresse = a
        assert brandenburg.address_of(e) == "", a
    e.adresse, e.gemeinde = "Hauptstraße 73", ""
    assert brandenburg.address_of(e) == ""


def test_name_keys():
    assert "bad freienwalde" in brandenburg.name_keys("Bad Freienwalde (Oder)")
    assert "fürstenwalde" in brandenburg.name_keys("Fürstenwalde/Spree")
    assert brandenburg.name_keys("Märkisch-Linden") & brandenburg.name_keys("Märkisch Linden")
