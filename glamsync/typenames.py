"""Genauere deutsche Art aus dem Namen („Landesarchiv“, „Heimatmuseum“, „archivio parrocchiale“ →
Pfarrarchiv). Nur feste Wortlisten: Namen wie „Goethemuseum“ sind keine Art."""

from __future__ import annotations

import re

# deutsche Komposita je Gattung, nur als ganzes Wort im Namen
GERMAN = {
    "archive": """Hauptstaatsarchiv Landeshauptarchiv Generallandesarchiv Landesarchiv Staatsarchiv Bundesarchiv
        Stadtarchiv Gemeindearchiv Marktarchiv Amtsarchiv Samtgemeindearchiv Verbandsgemeindearchiv Kreisarchiv
        Kommunalarchiv Universitätsarchiv Hochschularchiv Diözesanarchiv Bistumsarchiv Erzbistumsarchiv
        Pfarrarchiv Klosterarchiv Stiftsarchiv Kirchenkreisarchiv Unternehmensarchiv Firmenarchiv Konzernarchiv
        Wirtschaftsarchiv Filmarchiv Literaturarchiv Musikarchiv Parlamentsarchiv Familienarchiv Adelsarchiv
        Verwaltungsarchiv Sozialarchiv Frauenarchiv Bildarchiv Pressearchiv""",
    "library": """Landesbibliothek Staatsbibliothek Nationalbibliothek Kantonsbibliothek Provinzbibliothek
        Regionalbibliothek Universitätsbibliothek Hochschulbibliothek Fachhochschulbibliothek Stadtbibliothek
        Stadtbücherei Gemeindebibliothek Gemeindebücherei Samtgemeindebibliothek Samtgemeindebücherei
        Marktbibliothek Marktbücherei Ortsbücherei Kreisbibliothek Kreisbücherei Stadtteilbibliothek
        Stadtteilbücherei Zweigbibliothek Zentralbibliothek Schulbibliothek Schulbücherei Pfarrbibliothek
        Pfarrbücherei Diözesanbibliothek Dombibliothek Klosterbibliothek Stiftsbibliothek Kirchenbibliothek
        Gerichtsbibliothek Behördenbibliothek Patientenbibliothek Fachbibliothek Spezialbibliothek
        Forschungsbibliothek Institutsbibliothek Fahrbibliothek Fahrbücherei Musikbibliothek Militärbibliothek
        Archivbibliothek Volksbücherei Leihbibliothek Jugendbibliothek Kinderbibliothek""",
    "museum": """Heimatmuseum Stadtmuseum Dorfmuseum Ortsmuseum Talmuseum Gemeindemuseum Bezirksmuseum
        Kreismuseum Regionalmuseum Landesmuseum Freilichtmuseum Volkskundemuseum Völkerkundemuseum
        Bauernmuseum Bauernhausmuseum Bauernhofmuseum Bergbauernmuseum Landwirtschaftsmuseum Agrarmuseum
        Kunstmuseum Naturkundemuseum Naturmuseum Burgmuseum Schlossmuseum Stiftsmuseum Klostermuseum
        Abteimuseum Pfarrmuseum Diözesanmuseum Dommuseum Römermuseum Keltenmuseum Bergbaumuseum
        Industriemuseum Technikmuseum Eisenbahnmuseum Straßenbahnmuseum Seilbahnmuseum Automuseum
        Automobilmuseum Oldtimermuseum Motorradmuseum Fahrradmuseum Velomuseum Traktormuseum Kutschenmuseum
        Luftfahrtmuseum Schifffahrtsmuseum Marinemuseum Fischereimuseum Feuerwehrmuseum Schulmuseum
        Spielzeugmuseum Puppenmuseum Kindermuseum Literaturmuseum Theatermuseum Filmmuseum Fotomuseum
        Musikinstrumentenmuseum Orgelmuseum Uhrenmuseum Glasmuseum Porzellanmuseum Töpfereimuseum
        Textilmuseum Holzmuseum Steinmetzmuseum Ziegelmuseum Mineralienmuseum Geologiemuseum Waldmuseum
        Forstmuseum Jagdmuseum Weinmuseum Weinbaumuseum Biermuseum Brauereimuseum Schnapsmuseum
        Apothekenmuseum Handwerksmuseum Gewerbemuseum Mühlenmuseum Hüttenmuseum Salzmuseum Zollmuseum
        Postmuseum Polizeimuseum Militärmuseum Kriegsmuseum Festungsmuseum Friedensmuseum Krippenmuseum
        Bibelmuseum Frauenmuseum Schokoladenmuseum Tabakmuseum Computermuseum Rundfunkmuseum
        Architekturmuseum Medizinmuseum Skimuseum Brauchtumsmuseum""",
}
# „Universitäts- und Landesbibliothek“, „Stadt- und Kreisarchiv“
_PAIR = r"(?:(?:stadt|kreis|gemeinde|universitäts|landes|hochschul|pfarr|schul|markt|staats|dom|volks)- (?:und|&) )"
_GERMAN = {genus: re.compile(rf"(?<![\w-])({_PAIR}*)({'|'.join(sorted(words.split(), key=len, reverse=True))})"
                             rf"(?![\w-])", re.I)
           for genus, words in GERMAN.items()}
