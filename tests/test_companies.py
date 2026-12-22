"""Unternehmen ↔ GLEIF (`unternehmen`): Prüfungen und QuickStatements (ohne Netz)."""

import zipfile

from glamsync import companies as C
from glamsync.sources import gleif as G


def rec(**kw):
    base = dict(lei="5299003R1SPPRIFHWM57", legal_name="Omterra A/S", language="da", legal_form="ZRPO",
                status="ACTIVE", registration_status="ISSUED", country="DK", city="Brande")
    base.update(kw)
    return G.LeiRecord(**base)


def ent(labels=None, aliases=None, **claims):
    out = {}
    for p, vs in claims.items():
        out[p] = [v if isinstance(v, dict) else {"v": v, "rank": "normal", "q": {}} for v in vs]
    return {"labels": labels or {"de": "Omterra A/S"}, "aliases": aliases or {}, "claims": out}


# --- Namen ---------------------------------------------------------------------------------------------------
def test_name_new_when_missing():
    rows = C.check_name("Q1", ent(), rec())
    assert [(r.action, r.value) for r in rows] == [(C.NEU, "da:Omterra A/S")]
    assert C.check_name("Q1", ent(P1448=["da:Omterra A/S"]), rec())[0].action == C.VORHANDEN


def test_name_in_capitals_needs_known_spelling():
    r = rec(lei="9598004BR8D81D3M1D64", legal_name="OMTERRA SA", language="es", country="ES")
    assert C.check_name("Q1", ent(labels={"de": "Siemens Gamesa"}), r)[0].action == C.PRUEFEN
    rows = C.check_name("Q1", ent(labels={"de": "Siemens Gamesa"}, aliases={"en": ["Omterra SA"]}), r)
    assert [(r.action, r.value) for r in rows] == [(C.NEU, "es:Omterra SA")]


def test_capitals_detection():
    assert C.is_upper("OMTERRA SA") and C.is_upper("STEELSERIES ApS")
    assert not C.is_upper("DHI") and not C.is_upper("SP Group A/S") and not C.is_upper("Hempel A/S")


def test_name_change_on_item_with_old_name():
    r = rec(previous_names=["Siemens Gamesa Renewable Energy A/S"], name_changes=["2026-12-18"])
    rows = C.check_name("Q1", ent(P1448=["da:Siemens Gamesa Renewable Energy A/S"]), r)
    assert [(x.action, x.value, x.quals) for x in rows] == [
        (C.PRUEFEN, "da:Siemens Gamesa Renewable Energy A/S", "\tP582\t+2026-12-18T00:00:00Z/11"),
        (C.PRUEFEN, "da:Omterra A/S", "\tP580\t+2026-12-18T00:00:00Z/11")]
    # Ende schon eingetragen: nur der neue Name
    old = {"v": "da:Siemens Gamesa Renewable Energy A/S", "rank": "normal", "q": {"P582": ["x"]}}
    rows = C.check_name("Q1", ent(P1448=[old]), r)
    assert [x.value for x in rows] == ["da:Omterra A/S"]


def test_name_change_without_name_on_item():
    r = rec(previous_names=["Siemens Gamesa Renewable Energy A/S"], name_changes=["2026-12-18"])
    rows = C.check_name("Q1", ent(), r)
    assert [(x.action, x.quals[:5]) for x in rows] == [(C.PRUEFEN, "\tP580"), (C.PRUEFEN, "\tP582")]


def test_other_name_and_unknown_language_only_report():
    assert C.check_name("Q1", ent(P1448=["da:Etwas anderes A/S"]), rec())[0].action == C.BERICHT
    assert C.check_name("Q1", ent(), rec(language="", country="BE"))[0].action == C.BERICHT


# --- Rechtsform, Mutter, Auflösung ----------------------------------------------------------------------------
def test_legal_form():
    elf = {"ZRPO": ["Q2624520"], "6QQB": ["Q1", "Q2"]}
    assert C.check_legal_form("Q9", ent(), rec(), elf)[0].action == C.NEU
    assert C.check_legal_form("Q9", ent(P1454=["Q2624520"]), rec(), elf)[0].action == C.VORHANDEN
    assert C.check_legal_form("Q9", ent(P1454=["Q59553900"]), rec(), elf)[0].action == C.BERICHT
    assert C.check_legal_form("Q9", ent(), rec(legal_form="6QQB"), elf)[0].action == C.BERICHT
    assert C.check_legal_form("Q9", ent(), rec(legal_form="8888"), elf) == []


def test_related_legal_form_counts_as_present():
    rows = [C.Row("Q9", "P1454", "Q111085796", C.BERICHT, "andere Rechtsform am Item (ELF SGST)", "X",
                  "Q422062, Q279014"),
            C.Row("Q8", "P1454", "Q422062", C.BERICHT, "andere Rechtsform am Item (ELF 6QQB)", "X", "Q460178")]
    C.mark_related_forms(rows, {("Q279014", "Q111085796")})
    assert [r.action for r in rows] == [C.VORHANDEN, C.BERICHT]


