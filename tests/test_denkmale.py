from glamsync import denkmale as D
from glamsync import geo
from glamsync.sources import denkmalatlas, osm, wplisten
from glamsync.sources.denkmalatlas import Monument

# gekürzt aus /viewer/metsresolver?id=a8f01f66-71ef-479e-80ce-a156891021bd (Jüdischer Friedhof Wolfenbüttel)
XML = """<?xml version="1.0" encoding="UTF-8"?>
<monument xmlns="http://denkxweb.de/">
  <uuid>a8f01f66-71ef-479e-80ce-a156891021bd</uuid>
  <fylrId>61425084</fylrId>
  <adabwebId>33874102</adabwebId>
  <district>Wolfenbüttel</district>
  <jointCommunity>Wolfenbüttel, Stadt</jointCommunity>
  <municipality>Wolfenbüttel</municipality>
  <area>Wolfenbüttel</area>
  <addresses><address>Am Jahnstein</address></addresses>
  <name>Jüdischer Friedhof Wolfenbüttel</name>
  <reason>Begründungstext (CC BY-SA) – darf nicht übernommen werden</reason>
  <bukCategory>Grünanlage</bukCategory>
  <relevance>Geschichtliche Bedeutung, Städtebauliche Bedeutung, Wissenschaftliche Bedeutung</relevance>
  <legalState>Einzeldenkmal (gemäß § 3 Abs. 2 NDSchG)</legalState>
  <buildingType>Friedhof</buildingType>
  <datingFrom>1742</datingFrom>
  <groups><group><gId>61422378</gId><fId>61425084</fId><buildingType>Jüdischer Friedhof</buildingType>
    <linkDda url="90fab807-14c0-4ea9-ac6c-0850c8f5b1e7" /></group></groups>
  <geoReference>
    <position><gml:Point xmlns:gml="http://www.opengis.net/gml/3.2" srsName="http://www.opengis.net/def/crs/epsg/0/25832">
      <gml:pos>606106.85135 5780565.8451499995</gml:pos></gml:Point></position>
    <surface><gml:MultiSurface xmlns:gml="http://www.opengis.net/gml/3.2"><gml:surfaceMember><gml:Polygon><gml:exterior><gml:LinearRing>
      <gml:posList>606063.1685 5780546.4635 606100.3642 5780579.9495 606126.1643 5780607.0283 606150.5342 5780575.8205 606133.7106 5780560.0071 606122.885 5780561.5666 606111.6293 5780549.8815 606106.7812 5780548.3222 606081.7008 5780524.662 606063.1685 5780546.4635</gml:posList>
    </gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember></gml:MultiSurface></surface>
  </geoReference>
</monument>"""

WIKI = """{{Denkmalliste Niedersachsen Tabellenkopf|Gemeinde=Wolfenbüttel}}
=== Jüdischer Friedhof Wolfenbüttel ===
* ID 33862455 [https://denkmalatlas.niedersachsen.de/viewer/metadata/33862455/1/-/]
{{Denkmalliste Niedersachsen Tabellenzeile
| ID = 33874102
| Name = Friedhof
| Artikel = Jüdischer Friedhof (Wolfenbüttel)
| Adresse = Am Jahnstein
| NS = 52.165386
| EW = 10.551343
| Bild = Juedischer Friedhof Wolfenbuettel-Eingangstor-DSC00741.JPG
| Commonscat = Jüdischer Friedhof (Wolfenbüttel)
| Wikidata    = Q2737738
}}
{{Denkmalliste Niedersachsen Tabellenzeile
| ID           = 33887236
| Name         = Grabmal
| Artikel      =
| Adresse      = Am Jahnstein
| NS           = 52.165386
| EW           = 10.551343
| Bild         =
| Commonscat   =
}}
{{Denkmalliste Niedersachsen Tabellenzeile
| ID =
| Name = ohne ID
}}"""

TYPES = {"friedhof": {"qid": "Q39614", "de": "Friedhof"}, "wohnhaus": {"qid": "Q11755880", "de": "Wohnhaus"}}


def test_utm_conversion():
    lat, lon = geo.utm32_to_wgs84(606106.85135, 5780565.84515)
    # Gegenrechnung mit der Krüger-Reihe (mm-genau): 52.16536816, 10.55137788
    assert geo.distance_m((lat, lon), (52.16536816, 10.55137788)) < 0.1
    assert geo.distance_m((lat, lon), (52.165386, 10.551343)) < 5  # Wert der Wikipedia-Liste
    assert geo.utm32_to_wgs84(500000, 5780000)[1] == 9.0


def test_parse_denkxweb_reads_cc0_fields_only():
    m = denkmalatlas.parse_denkxweb(XML)
    assert m.adabweb_id == "33874102" and m.uuid.startswith("a8f01f66")
    assert m.addresses == ["Am Jahnstein"] and m.building_type == "Friedhof"
    assert m.relevance == ["Geschichtliche Bedeutung", "Städtebauliche Bedeutung", "Wissenschaftliche Bedeutung"]
    assert m.group_uuids == ["90fab807-14c0-4ea9-ac6c-0850c8f5b1e7"] and not m.is_group
    assert m.point and len(m.surface) == 1 and len(m.surface[0]) == 10
    assert geo.in_surface(m.point, m.surface)
    assert "Begründung" not in repr(m)


def test_parse_denkxweb_rejects_garbage():
    assert denkmalatlas.parse_denkxweb("<html>Fehler</html>") is None
    assert denkmalatlas.parse_denkxweb("kein xml") is None


def test_wikipedia_rows_and_groups():
    rows = wplisten.parse_rows(WIKI, "Liste")
    assert [r.id for r in rows] == ["33874102", "33887236", ""]  # ohne ID: Zuordnung über die Anschrift
    assert rows[0].wikidata == "Q2737738" and rows[0].artikel == "Jüdischer Friedhof (Wolfenbüttel)"
    assert rows[1].artikel == "" and rows[1].lat == 52.165386
    assert wplisten.parse_group_ids(WIKI) == ["33862455"]


def test_list_pages_from_navbox():
    nav = "[[Liste der Baudenkmale in Wolfenbüttel-Atzum|Atzum]] [[Baudenkmalensemble Freiheit|Freiheit]] [[Wolfenbüttel]]"
    assert wplisten.list_pages(nav, "Wolfenbüttel") == ["Liste der Baudenkmale in Wolfenbüttel",
                                                         "Liste der Kulturdenkmale in Wolfenbüttel",
                                                         "Liste der Baudenkmale in Wolfenbüttel-Atzum",
                                                         "Baudenkmalensemble Freiheit"]
    # Braunschweig: Übersicht „Liste der Kulturdenkmale in …“ verlinkt Teillisten je Stadtbezirk
    over = ("[[Liste der Kulturdenkmale im Stadtbezirk Broitzem]] [[Liste der beweglichen Denkmale in Braunschweig]] "
            "[[Liste der Baudenkmale in Niedersachsen]]")
    assert wplisten.list_pages(over, "Braunschweig")[2:] == ["Liste der Kulturdenkmale im Stadtbezirk Broitzem"]


def test_osm_links():
    d = {"elements": [{"type": "node", "id": 1, "lat": 52.1, "lon": 10.5,
                       "tags": {"heritage:ref": "33879890", "wikidata": "Q124359472"}},
                      {"type": "way", "id": 2, "center": {"lat": 52.1, "lon": 10.5}, "tags": {"ref:nld": "1;2", "wikidata": "Q5"}},
                      {"type": "way", "id": 3, "tags": {"heritage:ref": "3", "wikidata": "x"}},
                      {"type": "area", "id": 4, "tags": {}}]}
    objs = osm.parse_objects(d)
    assert [(o.type, o.prop, o.center is not None) for o in objs] == [("node", "P11693", True), ("way", "P10689", True),
                                                                      ("way", "P10689", False)]
    assert osm.parse_links(objs) == {"33879890": "Q124359472", "1": "Q5", "2": "Q5"}


