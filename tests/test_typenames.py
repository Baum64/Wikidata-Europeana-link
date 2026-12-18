

def test_carrier_type_from_library_name():
    from glamsync.typenames import carrier_type, named_type
    assert carrier_type("Institut für Binnenfischerei Potsdam-Sacrow, Bibliothek") == "Institutsbibliothek"
    assert carrier_type("Landesarbeitsgericht Baden-Württemberg, Bibliothek") == "Gerichtsbibliothek"
    assert carrier_type("Bayerisches Staatsministerium für Wirtschaft / Bibliothek") == "Behördenbibliothek"
    assert carrier_type("Bibliothek des Fraunhofer-Instituts für Mikroelektronische Schaltungen") == "Institutsbibliothek"
    assert carrier_type("Städtisches Klinikum, Zentrale Bibliothek") == "Krankenhausbibliothek"
    assert carrier_type("LVR-LandesMuseum Bonn, Bibliothek") == "Museumsbibliothek"
    # Vereine, Stiftungen, Zentren: offen
    assert carrier_type("Zentrum Moderner Orient, Bibliothek, Geisteswissenschaftliche Zentren Berlin e.V.") == ""
    assert carrier_type("Stiftung Reichspräsident-Friedrich-Ebert-Gedenkstätte, Bibliothek") == ""
    assert carrier_type("Stadtbücherei Hof") == ""
    # ein Artwort im Namen geht vor
    assert named_type(["Stadtbibliothek im Klinikum, Bibliothek"], "library") == "Stadtbibliothek"


def test_branch_of_national_museum_is_not_national_museum():
    from glamsync.typenames import official
    assert official(["Bayerisches Nationalmuseum / Museum Kloster Asbach"], "museum") == ""
    assert official(["Germanisches Nationalmuseum"], "museum") == "Nationalmuseum"
