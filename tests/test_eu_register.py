"""Tests für ICCU (Anagrafe delle biblioteche italiane), LIBRIS und Archives Portal Europe ohne Netz."""

from glamsync.neuanlage import (
    ape_candidate_block,
    iccu_create_block,
    iccu_new_items,
    iccu_secondary,
    libris_create_block,
    libris_new_items,
    mnm_rows,
)
from glamsync.normalize import compare_key, normalize
from glamsync.registry import (
    KEIN_TREFFER,
    KONFLIKT,
    MEHRDEUTIG,
    SCHWACH,
    SICHER,
    RegistryMatch,
    mark_by_key,
    mark_outside_pool,
)
from glamsync.sources.registry import parse_ape, parse_iccu, parse_libris

DATE = "2026-12-07"


def iccu_json(isil="IT-AG0001", name="Biblioteca Pirro Marconi", comune="Agrigento", istat="084001",
              stato=None, tipo="Specializzata", acnp=None, rism=None, cei=None, urls=("www.example.it",)):
    return {
        "codici-identificativi": {"isil": isil, "acnp": acnp, "cei": cei, "cmbs": None, "rism": rism, "sbn": "AGR27"},
        "denominazioni": {"ufficiale": name, "precedenti": ["Biblioteca della Soprintendenza"], "alternative": []},
        "indirizzo": {"via-piazza": "Contrada S. Nicola", "frazione": None, "cap": "92100",
                      "comune": {"nome": comune, "istat": istat},
                      "provincia": {"nome": comune, "istat": "084", "sigla": "AG"}, "regione": "SICILIA",
                      "coordinate": [37.3361677, 13.5880717]},
        "contatti": [{"tipo": "Telefono", "valore": "+39 0922595830", "note": None}]
                    + [{"tipo": "Url", "valore": u, "note": None} for u in urls],
        "tipologia-funzionale": tipo, "tipologia-amministrativa": "Regione",
        "ente": "Regione siciliana", "stato-registrazione": stato,
    }


def iccu(**kw):
    return parse_iccu({"biblioteche": [iccu_json(**kw)]})[0]


def test_parse_iccu():
    r = iccu(acnp="AG001", rism="I-AG", cei="CEI659B00001")
    assert (r.source, r.prop, r.value, r.country) == ("iccu", "P791", "IT-AG0001", "IT")
    assert r.name == "Biblioteca Pirro Marconi" and r.alt_names == ["Biblioteca della Soprintendenza"]
    assert (r.city, r.postal_code, r.street) == ("Agrigento", "92100", "Contrada S. Nicola")
    assert (r.lat, r.lon) == (37.3361677, 13.5880717)
    assert r.websites == ["www.example.it"]
    assert r.url == "https://anagrafe.iccu.sbn.it/isil/IT-AG0001"
    assert r.extra["istat"] == "084001" and r.extra["provincia"] == "AG"
    assert iccu_secondary(r) == {"P10667": "AG001", "P11550": "I-AG", "P8199": "CEI659B00001"}


def test_iccu_secondary_skips_cei_archive_codes():
    assert iccu_secondary(iccu(cei="CEI659A00001")) == {}


def test_parse_ape():
    pages = [{"totalResults": 3, "institutes": [
        {"id": 1, "name": "Stadtarchiv Bonn", "country": "Germany", "repositoryCode": "DE-Bo133"},
        {"id": 2, "name": "Ohne Code", "country": "Germany", "repositoryCode": ""},
        {"id": 3, "name": "Archives départementales", "country": "France", "repositoryCode": "FR-AD075"},
    ]}, {"totalResults": 3, "institutes": [
        {"id": 1, "name": "Stadtarchiv Bonn", "country": "Germany", "repositoryCode": "DE-Bo133"},
    ]}]
    recs = parse_ape(pages)
    assert [r.value for r in recs] == ["DE-Bo133", "FR-AD075"]
    assert recs[0].prop == "P7764" and recs[0].country == "Germany" and recs[0].extra["isil"] == "DE-Bo133"
    assert recs[0].url.endswith("/code/DE-Bo133")


def test_p7764_compare_ignores_case():
    assert compare_key("P7764", "DE-Bo133") == compare_key("P7764", "DE-BO133")


def m(rec, status=KEIN_TREFFER, qids=None):
    return RegistryMatch(rec, status, list(qids or []))


def test_mark_by_key():
    a, b, c, d = (m(iccu(isil=f"IT-AG000{i}")) for i in range(1, 5))
    e, f = m(iccu(isil="IT-AG0005")), m(iccu(isil="IT-AG0006"))
    hits = {"IT-AG0001": ["Q1"], "IT-AG0002": ["Q2"], "IT-AG0003": ["Q3", "Q4"],
            "IT-AG0005": ["Q5"], "IT-AG0006": ["Q5"]}
    n = mark_by_key([a, b, c, d, e, f], hits, {"Q2": ["IT-XX0001"]}, "P791", "ACNP")
    assert n == 1
    assert (a.status, a.qids) == (SICHER, ["Q1"])
    assert b.status == KONFLIKT
    assert c.status == MEHRDEUTIG
    assert d.status == KEIN_TREFFER
    assert e.status == f.status == KEIN_TREFFER  # zwei Einträge auf dasselbe Item → unverändert