_CANONICAL = {w.casefold(): w for words in GERMAN.values() for w in words.split()}

# Wendungen in anderen Sprachen (Name klein, Apostroph '). Bei Archiven und Bibliotheken gilt die
# erste passende Zeile (genauere zuerst), bei Museen nur eine eindeutige Art.
FOREIGN = {
    "archive": [
        ("Staatsarchiv", r"archivio di stato|rijksarchief|archiwum państwowe"),
        ("Pfarrarchiv", r"ar(?:chivo|xiu) parroquial"),
        ("Diözesanarchiv", r"archivo (?:histórico )?(?:archi)?diocesano|arxiu diocesà|"
                           r"archiwum (?:archi)?diecezjalne"),
        ("Domarchiv", r"archivo (?:de la catedral|catedralicio)|arxiu capitular"),
        ("Provinzarchiv", r"(?:archivo (?:histórico )?|arxiu (?:històric )?)provincial"),
        ("Regionalarchiv", r"arxiu (?:històric )?comarcal|egnsarkiv"),
        ("Kommunalarchiv", r"archivo (?:histórico )?municipal|ar(?:xiu|quivo) (?:històric )?municipal|"
                           r"udal artxibo"),
        ("Universitätsarchiv", r"archivo (?:de la )?universidad|arxiu (?:de la )?universitat|archiwum uniwersytetu"),
        ("Landesarchiv", r"\blandsarkivet"),
        ("Nationalarchiv", r"rigsarkivet|archivo histórico nacional"),
        ("Stadtarchiv", r"\bstadsarkiv"),
        ("Lokalarchiv", r"lokalarkiv|lokalhistorisk(?:e)? (?:arkiv|samling)"),
        ("Pfarrarchiv", r"archivio (?:storico )?(?:parrocchiale|della parrocchia)|^parrocchia\b|parochiearchief|"
                        r"parochie\b"),
        ("Diözesanarchiv", r"archivio (?:storico )?(?:arci)?(?:diocesano|vescovile)|archivio (?:storico )?"
                           r"arcivescovile|archivio (?:storico )?(?:della )?(?:arci)?diocesi|^(?:arci)?diocesi d|"
                           r"archives diocésaines|bisdomarchief|archief van het bisdom|diocesaan archief|"
                           r"bisschoppelijk archief"),
        ("Klosterarchiv", r"archivio (?:storico )?(?:del (?:monastero|convento)|dell'abbazia)|abdijarchief|"
                          r"kloosterarchief"),
        ("Universitätsarchiv", r"archivio (?:storico )?(?:dell'università|universitario|di ateneo|dell'ateneo)|"
                               r"universiteitsarchief|^università degli studi"),
        ("Departementarchiv", r"archives départementales"),
        ("Nationalarchiv", r"archives nationales"),
        ("Regionalarchiv", r"archives régionales|regionaal archief|streekarchi|regionaal historisch centrum"),
        ("Provinzarchiv", r"provinciaal archief|provinciearchief"),
        ("Stadtarchiv", r"\bstadsarchief"),
        ("Kommunalarchiv", r"archivio (?:storico )?(?:comunale|civico|del comune)|^comune d|"
                           r"archives (?:municipales|communales)|gemeentearchief|gemeentelijke? archief"),
        ("Stiftungsarchiv", r"archivio (?:storico )?della fondazione|^fondazione\b"),
        ("Schularchiv", r"^(?:direzione didattica|liceo|scuola (?:primaria|media|secondaria|elementare|statale)|istituto (?:comprensivo|tecnico|professionale|"
                        r"magistrale|d'istruzione|statale d'istruzione))\b"),
        ("Unternehmensarchiv", r"\(numero rea\b"),  # Handelsregisternummer
        ("Vereinsarchiv", r"^(?:associazione|club alpino)\b"),
    ],
    "library": [
        ("katholische öffentliche Bücherei", r"katholische öffentliche (?:büch|bib)|\bköb\b"),
        ("Woiwodschaftsbibliothek", r"wojewódzka (?:i miejska )?biblioteka"),
        ("Kreisbibliothek", r"powiatowa (?:i miejska )?biblioteka"),
        ("pädagogische Bibliothek", r"pedagogiczna biblioteka|biblioteka pedagogiczna"),
        ("Gemeindebibliothek", r"gminna biblioteka"),
        ("Stadtbibliothek", r"miejska biblioteka"),
        ("Diözesanbibliothek", r"biblioteca diocesana|biblioteka diecezjalna"),
        ("Universitätsbibliothek", r"biblioteca universitària|biblioteka uniwersytecka|universitetsbibliotek"),
        ("Provinzbibliothek", r"biblioteca (?:pública )?provincial"),
        ("Zentralbibliothek", r"centralbibliotek"),
        ("Schulbibliothek", r"biblioteca escolar|skolebibliotek"),
        ("öffentliche Bibliothek", r"biblioteca pública|biblioteca municipal|(?:udal|herri) liburutegi|"
                                   r"biblioteka publiczna|folkebibliotek"),
        ("evangelische öffentliche Bücherei", r"evangelische öffentliche (?:büch|bib)"),
        ("Pfarrbibliothek", r"biblioteca parrocchiale"),
        ("Diözesanbibliothek", r"biblioteca (?:storica )?(?:arci)?(?:diocesana|vescovile)|biblioteca arcivescovile|"
                               r"biblioteca (?:della )?(?:arci)?diocesi|bibliothèque diocésaine"),
        ("Klosterbibliothek", r"biblioteca (?:del |dell'|della )?(?:monastero|convento|abbazia|certosa)|"
                              r"abdijbibliotheek|bibliotheek van de .*abdij\b"),
        ("Seminarbibliothek", r"biblioteca (?:del )?seminario"),
        ("Schulbibliothek", r"biblioteca (?:scolastica|del liceo|dell'istituto (?:comprensivo|tecnico|"
                            r"(?:statale )?d'istruzione))|biblioteca .*(?:scuola (?:primaria|media|"
                            r"secondaria|elementare)|\biis\b|istituto (?:statale )?(?:di |d')istruzione)"),
        ("Gerichtsbibliothek", r"biblioteca .*(?:corte d(?:i |')appello|\btribunale\b)"),
        ("Militärbibliothek", r"biblioteca militare"),
        ("Museumsbibliothek", r"biblioteca del museo"),
        ("Archivbibliothek", r"biblioteca dell'archivio"),
        ("Universitätsbibliothek", r"biblioteca universitaria|bibliothèque universitaire|"
                                   r"bibliothèque de l'université|universiteitsbibliotheek"),
        ("Departementbibliothek", r"bibliothèque départementale"),
        ("Provinzbibliothek", r"provinciale bibliotheek"),
        ("Mediathek", r"médiathèque|mediateca"),
        ("öffentliche Bibliothek", r"biblioteca (?:comunale|civica|municipale)|öffentliche (?:bücherei|bibliothek)|"
                                   r"bibliothèque (?:municipale|communale)|openbare bibliotheek"),
    ],
    "museum": [
        ("Diözesanmuseum", r"muse[oiu] (?:arci|archi)?diocesa|musée diocésain|diocesaan museum|"
                           r"muzeum (?:archi)?diecezjalne"),
        ("Dommuseum", r"museo (?:catedralicio|de la catedral)|muzeum katedralne"),
        ("archäologisches Museum", r"archeologic|archéologi|archeologisch|archäologiemuseum|arqueol|arkæolog"),
        ("Naturkundemuseum", r"storia naturale|naturalistic|histoire naturelle|sciences naturelles|natuurmuseum|"
                             r"natuurhistorisch|ciencias naturales|ciències naturals|historia natural|"
                             r"muzeum przyrodnicze|naturhistorisk"),
        ("ethnologisches Museum", r"etnografic|ethnograph|etnográf|etnogràf|etnològ|etnológ|etnografisk"),
        ("Kunstmuseum", r"pinacoteca|(?:muse[oi]|galleria) (?:civic[oa] )?(?:d'|di )arte|beaux[- ]arts|"
                        r"musée d'art\b(?! et)|"
                        r"kunstmuseum|museum (?:voor|van) (?:schone|moderne|hedendaagse) kunst|bellas artes|"
                        r"belles arts|arte contemporáneo|art contemporani|muzeum sztuki"),
        ("historisches Museum", r"museo (?:civico )?storico\b|musée d'histoire(?! naturelle)(?! et)|"
                                r"(?<!\w)historisch museum|museo (?:de )?historia\b(?! natural)|museu d'història(?! natural)|"
                                r"muzeum historyczne"),
        ("Nationalmuseum", r"muzeum narodowe|muse[ou] na[cz]ional"),
        ("Regionalmuseum", r"muzeum (?:regionalne|okręgowe|ziemi\b)|egnsmuseum|muse[ou] comarcal|streekmuseum"),
        ("Stadtmuseum", r"\bbymuseum|muzeum miejskie|museu de la ciutat|museo de la ciudad|stadsmuseum"),
        ("Freilichtmuseum", r"\bskansen\b|frilandsmuseum|openluchtmuseum"),
        ("Ecomuseum", r"ecomuse[ou]|écomusée"),
        ("Eisenbahnmuseum", r"museo ferroviario|musée du chemin de fer|spoorwegmuseum|muse[ou] del ferrocarril|"
                            r"muzeum kolejnictwa|jernbanemuseum"),
        ("Technikmuseum", r"muzeum techniki|teknisk museum"),
        ("Straßenbahnmuseum", r"trammuseum|tramwaymuseum"),
        ("Luftfahrtmuseum", r"musée de l'aviation|museo dell'aviazione|luchtvaartmuseum"),
        ("Automuseum", r"musée de l'automobile|museo dell'automobile"),
        ("Schifffahrtsmuseum", r"scheepvaartmuseum"),
        ("Spielzeugmuseum", r"musée du jouet|museo del giocattolo|speelgoedmuseum|museo del juguete|"
                            r"museu del joguet|muzeum zabawek|legetøjsmuseum"),
        ("Schulmuseum", r"musée de l'école|museo della scuola|schoolmuseum|museo pedagógico|skolemuseum"),
        ("Bergbaumuseum", r"musée de la mine|museo minerario|mijnmuseum"),
        ("Weinbaumuseum", r"musée de la vigne|musée du vin\b|museo del vino|museu del vi\b"),
        ("Militärmuseum", r"musée militaire|museo militare|muse[ou] militar\b|muzeum (?:wojska|oręża)"),
        ("Kriegsmuseum", r"oorlogsmuseum"),
        ("Dorfmuseum", r"dorpsmuseum"),
        ("Heimatmuseum", r"heemmuseum|heemkundig"),
        ("Volkskundemuseum", r"volkskundemuseum"),
        ("Feuerwehrmuseum", r"brandweermuseum"),
        ("Rundfunkmuseum", r"radiomuseum"),
        ("Landwirtschaftsmuseum", r"landbouwmuseum|muzeum rolnictwa|landbrugsmuseum"),
        ("Bauernhausmuseum", r"boerderijmuseum"),
        ("Landwirtschaftsmuseum", r"landwirtschaftliches museum"),
        ("Fischereimuseum", r"visserijmuseum"),
        ("Modemuseum", r"modemuseum"),
        ("Kindermuseum", r"kindermuseum"),
    ],
}
_FOREIGN = {genus: [(word, re.compile(rx)) for word, rx in rows] for genus, rows in FOREIGN.items()}

