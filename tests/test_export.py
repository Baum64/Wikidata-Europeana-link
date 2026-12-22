

def test_qs_tabs():
    from glamsync.export import qs_tabs
    assert qs_tabs('LAST|Lde|"A | B"') == 'LAST\tLde\t"A | B"'
    assert qs_tabs('#Q1|P1810|"x \\"q\\" |y"|S248|Q2') == '#Q1\tP1810\t"x \\"q\\" |y"\tS248\tQ2'
    assert qs_tabs("## Hinweis a|b") == "## Hinweis a|b"
    assert qs_tabs("-Q1|P31|Q2") == "-Q1\tP31\tQ2"