def test_mark_outside_pool():
    a, b = m(iccu(isil="IT-AG0001")), m(iccu(isil="IT-AG0002"), status=SICHER, qids=["Q9"])
    assert mark_outside_pool([a, b], {"IT-AG0001": ["Q7"], "IT-AG0002": ["Q8"]}) == 1
    assert (a.status, a.qids) == (SCHWACH, ["Q7"]) and b.status == SICHER


def test_iccu_create_block():
    block = iccu_create_block(iccu(acnp="AG001"), "Q13", DATE)
    assert block[0].startswith("## IT-AG0001 · Biblioteca Pirro Marconi · Agrigento (AG) · Specializzata")
    assert all(line.startswith("#") for line in block)
    ref = f"|S248|Q19753501|S813|+{DATE}T00:00:00Z/11"
    assert "#CREATE" in block
    assert '#LAST|Lit|"Biblioteca Pirro Marconi"' in block
    assert '#LAST|Dit|"biblioteca specializzata ad Agrigento"' in block
    assert '#LAST|Dde|"Fachbibliothek in Agrigento, Italien"' in block
    assert f"#LAST|P31|Q385994{ref}" in block
    assert "#LAST|P17|Q38" in block
    assert f"#LAST|P131|Q13{ref}" in block
    assert f"#LAST|P625|@37.3361677/13.5880717{ref}" in block
    assert f'#LAST|P6375|it:"Contrada S. Nicola, 92100 Agrigento"{ref}' in block
    assert f'#LAST|P791|"IT-AG0001"{ref}' in block
    assert f'#LAST|P10667|"AG001"{ref}' in block
    assert f'#LAST|P856|"http://www.example.it"{ref}' in block


def test_iccu_create_block_without_unique_website():
    block = iccu_create_block(iccu(urls=("a.it", "b.it")), None, DATE)
    assert not any("P856" in line or "P131" in line for line in block)


def test_iccu_new_items_filters():
    ok = m(iccu(isil="IT-RM0001", name="Biblioteca A", comune="Roma", istat="058091"))
    closed = m(iccu(isil="IT-RM0002", name="Biblioteca B", comune="Roma", istat="058091",
                    stato="Biblioteca non più esistente"))
    twin1 = m(iccu(isil="IT-RM0003", name="Biblioteca comunale", comune="Roma", istat="058091"))
    twin2 = m(iccu(isil="IT-RM0004", name="Biblioteca Comunale", comune="Roma", istat="058091"))
    found = m(iccu(isil="IT-RM0005", name="Biblioteca C", comune="Roma", istat="058091"), status=SCHWACH)
    groups, stats = iccu_new_items([ok, closed, twin1, twin2, found], {"058091": ["Q220"]}, DATE)
    assert len(groups) == 1 and "IT-RM0001" in groups[0][0]
    assert '#LAST|Dit|"biblioteca specializzata a Roma"' in groups[0]
    assert stats["vorgeschlagen"] == 1
    assert stats["nicht aktiv (Status der Anagrafe)"] == 1
    assert stats["gleicher Name im selben Comune"] == 2


def test_mnm_rows():
    lib = m(iccu(isil="IT-RM0001", stato="Temporaneamente chiusa"))
    other = m(iccu(isil="IT-RM0002", stato="Altri istituti collegati ad attività dell'ICCU"))
    rows = mnm_rows([lib, other, m(iccu(isil="IT-RM0003"), status=SICHER)], "iccu")
    assert [r["id"] for r in rows] == ["IT-RM0001"]
    assert rows[0]["type"] == "Q7075" and "Temporaneamente chiusa" in rows[0]["description"]
    ape = parse_ape([{"institutes": [{"id": 1, "name": "Stadtarchiv Bonn", "country": "Germany",
                                      "repositoryCode": "DE-Bo133"}]}])[0]
    row = mnm_rows([m(ape)], "ape")[0]
    assert row == {"id": "DE-Bo133", "name": "Stadtarchiv Bonn", "description": "Germany; ISIL DE-Bo133",
                   "url": ape.url, "type": "Q166118"}


def test_ape_candidate_block():
    ape = parse_ape([{"institutes": [{"id": 1, "name": "Stadtarchiv Bonn", "country": "Germany",
                                      "repositoryCode": "DE-Bo133"}]}])[0]
    block = ape_candidate_block(RegistryMatch(ape, SCHWACH, ["Q1"], "gleicher Name"), DATE)
    assert block[0].startswith("## DE-Bo133 · Stadtarchiv Bonn · Germany")
    assert block[1] == f'#Q1|P7764|"DE-Bo133"|S248|Q15427386|S813|+{DATE}T00:00:00Z/11'


