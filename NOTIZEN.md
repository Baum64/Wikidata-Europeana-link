# Notizen

Arbeitsnotizen zum Repository. Der Abschnitt zwischen den Markierungen wird erzeugt.

<!-- scientists-props:start -->
## Properties und QIDs (`scientists props`, Stand 2026-12-08)

Live gelesen über `wbgetentities`. Datentypabweichung = Abbruch; Labelabweichung = Rückfrage.

| Property | erwartet | Label en | Label de | Datentyp | Status | geplante Qualifikatoren nicht erlaubt |
|---|---|---|---|---|---|---|
| P31 | instance of | instance of | ist ein(e) | wikibase-item | ok |  |
| P21 | sex or gender | sex or gender | Geschlecht | wikibase-item | ok |  |
| P27 | country of citizenship | country of citizenship | Land der Staatsangehörigkeit | wikibase-item | ok |  |
| P569 | date of birth | date of birth | Geburtsdatum | time | ok |  |
| P570 | date of death | date of death | Sterbedatum | time | ok |  |
| P19 | place of birth | place of birth | Geburtsort | wikibase-item | ok |  |
| P20 | place of death | place of death | Sterbeort | wikibase-item | ok |  |
| P106 | occupation | occupation | Tätigkeit | wikibase-item | ok |  |
| P101 | field of work | field of work | Arbeitsgebiet | wikibase-item | ok |  |
| P69 | educated at | educated at | besuchte Bildungseinrichtung | wikibase-item | ok |  |
| P512 | academic degree | academic degree | akademischer Grad | wikibase-item | ok |  |
| P1026 | doctoral thesis | academic thesis | Hochschulschrift | wikibase-item | ok |  |
| P184 | doctoral advisor | doctoral advisor | Promotionsbetreuer | wikibase-item | ok |  |
| P185 | doctoral student | doctoral student | Doktorand | wikibase-item | ok |  |
| P1066 | student of | student of | Schüler von | wikibase-item | ok |  |
| P802 | student | student | Schüler | wikibase-item | ok |  |
| P108 | employer | employer | Arbeitgeber | wikibase-item | ok |  |
| P1416 | affiliation | affiliation | Zugehörigkeit zu | wikibase-item | ok |  |
| P39 | position held | position held | öffentliches Amt oder Stellung | wikibase-item | ok |  |
| P937 | work location | work location | Wirkungsort | wikibase-item | ok |  |
| P551 | residence | residence | Wohnsitz | wikibase-item | ok |  |
| P463 | member of | member of | Mitglied von | wikibase-item | ok |  |
| P166 | award received | award received | Auszeichnung | wikibase-item | ok |  |
| P800 | notable work | notable work | bedeutendes Werk | wikibase-item | ok |  |
| P61 | discoverer or inventor | discoverer or inventor | Entdecker, Erfinder oder Konstrukteur | wikibase-item | ok |  |
| P575 | time of discovery or invention | time of discovery or invention | Zeitpunkt der Entdeckung oder Erfindung | time | ok |  |
| P138 | named after | named after | benannt nach | wikibase-item | ok |  |
| P50 | author | author | Autor | wikibase-item | ok |  |
| P485 | archives at | archives at | archiviert in | wikibase-item | ok |  |
| P227 | GND ID | GND ID | GND-Kennung | external-id | ok |  |
| P214 | VIAF cluster ID | VIAF cluster ID | VIAF-Clusterkennung | external-id | ok |  |
| P496 | ORCID iD | ORCID iD | ORCID-Kennung | external-id | ok |  |
| P549 | Mathematics Genealogy Project ID | Mathematics Genealogy Project ID | MGP-ID | external-id | ok |  |
| P1153 | Scopus author ID | Scopus author ID | Scopus-Autorenkennung | external-id | ok |  |
| P10283 | OpenAlex ID | OpenAlex ID | OpenAlex-Kennung | external-id | ok |  |
| P7902 | Deutsche Biographie (GND) ID | Deutsche Biographie (GND) ID | Deutsche-Biographie-Kennung | external-id | ok |  |
| P7704 | Europeana entity | Europeana entity | Europeana-Kennung | external-id | ok |  |
| P13081 | DDB institution ID | DDB institution ID | DDB-Institutionen-ID | external-id | ok |  |
| P791 | ISIL | ISIL | ISIL | external-id | ok |  |
| P6782 | ROR ID | ROR ID | ROR-Kennung | external-id | ok |  |
| P571 | inception | inception | Datum der Gründung, Entstehung, Erbauung | time | ok |  |
| P576 | dissolved | dissolved, abolished or demolished | Auflösungsdatum | time | ok |  |
| P17 | country | country | Staat | wikibase-item | ok |  |
| P131 | located in the administrative territorial entity | located in the administrative territorial entity | liegt in der Verwaltungseinheit | wikibase-item | ok |  |
| P159 | headquarters location | headquarters location | Hauptverwaltung | wikibase-item | ok |  |
| P625 | coordinate location | coordinate location | geographische Koordinaten | globe-coordinate | ok |  |
| P112 | founded by | founder | Gründer | wikibase-item | ok |  |
| P1037 | director/manager | director / manager | Leiter | wikibase-item | ok |  |
| P361 | part of | part of | ist Teil von | wikibase-item | ok |  |
| P527 | has part(s) | has part(s) | besteht aus | wikibase-item | ok |  |
| P749 | parent organization | parent organization or unit | übergeordnete Organisation | wikibase-item | ok |  |
| P355 | subsidiary | child organization or unit | nachgeordnete Organisation | wikibase-item | ok |  |
| P1365 | replaces | replaces | ersetzt | wikibase-item | ok |  |
| P1366 | replaced by | replaced by | ersetzt durch | wikibase-item | ok |  |
| P2868 | subject has role | subject has role | Subjekt fungiert als | wikibase-item | ok |  |
| P518 | applies to part | applies to part | betroffener Teil | wikibase-item | ok |  |
| P856 | official website | official website | offizielle Website | url | ok |  |
| P248 | stated in | stated in | nachgewiesen in | wikibase-item | ok |  |
| P854 | reference URL | reference URL | URL der Fundstelle | url | ok |  |
| P813 | retrieved | retrieved | abgerufen am | time | ok |  |
| P304 | page(s) | page(s) | Seite(n) | string | ok |  |
| P1810 | subject named as | subject named as | genannt als | string | ok |  |
| P580 | start time | start time | Startzeitpunkt | time | ok |  |
| P582 | end time | end time | Endzeitpunkt | time | ok |  |
| P585 | point in time | point in time | Zeitpunkt/Stand | time | ok |  |
| P1545 | series ordinal | series ordinal | Ordnungsnummer | string | ok |  |
| P8274 | living people protection class | living people protection class | Lebende-Personen-Schutzklasse | wikibase-item | ok |  |
| P2302 | property constraint | property constraint | Eigenschaftseinschränkung | wikibase-item | ok |  |
| P2308 | class | class | Klasse | wikibase-item | ok |  |
| P2309 | relation | relation | Beziehung | wikibase-item | ok |  |
| P2306 | property | property | Eigenschaft | wikibase-property | ok |  |
| P2305 | item of property constraint | item of property constraint | Datenobjekt | wikibase-item | ok |  |
| P2316 | constraint status | constraint status | Einschränkungsstatus | wikibase-item | ok |  |
| P5314 | property scope | property scope | Anwendungsbereich der Eigenschaft | wikibase-item | ok |  |
| P172 | ethnic group | ethnic group | Bevölkerungsgruppe | wikibase-item | ok |  |
| P140 | religion or worldview | religion or worldview | Religion oder Weltanschauung | wikibase-item | ok |  |
| P91 | sexual orientation | sexual orientation | sexuelle Orientierung | wikibase-item | ok |  |
| P102 | member of political party | member of political party | Parteizugehörigkeit | wikibase-item | ok |  |

### Constraints der geschriebenen Properties

Subjekttyp/Werttyp: Klassen (Relation); erlaubte Qualifikatoren: vollständige Liste.

