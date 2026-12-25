"""Kontrolle nach dem Einspielen (`eingespielt`): Einlesen und Vergleich, ohne Netz."""

from glamsync import eingespielt as E


def write(tmp_path, text, name="2026-12-22_P281_x_neu_part01.txt"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def ent(claims=None, **terms):
    return {"id": "Q1", "labels": terms.get("labels", {}), "descriptions": terms.get("descriptions", {}),
            "aliases": terms.get("aliases", {}), "claims": claims or {}}


def st(v, q=None, refs=None, rank="normal"):
    return {"v": v, "rank": rank, "q": q or {}, "refs": refs or []}


def test_parse_tab_pipe_comments_create(tmp_path):
    p = write(tmp_path, "\n".join([
        "## Beschreibung",
        'Q1\tP281\t"412 56"\tS248\tQ55502519\tS13421\t"Gbg"\tS813\t+2026-12-22T00:00:00Z/11',
        '#Q2\tP281\t"111 11"',
        "Q3|Dde|\"Bibliothek in Lund\"",
        "-Q4\tAde\t\"alt\"",
        "CREATE", 'LAST\tLsv\t"X"', 'LAST\tP281\t"123 45"', 'LAST\tP13421\t"Abc"',
        "MERGE\tQ5\tQ6",
        "# 1970-05-27: Gebietsstand",
    ]))
    cmds = E.parse_file(p)
    assert [c.prop for c in cmds] == ["P281", "Dde", "Ade", "CREATE", "MERGE"]
    assert cmds[0].refs == [("P248", "Q55502519"), ("P13421", '"Gbg"'), ("P813", "+2026-12-22T00:00:00Z/11")]
    assert cmds[2].remove and cmds[2].qid == "Q4"
    assert cmds[3].create_key == ("P13421", "Abc")  # P281 ist keine Kennung
    assert cmds[4].other == "Q6"
    assert [c.qid for c in E.parse_file(p, with_commented=True)][:2] == ["Q1", "Q2"]


def test_match_value_types():
    assert E.match("sv:Götaplatsen 3, 412 56 Göteborg", 'sv:"Götaplatsen 3, 412 56 Göteborg"')
    assert E.match("57.6970001,11.98", "@57.697/11.98")
    assert E.match("+12345", "12345") and E.match("+12345", "12345U11573")
    assert E.match({"time": "+2011-00-00T00:00:00Z", "precision": 9, "calendar": "Q1985727"},
                   "+2011-00-00T00:00:00Z/9")
    assert E.match("412 56", '"412 56"') and not E.match("412 56", '"412 57"')


def test_check_reference_and_qualifier():
    c = E.Command("f", 1, "Q1", "P856", '"https://a.se/"', qualifiers=[("P407", "Q9027")],
                  refs=[("P248", "Q55502519"), ("P813", "+2026-12-22T00:00:00Z/11")])
    full = ent({"P856": [st("https://a.se/", {"P407": ["Q9027"]}, [{"P248": ["Q55502519"], "P813": ["x"]}])]})
    assert E.check(c, full) == (E.ANGEKOMMEN, "")
    noref = ent({"P856": [st("https://a.se/", {"P407": ["Q9027"]})]})
    assert E.check(c, noref)[0] == E.TEILWEISE
    other = ent({"P856": [st("https://b.se/")]})
    assert E.check(c, other) == (E.FEHLT, "anderer Wert: https://b.se/")


def test_check_terms_and_removal():
    C = E.Command
    e = ent(labels={"mul": "Uni X"}, aliases={"de": ["alt"]}, descriptions={"de": "Bibliothek"})
    assert E.check(C("f", 1, "Q1", "Lmul", '"Uni X"'), e)[0] == E.ANGEKOMMEN
    assert E.check(C("f", 1, "Q1", "Dde", '"Museum"'), e) == (E.FEHLT, "anderer Text: Bibliothek")
    assert E.check(C("f", 1, "Q1", "Ade", '"alt"', remove=True), e) == (E.FEHLT, "noch vorhanden")
    assert E.check(C("f", 1, "Q1", "P31", "Q5", remove=True), ent({"P31": [st("Q7075")]}))[0] == E.ANGEKOMMEN


def test_select_files_by_name_parts(tmp_path, monkeypatch):
    day = tmp_path / "out" / "2026-12-22"
    day.mkdir(parents=True)
    for n in ("2026-12-22_P281_libris_Q34_ergaenzen_neu_part01.txt",
              "2026-12-22_P281_libris_Q34_ergaenzen_pruefen_part01.txt",
              "2026-12-22_P856_iccu_Q38_ergaenzen_neu_part01.txt"):
        (day / n).write_text("", encoding="utf-8")
    monkeypatch.setattr(E.config, "PROJECT_ROOT", tmp_path)
    assert len(E.select_files(["2026-12-22"], ["libris"])) == 2
    assert [p.name for p in E.select_files(["2026-12-22"], ["P856", "iccu"])] == \
        ["2026-12-22_P856_iccu_Q38_ergaenzen_neu_part01.txt"]


def test_run_blockwise_with_redirect_and_merge(tmp_path, monkeypatch):
    from glamsync import config
    from glamsync.scientists import entities

    day = tmp_path / "out" / "2026-12-22"
    day.mkdir(parents=True)
    write(day, "\n".join(['Q1\tP281\t"412 56"', 'Q2\tP281\t"412 56"', 'Q3\tP281\t"111 11"', "MERGE\tQ4\tQ5",
                          'Q9\tP281\t"1"']))
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(config, "OUT_DIR", tmp_path / "out")
    db = {"Q1": ent({"P281": [st("412 56")]}), "Q2": ent(), "Q7": ent({"P281": [st("412 56")]}),
          "Q3": ent(), "Q4": ent(), "Q5": ent(), "Q9": {"missing": True}}
    for q, e in db.items():
        e.setdefault("id", q) if e.get("missing") else e.update(id={"Q2": "Q7", "Q4": "Q5"}.get(q, q))
    calls = []

    def fetch(client, qids):
        calls.append(set(qids))
        return {q: db[q] for q in qids}

    monkeypatch.setattr(entities, "fetch", fetch)
    s = E.run(None, ["2026-12-22"], [], block=2)
    assert [r["status"] for r in s["rows"]] == [E.ANGEKOMMEN, E.WEITERLEITUNG, E.FEHLT, E.ANGEKOMMEN, E.GELOESCHT]
    assert "Wert dort vorhanden" in s["rows"][1]["hinweis"]
    assert max(len(c) for c in calls) <= 3  # blockweise, nie alles auf einmal


def test_select_files_subfolders_without_ersetzt(tmp_path, monkeypatch):
    from glamsync import config

    day = tmp_path / "out" / "2026-12-10"
    for sub in ("", "bibliotheken", "ersetzt", "ersetzt/vor_P227"):
        (day / sub).mkdir(parents=True, exist_ok=True)
        write(day / sub, 'Q1\tDde\t"x"', name="2026-12-10_Dde_Q183_neu_part01.txt")
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    assert [E.label(p) for p in E.select_files(["2026-12-10"], [])] == \
        ["2026-12-10_Dde_Q183_neu_part01.txt", "bibliotheken/2026-12-10_Dde_Q183_neu_part01.txt"]


def test_create_without_id_uses_label_and_place(tmp_path):
    p = write(tmp_path, "\n".join(["CREATE", 'LAST\tLde\t"Palais Doeben"', "LAST\tP131\tQ432982",
                                   'LAST\tP18\t"Palais.jpg"']), name="2026-12-22_CREATE_Q1724_frei_part01.txt")
    c = E.parse_file(p)[0]
    assert c.create_key is None and c.create_label == ("de", "Palais Doeben") and c.create_place == "Q432982"
    found = {"label": {("de", "Palais Doeben", "Q432982"): ["Q1"]}}
    assert E._create_status(c, found)[0] == E.ANGEKOMMEN
    assert E._create_status(c, {"label": {}})[0] == E.FEHLT
