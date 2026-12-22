"""GLEIF-Sätze lesen (ohne Netz)."""

from glamsync.sources import gleif as G


def record():
    return {"id": "5299003R1SPPRIFHWM57", "attributes": {
        "lei": "5299003R1SPPRIFHWM57",
        "entity": {
            "legalName": {"name": "Omterra A/S", "language": "da"},
            "otherNames": [{"name": "Siemens Gamesa Renewable Energy A/S", "language": "da",
                            "type": "PREVIOUS_LEGAL_NAME"},
                           {"name": "SGRE", "type": "TRADING_OR_OPERATING_NAME"}],
            "legalAddress": {"city": "Brande", "country": "DK"},
            "legalForm": {"id": "ZRPO"}, "status": "ACTIVE", "registeredAs": "76486212",
            "creationDate": "1984-12-02T23:00:00Z",
            "eventGroups": [{"groupType": "STANDALONE", "events": [
                {"type": "CHANGE_LEGAL_NAME", "status": "COMPLETED", "effectiveDate": "2026-12-17T23:00:00Z"},
                {"type": "CHANGE_LEGAL_ADDRESS", "status": "COMPLETED", "effectiveDate": "2020-01-01T00:00:00Z"},
                {"type": "CHANGE_LEGAL_NAME", "status": "IN_PROGRESS", "effectiveDate": "2027-02-01T00:00:00Z"}]}],
        }}}


def test_parse_name_history():
    r = G.parse(record())
    assert r.legal_name == "Omterra A/S" and r.language == "da"
    assert r.previous_names == ["Siemens Gamesa Renewable Energy A/S"]  # keine Handelsnamen
    assert r.name_changes == ["2026-12-18"]  # nur abgeschlossene Namensänderungen, Ortsdatum
    assert (r.legal_form, r.registered_as, r.city, r.country) == ("ZRPO", "76486212", "Brande", "DK")
    assert r.created == "1984-12-03"


def test_local_date():
    assert G.local_date("2026-11-25T11:00:00Z") == "2026-11-25"
    assert G.local_date("2026-12-17T23:00:00Z") == "2026-12-18"
    assert G.local_date("") == "" and G.local_date(None) == ""
