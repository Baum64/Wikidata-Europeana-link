"""Tests für die Ergänzung vorhandener Items aus der Anagrafe (ICCU), ohne Netz."""

import pytest

from glamsync import register_fill as F
from glamsync import websites as W
from glamsync.sources.registry import RegistryRecord


def rec(isil="IT-PA0001", street="Via Roma 1", cap="90133", city="Palermo", istat="082053", prov="PA",
        lat=38.11, lon=13.36, websites=()):
    return RegistryRecord("iccu", "P791", isil, "Biblioteca comunale", city=city, country="IT", websites=list(websites),
                          lat=lat, lon=lon, street=street, postal_code=cap, extra={"istat": istat, "provincia": prov})


@pytest.fixture
def facts():
    many = [rec(f"IT-PA1{i:03d}", f"Via {i}", f"901{33 + i % 5}", lat=38.1 + i / 1000) for i in range(40)]
    many += [rec("IT-PA9001", "Via X 1", lat=38.5, lon=13.5), rec("IT-PA9002", "Via Y 2", lat=38.5, lon=13.5),
             rec("IT-PA9003", "Via Z 3", lat=38.5, lon=13.5)]
    return F.facts(many + [rec("IT-PA0017", cap="00017")])


COMUNE, POINTS = "Q2656", {"Q2656": (38.11, 13.36)}


def st(value, rank="normal"):
    return {"value": value, "rank": rank}


def by_prop(rows):
    return {r.prop: r for r in rows}


def test_placeholder_cap_is_rejected_with_address(facts):
    rows = by_prop(F.fill("Q1", {}, rec(cap="00017"), COMUNE, facts, {}, POINTS))
    assert rows["P281"].status == rows["P6375"].status == "bericht"
    assert "Provinz PA" in rows["P281"].note
    assert rows["P625"].status == rows["P131"].status == "neu"


def test_generic_cap_only_for_review(facts):
    assert F.cap_check(rec(cap="90100"), facts)[0] == "90100"
    assert by_prop(F.fill("Q1", {}, rec(cap="90100"), COMUNE, facts, {}, POINTS))["P281"].status == "pruefen"
    # Stadt ohne Zonen-PLZ: 90100 wäre dort regulär
    assert F.cap_check(rec(cap="90100", istat="082001"), facts) == ("90100", "")


def test_complete_fill_and_command(facts):
    rows = by_prop(F.fill("Q1", {}, rec(), COMUNE, facts, {}, POINTS))
    assert {r.status for r in rows.values()} == {"neu"}
    assert rows["P6375"].value == 'it:"Via Roma 1, 90133 Palermo"'
    assert F.command(rows["P281"], "2026-12-21") == \
        'Q1\tP281\t"90133"\tS248\tQ19753501\tS791\t"IT-PA0001"\tS813\t+2026-12-21T00:00:00Z/11'


def test_existing_values_stay_untouched(facts):
    claims = {"P131": [st(COMUNE)], "P281": [st("90133")], "P6375": [st({"text": "x", "language": "it"})],
              "P625": [st({"latitude": 38.11, "longitude": 13.36})]}
    assert F.fill("Q1", claims, rec(), COMUNE, facts, {}, POINTS) == []


def test_conflict_with_wikidata_holds(facts):
    other = {"P131": [st("Q999")]}
    rows = F.fill("Q1", other, rec(), COMUNE, facts, {}, POINTS)
    assert rows and {r.status for r in rows} == {"pruefen"}
    # feiner als das Comune (Ortsteil) ist kein Widerspruch
    assert {r.status for r in F.fill("Q1", other, rec(), COMUNE, facts, {"Q999": {COMUNE}}, POINTS)} == {"neu"}


def test_deprecated_value_is_not_proposed_again(facts):
    rows = by_prop(F.fill("Q1", {"P281": [st("90133", "deprecated")]}, rec(), COMUNE, facts, {}, POINTS))
    assert rows["P281"].status == "bericht"