def _osm(typ, oid, center=None, **tags):
    return osm.OsmObject(typ, oid, {k.replace("_", ":"): v for k, v in tags.items()}, center)


def test_osm_matches():
    mons = {"1": _mon("1", "Wohnhaus", (52.1601, 10.5301), ["Kornmarkt 5"], surface=[SQUARE]),
            "2": _mon("2", "Kirche", (52.17, 10.54)),
            "3": _mon("3", "Wohnhaus", (52.1601, 10.5301), ["Kornmarkt 7"], surface=[SQUARE])}
    objs = [_osm("way", "10", (52.16010, 10.53010), addr_street="Kornmarkt", addr_housenumber="5"),
            _osm("way", "11", (52.16015, 10.53015), addr_street="Kornmarkt", addr_housenumber="7"),
            _osm("way", "12", (52.16015, 10.53015), addr_street="Kornmarkt", addr_housenumber="7"),  # zwei → keiner
            _osm("relation", "20", None, heritage_ref="2", wikidata="Q2"),
            _osm("node", "30", None, wikidata="Q9"), _osm("node", "31", None, wikidata="Q8"),
            _osm("node", "32", None, wikidata="Q8")]
    item_osm, mon_osm = osm_matches_call(objs, mons, {"Q2", "Q8", "Q9"})
    assert {k: v.id for k, v in item_osm.items()} == {"Q2": "20", "Q9": "30"}  # Q8 doppelt → keines
    assert {k: v.id for k, v in mon_osm.items()} == {"1": "10", "2": "20"}


def osm_matches_call(objs, mons, qids):
    return D.osm_matches(objs, mons, qids)


def test_proposal_osm_line_only_without_osm_id():
    mon = _mon("1", "Wohnhaus", (52.1601, 10.5301), ["Kornmarkt 5"], surface=[SQUARE])
    o = _osm("way", "10", (52.1601, 10.5301))
    m = D.Match("1", "sicher", "Q1", "flaeche")
    args = ({"1": mon}, None, {}, TYPES, {}, "Q4122", "Wolfenbüttel", {}, "2026-12-20", {}, {"1": o})
    p = D.proposals([m], args[0], {"Q1": _item("Q1", "Kornmarkt 5", (52.1601, 10.5301))}, *args[2:])[0]
    assert p.lines["P10689"] == ['Q1|P10689|"10"']
    p = D.proposals([m], args[0], {"Q1": _item("Q1", "Kornmarkt 5", (52.1601, 10.5301), P11693=["5"])}, *args[2:])[0]
    assert "P10689" not in p.lines
    o.tags["wikidata"] = "Q99"  # OSM-Objekt gehört zu einem anderen Item
    p = D.proposals([m], args[0], {"Q1": _item("Q1", "Kornmarkt 5", (52.1601, 10.5301))}, *args[2:])[0]
    assert "P10689" not in p.lines


def test_osm_for_items():
    items = {"Q1": _item("Q1", "Schule", (52.16, 10.53)), "Q2": _item("Q2", "Museum", (52.16, 10.53), P10689=["1"]),
             "Q3": _item("Q3", "Fern", (52.20, 10.53)), "Q4": _item("Q4", "Denkmal", (52.16, 10.53))}
    item_osm = {q: _osm("node", q[1:], (52.1601, 10.5301), wikidata=q) for q in items}
    assert D.osm_for_items(items, item_osm, {"Q4"}) == ['Q1|P11693|"1"']


def test_deferred_types():
    types = {"wohnhaus": {"qid": "Q11755880", "de": "Wohnhaus", "zurueckstellen": True}, **{k: v for k, v in TYPES.items() if k != "wohnhaus"}}
    assert D.deferred(_mon("1", "Wohnhaus", None), types, False)
    assert not D.deferred(_mon("1", "Wohnhaus", None), types, True)  # mit Artikel
    assert not D.deferred(_mon("1", "Friedhof", None, btype="Friedhof"), types, False)


def test_create_block_osm():
    mon = _mon("1", "Wohnhaus", (52.16, 10.53), ["Kornmarkt 5"])
    b = D.create_block(mon, None, TYPES, "Q4122", "Wolfenbüttel", "Wolfenbüttel", {}, "", "2026-12-20", False, "",
                       _osm("way", "10"))
    assert '#LAST|P10689|"10"' in b
    b = D.create_block(mon, None, TYPES, "Q4122", "Wolfenbüttel", "Wolfenbüttel", {}, "", "2026-12-20", False, "",
                       _osm("way", "10", wikidata="Q5"))
    assert not any("P10689" in x for x in b[1:]) and "verweist auf Q5" in b[0]


def test_address_tolerates_spelling():
    mon = _mon("1", "Wohnhaus", None, ["Reichstraße 3"])
    assert D.address_hit(mon, _item("Q1", "Haus Reichsstraße 3", None))
    assert not D.address_hit(mon, _item("Q1", "Haus Reichsstraße 5", None))
    assert not D.address_hit(mon, _item("Q1", "Lange Straße 3", None))


def test_address_value_needs_house_number():
    assert D.address_value(_mon("1", "x", None, ["Kornmarkt 5"]), "Wolfenbüttel") == "Kornmarkt 5, Wolfenbüttel"
    assert D.address_value(_mon("1", "x", None, ["Harztorwall"]), "Wolfenbüttel") == ""
    assert D.address_value(_mon("1", "x", None, ["B 4"]), "Wolfenbüttel") == ""
    assert D.address_value(_mon("1", "x", None, ["Schloßplatz 8 a"]), "Wolfenbüttel") == "Schloßplatz 8 a, Wolfenbüttel"


def test_article_link_far_and_other_name_is_check():
    mons = {"1": _mon("1", "Pächterwohnhaus", (52.2000, 10.5000), ["Braunschweiger Straße 1"])}
    items = {"Q9": _item("Q9", "Schloss Salzdahlum", (52.2025, 10.5000))}  # ~280 m
    m = D.match(mons, {}, items, {}, {"1": {"Q9": "artikel"}}, TYPES, "Wolfenbüttel")[0]
    assert m.status == "pruefen" and "Artikel-Link" in m.reasons[0]
    m = D.match(mons, {}, items, {}, {"1": {"Q9": "liste"}}, TYPES, "Wolfenbüttel")[0]
    assert m.status == "sicher"  # Wikidata= in der Liste ist eine ausdrückliche Angabe


def test_place_names_do_not_count():
    it = _item("Q9", "Schloss Salzdahlum", None)
    assert not D.name_hit("Pächterwohnhaus Dom. Salzdahlum", it, TYPES, {"salzdahlum"})[0]
    it = _item("Q9", "Jüdischer Friedhof (Wolfenbüttel)", None)
    assert D.name_hit("Jüdischer Friedhof Wolfenbüttel", it, TYPES, {"wolfenbüttel"})[0]


def test_open_space_in_surface_is_check():
    mons = {"1": _mon("1", "Gut Linden", (52.1601, 10.5301), ["Neindorfer Straße 9"], btype="Park", surface=[SQUARE])}
    items = {"Q1": _item("Q1", "Gutshaus", (52.16012, 10.53012), P6375=["Neindorfer Straße 9, 38304 Wolfenbüttel"])}
    m = D.match(mons, {}, items, {}, {}, TYPES, "Wolfenbüttel")[0]
    assert m.status == "pruefen" and "Gebäude daneben" in m.reasons[0]


def test_helpers():
    assert D.gemeinde_name("Wolfenbüttel, Stadt") == "Wolfenbüttel"
    assert D.gemeinde_name("Hannover, Landeshauptstadt") == "Hannover"
    linden = [{"uuid": "a", "district": "Region Hannover", "municipality": "Linden"},
              {"uuid": "b", "district": "Segeberg", "municipality": "Linden"}]
    assert denkmalatlas.oai_uuids(linden, "Hannover", {"Linden"}, "Region Hannover") == ["a"]


