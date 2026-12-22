"""mul-Labels für Unternehmen und andere Rechtsträger mit LEI (`labels --source firmen`). Schreibt nur Dateien.

Firmennamen sind Eigennamen und werden nicht übersetzt; ohne de- und mul-Label erscheint ein Item in der
deutschen Ansicht nur als englischer Name oder als QID. Grundmenge je Staat (P17): alle Items mit LEI (P1278)
ohne mul- und ohne de-Label.

Vorschlag wie bei den GLAM-Einrichtungen (labels.label_proposals): das vorhandene Label in einer Landessprache,
nie ein eigener Name und nicht der GLEIF-Name (Großbuchstaben, Rechtsform). Mehrere Landesnamen, nichtlateinische
Schrift, fehlerhafte Labels → nur Bericht; kein Lmul bei de + fr (entfällt hier, weil de fehlt).

Zusätzlich für Firmen – Abgleich mit dem GLEIF-Namen der LEI, sonst Prüfdatei:
  - Das Label teilt ein Wort (ohne Rechtsform) mit dem heutigen Namen → neu.
  - Es teilt eins nur mit einem früheren Namen → Umfirmierung, das Label nennt den alten Namen (Neopost/Quadient).
  - Es teilt keins → Abkürzung, Marke oder falsche LEI am Item.
  - Sitz laut GLEIF in einem anderen Staat als P17 (Helaba mit P17 Frankreich).
  - In DE und AT (GERMAN): Items ohne Landeslabel bekommen ein deutsches Label (Lde) aus einem vorhandenen Label,
    meist en, wenn alle seine Wörter ohne Rechtsform im heutigen GLEIF-Namen stehen (german_label).
  - Namen mit höchstens 4 Buchstaben (Abkürzungen, Codes) und beschreibende Bezeichnungen aus Art + Ort
    (Pfarreien, Genossenschaften, Eigentümergemeinschaften …, DESCRIPTIVE) → nicht vorgeschlagen, nur Bericht.
  - Klammern im Namen, nur Großbuchstaben (außer kurzen Abkürzungen) oder kleiner Anfang → Prüfdatei.
"""

from __future__ import annotations

import logging
import re
from collections import Counter

from . import export
from . import labels as L
from .kennzahlen import _words, pool_leis

log = logging.getLogger(__name__)

SKIP = ("mul", "de")
# EU-27 → ISO 3166-1 (Sitzland laut GLEIF)
ISO = {"Q35": "DK", "Q183": "DE", "Q40": "AT", "Q142": "FR", "Q38": "IT", "Q31": "BE", "Q55": "NL", "Q29": "ES",
       "Q36": "PL", "Q45": "PT", "Q27": "IE", "Q32": "LU", "Q34": "SE", "Q33": "FI", "Q191": "EE", "Q211": "LV",
       "Q37": "LT", "Q213": "CZ", "Q214": "SK", "Q28": "HU", "Q215": "SI", "Q224": "HR", "Q218": "RO", "Q219": "BG",
       "Q41": "GR", "Q229": "CY", "Q233": "MT"}


def gleif_check(name: str, legal: str, previous: list[str]) -> str:
    """Grund für die Handprüfung, sonst ''."""
    if not legal:
        return ""
    w = _words(name)
    if w & _words(legal):
        return ""
    old = next((p for p in previous if w & _words(p)), "")
    if old:
        return f"Label nennt früheren Namen „{old}“, GLEIF heute „{legal}“ – Umfirmierung"
    return f"Label passt nicht zum GLEIF-Namen „{legal}“ – Abkürzung, Marke oder falsche LEI?"


MIN_LETTERS = 5  # Namen mit höchstens 4 Buchstaben (Abkürzungen, Codes wie „E 43 AJ“) nicht vorschlagen – Nutzerregel 21.12.
SHORT = f"Name mit höchstens {MIN_LETTERS - 1} Buchstaben – nicht vorgeschlagen"


# Bezeichnungen aus Art + Ort/Adresse statt Eigenname („Římskokatolická farnost Vratěnín“ = röm.-kath. Pfarrei
# Vratěnín): werden in anderen Sprachen übersetzt, also kein mul – Nutzerregel 21.12. Nur am Anfang des Namens.
DESCRIPTIVE = re.compile(r"(?i)^(?:"
    r"(?:řecko|římsko|starokato)katolická farnost|farnost|farní sbor|sbor |církevní sbor|církev |náboženská obec|"
    r"evangelick[ýá] (?:sbor|církev)|rímskokatolícka farnosť|gréckokatolícka farnosť|parafia |"
    r"zemědělsk[éá] (?:družstvo|společnost)|poľnohospodárske družstvo|(?:stavební )?bytové družstvo|"
    r"společenství vlastníků|spoločenstvo vlastníkov|odborový svaz|základní organizace|lesní společnost|"
    r"vodovody a kanalizace|(?:soukromý )?svěřenský fond|transformovaný fond|myslivecký spolek|"
    r"honební společenstvo|pozemkové společenstvo|sbor dobrovolných hasičů|ochotnicza straż|"
    r"základní škola|mateřská škola|střední škola|nemocnice |domov |obec |město |městys |statutární město|"
    r"gmina |spółdzielnia mieszkaniowa|asunto oy|asunto-osakeyhtiö|kiinteistö oy|bostadsrättsförening|brf |"
    r"andelsboligforening|ejerforening|grundejerforening|vereniging van eigenaars)")