def test_coordinates_far_or_shared(facts):
    far = by_prop(F.fill("Q1", {}, rec(lat=45.0, lon=9.0), COMUNE, facts, {}, POINTS))["P625"]
    assert far.status == "pruefen" and "km vom Comune" in far.note
    # 38.5/13.5 liegt > 25 km weg; Comune-Punkt daneben setzen, damit nur die Mehrfachnutzung greift
    shared = by_prop(F.fill("Q1", {}, rec(lat=38.5, lon=13.5), COMUNE, facts, {}, {COMUNE: (38.5, 13.5)}))["P625"]
    assert shared.status == "pruefen" and "3 verschiedene Adressen" in shared.note


def test_urls_are_split():
    assert F.urls_of(rec(websites=["https://a.it/x; https://a.it/", "www.b.it"])) == \
        ["https://a.it/x", "https://a.it/", "www.b.it"]


def prop(value, title=""):
    return W.Proposal("Q1", "x", W.NEU, value, title=title, sources=[W.SourceUrl("iccu", "IT-1", value)])


def test_websites_tightened():
    f = F.facts([rec("IT-1", websites=["https://polo.it/"]), rec("IT-2", websites=["http://www.polo.it"])])
    shared, owner, own = prop("https://polo.it/"), prop("https://www.liceo.it/", "Liceo X"), prop("https://x.it/", "Biblioteca X")
    for p in (shared, owner, own):
        F.tighten(p, f)
    assert (shared.status, owner.status, own.status) == (W.GETEILT, W.PRUEFEN, W.NEU)


def test_italian_municipal_homepage():
    assert W.registrable("www.comune.atella.pz.it") == "atella.pz.it"
    assert W.municipal_homepage("https://www.comune.atella.pz.it/", ["Atella"])
    assert W.registrable("www.bibliodonnafrau.org") == "bibliodonnafrau.org"


def test_iccu_falls_back_to_local_dump(tmp_path, monkeypatch):
    import json
    import os
    import types
    import zipfile

    import requests

    from glamsync import config
    from glamsync.sources import registry as R

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    path = tmp_path / "iccu_biblioteche.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("biblioteche.json", json.dumps({"biblioteche": [{"codici-identificativi": {"isil": "IT-RM0001"}}]}))
    os.utime(path, (1_765_100_000, 1_765_100_000))  # älter als ein Tag

    def down(*a, **k):
        raise requests.ConnectTimeout("weg")

    client = types.SimpleNamespace(use_cache=True, session=types.SimpleNamespace(get=down))
    assert [r.value for r in R.fetch_iccu(client)] == ["IT-RM0001"]
    assert R.iccu_date() == "2025-12-07"
    client.use_cache = False
    with pytest.raises(requests.ConnectTimeout):
        R.fetch_iccu(client)


@pytest.mark.parametrize("url,title,status", [
    ("https://www.beweb.chiesacattolica.it/istituticulturali/istituto/302/Biblioteca", "Biblioteca X", W.PRUEFEN),
    ("https://opac.uniroma1.it/SebinaOpacRMS/library/RMSTI", "Biblioteca X", W.PRUEFEN),
    ("https://www.associazione.it/", "Archivio storico", W.PRUEFEN),
    ("https://biblio.bz.it/falzes", "Öffentliche Bibliothek", W.NEU),
])
def test_directory_entries_only_for_review(url, title, status):
    p = prop(url, title)
    F.tighten(p, F.facts([]))
    assert p.status == status


def test_italian_challenge_page_is_unclear():
    from glamsync.sources.linkcheck import Check

    assert W.url_state(Check("https://x.it", 200, "https://x.it/", title="Verifica in corso… / Checking…"))[0] == W.UNKLAR