# --- LIBRIS ---------------------------------------------------------------------------
def libris_json(sigel="Bast", name="Båstads bibliotek", lib_type="folkskolbib", typ="library", kommun="1278",
                country="se", url="https://bibliotekfh.se/", lat=56.426198, lon=12.8482903):
    return {
        "sigel": sigel, "name": name, "alt_name": "Båstads kommunbibliotek", "type": typ,
        "library_type": lib_type, "library_subtype": "kommunbib", "municipality_code": kommun,
        "country_code": country, "url": url, "latitude": lat, "longitude": lon, "alive": True,
        "county": "LM", "sigel_old": "Båst", "sigel_new": None, "organisation": {"name": "Familjen Helsingborg"},
        "address": [
            {"address_type": "gen", "street": "Vångavägen 9", "zip_code": "269 31", "city": "Båstad",
             "email": "bastad.bibliotek@bastad.se"},
            {"address_type": "vis", "street": "Lyckan 7, Båstad", "zip_code": "", "city": ""},
            {"address_type": "stat", "street": "Vångavägen 9", "zip_code": None, "city": "Båstad"},
        ],
    }


def libris(**kw):
    return parse_libris([libris_json(**kw)])[0]


def test_parse_libris():
    r = libris()
    assert (r.source, r.prop, r.value, r.country) == ("libris", "P13421", "Bast", "SE")
    assert r.name == "Båstads bibliotek" and r.alt_names == ["Båstads kommunbibliotek"]
    # Ort aus der ersten Adresse mit Ort (Besuch leer → Statistik), Anschrift aus der ersten vollständigen
    assert r.city == "Båstad"
    assert (r.street, r.postal_code, r.site_city) == ("Vångavägen 9", "269 31", "Båstad")
    assert (r.lat, r.lon) == (56.426198, 12.8482903) and r.websites == ["https://bibliotekfh.se/"]
    assert r.url == "https://biblioteksdatabasen.libris.kb.se/library/Bast/"
    assert r.extra["kommun"] == "1278" and r.extra["bibliotekstyp"] == "folkskolbib"
    assert libris(kommun="1").extra["kommun"] == ""
    assert libris(lat=0, lon=0).lat is None


def test_p13421_compare_ignores_case():
    assert compare_key("P13421", "Bast") == compare_key("P13421", "BAST")


def test_normalize_sigel_and_ape():
    assert normalize("P13421", " Båst ") == "Båst" and normalize("P13421", "8crj") == "8crj"
    assert normalize("P13421", "B st") is None and normalize("P13421", "") is None
    assert normalize("P7764", "DE-Bo133") == "DE-Bo133" and normalize("P7764", "a b") is None


def test_libris_create_block():
    block = libris_create_block(libris(), "Q501", DATE)
    ref = f"|S248|Q55502519|S813|+{DATE}T00:00:00Z/11"
    assert block[0].startswith("## Bast · Båstads bibliotek · Båstad · folkskolbib")
    assert all(line.startswith("#") for line in block)
    assert '#LAST|Lsv|"Båstads bibliotek"' in block
    assert '#LAST|Dsv|"folkbibliotek i Båstad"' in block
    assert '#LAST|Dde|"öffentliche Bibliothek in Båstad, Schweden"' in block
    assert f"#LAST|P31|Q28564{ref}" in block and "#LAST|P17|Q34" in block
    assert f"#LAST|P131|Q501{ref}" in block
    assert f'#LAST|P6375|sv:"Vångavägen 9, 269 31 Båstad"{ref}' in block
    assert f'#LAST|P13421|"Bast"{ref}' in block
    assert f'#LAST|P856|"https://bibliotekfh.se/"{ref}' in block
    bus = libris_create_block(libris(name="Lycksele bokbuss"), None, DATE)
    assert f"#LAST|P31|Q65770401{ref}" in bus and not any("P131" in x for x in bus)


def test_libris_new_items_filters():
    ok = m(libris(sigel="A1", name="Biblioteket A"))
    firm = m(libris(sigel="A2", name="ABB AB", lib_type="busbib"))
    bib = m(libris(sigel="A3", name="Svensk bibliografi", typ="bibliography", lib_type=None))
    test = m(libris(sigel="A4", name="Axiell test sigel", lib_type="skolbib"))
    norway = m(libris(sigel="A5", name="Østre Toten folkbibliotek", country="no"))
    twin1, twin2 = m(libris(sigel="A6", name="Skolbiblioteket")), m(libris(sigel="A7", name="skolbiblioteket"))
    groups, stats = libris_new_items([ok, firm, bib, test, norway, twin1, twin2], {"1278": ["Q501"]}, DATE)
    assert len(groups) == 1 and groups[0][0].startswith("## A1 ")
    assert stats["vorgeschlagen"] == 1 and stats["nicht in Schweden"] == 1
    assert stats["keine Bibliothek (Bibliografie, Verlag, Testsigel)"] == 2
    assert stats["gleicher Name in derselben Kommun"] == 2
    rows = mnm_rows([ok, firm, bib, test, norway], "libris")
    assert [r["id"] for r in rows] == ["A1", "A2"]  # Firmenbibliothek nur in Mix'n'match
    assert rows[0]["description"] == "Båstad; folkskolbib; Familjen Helsingborg"
