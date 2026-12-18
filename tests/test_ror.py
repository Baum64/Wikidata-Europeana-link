"""ROR-Dump ↔ Wikidata (`ror`): Satzform, Feldprüfungen und QuickStatements (ohne Netz)."""

import json

from glamsync import ror as R


def rec(**kw):
    base = {"status": "active", "established": None, "wikidata": [], "name": "Uni X", "websites": [],
            "successors": [], "predecessors": [], "parents": [], "children": [], "types": ["education"],
            "countries": ["DE"], "isni": [], "fundref": [], "fundref_pref": None, "grid": []}
    base.update(kw)
    return base


def ent(**claims):
    out = {}
    for p, vs in claims.items():
        out[p] = [{"v": v, "rank": "normal"} for v in vs]
    return {"labels": {"de": "Uni X"}, "claims": out}


def year(y):
    return {"time": f"+{y}-00-00T00:00:00Z", "precision": 9}


def test_parse_dump_record():
    raw = {"id": "https://ror.org/02kkvpp62", "status": "active", "established": 1868, "types": ["education"],
           "names": [{"value": "Technical University of Munich", "types": ["ror_display", "label"], "lang": "en"}],
           "links": [{"type": "website", "value": "https://www.tum.de"}, {"type": "wikipedia", "value": "x"}],
           "external_ids": [{"type": "isni", "all": ["0000 0001 2322 2966"], "preferred": None},
                            {"type": "fundref", "all": ["501100005713", "501100009375"], "preferred": "501100005713"},
                            {"type": "wikidata", "all": ["Q157808"], "preferred": None}],
           "relationships": [{"type": "child", "id": "https://ror.org/04j4kfb22", "label": "C"},
                             {"type": "parent", "id": "https://ror.org/0abc", "label": "P"}],
           "locations": [{"geonames_details": {"country_code": "DE"}}]}
    r = R.parse(raw)
    assert r["isni"] == ["0000000123222966"]
    assert r["fundref_pref"] == "501100005713" and r["wikidata"] == ["Q157808"]
    assert r["websites"] == ["https://www.tum.de"] and r["parents"] == ["0abc"] and r["children"] == ["04j4kfb22"]
    assert r["countries"] == ["DE"] and r["name"] == "Technical University of Munich"


def test_index_is_cached(tmp_path):
    dump = tmp_path / "v9-2026-01-01-ror-data.json"
    dump.write_text(json.dumps([{"id": "https://ror.org/01", "status": "active"}]), encoding="utf-8")
    assert R.index(dump)["01"]["status"] == "active"
    assert (tmp_path / ("v9-2026-01-01-ror-data" + R.INDEX_SUFFIX)).is_file()


def test_isni_only_when_missing_and_free():
    r = rec(isni=["0000000121861887"])
    assert R.check_id("Q1", ent(), "01", r, "P213", {})[0].action == R.NEU
    assert R.check_id("Q1", ent(), "01", r, "P213", {"0000000121861887": ["Q2"]})[0].action == R.PRUEFEN
    assert R.check_id("Q1", ent(P213=["0000000121861887"]), "01", r, "P213", {})[0].action == R.VORHANDEN
    assert R.check_id("Q1", ent(P213=["0000000400000001"]), "01", r, "P213", {})[0].action == R.BERICHT
    assert R.check_id("Q1", ent(), "01", rec(isni=["123"]), "P213", {})[0].action == R.BERICHT  # Format
    assert R.check_id("Q1", ent(), "01", rec(), "P213", {}) == []


def test_fundref_only_preferred():
    r = rec(fundref=["501100005713", "501100009375"], fundref_pref="501100005713")
    rows = R.check_id("Q1", ent(), "01", r, "P3153", {})
    assert [(x.value, x.action) for x in rows] == [("501100005713", R.NEU)]
    rows = R.check_id("Q1", ent(), "01", rec(fundref=["501100005713", "501100009375"]), "P3153", {})
    assert {x.action for x in rows} == {R.PRUEFEN} and len(rows) == 2
    # irgendeine der IDs schon am Item → vorhanden
    assert R.check_id("Q1", ent(P3153=["501100009375"]), "01", r, "P3153", {})[0].action == R.VORHANDEN


