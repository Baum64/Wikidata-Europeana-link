from glamsync import config
from glamsync.sources import places

P = places.PLACE_URI


class Client:
    """Zwei Lieferländer; das erste füllt die Facette und wird nach Typ aufgeteilt."""

    def get_json(self, url, params=None, **kw):
        field, qf = params["facet"], params.get("qf", [])
        data = {
            ("COUNTRY",): [("a", 9), ("b", 1)],
            ("edm_place", 'COUNTRY:"a"'): [(P + "1", 5), ("geo:1,2", 4)],
            ("TYPE", 'COUNTRY:"a"'): [("IMAGE", 6), ("TEXT", 3)],
            ("edm_place", 'COUNTRY:"a"', 'TYPE:"IMAGE"'): [(P + "1", 5)],
            ("edm_place", 'COUNTRY:"a"', 'TYPE:"TEXT"'): [(P + "2", 1)],
            ("edm_place", 'COUNTRY:"b"'): [(P + "1", 1)],
        }[(field, *qf)]
        return {"facets": [{"fields": [{"label": l, "count": c} for l, c in data]}]}


def test_places_with_objects_splits_full_facets_and_adds_counts(monkeypatch):
    monkeypatch.setattr(places, "FACET_LIMIT", 2)
    monkeypatch.setattr(config, "EUROPEANA_API_KEY", "x")
    assert places.places_with_objects(Client()) == {"1": 6, "2": 1}