- **P31** instance of: allowed qualifiers constraint: P1264, P2241, P1013, P1534, P3005, P5102, P1114, P1480, P805, P1012, P1310, P3680, P459, P1932, P4649, P2210, P7452, P1001, P5168, P1011, P585, P1810, P1706, P5830, P6072, P1532, P580, P582, P3415, P3416, P1326, P1319, P8554, P1568, P1571, P5817, P1545, P155, P156, P1365, P1366, P5816, P8032, P10241, P1552, P12506, P1056, P376, P407, P1107, P12912, P12913, P10663, P1591, P1027, P12992, P12995, P12994, P12993, P4330, P921, P361, P527, P2670, P13044, P8555, P887, P144, P16, P749, P186, P460, P138, P131, P1268, P1531, P6001, P13188, P828, P1269, P1542, P118, P1354, P2389, P708, P1535, P13308, P81, P170, P12328, P518, P1547, P2559, P945, P2868, P3831, P611, P1376, P8115, P1336, P13359, P101, P571, P1192, P13718, P2283, P13883, P13884, P1416, P547, P1683, P366, P7528, P1793, P1478, P279, P1050, P437, P5607, P195, P3113, P6477, P4241, P495, P7888, P17, P8327, P1454, P291, P2360, P452, P5004; property scope constraint: Q54828448, Q54828449
- **P21** sex or gender: property scope constraint: Q54828448, Q54828449; allowed qualifiers constraint: P580, P582, P1480, P5102, P2241, P7452, P518, P7528, P8555, P1319, P8554, P1326, P6949, P1932, P10663, P3680, P459, P13589; subject type constraint: Q5 human, Q729 animal, Q115537581 imaginary character, Q15619164 abstract being, Q201662 alter ego, Q40614 fossil, Q7239 organism, Q11012 robot, Q10832 sex doll, Q79600797 synthetic voice, Q16521 taxon, Q1285470 kunya, Q26513 human fetus, Q2345820 stillborn child, Q111282474 doll or action figure model, Q2593744 fictional creature, Q168658 doll, Q15707583 fictional taxon, Q26401003 individual animal, Q61002 pseudonym, Q193291 spirit, Q2239243 mythical creature, Q24577895 mythical group of characters, Q4271324 mythical character (Q21503252)
- **P27** country of citizenship: value-type constraint: Q96196009 former or current state, Q57662985 country in a fiction work, Q6266 nation, Q161243 dependent territory, Q148837 polis, Q2775969 fictional planet, Q231002 nationality, Q170156 confederation, Q6256 country, Q3024240 historical country, Q15239622 disputed territory, Q1145276 fictional country, Q133442 city-state, Q1048835 political territorial entity, Q3624078 sovereign state, Q48349 empire, Q42138 citizenship, Q133156 colony, Q107390 federated state (Q21503252); subject type constraint: Q5 human, Q21070598 figure that may or may not be fictional, Q95074 fictional character, Q15632617 fictional human, Q217438 demonym, Q16334295 group of humans (Q30208840); allowed qualifiers constraint: P580, P582, P805, P1480, P1534, P828, P5102, P1264, P1310, P2241, P1545, P1319, P1326, P3680, P7452, P8555, P8554, P10663, P6885, P7528, P518, P945, P3831, P3629, P813, P3842; property scope constraint: Q54828448, Q54828449
- **P569** date of birth: property scope constraint: Q54828448, Q54828449; allowed qualifiers constraint: P459, P805, P1319, P1326, P1480, P1013, P2241, P1310, P4241, P4895, P5102, P3680, P421, P7452, P1932, P10663, P837, P3831, P31, P8327; subject type constraint: Q5 human, Q95074 fictional character, Q21070568 human whose existence is disputed, Q146 cat, Q144 dog, Q726 horse, Q3542731 fictional animal character, Q30017383 fictional organism, Q13002315 legendary figure, Q75855169 hypothetical person, Q64520857 fictional human formerly considered to be historical, Q64643615 prosopographical phantom, Q18347143 Hominin fossil, Q2345820 stillborn child, Q57812611 captive mammal, Q611804 clonal colony, Q729 animal, Q10855152 individual organism (Q21503252); single-best-value constraint; citation-needed constraint
- **P570** date of death: subject type constraint: Q5 human, Q95074 fictional character, Q7239 organism, Q215627 person, Q13002315 legendary figure, Q16334295 group of humans, Q21070568 human whose existence is disputed, Q115537581 imaginary character, Q14514600 group of fictional characters (Q21503252); allowed qualifiers constraint: P1480, P1319, P1326, P7452, P2241, P4241, P459, P3629, P805, P5102, P3680, P4895, P421, P6949, P1932, P7528, P10663, P3831, P1310, P31, P1442, P1684, P509, P8327, P793; single-best-value constraint; property scope constraint: Q54828448, Q54828449, Q54828450; citation-needed constraint
- **P19** place of birth: allowed qualifiers constraint: P17, P131, P5607, P4856, P670, P6375, P669, P1810, P1932, P5102, P805, P3680, P1310, P1480, P459, P18, P1065, P2960, P2241, P7452, P206, P10663, P518, P3842, P2210, P708, P8338, P6885, P625, P276, P3831; subject type constraint: Q5 human, Q729 animal, Q15619164 abstract being, Q95074 fictional character, Q21070568 human whose existence is disputed, Q14514600 group of fictional characters, Q340069 processional giant, Q14756018 twins, Q22988604 mythological Greek character, Q16334295 group of humans, Q20643955 human biblical figure (Q21503252); value-type constraint: Q2221906 geographic location, Q3895768 fictional location, Q27096213 geographic entity, Q3238337 mythical location, Q6999 astronomical object, Q11446 ship, Q16391167 vessel, Q18670171 fictional vessel, Q811979 built structure, Q115095765 location quality, Q4130 orbit, Q219858 zone (Q30208840); single-best-value constraint; citation-needed constraint; property scope constraint: Q54828448, Q54828449
- **P20** place of death: subject type constraint: Q5 human, Q7239 organism, Q15619164 abstract being, Q95074 fictional character, Q4271324 mythical character, Q21070568 human whose existence is disputed, Q13002315 legendary figure, Q30017383 fictional organism, Q16334295 group of humans, Q14514600 group of fictional characters, Q24334685 mythical entity (Q30208840); allowed qualifiers constraint: P17, P131, P805, P1480, P625, P1932, P670, P6375, P1013, P5102, P3680, P1310, P7452, P2241, P276, P7528, P1441, P669, P459, P8338, P4856, P2044, P654, P1810, P10663, P3842, P6885, P708, P3831, P518; single-best-value constraint; citation-needed constraint; property scope constraint: Q54828448, Q54828449; value-type constraint: Q2221906 geographic location, Q3895768 fictional location, Q27096213 geographic entity, Q837142 nursing home, Q4260475 medical facility, Q3238337 mythical location, Q178561 battle, Q16917 hospital, Q6999 astronomical object, Q67140121 residential facility, Q13226383 facility, Q55438959 at sea, Q41176 building, Q618123 geographical feature, Q233324 seminary, Q4130 orbit, Q219858 zone, Q112872396 type of educational institution (Q30208840)
- **P106** occupation: property scope constraint: Q54828448, Q54828449; value-type constraint: Q12737077 occupation, Q28640 profession, Q17305127 fictional profession, Q192581 job activity, Q47472256 fictional religious occupation, Q480319 title of authority, Q4164871 position, Q115580828 fictional analog of an occupation, Q63188808 Catholic vocation, Q63188683 Christian religious occupation, Q21451536 fictional office, position, or title, Q228534 working animal, Q108377574 Islamic religious occupation, Q4504549 religious role, Q9363889 literary translator (Q30208840); subject type constraint: Q215627 person, Q21070598 figure that may or may not be fictional, Q95074 fictional character, Q5 human, Q11012 robot, Q11415657 professional name, Q26401003 individual animal, Q228534 working animal, Q10855152 individual organism, Q61002 pseudonym, Q3046146 married couple (Q21503252); allowed qualifiers constraint: P580, P582, P136, P1932, P101, P1995, P585, P276, P108, P425, P937, P1365, P1366, P131, P1480, P1534, P945, P400, P7452, P2241, P10663, P805, P1013, P2283, P2868, P1810, P1264, P1552, P5102, P3629, P8554, P8555, P708, P1319, P800, P7528, P1416, P2210, P1326, P768, P12912, P12913, P12992, P767, P453, P1056, P2389, P1001, P121, P2541, P531, P607, P7779, P1268, P6001, P1303, P463, P611, P7604, P5096, P102, P5832, P4100, P748, P921, P3919, P3831, P4241, P793, P825, P13883, P13884, P1344, P13044, P7163, P3438, P2650, P3680, P742, P1310
- **P101** field of work: subject type constraint: Q5 human, Q106559804 person or organization, Q16334295 group of humans, Q729 animal, Q4164871 position, Q95074 fictional character, Q215627 person, Q1002697 periodical, Q14623646 fictional organization, Q170584 project, Q8148 industry, Q33506 museum, Q618779 award, Q114834437 conference, Q7406919 service, Q13473501 collective, Q4271324 mythical character, Q735 art, Q68773434 center, Q132241 festival, Q1003030 test, Q546113 public policy, Q702269 professional, Q24354 theatre building, Q288514 fair, Q464980 exhibition, Q13226383 facility, Q13442814 scholarly article, Q737498 academic journal, Q18918145 academic journal article, Q571 book, Q21481766 scholarly chapter, Q11826511 scientific work, Q15275719 recurring event, Q42240 research, Q8513 database, Q17537576 creative work, Q1497649 memory institution, Q268592 industry, Q3533467 group action, Q21070568 human whose existence is disputed, Q126152628 fictional industry, Q151885 concept, Q122460187 fictional concept, Q10383930 academic work, Q2133344 space mission, Q40218 spacecraft, Q108117266 fictional facility, Q24902509 human activity, Q820655 statute, Q431289 brand, Q476300 competition (Q30208840); property scope constraint: Q54828448, Q54828449
- **P69** educated at: property scope constraint: Q54828448, Q54828449; subject type constraint: Q5 human, Q95074 fictional character, Q18204 class, Q508719 alumnus (Q30208840); value-type constraint: Q2385804 educational institution, Q15690029 fictional educational institution, Q23005223 division of an educational institution, Q44613 monastery, Q1128397 convent, Q2023606 education program, Q16519632 scientific organization, Q16917 hospital, Q5341295 educational organization, Q504703 seminar, Q20860083 educational facility, Q15893266 former entity, Q43229 organization, Q96086516 former educational institution, Q32053225 training organization, Q13235160 manufacturer (Q30208840); allowed qualifiers constraint: P580, P582, P1534, P512, P812, P811, P1026, P1066, P184, P585, P2047, P276, P7174, P7374, P1932, P1810, P5102, P805, P3680, P1310, P3323, P1480, P459, P4241, P1319, P8555, P8554, P1326, P1317, P101, P8258, P166, P39, P1416, P3831, P2868, P4626, P4649, P1552, P828, P8324, P2241, P7452, P10663, P1013, P131, P528, P8338, P12506, P5168, P5021, P937, P355, P518, P6424, P2650, P11814
- **P184** doctoral advisor: property scope constraint: Q54828448, Q54828449, Q54828450; subject type constraint: Q5 human, Q15632617 fictional human (Q21503252); value-type constraint: Q5 human, Q15632617 fictional human (Q21503252)
- **P1066** student of: property scope constraint: Q54828448, Q54828449; subject type constraint: Q5 human, Q115537581 imaginary character, Q16334295 group of humans (Q21503252); value-type constraint: Q5 human, Q115537581 imaginary character, Q16334295 group of humans (Q21503252); allowed qualifiers constraint: P69, P580, P582, P276, P1480, P812, P2047, P1319, P1326, P585, P5102, P805, P1264, P1810, P2241, P7452, P1013, P1534, P8555, P8554, P2868, P101, P3831, P10663, P4895, P1026, P12506
- **P108** employer: value-type constraint: Q43229 organization, Q14623646 fictional organization, Q16334295 group of humans, Q5 human, Q95074 fictional character, Q327333 government agency, Q1248784 airport, Q1002697 periodical, Q102496 parish, Q13002315 legendary figure, Q5446565 fictional company, Q35127 website, Q783794 company, Q10648343 duo, Q15632617 fictional human, Q11812394 theatre company, Q2659904 government organization, Q15416 television program, Q16560 palace, Q24634210 podcast show, Q15911314 association, Q2001305 television channel, Q3152824 cultural institution, Q56061 administrative territorial entity, Q11032 newspaper, Q1555508 radio program, Q245016 military base, Q820477 mine, Q2385804 educational institution, Q13235160 manufacturer, Q13226383 facility, Q6056746 campaign, Q1474440 radio channel, Q22988604 mythological Greek character, Q21070568 human whose existence is disputed, Q167037 corporation, Q2085381 publishing house, Q431289 brand, Q15265344 broadcaster, Q135106502 non-human animal role (Q30208840); allowed qualifiers constraint: P580, P582, P1534, P585, P2047, P1264, P39, P361, P1365, P1366, P748, P5168, P3831, P2868, P4626, P4649, P1552, P828, P101, P937, P276, P355, P1810, P1932, P5102, P805, P3680, P1310, P1480, P459, P4241, P1319, P8555, P8554, P1326, P1317, P4550, P6424, P1065, P2960, P2241, P7452, P8338, P1416, P10663, P106, P199, P12506, P1269, P13883, P13884, P7604, P1875, P2210, P531, P127; subject type constraint: Q5 human, Q95074 fictional character, Q15632617 fictional human, Q3895768 fictional location, Q16334295 group of humans, Q21070568 human whose existence is disputed, Q4271324 mythical character, Q584529 humanoid robot (Q30208840); property scope constraint: Q54828448, Q54828449
- **P1416** affiliation: property scope constraint: Q54828448, Q54828449; value-type constraint: Q43229 organization, Q14623646 fictional organization, Q170584 project, Q1729207 Christian ministry, Q16970 church building, Q1370598 structure of worship, Q62662717 fictional place of worship, Q995347 Christian movement, Q13414953 religious denomination, Q16334295 group of humans, Q334453 division, Q55155641 VTuber, Q618779 award, Q35127 website, Q14514600 group of fictional characters, Q41298 magazine (Q30208840); subject type constraint: Q5 human, Q16334295 group of humans, Q14623646 fictional organization, Q95074 fictional character, Q43229 organization, Q15831598 fictional astronomical object, Q21192438 fictional species, Q13226383 facility, Q2217301 serial, Q8513 database, Q2659904 government organization, Q170584 project, Q14514600 group of fictional characters, Q136324926 group of organizations, Q618779 award (Q21503252)
- **P39** position held: property scope constraint: Q54828448, Q54828449; subject type constraint: Q5 human, Q21070598 figure that may or may not be fictional, Q95074 fictional character, Q4271324 mythical character, Q64520857 fictional human formerly considered to be historical, Q64643615 prosopographical phantom, Q75855169 hypothetical person, Q26401003 individual animal, Q43229 organization, Q228534 working animal, Q135106502 non-human animal role (Q21503252); value-type constraint: Q4164871 position, Q21451536 fictional office, position, or title, Q355567 noble title, Q3687335 Council of state, Q81752537 professorship, Q11452125 East Asian government position, Q16631188 military position, Q21114371 episcopal title, Q28640 profession, Q114962596 historical position, Q713223 artist-in-residence, Q480319 title of authority, Q124467070 historical episcopal title, Q124515690 Anglican episcopal title, Q124466786 historical ecclesiastical position, Q136649946 type of position, Q3139516 ecclesiastical occupation, Q20006438 fellowship award, Q138024519 Roman Catholic episcopal title, Q1221126 (Q30208840); allowed qualifiers constraint: P580, P582, P1534, P585, P1365, P1366, P155, P156, P1545, P1706, P108, P748, P4353, P2715, P768, P1268, P1111, P1734, P2097, P138, P1810, P1932, P5102, P805, P3680, P1310, P1480, P459, P2937, P4100, P102, P463, P361, P1393, P3831, P2868, P4626, P4649, P1552, P828, P1001, P4241, P1319, P8555, P8554, P1326, P1317, P530, P531, P5054, P708, P1598, P611, P1416, P276, P937, P101, P1444, P94, P1065, P2960, P2241, P7452, P2047, P7779, P180, P10663, P1264, P41, P1478, P9570, P410, P9680, P742, P6149, P7528, P1875, P12912, P2389, P12506, P1542, P5096, P1830, P12413, P6001, P1027, P7604, P2210, P5832, P3919, P131, P54, P541, P13883, P13884, P825, P12913, P800, P2650, P1344, P14186, P518, P793, P1448
- **P937** work location: subject type constraint: Q215627 person, Q134601727 group of persons, Q1747829 notname, Q192581 job activity, Q4164871 position, Q1047113 field of study, Q28640 profession, Q228534 working animal, Q43229 organization, Q170584 project, Q95074 fictional character (Q30208840); value-type constraint: Q17334923 physical location, Q3895768 fictional location, Q1229765 watercraft, Q56061 administrative territorial entity, Q2221906 geographic location, Q628858 workplace, Q41176 building, Q486972 human settlement, Q82794 region, Q43229 organization, Q2385804 educational institution, Q13226383 facility (Q30208840); property scope constraint: Q54828448, Q54828449
- **P463** member of: property scope constraint: Q54828448, Q54828449; value-type constraint: Q43229 organization, Q14623646 fictional organization, Q16334295 group of humans, Q14514600 group of fictional characters, Q49773 social movement, Q1729207 Christian ministry, Q16887380 group, Q34627 synagogue, Q48204 voluntary association, Q49459835 fraternal hall, Q2638480 church congregation, Q55657615 commission, Q264965 subculture, Q13473501 collective, Q431603 advocacy group, Q627272 employers' organization, Q1900326 network, Q56561357 fictional criminal organization, Q16970 church building (Q30208840); subject type constraint: Q215627 person, Q43229 organization, Q95074 fictional character, Q49848 document, Q183366 territory, Q1048835 political territorial entity, Q14623646 fictional organization, Q13002315 legendary figure, Q5 human, Q63188808 Catholic vocation, Q63188683 Christian religious occupation, Q6857706 military profession, Q214339 social role, Q13473501 collective, Q4835091 territory, Q16334295 group of humans, Q3147836 political identity, Q56561357 fictional criminal organization, Q35127 website, Q17197366 type of organization, Q4504549 religious role, Q14514600 group of fictional characters (Q21503252); allowed qualifiers constraint: P580, P582, P1534, P585, P1416, P3831, P2868, P4626, P4649, P1810, P1932, P5102, P805, P3680, P1310, P1480, P459, P1264, P1366, P1365, P3629, P1706, P1268, P748, P4241, P1319, P8555, P8554, P1326, P1317, P1545, P1352, P2241, P7452, P7528, P2715, P528, P11327, P973, P39, P12413, P12506, P9680, P1001, P1449, P749, P1454, P2541, P13883, P13884, P10663, P6208, P14186, P2031, P742, P101
- **P166** award received: allowed qualifiers constraint: P1810, P1686, P585, P805, P1027, P4353, P6949, P1706, P155, P156, P6208, P2121, P1552, P1932, P453, P4633, P1416, P1480, P1319, P8555, P8554, P1326, P18, P1476, P823, P2598, P1545, P276, P27, P1114, P2699, P2553, P937, P101, P512, P1448, P3629, P2868, P3831, P828, P1534, P361, P580, P582, P366, P444, P1065, P2960, P2241, P7452, P1346, P4566, P6375, P3680, P1310, P8264, P3342, P793, P5997, P400, P1352, P5102, P2096, P1001, P1269, P13713, P12912, P175, P118, P14360, P1351, P1618, P577, P1066; citation-needed constraint; property scope constraint: Q54828448, Q54828449; value-type constraint: Q618779 award, Q38033430 class of award, Q131647 medal, Q193622 order, Q4164871 position, Q1046088 hall of fame, Q3320743 title of honor, Q657438 Roman triumph, Q1788716 military decoration, Q11448906 science award, Q378427 literary award, Q7302601 recognition, Q16249975 homage, Q60466213 fictional award, Q480319 title of authority, Q14659 coat of arms, Q56116950 film award category, Q1499804 grade of an order, Q5257307 prize (Q30208840)
- **P800** notable work: subject type constraint: Q5 human, Q16334295 group of humans, Q95074 fictional character, Q14514600 group of fictional characters, Q61002 pseudonym, Q52688389 animal actor, Q968159 art movement, Q431289 brand, Q107307291 artificially intelligent entity, Q43229 organization, Q115537581 imaginary character, Q193564 game engine, Q170584 project, Q41298 magazine (Q30208840); property scope constraint: Q54828448, Q54828449
- **P61** discoverer or inventor: value-type constraint: Q5 human, Q13226383 facility, Q1378139 robotic spacecraft, Q550089 astronomical survey, Q6502154 exploration, Q43229 organization, Q16334295 group of humans, Q7397 software, Q18327510 fictional robot, Q95074 fictional character, Q14514600 group of fictional characters, Q1047213 measurement tool, Q14897293 fictional entity, Q10855061 archaeological find, Q1298668 science project, Q12579633 invention (Q21503252); property scope constraint: Q54828448, Q54828449
- **P485** archives at: value-type constraint: Q43229 organization, Q5 human, Q178706 institution (Q21503252); allowed qualifiers constraint: P973, P518, P2699, P217, P805, P1810, P275, P6241, P6224, P2960, P1476, P580, P582, P2701, P3912, P3803, P304, P1104, P495, P437, P276, P5816, P144, P996, P813, P2241, P7452, P1436, P6216, P7103, P7104, P8555, P1319, P8554, P1326, P195, P7228, P7261, P1028, P7328, P9335, P856, P2754, P7535, P3831, P1932, P11868, P2670, P1706, P12095; property scope constraint: Q54828448, Q54828449, Q54828450
- **P227** GND ID: property scope constraint: Q54828448, Q54828450; allowed qualifiers constraint: P1810, P21, P585, P580, P582, P276, P518, P2868, P2241, P4970, P4390, P9570, P8327, P4070, P4900, P7452, P791, P14457; single-best-value constraint
- **P7704** Europeana entity: property scope constraint: Q54828448, Q54828450; single-value constraint
- **P571** inception: property scope constraint: Q54828448, Q54828449, Q54828450; single-best-value constraint; allowed qualifiers constraint: P1480, P1013, P518, P1001, P5168, P580, P582, P1319, P8555, P8554, P1326, P4241, P4895, P828, P1552, P4626, P4649, P2868, P3831, P1810, P1932, P5102, P805, P1310, P3680, P1027, P1683, P1545, P2241, P7452, P8338, P459, P790, P276, P740, P5997, P1365, P1706, P421, P9680, P10663, P12506, P17, P400, P2894, P12693, P577, P3629, P6001, P13044, P8327, P2348, P2960, P1534, P1366
- **P576** dissolved, abolished or demolished: property scope constraint: Q54828448, Q54828449; single-best-value constraint; subject type constraint: Q43229 organization, Q56061 administrative territorial entity, Q4406616 concrete object, Q15275719 recurring event, Q4164871 position, Q15642541 human-geographic territorial entity, Q14897293 fictional entity, Q8445 marriage, Q23649976 content rating category, Q1151067 rule, Q618779 award, Q8513 database, Q35127 website, Q63981919 sport rivalry, Q15710813 physical structure, Q15893266 former entity, Q1002697 periodical, Q16686448 artificial object, Q476300 competition, Q16334295 group of humans, Q2135465 legal term or legal concept, Q1067164 transport service itinerary, Q170584 project, Q1221126 (Q30208840)
- **P112** founder: subject type constraint: Q43229 organization, Q14623646 fictional organization, Q618123 geographical feature, Q811979 built structure, Q1656682 planned event, Q177634 community, Q2217301 serial, Q170584 project, Q618779 award, Q60031086 branch of pseudoscience, Q7257 ideology, Q35127 website, Q732577 publication, Q49773 social movement, Q3895768 fictional location, Q58778 system, Q16334295 group of humans, Q17364638 fictional religion, Q14514600 group of fictional characters, Q1047113 field of study, Q2668072 collection, Q9174 religion, Q6056746 campaign, Q783794 company, Q18127 record label, Q4164871 position, Q7397 software, Q431289 brand, Q55097243 defunct organization, Q15893266 former entity, Q15275719 recurring event, Q71966963 religion or world view, Q13226383 facility (Q21503252); value-type constraint: Q5 human, Q16334295 group of humans, Q15632617 fictional human, Q95074 fictional character, Q21070568 human whose existence is disputed, Q13002315 legendary figure, Q215627 person, Q66481339 fictional artificial intelligence, Q43229 organization, Q4271324 mythical character, Q41710 ethnic group, Q14514600 group of fictional characters (Q21503252); property scope constraint: Q54828448
- **P1037** director / manager: subject type constraint: Q43229 organization, Q14623646 fictional organization, Q89753576 assembly (the subject of article 11 ECHR), Q1656682 planned event, Q170584 project, Q15284636 presidential term, Q13226383 facility, Q20655472 editorial collection, Q108117266 fictional facility (Q21503252); value-type constraint: Q5 human, Q95074 fictional character, Q21070568 human whose existence is disputed (Q21503252); property scope constraint: Q54828448

