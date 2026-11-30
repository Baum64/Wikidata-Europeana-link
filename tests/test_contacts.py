"""Tests des Kontaktabgleichs (glamsync/contacts.py) ohne Netz."""

from glamsync import contacts as K
from glamsync.sources.registry import _isil_record


def contact(isil="DE-Stl1", **kw):
    base = dict(name="Stadtarchiv Straelen", phone_country="49", phone_area="2834", phone_local="65 98",
                email="stadtarchiv@straelen.de")
    return K.Contact(isil, **{**base, **kw})


def st(value, rank="normal"):
    return {"value": value, "rank": rank}


# --- Register --------------------------------------------------------------------------
def test_isil_record_reads_site_contact_and_opening_hours():
    m = {"identifier": "DE-Stl1", "name": "Stadtarchiv Straelen", "data": {
        "032P": [[{"a": "Kuhstr. 21"}, {"b": "Straelen"}, {"e": "47638"},
                  {"i": "Di-Mi und Fr 9.00-12.00, Do 14.30-17.30"}, {"2": "S"}]],
        "035B": [[{"a": "R"}, {"k": "rechnung@straelen.de"}],
                 [{"a": "S"}, {"d": "49"}, {"e": "2834"}, {"f": "65 98"}, {"k": "stadtarchiv@straelen.de"}]]}}
    r = _isil_record(m)
    assert (r.phone_country, r.phone_area, r.phone_local) == ("49", "2834", "65 98")
    assert r.email == "stadtarchiv@straelen.de"
    assert r.opening_hours.startswith("Di-Mi")
    c = K.contact_from_record(r)
    assert K.register_value("P1329", c) == ("+49-2834-6598", "")


def test_isil_record_without_site_contact():
    m = {"identifier": "DE-1", "name": "X", "data": {"035B": [[{"a": "W"}, {"k": "info@x.de"}]]}}
    r = _isil_record(m)
    assert (r.phone_local, r.email) == ("", "")


# --- Schreibweise --------------------------------------------------------------------------
def test_phone_value_formats():
    assert K.phone_value("49", "2834", "65 98") == ("+49-2834-6598", "")
    assert K.phone_value("49", "30", "3 15 17 37-0") == ("+49-30-31517370", "")  # Format-Constraint
    assert K.phone_value("49", "30", "20057-3247") == ("+49-30-20057-3247", "")
    assert K.phone_value("DE", "4521", "788740")[0] == "+49-4521-788740"
    assert K.phone_value("Deutschland", "0221", "221-22327") == ("+49-221-221-22327", "")
    assert K.phone_value("+49", "(0)89", "1234567") == ("+49-89-1234567", "")
    assert K.phone_value("39", "0471", "123456")[0] == "+39-471-123456"


def test_phone_value_takes_first_number():
    v, note = K.phone_value("49", "9131", "85-29371 und -29372")
    assert v == "+49-9131-85-29371" and "erste Nummer" in note
    assert K.phone_value("49", "711", "21 36-0 (Zentrale) und -12 (Fernleihe)")[0] == "+49-711-2136-0"
    assert K.phone_value("49", "6131", "39-3409(Bibl.) und 3407(Sekr.)")[0] == "+49-6131-39-3409"
    assert K.phone_value("49", "941", "9 43-3990 Zentrale Information")[0] == "+49-941-943-3990"


def test_phone_value_rejects():
    assert K.phone_value("", "2834", "6598") == ("", "ohne Landesvorwahl")
    assert K.phone_value("49", "", "6598")[0] == ""
    assert K.phone_value("49", "2834", "65/98")[0] == ""
    assert K.phone_value("49", "2834", "siehe Website")[0] == ""
    assert K.phone_value("49", "2", "1")[0] == ""  # zu kurz
    assert K.phone_value("49", "2834", "") == ("", "")


def test_phone_key_ignores_spelling():
    k = "4928346598"
    for v in ("+49-2834-6598", "+49 (0) 2834 65 98", "0049 2834 6598", "02834/6598", "tel:+49-2834-6598"):
        assert K.phone_key(v) == k, v