def test_assign_rows_strict():
    def run(rows):
        mons = {m.adabweb_id: m for m in [_mon("1", "", None, ["Markt 1"], btype="Villa"),
                                          _mon("2", "", None, ["Markt 1"], btype="Einfriedung"),
                                          _mon("3", "", None, ["Markt 2"], btype="Wohnhaus")]}
        rows = [wplisten.ListRow(id="", name=n, adresse=a) for n, a in rows]
        D.assign_rows(rows, mons)
        return [r.id for r in rows]
    # Bautyp entscheidet, unabhängig von der Reihenfolge
    assert run([("Einfriedung", "Markt 1"), ("Villa", "Markt 1")]) == ["2", "1"]
    assert run([("Haus Meyer", "Markt 1"), ("Villa", "Markt 1")]) == ["", "1"]
    # Bautyp der Zeile passt nicht / zwei Zeilen für einen Datensatz / Anschrift ohne Hausnummer
    assert run([("Villa", "Markt 2")]) == [""]
    assert run([("Haus A", "Markt 2"), ("Haus B", "Markt 2")]) == ["", ""]
    assert run([("Haus A", "Markt")]) == [""]
    assert run([("Haus A", "Markt 2 (ehem.: Gasse 5)")]) == ["3"]
    assert D.single_year("1742") == "1742"
    assert D.single_year("1608 - 1624") == "" and D.single_year("um 1700") == ""
    assert D.norm_addr("Reichstr. 3") == D.norm_addr("Reichstraße 3")


def _mon(mid, name, point, addresses=(), group=False, area="Wolfenbüttel", btype="Wohnhaus", surface=None, groups=()):
    m = Monument(adabweb_id=mid, uuid="u" + mid, name=name, addresses=list(addresses), area=area,
                 joint_community="Wolfenbüttel, Stadt", building_type=btype, point=point,
                 legal_state="Gruppe baulicher Anlagen" if group else "Einzeldenkmal", group_uuids=list(groups),
                 relevance=["Geschichtliche Bedeutung"])
    m.surface = surface or []
    return m


def _item(q, label, point, allowed=True, org=False, ensemble=False, **claims):
    return D.Item(q, {"de": label}, {k: v for k, v in claims.items()}, point, org=org, allowed=allowed, ensemble=ensemble)


SQUARE = [(52.16000, 10.53000), (52.16000, 10.53020), (52.16020, 10.53020), (52.16020, 10.53000), (52.16000, 10.53000)]


def test_match_stages():
    mons = {
        "1": _mon("1", "Wohnhaus", (52.1601, 10.5301), ["Reichstraße 3"], surface=[SQUARE]),
        "2": _mon("2", "Kirche St. Stephani", (52.1700, 10.5400), btype="Kirche"),
        "3": _mon("3", "Alte Heinrichstadt", (52.1640, 10.5346), group=True),
        "4": _mon("4", "Wohnhaus", (52.1800, 10.5500), ["Engestraße 2"]),
        "5": _mon("5", "Schloss", (52.1626, 10.5299), btype="Schloss"),
        "6": _mon("6", "Wohnhaus", (52.1500, 10.5000)),
    }
    items = {
        "Q1": _item("Q1", "Haus Reichsstraße 3", (52.16012, 10.53012)),  # in der Fläche, Adresse im Label
        "Q2": _item("Q2", "St. Stephani", (52.17005, 10.54005)),  # 6 m, Kernwort
        "Q3": _item("Q3", "Baudenkmalensemble Alte Heinrichstadt", (52.1601, 10.5301), ensemble=True),
        "Q4": _item("Q4", "Engestraße 2", (52.1800, 10.5500)),  # hat P7900 schon
        "Q5": _item("Q5", "Schloss Wolfenbüttel Museum", (52.1626, 10.5299), org=True),  # Einrichtung
        "Q6": _item("Q6", "Orgel", (52.1500, 10.5000), allowed=False),
    }
    out = {m.id: m for m in D.match(mons, {}, items, {"4": ["Q4"]}, {"5": {"Q5": "artikel"}}, TYPES, "Wolfenbüttel")}
    assert (out["1"].status, out["1"].qid, out["1"].stage) == ("sicher", "Q1", "flaeche")
    assert (out["2"].status, out["2"].qid, out["2"].stage) == ("pruefen", "Q2", "naehe")
    assert out["3"].status == "sicher" and out["3"].qid == "Q3"  # Gruppe ↔ Ensemble über Namen
    assert out["4"].status == "vorhanden"
    assert out["5"].status == "pruefen" and "Einrichtung" in out["5"].reasons[0]
    assert out["6"].status == "kein_item"  # Orgel ist kein Kandidat


def test_osm_address_link_is_check():
    mons = {"1": _mon("1", "Kanzleigebäude", (52.16, 10.53), ["Kanzleistraße 3"], btype="Amtsgebäude")}
    items = {"Q15122710": _item("Q15122710", "Neue Kanzlei", (52.1601, 10.5301), org=True)}
    m = D.match(mons, {}, items, {}, {"1": {"Q15122710": "osm_adresse"}}, TYPES, "Wolfenbüttel")[0]
    assert m.status == "pruefen" and any("OSM" in r for r in m.reasons)


def test_ensemble_never_matches_single_object():
    mons = {"1": _mon("1", "Wohnhaus", (52.1601, 10.5301), ["Stobenstraße 14"], surface=[SQUARE])}
    items = {"Q3": _item("Q3", "Stobenstraße 14", (52.1601, 10.5301), ensemble=True)}
    assert D.match(mons, {}, items, {}, {}, TYPES, "Wolfenbüttel")[0].status == "kein_item"


def test_generic_name_only_check_and_close():
    mons = {"1": _mon("1", "Wohnhaus", (52.1601, 10.5301))}
    near = {"Q1": _item("Q1", "Wohnhaus am Markt", (52.16015, 10.5301))}
    far = {"Q1": _item("Q1", "Wohnhaus am Markt", (52.16025, 10.5301))}  # ~17 m
    assert D.match(mons, {}, near, {}, {}, TYPES, "Wolfenbüttel")[0].status == "pruefen"
    assert D.match(mons, {}, far, {}, {}, TYPES, "Wolfenbüttel")[0].status == "kein_item"


def test_one_item_two_ids_goes_to_check():
    mons = {"1": _mon("1", "Wohnhaus", (52.1601, 10.5301), ["Kornmarkt 5"], surface=[SQUARE]),
            "2": _mon("2", "Wohnhaus", (52.1601, 10.5301), ["Kornmarkt 5"], surface=[SQUARE])}
    items = {"Q1": _item("Q1", "Kornmarkt 5", (52.16012, 10.53012))}
    out = D.match(mons, {}, items, {}, {}, TYPES, "Wolfenbüttel")
    assert {m.status for m in out} == {"pruefen"}


def test_other_municipality():
    m = _mon("1", "Wohnhaus", (52.1, 10.5))
    m.joint_community = "Cremlingen"
    assert D.match({"1": m}, {}, {}, {}, {}, TYPES, "Wolfenbüttel")[0].status == "andere_gemeinde"


def test_heritage_line():
    m = denkmalatlas.parse_denkxweb(XML)
    line = D.heritage_line("Q2737738", m, TYPES, "2026-12-20")
    assert line == ('Q2737738|P1435|Q126050321|P2868|Q39614|P1013|Q126052742|P1013|Q126052766|P1013|Q126086163|'
                    'P1810|"Jüdischer Friedhof Wolfenbüttel"|S248|Q82981060|S7900|"33874102"|S813|+2026-12-20T00:00:00Z/11')