def test_p571_rules():
    r = rec(established=1868)
    assert R.check_p571("Q1", ent(), "01", r, {})[0].action == R.NEU
    assert R.check_p571("Q1", ent(P571=[year(1868)]), "01", r, {})[0].action == R.VORHANDEN
    assert R.check_p571("Q1", ent(P571=[year(1870)]), "01", r, {})[0].action == R.BERICHT
    # GND hat ein Gründungsjahr → gnd-daten zuständig
    row = R.check_p571("Q1", ent(P227=["123-4"]), "01", r, {"123-4": 1870})[0]
    assert row.action == R.BERICHT and "gnd-daten" in row.note
    # Gründung nach der Auflösung → Nachfolger-Satz?
    assert R.check_p571("Q1", ent(P576=[year(1850)]), "01", r, {})[0].action == R.PRUEFEN
    assert R.check_p571("Q1", ent(), "01", rec(), {}) == []
    # Klinik, Unternehmen, Behörde → nur Prüfdatei
    assert R.check_p571("Q1", ent(), "01", rec(established=1457, types=["healthcare"]), {})[0].action == R.PRUEFEN
    assert R.check_p571("Q1", ent(), "01", rec(established=1947, types=["government"]), {})[0].action == R.PRUEFEN


def test_parent_and_succession_only_for_review():
    idx = {"0p": rec(name="Dach"), "0s": rec(name="Nachfolger")}
    r = rec(parents=["0p", "0x"], successors=["0s"])
    rows = R.check_parent("Q1", ent(), "01", r, {"0p": "Q5"}, idx)
    assert [(x.value, x.action) for x in rows] == [("Q5", R.PRUEFEN), ("", R.BERICHT)]
    assert R.check_parent("Q1", ent(P749=["Q5"]), "01", r, {"0p": "Q5"}, idx)[0].action == R.VORHANDEN
    rows = R.check_succession("Q1", ent(), "01", r, {"0s": "Q6"}, idx)
    assert [(x.prop, x.value, x.action) for x in rows] == [("P1366", "Q6", R.PRUEFEN)]


def test_website_comparison_by_domain():
    r = rec(websites=["https://www.tum.de"])
    assert R.check_website("Q1", ent(P856=["https://tum.de/en/"]), "01", r)[0].action == R.VORHANDEN
    assert R.check_website("Q1", ent(P856=["https://example.org"]), "01", r)[0].action == R.BERICHT
    assert R.check_website("Q1", ent(), "01", r) == []  # ohne P856 → Linkprüfung (websites.propose)


def test_commands_and_review_groups():
    d = "2026-12-12"
    ref = f'\tS248\t{R.ROR_ITEM}\tS6782\t"01"\tS813\t+{d}T00:00:00Z/11'
    assert R.command(R.Row("Q1", "P571", "1868", R.NEU, ror="01"), d) == f"Q1\tP571\t+1868-00-00T00:00:00Z/9{ref}"
    assert R.command(R.Row("Q1", "P213", "0000000121861887", R.NEU, ror="01"), d) == \
        f'Q1\tP213\t"0000000121861887"{ref}'
    assert R.command(R.Row("Q1", "P6782", "01", R.NEU, ror="01"), d) == \
        f'Q1\tP6782\t"01"\tS248\t{R.ROR_ITEM}\tS813\t+{d}T00:00:00Z/11'
    g = R.groups([R.Row("Q1", "P749", "Q5", R.PRUEFEN, "ROR: übergeordnet", "01")], R.PRUEFEN, d,
                 {"Q1": "Kind", "Q5": "Dach"})
    assert g[0][0].startswith("## Q1 „Kind“ (ROR 01) → Q5 „Dach“") and g[0][1].startswith("#Q1\tP749\tQ5")