# --- LIBRIS (Schweden) ------------------------------------------------------------------------
def se(sigel="Gbg", street="Götaplatsen 3", cap="412 56", city="Göteborg", kommun="1480", lat=57.697, lon=11.98,
       alive=True, country="SE", websites=()):
    return RegistryRecord("libris", "P13421", sigel, "Stadsbiblioteket Göteborg", city=city, country=country,
                          websites=list(websites), lat=lat, lon=lon, street=street, postal_code=cap, site_city=city,
                          extra={"kommun": kommun, "alive": alive})


@pytest.fixture
def se_facts():
    return F.facts([se(f"G{i}", f"Gata {i}", f"41{i % 9} 0{i % 7}", lat=57.6 + i / 1000) for i in range(30)], F.LIBRIS)


def test_swedish_postcode_normalised():
    assert F._cap_se("41256") == F._cap_se("412\xa056") == F._cap_se("412 56") == "412 56"
    assert F._cap_se("LV-1010") is None and F._cap_se("4125") is None


def test_libris_fill_and_command(se_facts):
    rows = by_prop(F.fill("Q1", {}, se(cap="41256"), "Q25287", se_facts, {}, {"Q25287": (57.7, 11.97)}, src=F.LIBRIS))
    assert {r.status for r in rows.values()} == {"neu"}
    assert rows["P281"].value == '"412 56"'
    assert rows["P6375"].value == 'sv:"Götaplatsen 3, 412 56 Göteborg"'
    assert F.command(rows["P281"], "2026-12-22", F.LIBRIS) == \
        'Q1\tP281\t"412 56"\tS248\tQ55502519\tS13421\t"Gbg"\tS813\t+2026-12-22T00:00:00Z/11'


def test_libris_postcode_of_other_region_rejected(se_facts):
    cap, note = F.cap_check(se(cap="981 31"), se_facts, F.LIBRIS)
    assert cap == "" and "Kommun 1480" in note


def test_libris_existing_postcode_with_nbsp_is_no_conflict(se_facts):
    rows = F.fill("Q1", {"P281": [st("412\xa056")]}, se(), "Q25287", se_facts, {}, {"Q25287": (57.7, 11.97)},
                  src=F.LIBRIS)
    assert "P281" not in by_prop(rows) and {r.status for r in rows} == {"neu"}


def test_libris_wider_distance_check(se_facts):
    # 40 km vom Kommun-Punkt: in Schweden noch plausibel (ICCU: 25 km)
    row = by_prop(F.fill("Q1", {}, se(lat=58.057), "Q25287", se_facts, {}, {"Q25287": (57.697, 11.98)},
                         src=F.LIBRIS))["P625"]
    assert row.status == "neu"


def test_libris_unusable_records():
    assert F.unusable(F.LIBRIS, se(country="NO")) == F.ANDERES_LAND
    assert F.unusable(F.LIBRIS, se(alive=False)) == F.NICHT_AKTIV
    assert F.unusable(F.LIBRIS, se()) == ""


def test_postbox_or_name_instead_of_street(se_facts):
    pts = {"Q25287": (57.7, 11.97)}
    for street in ("Box 5306", "Karlstads stadsbibliotek", "Kristinehamns kommun, 1 B", "20."):
        rows = by_prop(F.fill("Q1", {}, se(street=street), "Q25287", se_facts, {}, pts, src=F.LIBRIS))
        assert rows["P6375"].status == rows["P281"].status == "bericht"
    # Straße ohne Hausnummer: Adresse nur prüfen, PLZ direkt
    rows = by_prop(F.fill("Q1", {}, se(street="Skolgatan"), "Q25287", se_facts, {}, pts, src=F.LIBRIS))
    assert rows["P6375"].status == "pruefen" and rows["P281"].status == "neu"
    # Italien: Piazza ohne Hausnummer bleibt zulässig, Casella postale nicht
    assert F.street_problem(rec(street="Piazza Duomo")) == ""
    assert F.street_problem(rec(street="Casella postale 12"))
