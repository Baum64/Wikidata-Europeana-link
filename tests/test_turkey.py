from glamsync import descriptions as D
from glamsync import turkey as T


def place(label_de="", cls=(), parents=(), tr="", plate=()):
    labels = {k: v for k, v in (("de", label_de), ("tr", tr)) if v}
    return {"labels": labels, "descriptions": {},
            "claims": {"P31": list(cls), "P131": list(parents), "P395": list(plate)}}


# Istanbul: Provinz Q1, Stadt Q2 (Metropolgemeinde), Kreis Fatih Q3, Mahalle Q4; Provinz Kars Q5 mit Stadt Q6
PLACES = {
    "Q1": place("Istanbul", [T.PROVINCE], tr="İstanbul", plate=["34"]),
    "Q2": place("Istanbul", ["Q2716259"], ["Q1"]),
    "Q3": place("Fatih", ["Q1147395"], ["Q2"]),
    "Q4": place("Sultanahmet", ["Q17051044"], ["Q3"]),
    "Q5": place("Provinz Kars", [T.PROVINCE], tr="Kars", plate=["36"]),
    "Q6": place("Kars", ["Q3957"], ["Q5"]),
}


def item(q31=("Q33506",), p131=(), de="", desc="", tr="", **claims):
    labels = {k: v for k, v in (("de", de), ("tr", tr)) if v}
    return {"labels": labels, "descriptions": {"de": desc} if desc else {},
            "claims": {"P31": list(q31), "P131": list(p131), **claims}}


CLASSES = {"Q33506": D.ClassInfo("Museum", {"museum"})}


def test_norm_turkish_i():
    assert T.norm("İSTANBUL Arkeoloji") == T.norm("Istanbul arkeoloji") == T.norm("istanbul ARKEOLOJİ")


def test_place_mahalle_raised_and_province_added():
    towns, provs, prop = T.item_place(item(p131=["Q4"]), PLACES)
    assert (towns, provs, prop) == ({"Q3"}, {"Q1"}, "P131")
    assert T.place_phrase("Q3", "Q1", PLACES) == "Fatih, Istanbul"
    assert T.place_phrase("Q6", "Q5", PLACES) == "Kars"  # „Provinz Kars“ → gleicher Name


def test_place_name_without_bracket_and_district_word():
    places = {"Q8": place("Çankaya (ilçe)"), "Q9": place("Landkreis Ortaköy (Çorum)"), "Q10": place("(x)")}
    assert [T.place_name(q, places) for q in ("Q8", "Q9", "Q10")] == ["Çankaya", "Ortaköy", "(x)"]


def test_place_keeps_more_precise_of_nested():
    towns, _, _ = T.item_place(item(p131=["Q2", "Q3"]), PLACES)
    assert towns == {"Q3"}


def test_descriptions_new_sharpen_province():
    items = {"Q10": item(p131=["Q4"], tr="Mozaik Müzesi"),
             "Q11": item(p131=["Q6"], tr="Kars Müzesi", desc="Museum in der Türkei"),
             "Q12": item(p131=["Q5"], tr="Ani Müzesi"),
             "Q13": item(p131=["Q6"], tr="X Müzesi", desc="Museum über die Stadtgeschichte")}
    out = {p.qid: p for p in T.description_proposals(items, PLACES, CLASSES)}
    assert (out["Q10"].new, out["Q10"].status) == ("Museum in Fatih, Istanbul, Türkei", "neu")
    assert (out["Q11"].new, out["Q11"].status) == ("Museum in Kars, Türkei", "schaerfen")
    assert (out["Q12"].new, out["Q12"].status) == ("Museum in der Provinz Kars, Türkei", "provinz")
    assert "Q13" not in out


def test_descriptions_unique_with_new_mul():
    items = {"Q10": item(p131=["Q6"]), "Q11": item(p131=["Q6"])}
    out = T.description_proposals(items, PLACES, CLASSES, {"Q10": "Atatürk Evi", "Q11": "Atatürk Evi"})
    assert {p.status for p in out} == {"pruefen"}