# Wörter, die nur die Gattung nennen: jede Art aus dem Namen geht vor
PLAIN = {"Museum": "museum", "Spezialmuseum": "museum", "Archiv": "archive", "Bibliothek": "library",
         "Bücherei": "library"}
_PUBLIC = {w for w in GERMAN["library"].split()
           if re.match(r"(?:Stadt|Gemeinde|Samtgemeinde|Markt|Ortsb|Kreis|Zweig|Zentral|Volks|Fahr)", w)}
_PUBLIC |= {"katholische öffentliche Bücherei", "evangelische öffentliche Bücherei"}
_ACADEMIC = {"Universitätsbibliothek", "Hochschulbibliothek", "Landesbibliothek", "Fachhochschulbibliothek"}
# vorhandenes Artwort → Wörter aus dem Namen, die es genauer machen
NARROWER = {
    "Kommunalarchiv": {"Stadtarchiv", "Gemeindearchiv", "Marktarchiv", "Amtsarchiv", "Samtgemeindearchiv",
                       "Verbandsgemeindearchiv"},
    "Staatsarchiv": {"Hauptstaatsarchiv", "Landeshauptarchiv", "Generallandesarchiv", "Landesarchiv"},
    "öffentliche Bibliothek": _PUBLIC,
    "wissenschaftliche Bibliothek": _ACADEMIC,
    "Privatbibliothek": {"Diözesanbibliothek", "Klosterbibliothek", "Seminarbibliothek", "Pfarrbibliothek",
                         "Stiftsbibliothek", "Dombibliothek"},
}
GENUS = {**PLAIN, "Kommunalarchiv": "archive", "Staatsarchiv": "archive", "öffentliche Bibliothek": "library",
         "wissenschaftliche Bibliothek": "library", "Privatbibliothek": "library",
         "Universitätsbibliothek": "library"}