### QIDs im Code und im Suchprofil

| QID | erwartet | Status | Label en | Label de | Beschreibung en |
|---|---|---|---|---|---|
| P549 | Mathematics Genealogy Project ID | ok | Mathematics Genealogy Project ID | MGP-ID | identifier for mathematicians and computer scientists at the Mathematics Genealogy Project |
| P1415 | Oxford Dictionary of National Biography ID | ok | Oxford Dictionary of National Biography ID | Oxford-Biography-Index-Kennung | old identifier used by the Oxford Dictionary of National Biography, see discussion page for details |
| P1417 | Encyclopædia Britannica Online ID | ok | Encyclopædia Britannica Online ID | Encyclopædia-Britannica-Online-Kennung | identifier for an article in the online version of Encyclopædia Britannica |
| P1563 | MacTutor biography ID | ok | MacTutor biography ID | MacTutor-ID | identifier of the person's biography in the MacTutor History of Mathematics archive |
| P1648 | Dictionary of Welsh Biography ID | ok | Dictionary of Welsh Biography ID | Dictionary of Welsh Biography ID | identifier per the Dictionary of Welsh Biography |
| P1710 | Saxon Biography ID | ok | Saxon Biography ID | Sächsische-Biografie-Kennung | identifier for an entity in the Saxon Biography |
| P1907 | Australian Dictionary of Biography ID | ok | Australian Dictionary of Biography ID | AuDB-Kennung | article about the person in the Australian Dictionary of Biography |
| P1986 | Treccani's Biographical Dictionary of Italian People ID | ok | Treccani's Biographical Dictionary of Italian People ID | Dizionario biografico degli italiani | identifier for a person in the Biographical Dictionary of Italian People |
| P2005 | Catalogus Professorum Halensis ID | ok | Catalogus Professorum Halensis ID | Catalogus Professorum Halensis ID | biographical entry in the Catalogus Professorum Halensis |
| P2016 | Catalogus Professorum Academiae Groninganae ID | ok | Catalogus Professorum Academiae Groninganae ID | Catalogus Professorum Academiae Groninganae Nummer | identifier for a professor, in the Catalogus Professorum Academiae Groninganae |
| P2029 | Dictionary of Ulster Biography ID | ok | Dictionary of Ulster Biography ID | Dictionary of Ulster Biography-ID | identifier for a person in the Dictionary of Ulster Biography |
| P2070 | Fellow of the Royal Society ID | ok | Fellow of the Royal Society ID | RS-ID | Fellow ID of the Royal Society |
| P2273 | HAdW member ID | ok | HAdW member ID | HAdW-Mitglieder-ID | entry in the list of members of the Heidelberg Academy for Sciences and Humanities |
| P2277 | Magdeburger Biographisches Lexikon ID | ok | Magdeburger Biographisches Lexikon ID | Magdeburger Biographisches Lexikon ID | biographical article about people from the Magdeburg area |
| P2381 | Academic Tree ID | ok | Academic Tree ID | Academic-Tree-Kennung | identifier on academictree.org |
| P2454 | KNAW past member ID | ok | KNAW past member ID | KNAW Kennung eines ehemaligen Mitglieds | identifier for a person in the Royal Netherlands Academy of Arts and Sciences past member database |
| P2753 | Dictionary of Canadian Biography ID | ok | Dictionary of Canadian Biography ID | Dictionary-of-Canadian Biography-ID | entry of the item in the Dictionary of Canadian Biography |
| P2862 | Catalogus Professorum Academiae Rheno-Traiectinae ID | ok | Catalogus Professorum Academiae Rheno-Traiectinae ID |  | identifier for a professor at Utrecht University |
| P2924 | Great Russian Encyclopedia Online ID (2017) | ok | Great Russian Encyclopedia Online ID (2017) | Große-Russische-Enzyklopädie-Kennung | identifier for an entry on old.bigenc.ru, the official site of the Great Russian Encyclopedia Online 2014–2017 (current version of bigenc.ru is P11514) |
| P2940 | Catalogus Professorum Rostochiensium ID | ok | Catalogus Professorum Rostochiensium ID | CPR-Kennung | identifier in the Catalogus Professorum Rostochensium database on professors of the Rostock University from 1419 to present |
| P3029 | UK National Archives ID | ok | UK National Archives ID | UK-National-Archive-Kennung | identifier for a person, family or organisation, in the UK's National Archives database |
| P3159 | UGentMemorialis professor ID | ok | UGentMemorialis professor ID | UGentMemorialis ID | identifier for a professor at the Ghent University |
| P3187 | Marburger Professorenkatalog ID | ok | Marburger Professorenkatalog ID | Marburger Professorenkatalog-Kennung | identifier for a professor, in the Marburger Professorenkatalog of professors at the Philipps-Universität Marburg, Germany |
| P3217 | Dictionary of Swedish National Biography ID | ok | Dictionary of Swedish National Biography ID | Svenskt Biografiskt Lexikon ID | entry in the Dictionary of Swedish National Biography |
| P3219 | Encyclopædia Universalis ID | ok | Encyclopædia Universalis ID | Encyclopædia-Universalis-Kennung | identifier for an article in the online version of Encyclopædia Universalis |
| P3226 | HAS member ID | ok | HAS member ID |  | ID of the data sheet of members of the Hungarian Academy of Sciences (including members of its public body, not only full members) |
| P3409 | Catalogus Professorum Lipsiensis ID | ok | Catalogus Professorum Lipsiensis ID | Catalogus-Professorum-Lipsiensis-ID | biographical entry in the University of Leipzig catalog of professors |
| P3411 | Saxon Academy of Sciences member ID | ok | Saxon Academy of Sciences member ID | SAW-Mitglieder-ID | identifier in the members' database of the Saxon Academy of Sciences |
| P3475 | SANU member ID | ok | SANU member ID |  | identifier for a member of the Serbian Academy of Sciences and Arts |
| P3595 | Biografiskt Lexikon för Finland ID | ok | Biografiskt Lexikon för Finland ID | BLF-Kennung | identifier in the Biografiskt Lexikon för Finland released by Svenska litteratursällskapet i Finland (see also P10713) |
| P3807 | S2A3 Biographical Database ID | ok | S2A3 Biographical Database ID |  | identifier of a person in the S2A3 Biographical Database of Southern African Science |
| P3887 | KVAB member ID | ok | KVAB member ID |  | identifier of member of the Royal Flemish Academy of Belgium for Science and the Arts |
| P4228 | Encyclopedia of Australian Science ID | ok | Encyclopedia of Australian Science ID |  | identifier for a person or organisation in the Encyclopedia of Australian Science, an online compilation of biographical data about Australian scientists and their organisations |
| P4342 | Great Norwegian Encyclopedia ID | ok | Great Norwegian Encyclopedia ID | SNL-Kennung | identifier of an article in the online encyclopedia snl.no |
| P4459 | Spanish Biographical Dictionary ID | ok | Spanish Biographical Dictionary ID | DBE-ID | identifier for a person in the online version of the Diccionario Biográfico Español (Dictionary for Spanish Biography); obsolete: use P13371 |
| P4613 | Encyclopedia of Modern Ukraine ID | ok | Encyclopedia of Modern Ukraine ID | Encyclopedia-of-Modern-Ukraine-Kennung | identifier for an entry on the official website of the Encyclopedia of Modern Ukraine |
| P4823 | American National Biography ID | ok | American National Biography ID | ANB-ID | identifier of a person in the scholarly biographical encyclopedia |
| P4991 | Biographical Dictionary of Georgia ID | ok | Biographical Dictionary of Georgia ID | Biografisches-Lexikon-Georgiens-Kennung | identifier for a person in the Biographical Dictionary of Georgia |
| P5019 | Brockhaus Enzyklopädie online ID | ok | Brockhaus Enzyklopädie online ID | Brockhaus-Enzyklopädie-Kennung | identifier for an article in the online version of Brockhaus Enzyklopädie |
| P5212 | Armenian National Academy of Sciences ID | ok | Armenian National Academy of Sciences ID |  | identifier for a member of the Armenian National Academy of Sciences |
| P5374 | Académie des sciences d'outre-mer member ID | ok | Académie des sciences d'outre-mer member ID |  | identifier for a member on the Académie des sciences d'outre-mer website |
| P5380 | National Academy of Sciences member ID | ok | National Academy of Sciences member ID |  | identifier for a member or foreign associate on the American National Academy of Sciences website |
| P5462 | RHE professor ID | ok | RHE professor ID |  | identifier of a doctor on the database of professor of French Faculties of art and science from 1808 to 1880 |
| P5463 | AE member ID | ok | AE member ID | Academia Europæa-ID | identifier for a member of the Academy of Europe |
| P5541 | Paris Faculty of Science professor ID | ok | Paris Faculty of Science professor ID |  | identifier of a professor on the online version of Les Professeurs de la Faculté des sciences de Paris |
| P5546 | College de France professor ID (1909-1939) | ok | College de France professor ID (1909-1939) |  | identifier of a professor on the online version of Les Professeurs du Collège de France |
| P6194 | Austrian Biographical Encyclopedia ID | ok | Austrian Biographical Encyclopedia ID | Österreichisches Biographisches Lexikon 1815-1950 ID | іdentifier for people in the Austrian Biographical Encyclopedia edited by the Austrian Academy of Science |
| P6234 | Biographie nationale de Belgique ID | ok | Biographie nationale de Belgique ID |  | identifier for a person on the ''Biographie nationale de Belgique'' |
| P6235 | Académie royale de Belgique member ID | ok | Académie royale de Belgique member ID |  | identifier for a person (including members) on the website of the 'Académie royale de Belgique' |
| P6282 | French Academy of Sciences member ID | ok | French Academy of Sciences member ID |  | identifier for a member of the French Academy of Sciences on its website |
| P6715 | SIUSA archive producer person ID | ok | SIUSA archive producer person ID |  | identifier for an archive producer person in the Unified Information System for the Archival Superintendencies |
| P6815 | University of Amsterdam Album Academicum ID | ok | University of Amsterdam Album Academicum ID | Album-Academicum-Kennung | identifier of professors and doctors of the University of Amsterdam and its predecessor, the Athenaeum Illustre, from 1632 up to now |
| P6829 | Dictionary of Irish Biography ID | ok | Dictionary of Irish Biography ID |  | identifier in the Dictionary of Irish Biography |
| P7305 | Online PWN Encyclopedia ID | ok | Online PWN Encyclopedia ID | PWN-Enzyklopädie-Kennung | identifier for an entry in the online release of the Online PWN Encyclopedia |
| P7509 | Estonian biographical database ID | ok | Estonian biographical database ID |  | ID of someone in Estonian biographical database (Eesti biograafiline andmebaas ISIK) |
| P7666 | article ID in the Lithuanian Universal Encyclopedia Online | ok | article ID in the Lithuanian Universal Encyclopedia Online | Visuotinė-lietuvių-enciklopedija-Kennung | identifier for an item in the online edition of the Visuotinė lietuvių enciklopedija |
| P7902 | Deutsche Biographie (GND) ID | ok | Deutsche Biographie (GND) ID | Deutsche-Biographie-Kennung | GND identifier for an entity in the Deutsche Biographie |
| P8044 | Frankfurter Personenlexikon ID | ok | Frankfurter Personenlexikon ID | Frankfurter-Personenlexikon-ID | identifier for an article in the Frankfurter Personenlexikon |
| P8153 | Accademia delle Scienze di Torino ID | ok | Accademia delle Scienze di Torino ID | Accademia-delle-Scienze-Turin-Kennung | identifier for a member of Accademia delle Scienze di Torino |
| P8496 | Archive Site Trinity College Cambridge ID | ok | Archive Site Trinity College Cambridge ID |  | identifier for an entity (person, organization, family) in the website of the Archive of Trinity College, Cambridge |
| P8612 | past Fellow of the Royal Society ID | ok | past Fellow of the Royal Society ID |  | identifier for past Fellows (deceased) of the Royal Society |
| P8669 | Encyclopaedia Beliana ID | ok | Encyclopaedia Beliana ID | Encyclopaedia-Beliana-Kennung | identifier of an article in Encyclopaedia Beliana |
| P8832 | Polish Academy of Sciences ID | ok | Polish Academy of Sciences ID |  | identifier for a member of the Polish Academy of Sciences |
| P8902 | Archives at Yale agent ID | ok | Archives at Yale agent ID | Archives-at-Yale-Kennung | identifier for a person, organization or family in Archives at Yale |
| P8998 | Magyar életrajzi lexikon ID | ok | Magyar életrajzi lexikon ID | Magyar életrajzi lexikon ID | identifier for a person in “Magyar életrajzi lexikon” (Hungarian biographical encyclopedia) |
| P9036 | I professori dell'Università di Pavia (1859-1961) ID | ok | I professori dell'Università di Pavia (1859-1961) ID |  | numerical identifier for a university teacher on the website I professori dell'Università di Pavia |
| P9044 | GEPRIS Historisch person ID | ok | GEPRIS Historisch person ID | GEPRIS Historisch Personenkennung | identifier of a person in GEPRIS Historisch database of funded research projects of Deutsche Forschungsgemeinschaft (DFG, German Research Foundation) |
| P9160 | Biographical Dictionary of the Czech Lands ID | ok | Biographical Dictionary of the Czech Lands ID | Biographisches Wörterbuch der tschechischen Länder ID | identifier for a person in the Biographical Dictionary of the Czech Lands |
| P9371 | FranceArchives agent ID | ok | FranceArchives agent ID | FranceArchives-Kennung | identifier for a person on FranceArchives |
| P9594 | Bodleian Archives & Manuscripts person ID | ok | Bodleian Archives & Manuscripts person ID |  | identifier for a person in the database Bodleian Archives & Manuscripts |
| P9626 | Biographical Encyclopedia of Astronomers ID | ok | Biographical Encyclopedia of Astronomers ID | Biographical Encyclopedia of Astronomers ID | identifier for a person in the first edition of the Biographical Encyclopedia of Astronomers |
| P9640 | PAS member ID | ok | PAS member ID |  | identifier for a member of the Pontifical Academy of Sciences |
| P9656 | Istituto Veneto di Scienze, Lettere ed Arti member ID | ok | Istituto Veneto di Scienze, Lettere ed Arti member ID |  | identifier for a member of the Istituto Veneto di Scienze, Lettere ed Arti |
| P9765 | Great Ukrainian Encyclopedia Online ID | ok | Great Ukrainian Encyclopedia Online ID | Große-Ukrainische-Enzyklopädie-Kennung | ID for an entry on the official website of the Great Ukrainian Encyclopedia |
| P9964 | Kalliope-Verbund (GND) ID | ok | Kalliope-Verbund (GND) ID | Kalliope-Verbund-Kennung | GND identifier for an entity in the Kalliope-Verbund database |
| P10133 | Russian Academy of Sciences person ID | ok | Russian Academy of Sciences person ID |  | identifier for a member of the Russian Academy of Sciences |
| P10141 | Academy of Athens authority ID | ok | Academy of Athens authority ID |  | identifier for an authority in the catalogue of the Academy of Athens Library |
| P10299 | Leopoldina member ID (new) | ok | Leopoldina member ID (new) | Leopoldina-Mitglieder-ID | identifier for a Leopoldina member on the Leopoldina web site |
| P10704 | Biographical Memoirs of Fellows of the Royal Society ID | ok | Biographical Memoirs of Fellows of the Royal Society ID |  |  |
| P10713 | Biografiskt Lexikon för Finland ID (urn.fi) | ok | Biografiskt Lexikon för Finland ID (urn.fi) | BLF-Kennung (urn.fi) | urn.fi identifier in the Biografiskt Lexikon för Finland released by Svenska litteratursällskapet i Finland |
| P10879 | Hamburger Professorinnen- und Professorenkatalog ID | ok | Hamburger Professorinnen- und Professorenkatalog ID | Catalogus Professorum Hamburgensis ID | identifier for a person |
| P10880 | Catalogus Professorum (TU Berlin) person ID | ok | Catalogus Professorum (TU Berlin) person ID | Catalogus Professorum-Kennung (TU Berlin) | identifier for a person |
| P11514 | Great Russian Encyclopedia portal ID | ok | Great Russian Encyclopedia portal ID | Große-Russische-Enzyklopädie-Portalkennung | identifier of an entry on the web portal based on the Great Russian Encyclopedia (for the older version of encyclopedia use P2924) |
| P11834 | Professor at Cologne univ. ID | ok | Professor at Cologne univ. ID | Univ.-Prof.-Köln-Galerie-ID | biographical entry in the Galerie der Professorin­nen und Professoren der Universität zu Köln |
| P12858 | UNIBO professor ID | ok | UNIBO professor ID |  | identifier for a professor of the University of Bologna in the website of the historical archives of the University of Bologna |
| P13226 | Hessian Biography person ID | ok | Hessian Biography person ID | Hessische-Biografie-Kennung | identifier for a person in the Hessian Biography |
| P13408 | National Academy of Engineering member ID | ok | National Academy of Engineering member ID | National Academy of Engineering Mitglieder-ID | ID of a profile in National Academy of Engineering website |
| P13627 | Niedersächsische Personen ID | ok | Niedersächsische Personen ID | Niedersächsische-Personen-Kennung | identifier from database of the Lower Saxony State Library with 40 000 people |
| P13876 | Biographical Dictionary of the History of the Czech Lands ID | ok | Biographical Dictionary of the History of the Czech Lands ID | Biographisches Lexikon zur Geschichte der böhmischen Länder ID | identifier for the online version of the BLGBL |
| P14091 | Accademia Nazionale dei Lincei ID | ok | Accademia Nazionale dei Lincei ID | Accademia-Nazionale-dei-Lincei-Kennung | identifier for a member of the Accademia Nazionale dei Lincei |
| P14927 | LEO-BW person (GND) ID | ok | LEO-BW person (GND) ID | LEO-BW-Personenkennung | GND identifier for a person in the State Bibliography of Baden-Wuerttemberg |
| P14928 | Leipziger Biographie ID | ok | Leipziger Biographie ID | Leipziger-Biographie-Kennung | identificativo for a person in Leipziger Biographie, a biographical webiste regarding persons connected to Leipzig (Germany) |
| Q5 | human | ok | human | Mensch | any single member of Homo sapiens, unique extant species of the genus Homo |
| Q41 | Greece | ok | Greece | Griechenland | country in Southeast Europe |
| Q43 | Türkei | ok | Turkey | Türkei | country in West Asia and Southeast Europe |
| Q46 | Europe | ok | Europe | Europa | terrestrial continent located in north-western Eurasia |
| Q159 | Russia | ok | Russia | Russland | country in Eastern Europe and Northern Asia, the largest in the world by area |
| Q218 | Romania | ok | Romania | Rumänien | country in Southeast Europe |
| Q219 | Bulgaria | ok | Bulgaria | Bulgarien | country in southeast Europe |
| Q227 | Aserbaidschan | ok | Azerbaijan | Aserbaidschan | country in the Caucasus in Eastern Europe and Western Asia |
| Q230 | Georgien | ok | Georgia | Georgien | country in the Caucasus region of Europe and Asia |
| Q232 | Kasachstan | ok | Kazakhstan | Kasachstan | sovereign state in Eastern Europe and Central Asia |
| Q399 | Armenien | ok | Armenia | Armenien | sovereign state in the South Caucasus region of Eurasia |
| Q403 | Serbia | ok | Serbia | Serbien | country in Southeast Europe |
| Q3863 | asteroid | ok | asteroid | Asteroid | minor planet of the inner Solar System; not a comet |
| Q11467 | metallurgy / Metallurgie | ok | metallurgy | Metallurgie | domain of materials science that studies the physical and chemical behavior of metals |
| Q16521 | taxon | ok | taxon | Taxon | group of one or more organism(s), which a taxonomist adjudges to be a unit |
| Q34266 | Russian Empire | ok | Russian Empire | Russisches Kaiserreich | former empire in Eurasia and North America (1721–1917) |
| Q36578 | Integrated Authority File | ok | Integrated Authority File | Gemeinsame Normdatei | German National Library authority file for personal names, subject headings and corporate bodies |
| Q49738 | German Academy of Sciences at Berlin | ok | German Academy of Sciences at Berlin | Akademie der Wissenschaften der DDR | main research institution of East Germany (1946–1992) |
| Q55818 | impact crater | ok | impact crater | Einschlagkrater | circular depression in a solid astronomical body formed by the impact of a smaller object |
| Q83172 | Russian Academy of Sciences | ok | Russian Academy of Sciences | Russische Akademie der Wissenschaften | academy of sciences |
| Q83353 | mineralogy / Mineralogie | ok | mineralogy | Mineralogie | scientific study of minerals |
| Q117467 | Royal Society of Edinburgh | ok | Royal Society of Edinburgh | Royal Society of Edinburgh | academy of sciences |
| Q123885 | Royal Society | ok | Royal Society of London | Royal Society | English learned society for science |
| Q131647 | medal | ok | medal | Medaille | round piece of metal, often used as an award |
| Q160398 | crystallography / Kristallographie | ok | crystallography | Kristallographie | scientific study of crystal structures |
| Q188771 | French Academy of Sciences | ok | French Academy of Sciences | Académie des sciences | learned society, founded in 1666 by Louis XIV at the suggestion of Jean-Baptiste Colbert, to encourage and protect the spirit of French scientific research |
| Q191583 | Royal Swedish Academy of Sciences | ok | Royal Swedish Academy of Sciences | Königlich Schwedische Akademie der Wissenschaften | Sweden's national academy of sciences |
| Q214070 | physical law | ok | physical law | physikalisches Gesetz | scientific law of physics |
| Q222784 | Neue Deutsche Biographie | ok | Neue Deutsche Biographie | Neue Deutsche Biographie | biographical reference work by the Historical Committee at the Bavarian Academy of Sciences and Humanities |
| Q228736 | materials science / Materialwissenschaft | ok | materials science | Materialwissenschaft | research, discovery and design of physical materials (especially solids) |
| Q234110 | Europeana | ok | Europeana | Europeana | digital collection of European cultural heritage operated by the Europeana Foundation |
| Q253439 | Royal Netherlands Academy of Arts and Sciences | ok | Royal Netherlands Academy of Arts and Sciences | Königlich Niederländische Akademie der Wissenschaften | Dutch learned society |
| Q265058 | Hungarian Academy of Sciences | ok | Hungarian Academy of Sciences | Ungarische Akademie der Wissenschaften | learned society of Hungary |
| Q270794 | National Academy of Sciences | ok | National Academy of Sciences | National Academy of Sciences | science branch of the United States National Academies |
| Q299015 | Austrian Academy of Sciences | ok | Austrian Academy of Sciences | Österreichische Akademie der Wissenschaften | science academy in Austria |
| Q329464 | Royal Prussian Academy of Sciences | ok | Royal Prussian Academy of Sciences | Preußische Akademie der Wissenschaften | academy of sciences (1700–1946) |
| Q337234 | Academia Europaea | ok | Academia Europaea | Academia Europaea | pan-European academy |
| Q337580 | Royal Academy of Science, Letters and Fine Arts of Belgium | ok | Royal Academy of Science, Letters and Fine Arts of Belgium | Académie royale des sciences, des lettres et des beaux-arts de Belgique | Belgian national academy |
| Q338432 | Accademia Nazionale dei Lincei | ok | Accademia Nazionale dei Lincei | Accademia Nazionale dei Lincei | academy of sciences |
| Q379406 | Dictionary of Swedish National Biography | ok | Dictionary of Swedish National Biography | Wörterbuch der schwedischen Nationalbiographie | Swedish biographical dictionary |
| Q408891 | scientific law | ok | scientific law | Naturgesetz | statement based on repeated experimental observations that describes some aspects of the universe |
| Q414188 | Göttingen Academy of Sciences and Humanities in Lower Saxony | ok | Göttingen Academy of Sciences and Humanities in Lower Saxony | Niedersächsische Akademie der Wissenschaften zu Göttingen | academy of sciences in Göttingen, Germany |
| Q427318 | Royal Academy of Exact, Physical and Natural Sciences | ok | Royal Academy of Exact, Physical and Natural Sciences | Real Academia de Ciencias Exactas, Físicas y Naturales | academy of sciences of Spain |
| Q429795 | mineral variety | ok | mineral variety | Varietät | mineral variety of a IMA-CNMNC valid mineral species |
| Q451079 | Saxon Academy of Sciences and Humanities | ok | Saxon Academy of Sciences and Humanities | Sächsische Akademie der Wissenschaften | scientific academy in Leipzig, Germany |
| Q463303 | American Academy of Arts and Sciences | ok | American Academy of Arts and Sciences | American Academy of Arts and Sciences | United States honorary society and policy research center |
| Q466089 | American Philosophical Society | ok | American Philosophical Society | American Philosophical Society | American scholarly organization and learned society |
| Q543804 | German Academy of Sciences Leopoldina | ok | German Academy of Sciences Leopoldina | Deutsche Akademie der Naturforscher Leopoldina | national academy of Germany |
| Q590208 | Allgemeine Deutsche Biographie | ok | Allgemeine Deutsche Biographie | Allgemeine Deutsche Biographie | biographical reference work |
| Q602358 | Brockhaus and Efron Encyclopedic Dictionary | ok | Brockhaus and Efron Encyclopedic Dictionary | Brockhaus-Efron | comprehensive multi-volume encyclopedia in Russian |
| Q618779 | award | ok | award | Auszeichnung/Preis | something given to a person or a group of people to recognize their merit or excellence |
| Q621630 | Deutsche Digitale Bibliothek | ok | Deutsche Digitale Bibliothek | Deutsche Digitale Bibliothek | joint digital library of German cultural and scientific institutions |
| Q651690 | Polish Academy of Sciences | ok | Polish Academy of Sciences | Polnische Akademie der Wissenschaften | national academy of sciences for Poland |
| Q665807 | Biographisches Lexikon des Kaiserthums Oesterreich | ok | Biographisches Lexikon des Kaiserthums Oesterreich | Biographisches Lexikon des Kaiserthums Oesterreich | 60-volume biographical work by Constant von Wurzbach, published between 1856 and 1891 |
| Q667575 | dorsum | ok | dorsum | Dorsum | ridge, features found on the Moon, Mars and Venus |
| Q678259 | Nordisk familjebok | ok | Nordisk familjebok | Nordisk familjebok | Swedish encyclopedia published between 1876 and 1957 |
| Q684415 | Bavarian Academy of Sciences and Humanities | ok | Bavarian Academy of Sciences and Humanities | Bayerische Akademie der Wissenschaften | academy of sciences |
| Q708038 | Kaiser Wilhelm Society | ok | Kaiser Wilhelm Society | Kaiser-Wilhelm-Gesellschaft | German Scientific Institution (1911-1948) |
| Q726605 | powder metallurgy | ok | powder metallurgy | Pulvermetallurgie | process of sintering metal powders |
| Q826582 | X-ray crystallography | ok | X-ray crystallography | Kristallstrukturanalyse | technique used for determining the atomic or molecular structure of a crystal, in which the ordered atoms cause a beam of incident X-rays to diffract into specific directions |
| Q833738 | Heidelberg Academy of Sciences and Humanities | ok | Heidelberg Academy of Sciences and Humanities | Heidelberger Akademie der Wissenschaften | academy of sciences |
| Q864386 | Biographisch-literarisches Handwörterbuch zur Geschichte der exacten Wissenschaften | ok | Biographisch-literarisches Handwörterbuch zur Geschichte der exacten Wissenschaften | Biographisch-literarisches Handwörterbuch zur Geschichte der exacten Wissenschaften | literary work |
| Q867541 | Encyclopædia Britannica 11th edition | ok | Encyclopædia Britannica 11th edition | Encyclopædia Britannica (1911) | 11th edition of Encyclopædia Britannica |
| Q901677 | Romanian Academy | ok | Romanian Academy | Rumänische Akademie | Romanian Academy of Sciences and Culture |
| Q909501 | crystal chemistry | ok | crystal chemistry | Kristallchemie | study of the principles of chemistry behind crystals |
| Q958769 | National Academy of Sciences of Ukraine | ok | National Academy of Sciences of Ukraine | Nationale Akademie der Wissenschaften der Ukraine | academy of sciences |
| Q1029706 | New International Encyclopedia | ok | New International Encyclopedia | New International Encyclopedia | American encyclopedia first published in 1902 |
| Q1048894 | non-ferrous metallurgy | ok | non-ferrous metallurgy | Nichteisenmetallurgie | metallurgy of metals other than iron |
| Q1128169 | metallography / Metallografie | ok | metallography | Metallografie | study of the physical structure and components of metals |
| Q1132636 | Serbian Academy of Sciences and Arts | ok | Serbian Academy of Sciences and Arts | Serbische Akademie der Wissenschaften und Künste | most prominent academic institution in Serbia |
| Q1293220 | physical phenomenon | ok | physical phenomenon | physikalisches Phänomen | phenomenon of the material world |
| Q1348589 | lunar crater | ok | lunar crater | Mondkrater | impact crater on the surface of Earth's moon |
| Q1423356 | Norwegian Academy of Science and Letters | ok | Norwegian Academy of Science and Letters | Norwegische Akademie der Wissenschaften | academy of sciences |
| Q1485141 | Polish Biographical Dictionary | ok | Polish Biographical Dictionary | Polski Słownik Biograficzny | biographical dictionary |
| Q1493021 | National Academy of Engineering | ok | National Academy of Engineering | National Academy of Engineering | engineering branch of the United States National Academies |
| Q1509493 | Georgian Soviet Encyclopedia | ok | Georgian Soviet Encyclopedia | Georgische Sowjetenzyklopädie | encyclopedia |
| Q1636237 | Royal Danish Academy of Sciences and Letters | ok | Royal Danish Academy of Sciences and Letters | Königlich Dänische Akademie der Wissenschaften | academy of sciences |
| Q1754332 | Salmonsens Konversationsleksikon | ok | Salmonsens Konversationsleksikon | Salmonsens Konversationsleksikon | Danish encyclopedic dictionary |
| Q1766280 | Svensk uppslagsbok | ok | Svensk uppslagsbok | Svensk uppslagsbok | Swedish encyclopedia |
| Q1799072 | method | ok | method | Methode | planned path to reaching an objective |
| Q1924915 | metallographer / Metallograf | ok | metallographer | Metallograf |  |
| Q1960551 | Russian Biographical Dictionary | ok | Russian Biographical Dictionary | Russisches biographisches Wörterbuch | 25-volume biographical dictionary, published 1896-1918 |
| Q2041543 | Otto's encyclopedia | ok | Otto's encyclopedia | Ottos Enzyklopädie | 1888–1909 edition of the largest printed encyclopedia written in the Czech language |
| Q2370801 | Academy of Sciences of the USSR | ok | Academy of Sciences of the USSR | Akademie der Wissenschaften der UdSSR | scientific institution of the Soviet Union (1925–1991) |
| Q2657718 | Armenian Soviet Encyclopedia | ok | Armenian Soviet Encyclopedia | Armenian Soviet Encyclopedia | first general encyclopedia in Armenian language |
| Q2822396 | Academy of Sciences of Turin | ok | Academy of Sciences of Turin | Accademia delle Scienze Turin | science academy |
| Q3024240 | historical country | ok | historical country | historischer Staat | country, state or territory that once existed |
| Q3394637 | Royal Swedish Academy of Engineering Sciences | ok | Royal Swedish Academy of Engineering Sciences | Königlich Schwedische Akademie der Ingenieurwissenschaften | Swedish learned society |
| Q3624078 | sovereign state | ok | sovereign state | souveräner Staat | state that has the highest authority over a territory |
| Q3632898 | electrometallurgy | ok | electrometallurgy |  | field concerned with the processes of metal electrodeposition |
| Q3965281 | mineral series | ok | mineral series | Mineralreihe | group of minerals in which an element varies |
| Q4345832 | Saint Petersburg Academy of Sciences | ok | Saint Petersburg Academy of Sciences | Sankt Petersburger Akademie der Wissenschaften | historical academy (1724–1917) |
| Q4532138 | Granat Encyclopedic Dictionary | ok | Granat Encyclopedic Dictionary | Enzyklopädisches Wörterbuch Granat | seventh edition of Russian encyclopedic dictionary |
| Q5750455 | physical metallurgy | ok | physical metallurgy |  | a scientific approach to metallurgy, which considers in a systematic way the physical properties of metals and alloys |
| Q10843872 | process | ok | process | Prozess | set of interrelated tasks that transform inputs into outputs, where the tasks may be carried out by people, nature or machines using various resources |
| Q11448906 | science award | ok | science award | Wissenschaftspreis | type of award; award for science |
| Q12089225 | mineral species | ok | mineral species | Mineralart | Mineral species formerly or currently approved by the IMA/CNMNC |
| Q12912667 | Appletons' Cyclopædia of American Biography | ok | Appletons' Cyclopædia of American Biography | Appletons' Cyclopædia of American Biography | collection of biographies of notable people involved in the history of the New World |
| Q13028710 | Belarusian encyclopedia | ok | Belarusian encyclopedia |  |  |
| Q13416354 | mineralogist / Mineraloge | ok | mineralogist | Mineraloge | person studying minerals |
| Q15142825 | crystallographer / Kristallograph | ok | crystallographer | Kristallograph | person who studies crystallography |
| Q15987216 | Dictionary of National Biography, 1885–1900 | ok | Dictionary of National Biography, 1885–1900 | Dictionary of National Biography | biographical dictionary of the British people, 63 volumes |
| Q15987490 | 1922 Encyclopædia Britannica | ok | 1922 Encyclopædia Britannica |  | 12th edition of Encyclopædia Britannica |
| Q16014697 | Dictionary of National Biography, second supplement | ok | Dictionary of National Biography, second supplement | Dictionary of National Biography, 2. Ergänzung | biographical dictionary of British people, 3 volumes |
| Q16738642 | gemologist (oft Handel) | ok | gemologist | Gemmologe | person who studies natural and artificial gems and gemstones |
| Q17378135 | Great Soviet Encyclopedia (1969–1978) | ok | Great Soviet Encyclopedia (1969–1978) | Große Sowjetische Enzyklopädie (1969–1978) | 3rd edition of the Great Soviet Encyclopedia |
| Q18576582 | metallurgist / Metallurg | ok | metallurgist | Metallurg | person skilled in metallurgy |
| Q19036877 | Alumni Oxonienses: The Members of the University of Oxford, 1715–1886 | ok | Alumni Oxonienses: The Members of the University of Oxford, 1715–1886 | Alumni Oxonienses: The Members of the University of Oxford, 1715–1886 | edition of biographical dictionary |
| Q19085957 | The Encyclopedia Americana | ok | The Encyclopedia Americana | The Encyclopedia Americana | 1920 edition |
| Q19142610 | Biographisches Jahrbuch und Deutscher Nekrolog | ok | Biographisches Jahrbuch und Deutscher Nekrolog | Biographisches Jahrbuch und deutscher Nekrolog | German bibliographic encyclopedia |
| Q19180675 | Small Brockhaus and Efron Encyclopedic Dictionary | ok | Small Brockhaus and Efron Encyclopedic Dictionary | Enzyklopädisches Wörterbuch von Brockhaus-Efron | Russian encyclopedic dictionary |
| Q19190511 | New Encyclopedic Dictionary | ok | New Encyclopedic Dictionary | New Encyclopedic Dictionary | Russian dictionary published in 1911–1916 |
| Q19219752 | Meyers Konversations-Lexikon, 4th edition (1885–1890) | ok | Meyers Konversations-Lexikon, 4th edition (1885–1890) | Meyers Konversations-Lexikon, 4. Auflage (1885–1890) | edition of a German language encyclopaedia |
| Q19356817 | petrologist / Petrologe (Geologie) | ok | petrologist | Petrologe | person specializing in petrology |
| Q19474404 | single-value constraint | ok | single-value constraint | Eigenschaftseinschränkung „einzelner Wert“ | type of constraint for Wikidata properties: used to specify that this property generally contains a single value per item |
| Q20078554 | Great Soviet Encyclopedia (1926–1947) | ok | Great Soviet Encyclopedia (1926–1947) | Große Sowjetische Enzyklopädie (1926–1947) | 1st edition of the Great Soviet Encyclopedia |
| Q21329070 | materials scientist / Materialwissenschaftler | ok | materials scientist | Materialwissenschaftler | person who studies materials |
| Q21502404 | format constraint | ok | format constraint | Eigenschaftseinschränkung „Format“ | type of constraint for Wikidata properties: used to specify that the value for this property has to correspond to a given pattern |
| Q21502410 | distinct-values constraint | ok | distinct-values constraint | Eigenschaftseinschränkung „eindeutiger Wert“ | type of constraint for Wikidata properties: used to specify that the value for this property is likely to be different from all other items |
| Q21502838 | conflicts-with constraint | ok | conflicts-with constraint | Eigenschaftseinschränkung „Konflikt mit“ | type of constraint for Wikidata properties: used to specify that an item must not have a given statement |
| Q21503247 | item-requires-statement constraint | ok | item-requires-statement constraint | Eigenschaftseinschränkung „Datenobjekt erfordert Aussage“ | type of constraint for Wikidata properties: used to specify that an item with this property should also have another given property |
| Q21503250 | subject type constraint | ok | subject type constraint | Eigenschaftseinschränkung „Typ“ | type of constraint for Wikidata properties: used to specify that the item described by such properties should be a subclass or instance of a given type |
| Q21510851 | allowed qualifiers constraint | ok | allowed qualifiers constraint | Eigenschaftseinschränkung „erlaubte Qualifikatoren“ | type of constraint for Wikidata properties: used to specify that only the listed qualifiers should be used. "Novalue" disallows any qualifier |
| Q21510854 | difference-within-range constraint | ok | difference-within-range constraint | Eigenschaftseinschränkung „beschränkter Abstand“ | type of constraint for Wikidata properties: used to specify that the value of a given statement should only differ in the given way. Use with qualifiers minimum quantity/maximum quantity |
| Q21510855 | inverse constraint | ok | inverse constraint | inversive Abhängigkeit | type of constraint for Wikidata properties: used to specify that the referenced item has to refer back to this item with the given inverse property |
| Q21510856 | required qualifier constraint | ok | required qualifier constraint | Eigenschaftseinschränkung „erforderliche Qualifikatoren“ | type of constraint for Wikidata properties: used to specify that the listed qualifier has to be used |
| Q21510859 | one-of constraint | ok | one-of constraint | „einer vorgegebener Werte“-Einschränkung | type of constraint for Wikidata properties: used to specify that the value for this property has to be one of a given set of items |
| Q21510860 | range constraint | ok | range constraint | Eigenschaftseinschränkung „Wertebereich“ | type of constraint for Wikidata properties: used to specify that the value must be between two given values |
| Q21510864 | value-requires-statement constraint | ok | value-requires-statement constraint | Eigenschaftseinschränkung „Wert erfordert Aussage“ | type of constraint for Wikidata properties: used to specify that the referenced item should have a statement with a given property |
| Q21510865 | value-type constraint | ok | value-type constraint | Eigenschaftseinschränkung „Wertetyp“ | type of constraint for Wikidata properties: used to specify that the value item should be a subclass or instance of a given type |
| Q23038290 | fossil taxon | ok | fossil taxon | fossiles Taxon | taxon described on the basis of fossil material |
| Q25796498 | contemporary constraint | ok | contemporary constraint | Eigenschaftseinschränkung „gleichzeitig“ | type of constraint for Wikidata properties: used to specify that the subject and the object have to coincide or coexist at some point of history |
| Q27947380 | metallurgical engineer | ok | metallurgical engineer |  | profession, occupation |
| Q28657655 | directory of German Library Codes | ok | directory of German Library Codes | ISIL Datei und Sigelverzeichnis | directory of German library identifiers |
| Q28666511 | Faces of Moscow | ok | Faces of Moscow |  | hardcover edition |
| Q28721132 | The Biographical Dictionary of Women in Science | ok | The Biographical Dictionary of Women in Science |  | two-volume bio/bibliographical resource covering approximately 2500 women scientists |
| Q29569274 | former name | ok | former name | früherer Name | word or term that was formerly used for identification, but no longer is |
| Q44597997 | property likely to be challenged | ok | property likely to be challenged | Eintrag, der wahrscheinlich beanstandet wird | when this property is used with items of living people it's likely to be challenged; as a result those statements should be supported by a reliable public source as suggested in Wikidata:Living people |
| Q48711337 | Heidelberg Scholar Lexicon 1803–1932 | ok | Heidelberg Scholar Lexicon 1803–1932 | Heidelberger Gelehrtenlexikon 1803–1932 |  |
| Q52004125 | allowed-entity-types constraint | ok | allowed-entity-types constraint | Zulässige-Entitätstypen-Beschränkung | type of constraint for Wikidata properties: used to specify that a property may only be used on a certain listed entity type: Wikibase item, Wikibase property, lexeme, form, sense, Wikibase MediaInfo |
| Q52060874 | single-best-value constraint | ok | single-best-value constraint | Eigenschaftseinschränkung „einzelner bester Wert“ | type of constraint for Wikidata properties: used to specify that this property generally contains a single “best” value per item, though other values may be included as long as the “best” value is marked with preferred rank |
| Q52558054 | none-of constraint | ok | none-of constraint | Eigenschaftseinschränkung „keiner von“ | constraint specifying values that should not be used for the given property |
| Q53869507 | property scope constraint | ok | property scope constraint | Anwendungsbereich der Wikidata-Eigenschaft | constraint to define the scope of the property (as main property, as qualifier, as reference, or combination). Qualify with "property scope" (P5314) |
| Q54554025 | citation-needed constraint | ok | citation-needed constraint | Aussage benötigt Einzelnachweis | type of constraint for Wikidata properties: specifies that a property must have at least one reference |
| Q65007844 |  | ok |  |  | 1925–1933 Czech encyclopedia edition |
| Q76939752 | materials chemist | ok | materials chemist | Materialchemiker | chemist who uses chemistry for the design and synthesis of materials with interesting or potentially useful physical characteristics, such as magnetic, optical, structural or catalytic properties |
| Q104599609 | GEPRIS Historisch | ok | GEPRIS Historisch | GEPRIS Historisch | database of projects funded by German Research Foundation between 1920 and 1945 |
| Q104717708 | Biographisches Lexikon des Landes Österreich ob der Enns | ok | Biographisches Lexikon des Landes Österreich ob der Enns | Biographisches Lexikon des Landes Österreich ob der Enns | 1. edition 1931 |
| Q105802405 | Dictionary of Women Worldwide | ok | Dictionary of Women Worldwide | Dictionary of Women Worldwide | reference work on women’s biographies |
| Q109321545 | Album Academicum der Kaiserlichen Universität Dorpat | ok | Album Academicum der Kaiserlichen Universität Dorpat | Album Academicum der Kaiserlichen Universität Dorpat | 1889 book by Arnold Hasselblatt, students having IDs 1 to 14331 |
| Q110235640 | Research Organisation Registry | ok | Research Organisation Registry | Research Organisation Registry | community-led database of research organizations maintained by the ROR community |
| Q111018205 | polymer chemist (Chemie) | ok | polymer chemist | Polymerchemiker | chemist specializing in polymers |
| Q112066824 | Magyar múzeumi arcképcsarnok | ok | Magyar múzeumi arcképcsarnok |  | 'Portrait gallery of Hungarian museologists' Hungarian reference work (2002) |
| Q115627942 | Enciclopedia universal ilustrada europeo-americana (1908-1930) | ok | Enciclopedia universal ilustrada europeo-americana (1908-1930) | Enciclopedia universal ilustrada europeo-americana (1908-1930) |  |
| Q122820165 | materials physicist | ok | materials physicist |  | profession |
| Q124350773 | A historical dictionary of British women | ok | A historical dictionary of British women |  | book |
| Q126178049 | Physicists: Biographical Dictionary | ok | Physicists: Biographical Dictionary |  | reference work published in Moscow, 1983 |
| Q126678382 | substance formerly known as mineral | ok | substance formerly known as mineral | Substanz, ehemals als Mineral bezeichnet |  |
| Q131386647 | [Portraits of Hungarian Museologists] | ok | [Portraits of Hungarian Museologists] |  | book in Hungarian (2022) |
| Q136193769 |  | ok |  |  | biographical dictionary of Czech technicians (1938) |
| Q137041804 | crystallography award | ok | crystallography award | Kristallographiepreis | type of award; award for achievements in the field of crystallography |