def test_lmul_turkish_label_and_held_cases():
    terms = {"Q1": {"labels": {"tr": "Kars Müzesi", "en": "Kars Museum"}},
             "Q2": {"labels": {"tr": "Atatürk Evi (Trabzon)"}},
             "Q3": {"labels": {"tr": "İSTANBUL ARKEOLOJİ MÜZELERİ"}},
             "Q4": {"labels": {"mul": "Anıtkabir", "tr": "Anıtkabir"}},
             "Q5": {"labels": {"en": "Some Museum"}},
             "Q6": {"labels": {"tr": "SALT"}},
             "Q7": {"labels": {"tr": "Milli Kütüphane", "de": "Nationalbibliothek", "fr": "Bibliothèque nationale"}},
             "Q8": {"labels": {"tr": "Devlet Arşivleri", "de": "Staatsarchiv"}}}
    out = {p.qid: p for p in T.label_proposals(terms, {"tr"})}
    assert "Q7" not in out  # de und fr vorhanden: kein Lmul
    assert out["Q8"].mul == "Devlet Arşivleri"
    assert out["Q1"].mul == "Kars Müzesi"  # auch mit en-Label
    assert out["Q2"].held and not out["Q2"].mul
    assert out["Q3"].held and not out["Q3"].mul
    assert "Q4" not in out
    assert not out["Q5"].mul and out["Q5"].note
    assert out["Q6"].mul == "SALT"  # Kurzname


PRIVATE_HTML = """<table><tr><th>Özel Müze</th><th>Bulunduğu İl</th><th>Bağlı Olduğu Kurum/Kişi</th>
<th>Denetleyen Müze</th></tr>
<tr><td>Kars Kent Müzesi</td><td>Kars</td><td>Kafkas Üniversitesi</td><td>Kars Müzesi</td></tr>
<tr><td>Fatih Sanat Müzesi</td><td>İstanbul</td><td>Fatih Belediyesi</td><td></td></tr>
<tr><td>Yanlış İl Müzesi</td><td>Ankara</td><td>Kafkas Üniversitesi</td><td></td></tr></table>"""


def test_private_museums_operator():
    rows = T.parse_private_museums(PRIVATE_HTML)
    assert [r.name for r in rows] == ["Kars Kent Müzesi", "Fatih Sanat Müzesi", "Yanlış İl Müzesi"]
    items = {"Q10": {**item(tr="Kars Kent Müzesi"), "aliases": {}},
             "Q11": {**item(tr="Fatih Sanat Müzesi"), "aliases": {}},
             "Q12": {**item(tr="Başka Ad", P137=["Q99"]), "aliases": {"tr": ["Yanlış İl Müzesi"]}}}
    provinces = {"Q10": {T.norm("Kars")}, "Q11": {T.norm("İstanbul")}, "Q12": {T.norm("Kars")}}
    st, stats = T.operator_statements(rows, items, provinces, {"Kafkas Üniversitesi": ["Q50"]}, {"Q50": "Kafkas"})
    assert [(s.qid, s.value, s.status) for s in st] == [("Q10", "Q50", "neu")]
    assert stats["Träger ohne eindeutiges Item"] == 1 and stats["Provinz passt nicht"] == 1
    lines = T.statement_commands(st, "neu", "2026-12-05")
    assert lines == [["Q10\tP137\tQ50\tS854\t\"https://kvmgm.ktb.gov.tr/TR-135633/ozel-muzeler.html\""
                      "\tS813\t+2026-12-05T00:00:00Z/11"]]


def test_operator_other_value_goes_to_review():
    rows = [T.PrivateMuseum("Kars Kent Müzesi", "Kars", "Kafkas Üniversitesi", "")]
    items = {"Q10": {**item(tr="Kars Kent Müzesi", P137=["Q77"]), "aliases": {}}}
    st, _ = T.operator_statements(rows, items, {"Q10": {"kars"}}, {"Kafkas Üniversitesi": ["Q50"]}, {})
    assert st[0].status == "pruefen"