def test_parent():
    parents = {"5299003R1SPPRIFHWM57": ("5299005CHJZ14D4FDJ62", "PUBLISHED")}
    items = {"5299005CHJZ14D4FDJ62": ["Q89189545"]}
    r = C.check_parent("Q820588", ent(), rec(), parents, items)[0]
    assert (r.action, r.value) == (C.NEU, "Q89189545")
    r = C.check_parent("Q820588", ent(P361=["Q89189545"]), rec(), parents, items)[0]
    assert r.action == C.PRUEFEN and "P361" in r.note
    assert C.check_parent("Q820588", ent(P749=["Q89189545"]), rec(), parents, items)[0].action == C.VORHANDEN
    assert C.check_parent("Q820588", ent(P749=["Q5"]), rec(), parents, items)[0].action == C.BERICHT
    assert C.check_parent("Q820588", ent(), rec(), parents, {})[0].action == C.BERICHT
    lapsed = {"5299003R1SPPRIFHWM57": ("5299005CHJZ14D4FDJ62", "LAPSED")}
    assert C.check_parent("Q820588", ent(), rec(), lapsed, items)[0].action == C.PRUEFEN


def test_dissolution_with_successor():
    r = rec(status="INACTIVE", expiration_date="2024-06-30", expiration_reason="CORPORATE_ACTION",
            successors=["529900AAAAAAAAAAAA11"])
    rows = C.check_dissolution("Q1", ent(), r, {"529900AAAAAAAAAAAA11": ["Q2"]})
    assert [(x.prop, x.action, x.value) for x in rows] == [("P576", C.PRUEFEN, "2024-06-30"),
                                                         ("P1366", C.PRUEFEN, "Q2")]
    assert C.check_dissolution("Q1", ent(), rec(), {}) == []


def test_record_lapsed_and_bad_lei():
    rows = C.check_record("Q1", ent(), rec(registration_status="LAPSED"), "DK", C.FIELDS, {"ZRPO": ["Q3"]}, {}, {})
    assert rows and all(r.action != C.NEU for r in rows)
    rows = C.check_record("Q1", ent(), rec(registration_status="DUPLICATE"), "DK", C.FIELDS, {}, {}, {})
    assert [(r.prop, r.action) for r in rows] == [("P1278", C.BERICHT)]
    rows = C.check_record("Q1", ent(P1448=["da:Omterra A/S"]), rec(country="ES"), "DK", ("P1448",), {}, {}, {})
    assert ("P17", C.BERICHT) in [(r.prop, r.action) for r in rows]


# --- LEI über Registernummer -----------------------------------------------------------------------------------
def test_number_normalisation():
    assert C.norm_number("FN 123456a") == C.norm_number("123456A") == "123456A"
    assert C.norm_number("0000012345") == C.norm_number("12345")
    assert "556036-0793" in C.number_variants("SE", "5560360793")
    assert "0403.170.701" in C.number_variants("BE", "0403170701")
    assert "FN 123456a" in C.number_variants("AT", "123456a")


def test_match_registry():
    hit = rec(registered_as="76486212")
    e = ent(labels={"de": "Omterra A/S"})
    assert C.match_registry("Q1", e, "DK", ["76486212"], [hit], {})[0].action == C.NEU
    assert C.match_registry("Q1", e, "DK", ["76486212"], [hit], {hit.lei: ["Q2"]})[0].action == C.PRUEFEN
    assert C.match_registry("Q1", e, "DK", ["99999999"], [hit], {}) == []
    other = ent(labels={"de": "Ganz anders GmbH"})
    assert C.match_registry("Q1", other, "DK", ["76486212"], [hit], {})[0].action == C.PRUEFEN
    assert C.match_registry("Q1", e, "SE", ["76486212"], [hit], {}) == []  # anderes Land


# --- QuickStatements ---------------------------------------------------------------------------------------------
def test_commands():
    r = C.Row("Q1", "P1448", "da:Omterra A/S", C.PRUEFEN, "", "5299003R1SPPRIFHWM57", "",
              "\tP580\t+2026-12-18T00:00:00Z/11")
    assert C.command(r, "2026-12-19") == ('Q1\tP1448\tda:"Omterra A/S"\tP580\t+2026-12-18T00:00:00Z/11\tS248\t'
                                          'Q55259097\tS1278\t"5299003R1SPPRIFHWM57"\tS813\t+2026-12-19T00:00:00Z/11')
    assert C.command(C.Row("Q1", "P576", "2024-06-30", C.PRUEFEN, lei="X"), "2026-12-19").startswith(
        "Q1\tP576\t+2024-06-30T00:00:00Z/11\tS248")
    rows = [C.Row("Q1", "P1448", "de:Firma \u201eX\u201c GmbH", C.NEU, lei="X")]
    C.mark_unsafe(rows)
    assert rows[0].action == C.BERICHT