### Sperrliste P8274 (Stand 2026-12-08)

Abfrage: `SELECT ?prop ?cls WHERE { ?prop wdt:P8274 ?cls . ?prop a wikibase:Property . }`. Vollständig in `config/sperrliste_p8274.yaml`.

- Q44597997 „property likely to be challenged“: 24 Properties – P91 sexual orientation, P140 religion or worldview, P157 killed by, P172 ethnic group, P451 unmarried partner, P570 date of death, P941 inspired by, P1050 medical condition, P1142 political ideology, P1196 manner of death, P1387 political alignment, P1399 convicted of, P1576 lifestyle, P1595 charge, P1853 blood type, P2067 mass, P3716 social classification, P5246 Pornhub star ID, P5267 YouPorn performer ID (obsolete), P5540 RedTube pornstar ID, P6553 personal pronoun, P8720 xHamster pornstar ID, P12011 tribe, P14380 YouPorn performer ID
- Q44601380 „property that may violate privacy“: 46 Properties – P19 place of birth, P21 sex or gender, P39 position held, P69 educated at, P91 sexual orientation, P106 occupation, P108 employer, P140 religion or worldview, P172 ethnic group, P451 unmarried partner, P551 residence, P553 website account on, P569 date of birth, P968 email address, P1050 medical condition, P1329 phone number, P1387 political alignment, P1399 convicted of, P1477 birth name, P1576 lifestyle, P1595 charge, P1853 blood type, P2067 mass, P2218 net worth, P2900 fax number, P3150 birthday, P3716 social classification, P4174 Wikimedia username, P5246 Pornhub star ID, P5267 YouPorn performer ID (obsolete), P5389 permanent resident of, P5540 RedTube pornstar ID, P5797 Twitch username, P6322 vehicle identification number, P6375 street address, P6553 personal pronoun, P6837 Keybase username, P6945 Steam profile ID, P8002 Social Security Death Index entry, P8659 TDD number, P8720 xHamster pornstar ID, P8987 ISDS ID, P9101 Discord username, P12011 tribe, P13260 romantic orientation, P14380 YouPorn performer ID
- nie erzeugt (Aufgabenstellung): P91, P102, P140, P172

### Staatenliste (Stand 2026-12-08)

53 heutige und 572 historische Staaten (aufgelöst ab 1800) in `config/europa_staaten.yaml`.

<!-- scientists-props:end -->