# Rang im Namen, den P31 oft nicht kennt („Landesarchiv“ statt „Staatsarchiv“): geht jeder Art vor
OFFICIAL = {"archive": {"Hauptstaatsarchiv", "Landeshauptarchiv", "Generallandesarchiv", "Landesarchiv"},
            "library": {"Landesbibliothek", "Kantonsbibliothek", "Nationalbibliothek"}}


_NATIONAL_MUSEUM = re.compile(r"(?i)\bnationalmuseum\b|\bnationalmuseet\b|\bmuzeum narodowe\b")


def official(names: list[str], genus: str) -> str:
    """Rangbezeichnung aus dem Namen („Universitäts- und Landesbibliothek“, „Muzeum Narodowe“ →
    Nationalmuseum, dessen P31 sonst eine beliebige Sammlungsart liefert); sonst leer."""
    if genus == "museum":
        # „Bayerisches Nationalmuseum / Museum Kloster Asbach“: Zweigmuseum, der Träger heißt Nationalmuseum
        return "Nationalmuseum" if any(_NATIONAL_MUSEUM.search(n) and not re.search(r" / |, ", n)
                                       for n in names) else ""
    ranks = OFFICIAL.get(genus, set())
    for n in names:
        word = _german(n, genus) if ranks else ""
        if word and any(word.endswith(r) for r in ranks):
            return word
    return ""