def test_proposals_fill_only_missing_and_ortsteil():
    mon = _mon("1", "Wohnhaus", (52.1601, 10.5301), ["Lindenstr. 2"], area="Atzum", surface=[SQUARE])
    mon.dating = "1789"
    it = _item("Q1", "Lindenstraße 2", (52.16012, 10.53012), P131=["Q4122"], P18=["x.jpg"])
    row = wplisten.ListRow(id="1", bild="y.jpg", commonscat="Lindenstraße 2 (Atzum)")
    m = D.Match("1", "sicher", "Q1", "flaeche")
    p = D.proposals([m], {"1": mon}, {"Q1": it}, {"1": [row]}, TYPES, {"atzum": "Q758348"}, "Q4122", "Wolfenbüttel",
                    {"Category:Lindenstraße 2 (Atzum)": "Lindenstraße 2 (Atzum)"}, "2026-12-20")[0]
    assert p.lines["P7900"] == ['Q1|P7900|"1"']
    assert p.lines["P6375"][0].startswith('Q1|P6375|de:"Lindenstraße 2, Wolfenbüttel"|S248')
    assert p.lines["P131-ortsteil"][0] == "-Q1|P131|Q4122" and p.lines["P131-ortsteil"][1].startswith("Q1|P131|Q758348")
    assert p.lines["P571"][0].startswith("Q1|P571|+1789-00-00T00:00:00Z/9")
    assert "P18" not in p.lines and p.lines["P373"] == ['Q1|P373|"Lindenstraße 2 (Atzum)"']
    assert "P625" not in p.lines


def test_proposals_item_with_two_monuments_no_dating_image_address():
    # Celle Q142387872: zwei Denkmale an einem Item → keine widersprüchlichen P571/P18/P6375/P625
    mons = {}
    for mid, year, addr in (("1", "1702", "Lindenstr. 2"), ("2", "1654", "Lindenstr. 4")):
        mons[mid] = _mon(mid, "Wohnhaus", (52.1601, 10.5301), [addr])
        mons[mid].dating = year
    it = _item("Q1", "Lindenstraße 2", None, P131=["Q4122"])
    rows = {k: [wplisten.ListRow(id=k, bild=f"{k}.jpg")] for k in mons}
    matches = [D.Match("1", "sicher", "Q1", "flaeche"), D.Match("2", "sicher", "Q1", "flaeche")]
    ps = D.proposals(matches, mons, {"Q1": it}, rows, TYPES, {}, "Q4122", "Wolfenbüttel",
                     {"File:1.jpg": "1.jpg", "File:2.jpg": "2.jpg"}, "2026-12-22")
    for p in ps:
        assert not {"P571", "P18", "P6375", "P625"} & set(p.lines)
        assert p.lines["P7900"]
    one = D.proposals(matches[:1], mons, {"Q1": it}, rows, TYPES, {}, "Q4122", "Wolfenbüttel",
                      {"File:1.jpg": "1.jpg"}, "2026-12-22")[0]
    assert {"P571", "P18", "P6375", "P625"} <= set(one.lines)


def test_create_dupe_by_name_or_commons_category():
    it = _item("Q106693480", "Garnison-Kirche", None, P373=["Garnison-Kirche (Celle)"])
    items = {"Q106693480": it}
    cat_q = {"Garnison-Kirche (Celle)": "Q106693480"}
    mon = _mon("1", "Garnisonskirche", (52.62, 10.08), btype="Kirche")
    assert "Q106693480" in D.create_dupe(mon, "Garnison-Kirche (Celle)", {}, cat_q, items)
    assert D.create_dupe(mon, "Andere Kategorie", {}, cat_q, items) == ""
    assert "gleichen Namens" in D.create_dupe(mon, "", {"garnisonskirche": "Q106693480"}, {}, items)


def test_create_only_with_image_or_article():
    mons = {"1": _mon("1", "Wohnhaus", (52.16, 10.53), ["Kornmarkt 5"]),
            "2": _mon("2", "Wohnhaus", (52.16, 10.53), ["Kornmarkt 6"]),
            "3": _mon("3", "Kapelle", (52.16, 10.53), btype="Kapelle"),
            "4": _mon("4", "Gruppe", (52.16, 10.53), group=True)}
    rows = {"1": [wplisten.ListRow(id="1", bild="a.jpg")], "2": [wplisten.ListRow(id="2", bild="fehlt.jpg")],
            "3": [wplisten.ListRow(id="3", artikel="Kapelle X")], "4": [wplisten.ListRow(id="4", bild="a.jpg")]}
    matches = [D.Match(k, "kein_item") for k in mons]
    c = D.create_candidates(matches, mons, rows, {"File:a.jpg": "a.jpg"}, {})
    assert [x[0] for x in c] == ["3", "1"]  # Kapelle zuerst, 2 ohne Datei auf Commons, 4 ist Gruppe


def test_create_block():
    mon = _mon("1", "Wohnhaus", (52.165386, 10.551343), ["Lindenstr. 2"], area="Atzum")
    row = wplisten.ListRow(id="1", bild="a.jpg")
    b = D.create_block(mon, row, TYPES, "Q758348", "Atzum", "Wolfenbüttel", {"File:a.jpg": "a.jpg"}, "", "2026-12-20", False)
    assert b[0].startswith("## 1 Wohnhaus")
    assert all(x.startswith("#") for x in b)
    assert '#LAST|Lde|"Wohnhaus Atzum"' in b  # ohne Vergleichsmenge: Bautyp + Ort
    assert '#LAST|Dde|"Wohnhaus in Atzum, Wolfenbüttel, Deutschland"' in b
    assert "#LAST|P31|Q11755880" in b and '#LAST|P18|"a.jpg"' in b
    assert any(x.startswith("#LAST|P131|Q758348|S248|Q82981060") for x in b)
    assert any(x.startswith('#LAST|P6375|de:"Lindenstraße 2, Wolfenbüttel"') for x in b)


def test_ensemble_links_majority():
    g = _mon("9", "Alte Heinrichstadt", None, group=True)
    mons = {"9": g, "1": _mon("1", "a", None, groups=["u9"]), "2": _mon("2", "b", None, groups=["u9"]),
            "3": _mon("3", "c", None)}
    rows = [wplisten.ListRow(id=i, page="Baudenkmalensemble Alte Heinrichstadt") for i in ("1", "2", "3")]
    assert D.ensemble_links(mons, rows, {"Baudenkmalensemble Alte Heinrichstadt": "Q18410589"}) == {"9": "Q18410589"}


def _peers(*pairs):
    from collections import Counter
    return Counter({(D.norm(t), o): n for t, o, n in pairs})


def test_new_label():
    # Ort und Bautyp stehen in der Beschreibung; Bautyp + Ort nur, wenn im Ort einzig
    many = _peers(("Wohnhaus", "Wolfenbüttel", 346), ("Torhaus", "Wolfenbüttel", 3))
    assert D.new_label(_mon("1", "Wohnhaus", None, ["Kornmarkt 5"]), "Wolfenbüttel", peers=many) == "Wohnhaus Kornmarkt 5"
    assert D.new_label(_mon("1", "", None, ["Kirchring"], btype="Kirche"), "Wendessen") == "Kirche Wendessen"
    assert D.new_label(_mon("1", "Kirche St. Georg", None, ["Kirchring"], btype="Kirche"), "Wendessen") \
        == "Kirche St. Georg"
    m = _mon("2", "", None, ["Am Herzogtore 5"], btype="Torhaus")
    assert D.new_label(m, "Wolfenbüttel", peers=many) == "Torhaus Am Herzogtore 5"
    assert D.new_label(m, "Wolfenbüttel", peers=_peers(("Torhaus", "Wolfenbüttel", 1))) == "Torhaus Wolfenbüttel"
    # ein Item der Gemeinde heißt schon so → Anschrift
    assert D.new_label(m, "Wolfenbüttel", peers=_peers(("Torhaus", "Wolfenbüttel", 1)),
                       taken={"torhaus wolfenbüttel"}) == "Torhaus Am Herzogtore 5"
    w = _mon("3", "", None, ["Kornmarkt 6"], btype="Wohn-/Geschäftshaus")
    types = {"wohn geschäftshaus": {"qid": "Q1", "de": "Wohn- und Geschäftshaus"}}
    assert D.new_label(w, "Wolfenbüttel", types=types, peers=_peers(("Wohn-/Geschäftshaus", "Wolfenbüttel", 9))) \
        == "Wohn- und Geschäftshaus Kornmarkt 6"


