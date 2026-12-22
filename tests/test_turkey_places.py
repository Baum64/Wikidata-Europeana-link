from glamsync import turkey as T
from glamsync import turkey_places as P


def place(de="", cls=(), parents=(), tr=""):
    labels = {k: v for k, v in (("de", de), ("tr", tr)) if v}
    return {"labels": labels, "descriptions": {}, "claims": {"P31": list(cls), "P131": list(parents)}}


# Provinz Kayseri Q1, Großstadtgemeinde Q2, Kreis Develi Q3 (auch Kleinstadt), Kreis Merkez Q4 („Merkez İlçesi (Çorum)“)
PLACES = {
    "Q1": place("Provinz Kayseri", [T.PROVINCE]),
    "Q2": place("Kayseri", ["Q2716259"], ["Q1"]),
    "Q3": place("Develi", [P.DISTRICT, "Q3957"], ["Q2"]),
    "Q4": place("", [P.DISTRICT], ["Q1"], tr="Merkez İlçesi (Çorum)"),
    "Q5": place("Provinz Sivas", [T.PROVINCE]),
}


def item(cls, parents=(), desc="", label="X", **claims):
    return {"labels": {"tr": label}, "descriptions": {"de": desc} if desc else {},
            "claims": {"P31": [cls], "P131": list(parents), **claims}}


def run(items, kinds):
    return {p.qid: p for p in P.proposals(items, kinds, PLACES)}


def test_generic():
    assert P.is_generic("Ein Dorf in der Türkei") and P.is_generic("Siedlung in der Türkei")
    assert P.is_generic("Landkreis") and not P.is_generic("Ort in Araban, Provinz Gaziantep, Türkei")


def test_districts():
    items = {"Q10": item(P.DISTRICT, ["Q2"], label="Develi", P31x=[]),
             "Q11": item(P.DISTRICT, ["Q1"], desc="Distrikt von Kayseri", label="Bünyan"),
             "Q12": item(P.DISTRICT, ["Q1"], desc="Gemeinde der Großstadtkommune Kayseri", label="Kocasinan"),
             "Q13": item(P.DISTRICT, ["Q1"], desc="Landkreis in der Türkei", label="Felahiye")}
    items["Q10"]["claims"]["P31"].append("Q3957")
    out = run(items, {q: "kreise" for q in items})
    assert (out["Q10"].new, out["Q10"].status) == ("Stadt und Landkreis in der Provinz Kayseri, Türkei", "neu")
    assert (out["Q11"].new, out["Q11"].status) == ("Landkreis in der Provinz Kayseri, Türkei", "vereinheitlichen")
    assert "Q12" not in out
    assert out["Q13"].status == "schaerfen"


def test_villages():
    items = {"Q20": item(P.VILLAGE, ["Q3"], label="Ayvazhacı"),
             "Q21": item(P.VILLAGE, ["Q4"], desc="Ein Dorf in der Türkei", label="Çalabaş"),
             "Q22": item(P.VILLAGE, ["Q5"], label="Akçalı"),
             "Q23": item(P.VILLAGE, ["Q3"], desc="Ort in Develi, Provinz Kayseri, Türkei", label="Y"),
             "Q24": item(P.VILLAGE, [], label="Z"),
             "Q25": item(P.VILLAGE, ["Q3", "Q4"], label="W")}
    out = run(items, {q: "doerfer" for q in items})
    assert (out["Q20"].new, out["Q20"].status) == ("Dorf im Landkreis Develi, Provinz Kayseri, Türkei", "neu")
    assert (out["Q21"].new, out["Q21"].status) == ("Dorf im Landkreis Merkez, Provinz Kayseri, Türkei", "schaerfen")
    assert (out["Q22"].new, out["Q22"].status) == ("Dorf in der Provinz Sivas, Türkei", "provinz")
    assert "Q23" not in out
    assert out["Q24"].status == "kein_ort"
    assert out["Q25"].status == "pruefen" and "mehrere Kreise" in out["Q25"].notes[0] and not out["Q25"].new


def test_same_name_same_district_goes_to_review():
    items = {"Q20": item(P.VILLAGE, ["Q3"], label="Yeniköy"), "Q21": item(P.VILLAGE, ["Q3"], label="Yeniköy"),
             "Q22": item(P.VILLAGE, ["Q3"], label="Yeniköy", P576=["+1990"])}
    out = run(items, {q: "doerfer" for q in items})
    assert {p.status for p in out.values()} == {"pruefen"}
    assert any("aufgelöst" in n for n in out["Q22"].notes)


def test_village_under_town_gets_district_of_same_name():
    places = {**PLACES, "Q6": place("Develi", ["Q3957"], ["Q1"]), "Q7": place("Bünyan", ["Q3957"], ["Q1"])}
    items = {"Q20": item(P.VILLAGE, ["Q6"], label="A"), "Q21": item(P.VILLAGE, ["Q7"], label="B")}
    out = {p.qid: p for p in P.proposals(items, {q: "doerfer" for q in items}, places)}
    assert (out["Q20"].new, out["Q20"].status) == ("Dorf im Landkreis Develi, Provinz Kayseri, Türkei", "neu")
    assert out["Q21"].status == "provinz"  # kein Kreis „Bünyan“ bekannt


def test_items_without_label_do_not_collide():
    items = {"Q20": item(P.VILLAGE, ["Q3"], label=""), "Q21": item(P.VILLAGE, ["Q3"], label="")}
    items["Q20"]["labels"] = items["Q21"]["labels"] = {}
    assert {p.status for p in P.proposals(items, {q: "doerfer" for q in items}, PLACES)} == {"neu"}


def test_lmul_for_places():
    items = {"Q1": {"labels": {"tr": "Develi"}}, "Q2": {"labels": {"tr": "Doğanyol ilçesi"}},
             "Q3": {"labels": {"tr": "Ardahan (ilçe)"}}, "Q4": {"labels": {"tr": "Kars", "de": "Kars", "fr": "Kars"}},
             "Q5": {"labels": {"tr": "Yeniköy", "mul": "Yeniköy"}}, "Q6": {"labels": {"tr": "Tarlacık, Afşin"}}}
    out = {p.qid: p for p in P.label_proposals(items)}
    assert out["Q1"].mul == "Develi"
    assert out["Q2"].held and not out["Q2"].mul
    assert out["Q3"].held and not out["Q3"].mul
    assert "Q4" not in out and "Q5" not in out
    assert out["Q6"].held and not out["Q6"].mul


def test_mahalle():
    items = {"Q30": item(P.MAHALLE, ["Q3"], label="Cumhuriyet"),
             "Q31": item(P.MAHALLE, ["Q5"], desc="Siedlung in der Türkei", label="Yeni"),
             "Q32": item(P.MAHALLE, ["Q3"], desc="Ort in Develi, Provinz Kayseri, Türkei", label="Eski")}
    out = run(items, {q: "mahalle" for q in items})
    assert (out["Q30"].new, out["Q30"].status) == ("Mahalle im Landkreis Develi, Provinz Kayseri, Türkei", "neu")
    assert (out["Q31"].new, out["Q31"].status) == ("Mahalle in der Provinz Sivas, Türkei", "provinz")
    assert "Q32" not in out