def test_email_value():
    assert K.email_value("stadtarchiv@Straelen.DE") == ("mailto:stadtarchiv@straelen.de", "")
    assert K.email_value("mailto:a@b.de")[0] == "mailto:a@b.de"
    assert K.email_value("bue-guentersleben@gmx.d")[0] == ""
    assert K.email_value("a@b.de; c@d.de")[0] == ""
    assert K.email_key("mailto:Info@X.de") == K.email_key("info@x.de")


# --- Klassifikation -------------------------------------------------------------------------
def test_classify_new_and_existing():
    p = K.classify("Q1", {}, [contact()], "P1329")
    assert (p.status, p.value, p.isil) == (K.NEU, "+49-2834-6598", "DE-Stl1")
    p = K.classify("Q1", {"P1329": [st("+49 2834 65 98")]}, [contact()], "P1329")
    assert p.status == K.VORHANDEN
    p = K.classify("Q1", {"P1329": [st("+49-2834-1111")]}, [contact()], "P1329")
    assert p.status == K.ABWEICHEND and p.wikidata == "+49-2834-1111"
    p = K.classify("Q1", {"P968": [st("mailto:Stadtarchiv@straelen.de")]}, [contact()], "P968")
    assert p.status == K.VORHANDEN


def test_classify_deprecated_and_held():
    p = K.classify("Q1", {"P1329": [st("+49-2834-6598", "deprecated")]}, [contact()], "P1329")
    assert p.status == K.ABGELEHNT
    p = K.classify("Q1", {}, [contact()], "P968", held="Name passt kaum")
    assert p.status == K.PRUEFEN and "Name passt kaum" in p.note


def test_classify_without_or_bad_source():
    assert K.classify("Q1", {}, [contact(email="")], "P968").status == K.KEINE_QUELLE
    p = K.classify("Q1", {}, [contact(phone_country="")], "P1329")
    assert p.status == K.UNGUELTIG and "Landesvorwahl" in p.note


def test_classify_several_isil():
    same = [contact(), contact("DE-Stl2", phone_local="6598")]
    assert K.classify("Q1", {}, same, "P1329").status == K.NEU
    diff = [contact(), contact("DE-Stl2", phone_local="1111")]
    p = K.classify("Q1", {}, diff, "P1329")
    assert p.status == K.MEHRDEUTIG and "DE-Stl2" in p.register


def test_resolve_shared():
    a = K.classify("Q1", {}, [contact()], "P1329")
    b = K.classify("Q2", {}, [contact("DE-X")], "P1329")
    e1 = K.classify("Q1", {}, [contact()], "P968")
    e2 = K.classify("Q2", {}, [contact("DE-X")], "P968")
    c = K.classify("Q3", {}, [contact("DE-Y", phone_local="1", phone_area="2834 99", email="y@y.de")], "P968")
    n = K.resolve_shared([a, b, e1, e2, c], {}, {})
    assert n == 4
    assert (a.status, b.status) == (K.GETEILT, K.GETEILT) and "Q2" in a.note
    assert (e1.status, e2.status) == (K.PRUEFEN, K.PRUEFEN)  # E-Mail: nur auskommentiert
    assert c.status == K.NEU


def test_resolve_shared_wikidata_and_register():
    a = K.classify("Q1", {}, [contact()], "P1329")
    K.resolve_shared([a], {("P1329", "4928346598"): {"Q9"}}, {})
    assert a.status == K.GETEILT and "steht an Q9" in a.note
    a = K.classify("Q1", {}, [contact()], "P1329")
    K.resolve_shared([a], {}, {("P1329", "4928346598"): {"DE-Stl1", "DE-Stl1-A"}})
    assert a.status == K.PRUEFEN and "DE-Stl1-A" in a.note
    a = K.classify("Q1", {}, [contact()], "P1329")  # die andere ISIL steht am selben Item
    assert K.resolve_shared([a], {}, {("P1329", "4928346598"): {"DE-Stl1", "DE-Stl1-A"}},
                            {"Q1": ["DE-Stl1", "DE-STL1-A"]}) == 0
    assert a.status == K.NEU


def test_qs_line():
    p = K.classify("Q1", {}, [contact()], "P1329")
    assert K.qs_line(p, "2026-11-29") == ('Q1|P1329|"+49-2834-6598"|S248|Q28657655|S791|"DE-Stl1"'
                                         '|S813|+2026-11-29T00:00:00Z/11')