DESCRIBES = "beschreibende Bezeichnung (Art + Ort) – wird übersetzt, kein mul"


def too_short(name: str) -> bool:
    return sum(c.isalpha() for c in name) < MIN_LETTERS


def spelling_defect(name: str) -> str:
    """Registerschreibweise statt Name: ganz in Großbuchstaben (außer kurzen Abkürzungen wie KGHM, CCC) oder
    kleiner Anfang („osaühing Marelarn“). Marken schreiben sich teils so – daher nur Prüfdatei."""
    letters = [c for c in name if c.isalpha()]
    if letters and name[0].isalpha() and name[0].islower():
        return "kleiner Anfangsbuchstabe"
    long_caps = [w for w in name.split() if sum(c.isalpha() for c in w) > 4 and w.isupper()]
    if letters and all(c.isupper() for c in letters) and long_caps:
        return "nur Großbuchstaben (Registerschreibweise?)"
    return ""


# Überseegebiete mit eigenem ISO-Code, in denen die Landessprache dieselbe ist
OVERSEAS = {"FR": {"NC", "PF", "WF", "RE", "GP", "MQ", "GF", "YT", "PM", "BL", "MF", "TF"}, "DK": {"FO", "GL"},
            "NL": {"AW", "CW", "SX", "BQ"}}


def exclude_short(proposals: list[L.LabelProposal]) -> None:
    """Namen unter MIN_LETTERS Buchstaben und beschreibende Bezeichnungen (DESCRIPTIVE): kein Vorschlag, nur Hinweis
    im Bericht (vor allen anderen Prüfungen)."""
    for p in proposals:
        why = SHORT if p.mul and too_short(p.mul) else DESCRIBES if p.mul and DESCRIPTIVE.match(p.mul) else ""
        if why:
            p.note = "; ".join(x for x in (p.note, f"{why}: {p.mul}") if x)
            p.mul = ""


def hold_foreign(proposals: list[L.LabelProposal], seats: dict[str, set[str]], country: str) -> None:
    """Sitz laut GLEIF in einem anderen Staat als P17 (Helaba-Item mit P17 Frankreich): Das Label in der
    Landessprache von P17 ist dann eher eine Übersetzung oder eine Niederlassung → Prüfdatei."""
    iso = ISO.get(country)
    for p in proposals:
        ok = {iso} | OVERSEAS.get(iso, set())
        other = seats.get(p.qid, set()) - ok
        if p.mul and iso and seats.get(p.qid) and not seats[p.qid] & ok:
            L._hold(p, f"Sitz laut GLEIF in {', '.join(sorted(other))}, nicht {iso} – Label der Landessprache passt evtl. nicht")


def hold_mismatches(proposals: list[L.LabelProposal], names: dict[str, list[tuple[str, list[str]]]]) -> None:
    """names: QID → [(GLEIF-Name, frühere Namen)] je LEI des Items. Passt das Label zu einer LEI, genügt das."""
    for p in proposals:
        if not p.mul:
            continue
        if "(" in p.mul:
            L._hold(p, "Klammer im Namen")
            continue
        if why := spelling_defect(p.mul):
            L._hold(p, why)
            continue
        recs = names.get(p.qid, [])
        reasons = [gleif_check(p.mul, legal, prev) for legal, prev in recs]
        if recs and all(reasons):
            L._hold(p, reasons[0])


# Staaten mit Deutsch als Landessprache der Firmennamen: dort ein deutsches Label statt mul
GERMAN = {"Q183", "Q40"}


def german_label(labels: dict[str, str], gleif: list[tuple[str, list[str]]]) -> tuple[str, str, str]:
    """(Lde neu, Lde prüfen, Hinweis) für ein Item ohne de-Label in DE/AT. Vorgeschlagen wird ein vorhandenes
    Label (meist en), dessen Wörter ohne Rechtsform alle im heutigen GLEIF-Namen stehen – dann ist es der
    deutsche Name und keine Übersetzung („Stadtwerke Ahlen“ ↔ „Stadtwerke Ahlen GmbH“)."""
    cands = sorted({v for lang, v in labels.items() if not L._non_latin(v)},
                   key=lambda v: (labels.get("en") != v, v))
    legal = [g for g, _ in gleif if g]
    if not legal:
        return "", "", "keine GLEIF-Daten"
    for v in cands:
        w = _words(v)
        if not w or not any(w <= _words(g) for g in legal):
            continue
        clean = L._clean(v)
        if too_short(clean):
            return "", "", f"{SHORT}: {clean}"
        if not L._term_ok(clean):
            return "", "", f"Name für QuickStatements ungeeignet: {clean}"
        why = L.label_defect(clean) or spelling_defect(clean) or ("Klammer im Namen" if "(" in clean else "")
        return ("", clean, why) if why else (clean, "", "")
    for v in cands:
        w = _words(v)
        old = next((o for _, prev in gleif for o in prev if w and w <= _words(o)), "")
        if old and too_short(v):
            return "", "", f"{SHORT}: {v}"
        if old:
            return "", L._clean(v), f"Label nennt früheren Namen „{old}“, GLEIF heute „{legal[0]}“ – Umfirmierung"
    shown = " | ".join(cands) or "–"
    return "", "", f"kein Label passt zum GLEIF-Namen „{legal[0]}“ (Labels: {shown})"