def test_unique_labels():
    a = _mon("1", "", None, ["Stadtmarkt 2 /3"], btype="Rathaus")
    c = _mon("3", "Friedhof Wolfenbüttel", None, ["Lindener Straße 10"], btype="Torhaus")
    e = _mon("5", "", None, ["Am Herzogtore 6"], btype="Torhaus")
    f = _mon("6", "", None, ["Am Herzogtore 6"], btype="Torhaus")
    out = D.unique_labels([(x, "Wolfenbüttel") for x in (a, c, e, f)], TYPES)
    assert out["1"] == "Rathaus Wolfenbüttel"
    assert out["3"] == "Torhaus Friedhof Wolfenbüttel"  # Name meint die Anlage
    assert out["5"] == "Torhaus Am Herzogtore 6 (5)" and out["6"] == "Torhaus Am Herzogtore 6 (6)"
    h1 = _mon("7", "Hofbeamtenhaus", None, ["Kanzleistraße 3"])
    h2 = _mon("8", "Hofbeamtenhaus", None, ["Kanzleistraße 5"])
    out = D.unique_labels([(x, "Wolfenbüttel") for x in (h1, h2)], TYPES)
    assert out == {"7": "Hofbeamtenhaus Kanzleistraße 3", "8": "Hofbeamtenhaus Kanzleistraße 5"}


def test_new_label_cleanup():
    m = _mon("2", "ehem. Kommisse d. Heinrichst.", None, ["Kommißstraße 5"], btype="Wassermühle")
    assert D.new_label(m, "Wolfenbüttel") == "Wassermühle Wolfenbüttel"
    m = _mon("3", 'sog. "Caesarenbüste"', None, ["Braunschweiger Straße"], btype="Denkmal")
    assert D.new_label(m, "Salzdahlum") == "Caesarenbüste Braunschweiger Straße"
    m = _mon("4", "", None, ["Lindener Straße 10"], btype="Friedhof")
    assert D.new_label(m, "Wolfenbüttel", "Hauptfriedhof Wolfenbüttel") == "Hauptfriedhof Wolfenbüttel"
    m = _mon("5", "", None, ["Kreisstraße"], btype="Kirche", area="Leinde")
    assert D.new_label(m, "Leinde", "St. Petrus und Paulus (Leinde)") == "St. Petrus und Paulus"
    assert D.new_label(m, "Leinde") == "Kirche Leinde"
    assert D.clean_name("Pächterwohnhaus Dom. Salzdahlum") == "Pächterwohnhaus Domäne Salzdahlum"
    assert D.clean_name("<ehem. Kloster zur Ehre Gottes>") == "ehem. Kloster zur Ehre Gottes"


def test_unique_labels_cats():
    a = _mon("1", "", None, ["Lindener Straße 10"], btype="Friedhof")
    b = _mon("2", "Friedhof Wolfenbüttel", None, ["Lindener Straße 10"], btype="Torhaus")
    c = _mon("3", "", None, ["Stadtmarkt 2 /3"], btype="Rathaus")
    cats = {"1": "Hauptfriedhof Wolfenbüttel", "2": "Hauptfriedhof Wolfenbüttel", "3": "Rathaus Wolfenbüttel"}
    out = D.unique_labels([(x, "Wolfenbüttel") for x in (a, b, c)], {}, set(), cats)
    assert out["1"] == "Hauptfriedhof Wolfenbüttel" and out["3"] == "Rathaus Wolfenbüttel"
    assert out["2"] == "Torhaus Friedhof Wolfenbüttel"


def test_new_label_complex():
    m = _mon("1", "Gut Groß Stöckheim", None, ["Gemeindeweg 5"], btype="Herrenhaus (Bauwerk)", area="Groß Stöckheim")
    assert D.complex_name(m) and D.new_label(m, "Groß Stöckheim") == "Herrenhaus Gut Groß Stöckheim"
    m = _mon("2", "Pächterwohnhaus Dom. Salzdahlum", None, ["Braunschweiger Straße 26"], btype="Einfriedung")
    assert D.complex_name(m) and D.new_label(m, "Salzdahlum") == "Einfriedung Pächterwohnhaus Domäne Salzdahlum"
    m = _mon("3", "Feierabendhaus", None, ["Leibnizstraße 6"], btype="Altenheim")
    assert not D.complex_name(m) and D.new_label(m, "Wolfenbüttel") == "Feierabendhaus Leibnizstraße 6"
    m = _mon("4", "Realschule", None, ["Harzstraße 3"], btype="Erweiterungsbau")
    assert D.complex_name(m) and D.new_label(m, "Wolfenbüttel") == "Erweiterungsbau Realschule"


def test_no_address_or_part_names():
    many = _peers(("Wohnhaus", "Wolfenbüttel", 346))
    m = _mon("1", "Krumme Straße 20", None, ["Krumme Straße 20"])
    assert D.new_label(m, "Wolfenbüttel", peers=many) == "Wohnhaus Krumme Straße 20"
    m = _mon("2", "linker Bauteil", None, ["Kornmarkt 3"])
    assert D.new_label(m, "Wolfenbüttel", peers=many) == "Wohnhaus Kornmarkt 3"
    m = _mon("3", "", None, ["Krumme Straße 20"])
    assert D.new_label(m, "Wolfenbüttel", "Krumme Straße 20 (Wolfenbüttel)", peers=many) == "Wohnhaus Krumme Straße 20"


def test_parse_denkmalliste1():
    text = """{{Denkmalliste1 Tabellenzeile
 | Bild         = BS Broitzemer Strasse 1.JPG
 | Commonscat   = Andreasfriedhof (Braunschweig)
 | Bezeichnung  = [[Andreasfriedhof (Braunschweig)|Andreasfriedhof]]
 | Adresse      = Hamburger&nbsp;Straße 18
 | NS           = 52.1
 | EW           =
 | Nummer       = 35999531
}}
{{Denkmalliste1 Tabellenzeile
| Bezeichnung  = Ägidienmarkt 6
| Adresse      = Ägidienmarkt 6
| Nummer       =
}}"""
    a, b = wplisten.parse_rows(text, "L")
    assert (a.id, a.name, a.artikel, a.adresse, a.lat, a.lon) == (
        "35999531", "Andreasfriedhof", "Andreasfriedhof (Braunschweig)", "Hamburger Straße 18", 52.1, None)
    assert (b.id, b.name, b.artikel, b.adresse) == ("", "Ägidienmarkt 6", "", "Ägidienmarkt 6")


def test_assign_rows():
    mons = {m.adabweb_id: m for m in [
        _mon("1", "Wohnhaus", (52.0, 10.0), ["Reichsstr. 3"]),
        _mon("2", "Gruppe", (52.0, 10.0), ["Reichsstraße 3"], group=True),
        _mon("3", "Kirche", (52.0, 10.0), ["Markt 1"], btype="Kirche"),
        _mon("4", "Pfarrhaus", (52.001, 10.0), ["Markt 1"], btype="Pfarrhaus"),
        _mon("5", "A", (52.0, 10.0), ["Weg 2"]), _mon("6", "B", (52.0, 10.0), ["Weg 2"])]}
    rows = [wplisten.ListRow(id="", name="Achtermannsches Haus", adresse="Reichsstraße 3"),
            wplisten.ListRow(id="", name="Pfarrhaus", adresse="Markt 1"),
            wplisten.ListRow(id="", name="X", adresse="Weg 2"),  # zwei gleich nahe → offen
            wplisten.ListRow(id="", name="Y", adresse="Nirgends 1")]
    assert D.assign_rows(rows, mons) == 2
    assert [r.id for r in rows] == ["1", "4", "", ""]