def _german(name: str, genus: str) -> str:
    hits = []
    for m in _GERMAN[genus].finditer(name):
        if re.search(r"(?i)\b(?:im|beim) $", name[:m.start()]):
            continue  # „Familienarchiv im Landesarchiv“: nennt den Verwahrer
        word = _CANONICAL[m.group(2).casefold()]
        if m.group(1):  # Doppelbezeichnung: „Universitäts- und Landesbibliothek“
            head = m.group(1).replace("&", "und")
            word = head[0].upper() + re.sub(r"(?<=und )(\w)", lambda x: x.group(1).upper(), head[1:]) + word
        hits.append(word)
    if genus == "museum" and len(set(hits)) > 1:
        return ""
    return hits[0] if hits else ""


def _foreign(name: str, genus: str) -> str:
    n = " ".join(name.replace("’", "'").casefold().split())
    hits = [word for word, rx in _FOREIGN[genus] if rx.search(n)]
    if genus == "museum" and len(hits) > 1:
        return ""
    return hits[0] if hits else ""


# Bibliothek einer Einrichtung („Landesarbeitsgericht …, Bibliothek“, „Bibliothek des Fraunhofer-Instituts …“):
# die Art folgt aus dem Träger. Nur eindeutige Trägerwörter, in der Reihenfolge des Vorrangs; Vereine,
# Stiftungen, „Zentrum“ und „Akademie“ bleiben offen (nie raten).
CARRIER = [
    ("Gerichtsbibliothek", r"gericht|staatsanwaltschaft"),
    ("Parlamentsbibliothek", r"\b(?:land|bundes)tag\b|abgeordnetenhaus|bürgerschaft\b"),
    ("Behördenbibliothek", r"ministerium|\b(?:bundes|landes|amt|ämter)\w*amt\b|\bamt\b|behörde|bundesanstalt|"
                           r"landesanstalt|senatsverwaltung|regierungspräsidium|bezirksregierung|statistisches|rechnungshof|"
                           r"bundesagentur|agentur für arbeit|"
                           r"\bpolizei|auswärtigen amt"),
    ("Krankenhausbibliothek", r"klinikum|klinik\b|kliniken|krankenhaus|hospital"),
    ("Museumsbibliothek", r"museum|museen\b|kunsthalle|galerie\b"),
    ("Archivbibliothek", r"archiv\b"),
    ("Klosterbibliothek", r"kloster|abtei\b"),
    ("Institutsbibliothek", r"institut"),
    ("Hochschulbibliothek", r"hochschule|university of applied sciences"),
]
_CARRIER = [(w, re.compile(rx, re.I)) for w, rx in CARRIER]
_CARRIER_FORM = re.compile(r"^(?P<a>.+?)\s*[,/]\s*(?:(?:zentrale|wissenschaftliche|fach)\s*)?(?:bibliothek|bücherei|library)"
                           r"(?:\s+[\w-]+){0,3}$|^(?:bibliothek|bücherei)\s+(?:des|der|im|am|beim)\s+(?P<b>.+)$", re.I)