def german_rows(items: dict[str, dict], proposals: list[L.LabelProposal],
                names: dict[str, list[tuple[str, list[str]]]]) -> list[tuple]:
    """(QID, Labels, Lde neu, Lde prüfen, Hinweis) für Items ohne de- und mul-Label und ohne Lmul-Vorschlag.
    Unabhängig von skip_lmul: Die Regel „≥ 3 europäische Sprachen“ gilt nur für Lmul."""
    taken = {p.qid for p in proposals if p.mul or p.held}
    out = []
    for q in sorted(items, key=lambda x: int(x[1:])):
        labels = items[q]["labels"]
        if q in taken or "de" in labels or "mul" in labels or not labels:
            continue
        new, held, note = german_label(labels, names.get(q, []))
        out.append((q, labels, new, held, note))
    return out


def run(client, country: str) -> dict:
    from .sources import gleif as G
    from .sources.wikidata import Wikidata

    wd = Wikidata(client, patient=True)
    date, tag = export.today(), f"firmen_{country}"
    leis, _ = pool_leis(wd, country, None)
    terms = wd.terms(leis)
    official = wd.country_languages([country])
    items = {q: {**t, "countries": [country], "official_en": []} for q, t in terms.items()}
    proposals = L.label_proposals(items, official, skip=SKIP)
    log.info("%s: %d Items mit LEI, %d ohne de- und mul-Label", country, len(leis), len(proposals))

    german = country in GERMAN
    pool = items if german else {p.qid: None for p in proposals}
    with_mul = {p.qid for p in proposals if p.mul}
    wanted = {lei for q in pool if german or q in with_mul for lei in leis.get(q, [])}
    recs = G.fetch_many(client, wanted) if wanted else {}
    names = {q: [(r.legal_name, list(r.previous_names)) for lei in leis.get(q, []) if (r := recs.get(lei))]
             for q in pool}
    exclude_short(proposals)
    hold_foreign(proposals, {p.qid: {r.country for lei in leis.get(p.qid, []) if (r := recs.get(lei)) and r.country}
                             for p in proposals}, country)
    hold_mismatches(proposals, names)

    report = export.out_path(date, f"bezeichnungen_{tag}", ".csv")
    export.write_label_report(proposals, report, {country: country})
    files = export.write_qs_groups(L.label_commands(proposals, "Lmul"), "Lmul", tag, "neu", date)
    files += export.write_qs_groups(L.held_commands(proposals), "Lmul", tag, "pruefen", date)
    reasons = Counter(p.held_reason.split("„")[0].strip() for p in proposals if p.held)
    lde = german_rows(items, proposals, names) if german else []
    if lde:
        files += export.write_qs_groups([[f'{q}\tLde\t"{n}"'] for q, _, n, _, _ in lde if n], "Lde", tag, "neu", date)
        files += export.write_qs_groups([[f"## {q} „{h}“ – {note}", f'#{q}\tLde\t"{h}"'] for q, _, _, h, note in lde if h],
                                        "Lde", tag, "pruefen", date)
        de_report = export.out_path(date, f"bezeichnungen_firmen_de_{country}", ".csv")
        import csv
        with de_report.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["qid", "labels_wikidata", "gleif", "lde_neu", "lde_pruefen", "hinweis"])
            for q, labs, n, h, note in lde:
                w.writerow([q, " | ".join(f"{k}: {v}" for k, v in sorted(labs.items())),
                            " | ".join(g for g, _ in names.get(q, [])), n, h, note])
        files.append(de_report)
        reasons.update(f"Lde {'prüfen' if h else 'nur Bericht'}: {note.split('„')[0].split(':')[0].strip()}"
                       for _, _, n, h, note in lde if h or not n)
    return {"date": date, "country": country, "pool": len(leis), "ohne_de_mul": len(proposals),
            "neu": sum(1 for p in proposals if p.mul), "pruefen": sum(1 for p in proposals if p.held),
            "nur_bericht": sum(1 for p in proposals if not p.mul and not p.held),
            "zu_kurz": sum(1 for p in proposals if SHORT in p.note) + sum(1 for x in lde if SHORT in x[4]),
            "beschreibend": sum(1 for p in proposals if DESCRIBES in p.note),
            "gruende": reasons,
            "lde_neu": sum(1 for x in lde if x[2]), "lde_pruefen": sum(1 for x in lde if x[3]),
            "report": report.name, "files": [p.name for p in files]}
