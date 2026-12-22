from glamsync import glam_gemeinde as G
from glamsync.denkmale import Item
from glamsync.sources.denkmalatlas import Monument
from glamsync.sources.registry import RegistryRecord

DATE = "2026-12-20"


def rec(isil, name, **kw):
    return RegistryRecord(source="isil", prop="P791", value=isil, name=name, city="Wolfenbüttel", **kw)


def item(q, labels, point=None, **claims):
    return Item(q, labels, claims, point, org=True)


def test_check_cases():
    records = [
        rec("DE-23", "Herzog August Bibliothek Wolfenbüttel"),
        rec("DE-MUS-162514", "Herzog August Bibliothek"),
        rec("DE-MUS-065225", "Gärtnermuseum Wolfenbüttel"),
        rec("DE-MUS-140123", "Bürger Museum Wolfenbüttel", street="Kanzleistr. 3", lat=52.1625, lon=10.5361),
        rec("DE-Wo1", "Niedersächsisches Landesarchiv, Dienstbibliothek", parent="DE-1811-WO"),
        rec("ZDB-1-LISC", "Library and Information Science Collection"),
    ]
    items = {
        "Q663820": item("Q663820", {"de": "Herzog August Bibliothek"}, P131=["Q4122"], P791=["DE-23"]),
        "Q138673960": item("Q138673960", {"en": "Gärtnermuseum Wolfenbüttel"}, (52.17579, 10.53931), P131=["Q4122"]),
        "Q76636534": item("Q76636534", {"de": "Heimathaus Alte Mühle Schladen e.V."}, P131=["Q4122"], P791=["DE-MUS-162014"]),
        "Q134613969": item("Q134613969", {"de": "Stadtarchiv Wolfenbüttel"}, P276=["Q4122"]),
    }
    isil_of = {"DE-23": ["Q663820"], "DE-1811-WO": ["Q2324767"]}
    site_city = {"Q663820": "Wolfenbüttel", "Q76636534": "Schladen"}
    square = [(52.1757, 10.5392), (52.1757, 10.5395), (52.1759, 10.5395), (52.1759, 10.5392), (52.1757, 10.5392)]
    mon = Monument(adabweb_id="33887059", uuid="u", name="Wohn-/ Wirtschaftsgebäude", surface=[square])
    rows, out = G.check(records, items, isil_of, site_city, "Q4122", "Wolfenbüttel", {"atzum": "Q758348"},
                        [(mon, "Q999")], DATE)
    status = {(r.get("isil") or r.get("qid")): r["status"] for r in rows}
    assert status["DE-23"] == "verknuepft" and status["DE-Wo1"] == "teil" and "ZDB-1-LISC" not in status
    assert status["DE-MUS-065225"] == "name"
    assert status["DE-MUS-162514"] == "zweite_isil"
    assert out["P791_neu"] == [['Q663820|P791|"DE-MUS-162514"|S248|Q28657655|S813|+2026-12-20T00:00:00Z/11']]
    assert out["P791_pruefen"][0][1].startswith('#Q138673960|P791|"DE-MUS-065225"|S248|Q28657655')
    assert out["P791_pruefen"][0][2] == '#Q138673960|Lde|"Gärtnermuseum Wolfenbüttel"'
    create = out["CREATE_glam"][0]
    assert create[0].startswith("## DE-MUS-140123") and "#LAST|P31|Q33506" in create
    assert any(x.startswith('#LAST|P6375|de:"Kanzleistraße 3, Wolfenbüttel"') for x in create)
    assert out["P131_neu"] == [["Q134613969|P131|Q4122"]]
    assert out["P131_pruefen"][0][1] == "#-Q76636534|P131|Q4122"
    assert out["P276_pruefen"][0][1] == "#Q138673960|P276|Q999"


def test_guess_type():
    assert G.guess_type(rec("DE-2787", "Stadtbücherei Wolfenbüttel"))[0] == "Q28564"
    assert G.guess_type(rec("DE-4248", "Landeskirchliches Archiv"))[0] == "Q166118"
    assert G.guess_type(rec("DE-1", "Verein X")) == ("", "")