def carrier_type(name: str) -> str:
    """Art der Bibliothek aus dem Träger im Namen; sonst leer."""
    m = _CARRIER_FORM.match(" ".join(name.split()))
    if not m:
        return ""
    carrier = m.group("a") or m.group("b")
    return next((w for w, rx in _CARRIER if rx.search(carrier)), "")


def named_type(names: list[str], genus: str) -> str:
    """Art der Gattung, die einer der Namen nennt (Reihenfolge = Vorrang); sonst leer. Bei Bibliotheken
    zuletzt die Art aus dem Träger („…, Bibliothek“)."""
    if genus not in GERMAN:
        return ""
    word = next((w for n in names if (w := _german(n, genus) or _foreign(n, genus))), "")
    if not word and genus == "library":
        word = next((w for n in names if (w := carrier_type(n))), "")
    return word


def refine(word: str, names: list[str]) -> str:
    """Genaueres Artwort laut Name, wenn `word` nur die Gattung oder eine Oberart nennt; sonst `word`."""
    genus = GENUS.get(word)
    named = named_type(names, genus) if genus else ""
    if not named or named == word:
        return word
    if word in PLAIN or named in NARROWER.get(word, ()):
        return named
    if " und " in named and named.endswith("bibliothek") and word in ("Universitätsbibliothek",
                                                                      "wissenschaftliche Bibliothek"):
        return named
    return word