def test_oai_page_and_filter():
    xml = """<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><ListRecords>
<record><header><identifier>u1</identifier></header><metadata>
<oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:district>Stadt Braunschweig (kreisfrei)</dc:district><dc:municipality>Altewiek</dc:municipality>
<dc:address>Markt 1</dc:address><dc:address>Markt 2</dc:address></oai_dc:dc></metadata></record>
<record><header status="deleted"><identifier>u2</identifier></header></record>
<record><header><identifier>u3</identifier></header><metadata>
<oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:district>Wolfenbüttel</dc:district><dc:municipality>Cremlingen</dc:municipality></oai_dc:dc></metadata></record>
<resumptionToken cursor="100">abc</resumptionToken></ListRecords></OAI-PMH>"""
    recs, tok = denkmalatlas.parse_oai_page(xml)
    assert tok == "abc" and [r["uuid"] for r in recs] == ["u1", "u3"] and recs[0]["address"] == ["Markt 1", "Markt 2"]
    assert denkmalatlas.oai_uuids(recs, "Braunschweig") == ["u1"]
    assert denkmalatlas.oai_uuids(recs, "Wolfenbüttel") == []  # Landkreis zählt nicht als Gemeinde
    assert denkmalatlas.oai_uuids(recs, "Cremlingen") == ["u3"]
    assert D.gemeinde_name("Stadt Braunschweig (kreisfrei)") == "Braunschweig"
    assert D.gemeinde_name("Wolfenbüttel, Stadt") == "Wolfenbüttel"
    assert D.gemeinde_name("Oldenburg (Oldb), Stadt") == "Oldenburg"
    assert D.gemeinde_name("Hannover, Landeshauptstadt") == "Hannover"
    linden = [{"uuid": "a", "district": "Region Hannover", "municipality": "Linden"},
              {"uuid": "b", "district": "Segeberg", "municipality": "Linden"}]
    assert denkmalatlas.oai_uuids(linden, "Hannover", {"Linden"}, "Region Hannover") == ["a"]


def test_assign_rows_strict():
    def run(rows):
        mons = {m.adabweb_id: m for m in [_mon("1", "", None, ["Markt 1"], btype="Villa"),
                                          _mon("2", "", None, ["Markt 1"], btype="Einfriedung"),
                                          _mon("3", "", None, ["Markt 2"], btype="Wohnhaus")]}
        rows = [wplisten.ListRow(id="", name=n, adresse=a) for n, a in rows]
        D.assign_rows(rows, mons)
        return [r.id for r in rows]
    # Bautyp entscheidet, unabhängig von der Reihenfolge
    assert run([("Einfriedung", "Markt 1"), ("Villa", "Markt 1")]) == ["2", "1"]
    assert run([("Haus Meyer", "Markt 1"), ("Villa", "Markt 1")]) == ["", "1"]
    # Bautyp der Zeile passt nicht / zwei Zeilen für einen Datensatz / Anschrift ohne Hausnummer
    assert run([("Villa", "Markt 2")]) == [""]
    assert run([("Haus A", "Markt 2"), ("Haus B", "Markt 2")]) == ["", ""]
    assert run([("Haus A", "Markt")]) == [""]
    assert run([("Haus A", "Markt 2 (ehem.: Gasse 5)")]) == ["3"]


def test_label_rules_braunschweig():
    m = _mon("1", "WL Mühlengraben", None, ["Bohlweg 1"], btype="Brücke (Bauwerk)")
    assert D.abbreviated("WL Mühlengraben") and D.new_label(m, "Innenstadt") == "Brücke Innenstadt"
    m = _mon("2", "ehemaliges Städtisches Armenhaus", None, ["Am Wall 1"], btype="Armenhaus")
    assert D.new_label(m, "Braunschweig") == "Städtisches Armenhaus"
    # Bautyp + Stadt nur, wenn auch in den Ortsteilen kein weiteres Denkmal dieses Typs steht
    mons = [_mon("3", "", None, ["Markt 1"], btype="Kopfsteinpflaster", area="Braunschweig"),
            _mon("4", "", None, ["Dorfstraße 2"], btype="Kopfsteinpflaster", area="Broitzem")]
    peers = D.type_peers(mons, lambda m: m.area, "Braunschweig")
    assert D.new_label(mons[0], "Braunschweig", peers=peers) == "Kopfsteinpflaster Markt 1"
    assert D.new_label(mons[1], "Broitzem", peers=peers) == "Kopfsteinpflaster Broitzem"


def test_assign_rows_without_number():
    mons = {m.adabweb_id: m for m in [
        _mon("1", "WL Mühlengraben", None, ["Inselwall"], btype="Brücke (Bauwerk)"),
        _mon("2", "Denkmal Franz Abt", None, ["Am Theater"], btype="Denkmal"),
        _mon("3", "", None, ["Am Okerdüker"], btype="Gefallenendenkmal"),
        _mon("4", "Pfarrscheune", None, ["Grasseler Straße 88"], btype="Scheune")]}
    rows = [wplisten.ListRow(id="", name=n, adresse=a) for n, a in [
        ("Zaun am Inselwallpark", "Inselwall"), ("Denkmal für Franz Abt", "Am Theater"),
        ("Kirche Watenbüttel", "Am Okerdüker"), ("St. Peter und Paul", "Grasseler Straße 88"),
        ("Leisewitz-Haus", "Ägidienmarkt 12"), ("Diakonisches Werk", "Klostergang 66")]]
    mons["5"] = _mon("5", "Leisewitzhaus", None, ["Ägidienmarkt 12"])
    mons["6"] = _mon("6", "", None, ["Klostergang 66"], btype="Portal")
    D.assign_rows(rows, mons)
    assert [r.id for r in rows] == ["", "2", "", "", "5", ""]


def test_doubt_reasons():
    def doubt(name, label, article=False):
        return bool(D.doubt_reasons(_mon("1", name, None), _item("Q1", label, None), {"braunschweig"}, article))
    assert doubt("", "Stolperstein für Siegfried Fröhlich")
    assert doubt("Sportheim Franzsches Feld", "Franzsches Feld")
    assert doubt("Okerwehr der Ölper Mühle", "Ölper Mühle")
    assert doubt("Empfangsgebäude; Flughafen Braunschweig-Wolfsburg", "Flughafen Braunschweig-Wolfsburg")
    assert doubt("Botanisches Insitut", "Botanischer Garten der Technischen Universität Braunschweig", True)
    assert not doubt("ehem. Brüdernfriedhof", "Brüdernfriedhof")
    assert not doubt("Kirche St. Stephani", "St. Stephani")
    assert not doubt("Kolonialdenkmal Stadtpark", "Kolonialdenkmal (Braunschweig)", True)


def test_doubt_reasons_hannover():
    assert D.doubt_reasons(_mon("1", "Stadthalle Hannover", None), _item("Q1", "Stadttafel Stadthalle", None))
    assert D.doubt_reasons(_mon("1", "Parkhaus Osterstraße", None, ["Osterstraße 42"]), _item("Q1", "Osterstraße 65", None))
    assert not D.doubt_reasons(_mon("1", "", None, ["Asternstraße 25"]), _item("Q1", "Asternstraße 25", None))
    assert D.clean_address("Uhlhornstraße 10 , 12, 14") == "Uhlhornstraße 10, 12, 14"


# --- Länderlisten (Schleswig-Holstein, Saarland) ----------------------------------------------------
SH_WIKI = """== Sachgesamtheiten ==
{{Denkmalliste Schleswig-Holstein Tabellenzeile
| Id = 900
| Bezeichnung = Alter Markt
| Adresse = Alter Markt
| NS = 54.3235
| EW = 10.1389
| Beschreibung = Platz; 1242
* Begründung: geschichtlich, städtebaulich
| Bild =
| Wikidata=
}}
== Bauliche Anlagen ==
{{Denkmalliste Schleswig-Holstein Tabellenzeile
| Id = 11943
| Bezeichnung = Wohn- und Geschäftshaus
| Artikel =
| Adresse = Alter Markt 8
| NS = 54.323551
| EW = 10.138938
| Beschreibung = Wohn- und Geschäftshaus; 1894, Carl Imhoff für J. Lange; viergeschossiger Backsteinbau
* Begründung: geschichtlich, Städtebaulich
* Denkmaltyp: Bauliche Anlage, Sachgesamtheit: Alter Markt
| Bild = Stadtbäckerei Lange (04) (31200038105).jpg
| Commonscat = Stadtbäckerei Lange
|Wikidata = Q123
}}
{{Denkmalliste Schleswig-Holstein Tabellenzeile
| Id = 44247
| Bezeichnung = [[Lukaskirche (Kiel)|Lukaskirche]]
| Adresse = Bergstraße 1
| NS = 54.33
| EW = 10.13
| Beschreibung = Kirche; 1906/07
}}
== Ehemalige Kulturdenkmale ==
{{Denkmalliste Schleswig-Holstein Tabellenzeile
| Id = 1
| Bezeichnung = Abgerissen
}}
"""