def test_direct_parents_from_golden_copy(tmp_path):
    cols = ["Relationship.StartNode.NodeID", "Relationship.EndNode.NodeID", "Relationship.RelationshipType",
            "Relationship.RelationshipStatus", "Registration.RegistrationStatus"]
    lines = [",".join(cols),
             "A,B,IS_DIRECTLY_CONSOLIDATED_BY,ACTIVE,PUBLISHED",
             "A,C,IS_ULTIMATELY_CONSOLIDATED_BY,ACTIVE,PUBLISHED",
             "D,E,IS_DIRECTLY_CONSOLIDATED_BY,INACTIVE,PUBLISHED"]
    path = tmp_path / "20261219-0000-rr-golden-copy.csv.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("x.csv", "\n".join(lines))
    assert G.direct_parents(path) == {"A": ("B", "PUBLISHED")}


def test_turkish_dotless_i_and_language():
    assert C.norm_name("ALTINDAĞ BELEDİYESİ") == C.norm_name("Altındağ Belediyesi")
    assert C.COUNTRY_LANG["TR"] == "tr"


def _rec(lei, name, country="TR", reg="ISSUED", status="ACTIVE"):
    r = G.LeiRecord(lei, name)
    r.country, r.registration_status, r.status = country, reg, status
    return r


def test_identifier_match():
    e = {"labels": {"tr": "Türkiye İş Bankası"}, "aliases": {}}
    recs = {"L1": _rec("L1", "TÜRKİYE İŞ BANKASI ANONİM ŞİRKETİ"), "L2": _rec("L2", "ANDERE BANK", "DE")}
    [r] = C.match_identifier("Q1", e, "TR", {"L1": "BIC ISBKTRISXXX"}, recs, {})
    assert (r.value, r.action, r.note) == ("L1", "neu", "über BIC ISBKTRISXXX")
    [r] = C.match_identifier("Q1", e, "TR", {"L1": "ISIN TRAISCTR91N2"}, recs, {"L1": ["Q9"]})
    assert r.action == "pruefen" and "Q9" in r.note
    rows = C.match_identifier("Q1", e, "TR", {"L1": "ISIN A", "L2": "BIC B"}, recs, {})
    assert {r.action for r in rows} == {"pruefen"}
    [r] = C.match_identifier("Q1", {"labels": {"tr": "Akbank"}, "aliases": {}}, "TR", {"L1": "BIC X"}, recs, {})
    assert r.action == "pruefen" and "passt nicht" in r.note


def test_read_mapping(tmp_path):
    path = tmp_path / "bic.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("lei-bic.csv", "LEI,BIC\nL1,ISBKTRISXXX\nL2,AKBKTRIS123\n")
    assert G.read_mapping(path, "bic", ["isbktris", "NOPE0000"]) == {"ISBKTRISXXX": {"L1"}}


def test_name_and_seat():
    e = {"labels": {"tr": "Akbank"}, "aliases": {}}
    bank = _rec("L1", "AKBANK TÜRK ANONİM ŞİRKETİ")
    bank.city = "İSTANBUL"
    fund = _rec("L2", "AK PORTFÖY AKBANK YATIRIM FONU")
    fund.category, fund.city = "FUND", "İSTANBUL"
    [r] = C.match_name("Q1", e, "TR", [fund, bank], {C.norm_name("İstanbul"), C.norm_name("Şişli")}, {})
    assert (r.value, r.action) == ("L1", "pruefen") and "Sitz İSTANBUL" in r.note
    [r] = C.match_name("Q1", e, "TR", [bank], None, {})
    assert r.action == "pruefen" and "kein P159" in r.note
    [r] = C.match_name("Q1", e, "TR", [bank], {C.norm_name("Ankara")}, {})
    assert r.action == "bericht"
    assert C.match_name("Q1", e, "TR", [bank], None, {"L1": ["Q7"]}) == []
    other = _rec("L3", "AKBANK FAKTORİNG ANONİM ŞİRKETİ")
    other.city = "İSTANBUL"
    [r] = C.match_name("Q1", e, "TR", [bank, other], {C.norm_name("İstanbul")}, {})
    assert r.value == "L1" and "weitere Kandidaten" in r.note  # „AKBANK TÜRK“ vor „AKBANK FAKTORİNG“
    twin = _rec("L4", "AKBANK EVİM ANONİM ŞİRKETİ")
    twin.city = "İSTANBUL"
    assert {r.action for r in C.match_name("Q1", e, "TR", [other, twin], {C.norm_name("İstanbul")}, {})} == {"bericht"}
