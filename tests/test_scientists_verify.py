"""verify: QS-Zeilen lesen und gegen ein Item prüfen (ohne Netz)."""

from glamsync.scientists import verify as V


def test_parse_file(tmp_path):
    p = tmp_path / "2026-12-08_P108_naturwissenschaft_material_neu_part01.txt"
    p.write_text('Q1\tP108\tQ5\tP580\t+1900-00-00T00:00:00Z/9\tS248\tQ104599609\tS9044\t"51"\tS813\t+2026-12-08T00:00:00Z/11\n'
                 "## Hinweis\n#Q2\tP108\tQ6\tS248\tQ1\n"
                 '## neu\n#CREATE\n#LAST\tLde\t"X"\n#LAST\tP227\t"64295-2"\tS248\tQ36578\n', encoding="utf-8")
    cs = V.parse_file(p)
    assert [(c.qid, c.prop, c.commented) for c in cs] == [("Q1", "P108", False), ("Q2", "P108", True), ("", "CREATE", True)]
    assert cs[0].qualifiers == [("P580", "+1900-00-00T00:00:00Z/9")]
    assert ("P9044", '"51"') in cs[0].refs and cs[2].create_gnd == "64295-2"
    assert V.NAME.match(p.name)


def item(q=None, refs=None):
    return {"labels": {"de": "A"}, "descriptions": {}, "claims": {"P108": [
        {"v": "Q5", "rank": "normal", "q": q or {}, "refs": refs or []}]}}


def test_check_statuses():
    c = V.Command("f", 1, "Q1", "P108", "Q5", [("P580", "+1900-00-00T00:00:00Z/9")],
                  [("P248", "Q104599609"), ("P9044", '"51"'), ("P813", "+2026-12-08T00:00:00Z/11")])
    full = item({"P580": [{"time": "+1900-00-00T00:00:00Z", "precision": 9}]},
                [{"P248": ["Q104599609"], "P9044": ["51"], "P813": [{"time": "+2026-12-09T00:00:00Z", "precision": 11}]}])
    assert V.check(c, full)[0] == "angekommen"                   # Abrufdatum zählt nicht
    assert V.check(c, item())[0] == "teilweise"
    c.value = "Q6"
    assert V.check(c, full)[0] == "fehlt"
    lab = V.Command("f", 1, "Q1", "Lde", '"A"')
    assert V.check(lab, item())[0] == "angekommen"
    lab.value = '"B"'
    assert V.check(lab, item()) == ("fehlt", "anderer Text: A")