SL_WIKI = """== [[Altenkessel]] ==
{{Denkmalliste Saarland Tabellenzeile
|ID           =
|Name         = Kath. Betsaal für die Grube Gerhard
|Artikel      =
|Ortsteil     =
|Adresse      = Gerhardstraße 100a-c
|NS           = 49.260857
|EW           = 6.90727
|Datierung    = 1870
|Bild         =
}}
{{Denkmalliste Saarland Tabellenzeile
|ID           = 1503
|Name         = Ensemble [[Alter Friedhof Alt-Saarbrücken]]
|Adresse      = Komturstraße
|NS           = 49.23
|EW           = 6.97
}}
"""

LTYPES = {"wohn geschaftshaus": {"qid": "Q18760306", "de": "Wohn- und Geschäftshaus", "name": "Wohn-/Geschäftshaus",
                                "zurueckstellen": True},
         "kirche": {"qid": "Q16970", "de": "Kirche", "name": "Kirche", "zurueckstellen": False}}
LTYPES = {D.norm(v["name"]): v for v in LTYPES.values()}


def test_parse_land_rows_sh():
    rows = wplisten.parse_land_rows(SH_WIKI, "Liste der Kulturdenkmale in Kiel-Altstadt", "sh")
    assert [r.id for r in rows] == ["900", "11943", "44247"]  # ehemalige entfallen
    r = rows[1]
    assert (r.section, r.adresse, r.wikidata, r.commonscat) == ("Bauliche Anlagen", "Alter Markt 8", "Q123",
                                                                "Stadtbäckerei Lange")
    assert rows[2].name == "Lukaskirche" and rows[2].artikel == "Lukaskirche (Kiel)"


def test_monuments_from_rows_sh():
    D.set_land(D.LAENDER["Q1194"])
    try:
        rows = wplisten.parse_land_rows(SH_WIKI, "Liste der Kulturdenkmale in Kiel-Altstadt", "sh")
        mons, kept = D.monuments_from_rows(rows, "sh", "Kiel", LTYPES)
        assert mons["900"].is_group and not mons["11943"].is_group
        m = mons["11943"]
        assert (m.area, m.building_type, m.dating, m.group_uuids) == ("Altstadt", "Wohn-/Geschäftshaus", "1894", ["900"])
        assert m.relevance == ["Geschichtliche Bedeutung", "Städtebauliche Bedeutung"]
        assert mons["44247"].building_type == "Kirche"  # „Lukaskirche“ endet auf Kirche
        assert D.reference("11943", "2026-12-22") == "|S248|Q58361547|S6102|\"11943\"|S813|+2026-12-22T00:00:00Z/11"
        assert D.reference("11943", "2026-12-22", "P625").startswith("|S143|Q48183|S4656|\"https://de.wikipedia.org/wiki/")
        block = D.create_block(m, kept[1], LTYPES, "Q1", "Altstadt", "Kiel", {}, "Q9", "2026-12-22", False)
        assert "#LAST|P6102|\"11943\"" in block and not any("P7900" in x for x in block)
        assert any(x.startswith("#LAST|P1435|Q85192696") for x in block)
    finally:
        D.set_land(D.LAENDER["Q1197"])


def test_monuments_from_rows_sl():
    D.set_land(D.LAENDER["Q1201"])
    try:
        rows = wplisten.parse_land_rows(SL_WIKI, "Liste der Baudenkmäler in Saarbrücken", "sl")
        mons, kept = D.monuments_from_rows(rows, "sl", "Saarbrücken", LTYPES)
        betsaal = mons[kept[0].id]
        assert kept[0].id.startswith("wp-") and betsaal.area == "Altenkessel" and betsaal.dating == "1870"
        assert mons["1503"].is_group and mons["1503"].name == "Alter Friedhof Alt-Saarbrücken"
        assert kept[1].artikel == "Alter Friedhof Alt-Saarbrücken"
        block = D.create_block(betsaal, kept[0], LTYPES, "Q2", "Altenkessel", "Saarbrücken", {}, "", "2026-12-22", False)
        assert not any("P7900" in x or "P6102" in x for x in block)
        assert any("S143|Q48183" in x for x in block)
    finally:
        D.set_land(D.LAENDER["Q1197"])


def test_match_without_surface_needs_name_and_address():
    mon = _mon("1", "Lukaskirche", (54.33, 10.13), ["Bergstraße 1"], btype="Kirche")
    near = (54.33010, 10.13)  # ~11 m
    items = {"Q1": _item("Q1", "Lukaskirche", near, P6375=["Bergstraße 1"])}
    m = D.match({"1": mon}, {}, items, {}, {}, {"kirche": {"qid": "Q16970", "de": "Kirche"}}, "")[0]
    assert (m.status, m.stage) == ("sicher", "name_adresse")
    items = {"Q1": _item("Q1", "Lukaskirche", near)}  # ohne Anschrift nur prüfen
    assert D.match({"1": mon}, {}, items, {}, {}, {}, "")[0].status == "pruefen"


def test_type_from_name_head():
    types = {D.norm(k): {"qid": "Q", "de": d, "name": k} for k, d in
             [("Kirche", "Kirche"), ("Wasserturm", "Wasserturm"), ("Werkhalle", "Gebäude"), ("Pfarrhaus", "Pfarrhaus"),
              ("Bahnhof", "Bahnhof")]}
    assert D.type_from_name("ehem. Pastorat der Petrus-Kirche", types) == ""
    assert D.type_from_name("Fahrzeughalle mit Wasserturm", types) == ""
    assert D.type_from_name("Hörsaalgebäude des ehem. Botanischen Instituts", types) == ""
    assert D.type_from_name("Lutherkirche", types) == "Kirche"
    assert D.type_from_name("Hauptgüterbahnhof mit Verwaltungsgebäude", types) == "Bahnhof"
    assert D.type_from_name("Marineschule: Wasserturm", types) == "Wasserturm"


def test_new_label_land_lists():
    D.set_land(D.LAENDER["Q1194"])
    try:
        m = _mon("1", "ehem. Pädagogische Hochschule", None, ["Fröbelstraße 15"], area="Gaarden-Süd und Kronsburg", btype="")
        assert D.new_label(m, "Gaarden-Süd und Kronsburg", cat="Gaarden-Süd und Kronsburg") == "Pädagogische Hochschule"
        m = _mon("2", "Kriegerdenkmal 1914/18", None, [], btype="Gefallenendenkmal")
        assert D.new_label(m, "Ellerbek") == "Kriegerdenkmal 1914/18"
        m = _mon("3", "Mietwohnungshaus", None, ["Arndtplatz 3"], btype="")
        assert D.new_label(m, "Vorstadt") == "Mietwohnungshaus Arndtplatz 3"
    finally:
        D.set_land(D.LAENDER["Q1197"])


def test_address_value_cleanup():
    assert D.clean_address("Salzstraße am Wasser 3 -5") == "Salzstraße am Wasser 3–5"
    assert D.clean_address("Krusenrotter Weg 35 - 37") == "Krusenrotter Weg 35–37"
    assert D.clean_address("Hasseer Straße 100-104") == "Hasseer Straße 100-104"  # ohne Abstand unverändert
    m = _mon("1", "", None, ["Schlossplatz 1 (ehemals Burgstraße 3)"])
    assert D.address_value(m, "Kiel") == ""


def test_type_from_name_no_false_suffix():
    types = {D.norm(k): {"qid": "Q", "de": k, "name": k} for k in ("Torhaus", "Garten", "Kirche")}
    assert D.type_from_name("ehem. Kontorhaus", types) == ""
    assert D.type_from_name("Kindergarten", types) == ""
    assert D.type_from_name("Garten der Villa Martius", types) == "Garten"