def test_address_defects():
    assert T.address_defect("Gözcü Sokak No:2 06240 Ulus / ANKARA", {"06"}) == ""
    assert T.address_defect("Side Mahallesi Liman Caddesi No:1 Manavgat / Antalya", {"07"}) == ""
    assert T.address_defect("Göbeklitepe, Dağeteği Mahallesi, 63290", {"63"}) == "keine Straße"
    assert T.address_defect("Hacılar Harmanı Mahallesi, Konya Caddesi No: 5", set()) == "weder PLZ noch „Kreis/Provinz“"
    assert T.address_defect("İzmir Selçuk -", set()) == "Adresse bricht ab"
    assert T.address_defect("Cumhuriyet Bulvarı II.Meclis Binası No: 2/10 Ulus", {"06"}) == "weder PLZ noch „Kreis/Provinz“"
    assert T.address_defect("Haleplibahçe Mahallesi, 2372. Sk. No:74/1, 63200", {"06"}).startswith("PLZ 63200")


DETAIL_HTML = """<html><head><title>Anadolu Medeniyetleri Müzesi</title></head><body>
<div>Adres:</div><div>Gözcü Sokak No:2 06240 Ulus / ANKARA</div><div>E-mail:</div><div>x@ktb.gov.tr</div>
<a href="https://www.google.com/maps/dir/?api=1&amp;destination=39.938229,32.861906">Harita</a></body></html>"""


def test_museum_page_and_matching():
    pg = T.parse_museum_page(DETAIL_HTML, "AMM01", "AMM")
    assert (pg.title, pg.address, pg.lat) == ("Anadolu Medeniyetleri Müzesi", "Gözcü Sokak No:2 06240 Ulus / ANKARA", 39.938229)
    near = {"latitude": 39.9385, "longitude": 32.862}
    items = {"Q10": {**item(tr="Anadolu Medeniyetleri Müzesi", P625=[near]), "aliases": {}},
             "Q11": {**item(tr="Anadolu Medeniyetleri Müzesi", P625=[{"latitude": 41.0, "longitude": 29.0}]),
                     "aliases": {}}}
    st, stats = T.address_statements([pg], items, {"Q10": {"06"}})
    assert [(s.qid, s.value, s.status) for s in st] == [("Q10", 'tr:"Gözcü Sokak No:2 06240 Ulus / ANKARA"', "neu")]
    # P856 auf die Detailseite geht vor
    items["Q12"] = {**item(tr="Başka", P856=["https://muze.gov.tr/muze-detay?SectionId=AMM01&DistId=AMM"]), "aliases": {}}
    assert T.page_items([pg], items) == {"AMM01": ("Q12", "P856")}


def test_sitemap_pages_deduplicated():
    xml = ("<loc>https://muze.gov.tr/muze-detay?SectionId=SGT01&amp;DistId=SGT</loc>"
           "<loc>https://muze.gov.tr/muze-detay?DistId=SGT&amp;SectionId=SGT01</loc>")
    assert T.sitemap_pages(xml) == [("SGT01", "SGT")]


def test_operator_alias_only_goes_to_review():
    rows = [T.PrivateMuseum("Kars Kent Müzesi", "Kars", "Eski Ad Üniversitesi", "")]
    items = {"Q10": {**item(tr="Kars Kent Müzesi"), "aliases": {}}}
    st, _ = T.operator_statements(rows, items, {"Q10": {"kars"}}, {"Eski Ad Üniversitesi": ["Q50"]}, {},
                                  {("Eski Ad Üniversitesi", "Q50")})
    assert st[0].status == "pruefen" and "Alias" in st[0].notes[0]


def test_town_without_province_goes_to_review():
    places = {**PLACES, "Q7": place("Yenişehir", ["Q1147395"])}
    [p] = T.description_proposals({"Q10": item(p131=["Q7"])}, places, CLASSES)
    assert p.status == "pruefen" and "keine Provinz" in p.notes[0]
