"""mul-Labels für Firmen mit LEI (ohne Netz)."""

from glamsync import company_labels as C
from glamsync import labels as L

PL = {"Q36": {"pl"}}


def proposals(labels):
    return L.label_proposals({"Q1": {"labels": labels, "countries": ["Q36"], "official_en": []}}, PL, skip=C.SKIP)


def test_native_name_becomes_mul_even_with_en():
    p, = proposals({"pl": "Ferro", "en": "Ferro Group"})
    assert p.mul == "Ferro"


def test_items_with_de_or_mul_are_skipped():
    assert proposals({"pl": "Ferro", "de": "Ferro"}) == []
    assert proposals({"pl": "Ferro", "mul": "Ferro"}) == []


def test_gleif_check():
    assert C.gleif_check("Ferro", "FERRO SPÓŁKA AKCYJNA", []) == ""
    assert "früheren Namen" in C.gleif_check("Neopost", "QUADIENT S.A.", ["NEOPOST S.A."])
    assert "passt nicht" in C.gleif_check("PGNiG", "POLSKIE GÓRNICTWO NAFTOWE I GAZOWNICTWO SA", [])
    assert C.gleif_check("Ferro", "", []) == ""


def test_hold_mismatches():
    ps = proposals({"pl": "Neopost"}) + L.label_proposals(
        {"Q2": {"labels": {"pl": "Ferro (Polska)"}, "countries": ["Q36"], "official_en": []},
         "Q3": {"labels": {"pl": "Ferro"}, "countries": ["Q36"], "official_en": []}}, PL, skip=C.SKIP)
    C.hold_mismatches(ps, {"Q1": [("QUADIENT S.A.", ["NEOPOST S.A."])], "Q3": [("FERRO SA", [])]})
    by = {p.qid: p for p in ps}
    assert by["Q1"].held == "Neopost" and by["Q1"].mul == ""
    assert by["Q2"].held_reason == "Klammer im Namen"
    assert by["Q3"].mul == "Ferro"
    # zwei LEIs: eine passt → genügt
    p, = proposals({"pl": "Ferro"})
    C.hold_mismatches([p], {"Q1": [("ABC SA", []), ("FERRO SA", [])]})
    assert p.mul == "Ferro"


def test_spelling_defect():
    assert C.spelling_defect("OSAÜHING VATSON & VATSON")
    assert C.spelling_defect("ALDIREKT")
    assert C.spelling_defect("osaühing Marelarn")
    assert C.spelling_defect("KGHM") == "" and C.spelling_defect("CCC") == ""
    assert C.spelling_defect("PKN Orlen") == "" and C.spelling_defect("Lidl Eesti OÜ") == ""
    assert C.spelling_defect("D&HV Investments") == ""


def test_hold_foreign():
    p, = proposals({"pl": "Helaba"})
    C.hold_foreign([p], {"Q1": {"DE"}}, "Q36")
    assert p.held == "Helaba" and "DE" in p.held_reason
    p, = proposals({"pl": "Ferro"})
    C.hold_foreign([p], {"Q1": {"PL"}}, "Q36")
    assert p.mul == "Ferro"

    p, = L.label_proposals({"Q1": {"labels": {"fr": "Banque de Nouvelle-Calédonie"}, "countries": ["Q142"],
                                   "official_en": []}}, {"Q142": {"fr"}}, skip=C.SKIP)
    C.hold_foreign([p], {"Q1": {"NC"}}, "Q142")
    assert p.mul == "Banque de Nouvelle-Calédonie"


def test_german_label():
    g = [("Stadtwerke Ahlen GmbH", [])]
    assert C.german_label({"en": "Stadtwerke Ahlen"}, g) == ("Stadtwerke Ahlen", "", "")
    # Übersetzung/anderer Name passt nicht
    assert C.german_label({"en": "Ahlen Public Utilities"}, g)[:2] == ("", "")
    assert C.german_label({"en": "Werner und Erika Messmer Stiftung"},
                          [("Werner & Erika Messmer - Stiftung", [])])[0] == "Werner und Erika Messmer Stiftung"
    n, h, why = C.german_label({"en": "Walter Knoll (Germany)"}, [("Walter Knoll AG & Co KG", [])])
    assert n == h == "" and "kein Label passt" in why  # „Germany“ steht nicht im GLEIF-Namen → nur Bericht
    n, h, why = C.german_label({"en": "UGE Drosa-Kleeste GmbH  Co.KG"},
                               [("UGE Drosa-Kleeste GmbH & Co. KG Umweltgerechte Energie", [])])
    assert h and "Leerzeichen" in why
    n, h, why = C.german_label({"en": "DEA Deutsche Erdoel AG"},
                               [("HARBOUR ENERGY INTERNATIONAL GMBH", ["DEA Deutsche Erdoel AG"])])
    assert h == "DEA Deutsche Erdoel AG" and "Umfirmierung" in why
    assert C.german_label({"en": "X"}, []) == ("", "", "keine GLEIF-Daten")


def test_short_names_excluded():
    ps = L.label_proposals({"Q1": {"labels": {"pl": "GCC"}, "countries": ["Q36"], "official_en": []},
                            "Q2": {"labels": {"pl": "AG2910"}, "countries": ["Q36"], "official_en": []},
                            "Q3": {"labels": {"pl": "Orlen"}, "countries": ["Q36"], "official_en": []}}, PL, skip=C.SKIP)
    C.exclude_short(ps)
    C.hold_foreign(ps, {"Q1": {"NL"}}, "Q36")  # ING-Fall: Sitz im Ausland, trotzdem nicht in die Prüfdatei
    C.hold_mismatches(ps, {})
    by = {p.qid: p for p in ps}
    assert by["Q1"].mul == by["Q1"].held == "" and "4 Buchstaben" in by["Q1"].note
    assert C.too_short("KPMG") and not C.too_short("Orlen")
    assert by["Q2"].mul == ""
    assert by["Q3"].mul == "Orlen"
    assert C.german_label({"en": "EWE"}, [("EWE AG", [])]) == ("", "", f"{C.SHORT}: EWE")


def test_descriptive_names_excluded():
    for n in ("Římskokatolická farnost Vratěnín", "Zemědělské družstvo Bašnice", "Asunto Oy Joukola",
              "Společenství vlastníků domu Větrná 1454/72", "Farní sbor Českobratrské církve evangelické v Jablůnce"):
        assert C.DESCRIPTIVE.match(n), n
    for n in ("Komputronik", "Česká žula", "Nadace Charty 77", "Obecní dům"):
        assert not C.DESCRIPTIVE.match(n), n
    ps = L.label_proposals({"Q1": {"labels": {"cs": "Římskokatolická farnost Vratěnín"}, "countries": ["Q213"],
                                   "official_en": []}}, {"Q213": {"cs"}}, skip=C.SKIP)
    C.exclude_short(ps)
    assert ps[0].mul == "" and "beschreibende" in ps[0].note


def test_three_european_languages_no_lmul():
    assert L.skip_lmul({"cs": "Ferro", "en": "Ferro", "sk": "Ferro"})
    assert L.skip_lmul({"de": "X", "fr": "X"})
    assert not L.skip_lmul({"pl": "Ferro", "en": "Ferro"})
    assert not L.skip_lmul({"tr": "Pera Müzesi", "en": "Pera Museum", "ar": "x"})  # tr zählt nicht
    assert L.skip_lmul({"en": "A", "en-gb": "A", "pl": "A", "uk": "A"})  # en-gb = en, uk zählt
    assert proposals({"pl": "Ferro", "en": "Ferro", "cs": "Ferro"}) == []