def test_sitelinks_section_redirect_is_no_article():
    # „Kniestedter Herrenhaus“ leitet auf „Kniestedt (Salzgitter)#Kniestedter Herrenhaus“ – kein Sdewiki, kein Item
    class Fake:
        def get_json(self, url, params=None):
            if "wikipedia" in url:
                return {"query": {"redirects": [{"from": "Kniestedter Herrenhaus", "to": "Kniestedt (Salzgitter)",
                                                 "tofragment": "Kniestedter Herrenhaus"},
                                                {"from": "Altes Rathaus", "to": "Rathaus X"}]}}
            return {"entities": {"Q1553148": {"sitelinks": {"dewiki": {"title": "Kniestedt (Salzgitter)"}}}}}
    out = wplisten.sitelinks(Fake(), ["Kniestedter Herrenhaus", "Altes Rathaus"])
    assert out["Kniestedter Herrenhaus"] == ""
    assert out["Altes Rathaus"] == ""  # Weiterleitung, Ziel ohne Item: kein Sdewiki
    mons = {"1": _mon("1", "Kniestedter Herrenhaus", (52.1, 10.4), btype="Herrenhaus (Bauwerk)")}
    rows = {"1": [wplisten.ListRow(id="1", artikel="Kniestedter Herrenhaus", bild="a.jpg")]}
    c = D.create_candidates([D.Match("1", "kein_item")], mons, rows, {"File:a.jpg": "a.jpg"}, out)
    assert [(x[0], x[2]) for x in c] == [("1", False)]  # nur über das Bild, ohne Artikel


HH_TEXT = """{{Denkmalliste Hamburg Stadtteilliste|Hamburg-Altstadt|Hamburg-Mitte}}
== Denkmäler ==
{{Denkmalliste Hamburg Tabellenzeile
|Nummer=14221
|Art=O
|Adresse=[[Adolphsbrücke]] o.Nr.
|Typ=Kandelaber
|Beschreibung=Vier Kandelaber der Adolphsbrücke
|Datierung=1846
|Ensemble=
|Artikel=Adolphsbrücke
|Bild=Kandelaber.jpg
|NS=53.55061
|EW=9.98967
}}
{{Denkmalliste Hamburg Tabellenzeile
|Nummer=29221
|Art=O
|Adresse=[[Adolphsplatz]] 1
|Typ=Börse
|Beschreibung= Börse
|Datierung=1839
|Ensemble=
|Artikel=Hamburger Börse
|NS=53.54997
|EW=9.99145
}}
{{Denkmalliste Hamburg Tabellenzeile
|Nummer=30249
|Art=E
|Adresse=Amundsenstraße 1, 3
|Typ=
|Beschreibung=Amundsenstraße / Breite Straße
|Ensemble=30249
|NS=53.54689
|EW=9.94984
}}
{{Denkmalliste Hamburg Tabellenzeile
|Nummer=16435
|Art=O
|Adresse=Amundsenstraße 1
|Typ=Etagenhaus
|Beschreibung=
|Datierung=1950–1951
|Ensemble=30249
|NS=53.54707
|EW=9.95034
}}
"""


def test_hamburg_rows_name_article_and_ensemble():
    rows = wplisten.parse_land_rows(HH_TEXT, "Liste der Kulturdenkmäler in Hamburg-Eimsbüttel (Ost)", "hh")
    by = {r.id: r for r in rows}
    assert by["14221"].name == "Vier Kandelaber der Adolphsbrücke" and by["14221"].artikel == ""
    assert by["29221"].artikel == "Hamburger Börse"
    assert by["30249"].name.startswith("Ensemble")
    assert by["16435"].name == "Etagenhaus"
    mons, _ = D.monuments_from_rows(rows, "hh", "Hamburg", {"börse": {"qid": "Q1"}})
    assert mons["30249"].is_group and mons["16435"].group_uuids == ["30249"]
    assert mons["16435"].area == "Eimsbüttel" and mons["16435"].dating == "1950–1951"


def test_hamburg_is_its_own_land():
    assert D.land_of(None, "Q1055").key == "hh"


def test_hamburg_type_and_empty_info():
    types = D.load_types()
    assert D.hh_type("Etagenhaus (mit Laden)", types) == "Etagenhaus"
    assert D.hh_type("Siedlungsbau, Reihenhaus", types) == "Siedlungsbau"
    assert D.hh_type("Kuhstallbau", types) == "Kuhstallbau"
    assert D._sh_info("* Typ: \n* Ensemble: 29911", "Typ") == ""


def test_sitelinks_plain_redirect_gets_target_item():
    class Fake:
        def get_json(self, url, params=None):
            if "wikipedia" in url:
                return {"query": {"redirects": [{"from": "Feuerwache Innenstadt", "to": "Feuerwache Innenstadt (Hamburg)"}]}}
            return {"entities": {"Q19279595": {"sitelinks": {"dewiki": {"title": "Feuerwache Innenstadt (Hamburg)"}}}}}
    assert wplisten.sitelinks(Fake(), ["Feuerwache Innenstadt"])["Feuerwache Innenstadt"] == "Q19279595"


def test_sitelinks_red_link_is_no_article():
    class Fake:
        def get_json(self, url, params=None):
            if "wikipedia" in url:
                return {"query": {"pages": {"-1": {"ns": 0, "title": "Siemersscher Hof", "missing": ""}}}}
            return {"entities": {}}
    assert wplisten.sitelinks(Fake(), ["Siemersscher Hof"]) == {"Siemersscher Hof": ""}


def test_former_monument_flag():
    from glamsync.sources.denkmalatlas import Monument
    assert Monument(adabweb_id="1", uuid="u", legal_state="Ehemaliges Denkmal").is_former
    assert not Monument(adabweb_id="2", uuid="v", legal_state="Einzeldenkmal (gemäß § 3 Abs. 2 NDSchG)").is_former


def test_place_key_variants():
    from glamsync.denkmale import place_key
    assert place_key("Neustadt am Rübenberge,St.") == place_key("Neustadt am Rübenberge")
    assert place_key("Nienburg (Weser), Stadt") == place_key("Nienburg/Weser")
    assert place_key("Verden (Aller), Stadt") == place_key("Verden (Aller)")
    assert place_key("Buchholz i.d.N., Stadt") == place_key("Buchholz in der Nordheide")
    assert place_key("Oldenburg (Oldb), Stadt") == place_key("Oldenburg")
    assert place_key("Hannover") != place_key("Hannoversch Münden")


def test_article_title_and_list_names_from_article():
    from glamsync.sources import wplisten

    class C:
        def get_json(self, url, params=None):
            return {"entities": {"Q4185": {"sitelinks": {"dewiki": {"title": "Lingen (Ems)"}}}}}
    assert wplisten.article_title(C(), "Q4185") == "Lingen (Ems)"
    assert wplisten.start_pages("Lingen (Ems)")[0] == "Liste der Baudenkmale in Lingen (Ems)"


def test_luebeck_rows_have_no_state_id():
    """Lübeck: eigene Nummern („Denkmalliste Lübeck Tabellenzeile“) sind keine P6102 (Kollision mit Eutin u. a.)."""
    from glamsync.sources import wplisten
    text = ("== Am Bahnhof ==\n{{Denkmalliste Lübeck Tabellenzeile\n| Id = 1258\n| DB-Id = 2581\n|Bezeichnung =Stellwerk Lp\n"
            "| Adresse = Am Bahnhof 2-10\n| NS=53.86644\n| EW=10.66608\n| Bild = X.jpg\n}}\n"
            "{{Denkmalliste Schleswig-Holstein Tabellenzeile\n| Id = 1258\n|Bezeichnung =Scheune\n| Adresse = Dorfstraße 37\n}}\n")
    rows = wplisten.parse_land_rows(text, "Liste der Kulturdenkmale in Lübeck-St. Lorenz", "sh")
    assert [r.id for r in rows] == ["", "1258"]
