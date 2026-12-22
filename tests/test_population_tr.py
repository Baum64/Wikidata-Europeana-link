"""Tests für die TÜİK-Einwohnerzahlen, ohne Netz."""

import pytest

from glamsync import population as P
from glamsync import population_tr as T

HEAD = ("S.NO", "İL KAYIT NO", "İLÇE KAYIT NO", "BELEDİYE KAYIT NO", "MAHALLE\nKAYIT NO", "İL ADI", "İLÇE ADI",
        "BELEDİYE ADI", "MAHALLE ADI", "NİTELİK", "TOPLAM", "ERKEK", "KADIN")
SHEET = [("31 ARALIK 2025 TARİHLİ ADRESE DAYALI NÜFUS KAYIT SİSTEMİ (ADNKS) SONUÇLARI",), ("MAHALLE NÜFUSLARI",), (), HEAD,
         (1, 34, 1103, 16616, 40142, "İSTANBUL", "ADALAR", "ADALAR", "HEYBELİADA", "BÜYÜKŞEHİR İLÇE", 4500, 2400, 2100),
         (2, 34, 1103, 16616, 40143, "İSTANBUL", "ADALAR", "ADALAR", "X", "BÜYÜKŞEHİR İLÇE", "-", "-", "-"), ("Not",)]
DATE = "2025-12-31"


def item(name="Heybeliada", keys=("40142",), **kw):
    return T.Item("Q253317", {name}, set(keys), **kw)


def entry(value=4500):
    return T.Entry("40142", "HEYBELİADA", "ADALAR", value, value - 2100, 2100)


def st(value, date, rank="normal"):
    return P.Statement(value, date, 11, rank)


def test_parse_sheet_reads_date_and_skips_dashes():
    date, rows = T.parse_sheet(SHEET, "mahalle")
    assert date == DATE and rows == [entry()]
    assert T.parse_sheet(SHEET, "doerfer") is None


def test_missing_date_is_an_error():
    with pytest.raises(ValueError):
        T.parse_sheet([("MAHALLE NÜFUSLARI",), *SHEET[2:]], "mahalle")


@pytest.mark.parametrize("a,b", [("GİREĞİYENİKÖY", "Gireğiyeniköy"), ("KIRALAN", "Kıralan"), ("DERE", "Dere (Kaş)"),
                                 ("ŞİMŞİR", "Şimşir Mahallesi"), ("HACI BEY", "Hacıbey, Merkez")])
def test_fold_turkish_names(a, b):
    assert T.fold(a) == T.fold(b)


def test_new_value_and_command():
    r = T.classify(item(), entry(), DATE, [st(4325, "2021-12-31")], False)
    assert r.status == "neu"
    line = T.command(r, DATE, "2026-12-21")
    assert line.startswith("Q253317\tP1082\t4500\tP585\t+2025-12-31T00:00:00Z/11\tP1540\t2400\tP1539\t2100\tS123\tQ1375058")
    assert 'S1476\ttr:"Adrese Dayalı Nüfus Kayıt Sistemi Sonuçları, 2025"' in line


@pytest.mark.parametrize("it,sts,shared,status", [
    (item(), [st(4500, DATE)], False, "vorhanden"),
    (item(), [st(4499, DATE)], False, "abweichend"),
    (item(), [P.Statement(4499, "2025-01-01", 9)], False, "abweichend"),
    (item(), [st(4500, "2021-12-31")], False, "von_hand"),
    (item(), [st(1000, "2021-12-31")], False, "pruefen"),  # Sprung
    (item("Burgazada"), [], False, "pruefen"),
    (item(), [], True, "pruefen"),
    (item(keys=("40142", "7")), [], False, "pruefen"),
    (item(dissolved=True), [], False, "aufgeloest"),
])
def test_status(it, sts, shared, status):
    assert T.classify(it, entry(), DATE, sts, shared).status == status


def test_old_xls_is_rejected_with_hint(tmp_path):
    f = tmp_path / "a.xls"
    f.write_bytes(b"\xd0\xcf\x11\xe0")
    with pytest.raises(SystemExit, match="xlsx speichern"):
        T.read_file(f, ["mahalle"])
