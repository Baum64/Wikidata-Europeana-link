"""Brandenburgische Baudenkmale: Ergänzungen und Neuanlagen mit BLDAM-Objekt-ID (P2081).

Zwei Quellen:
  amtlich   Denkmalliste des Landes Brandenburg (Q1188463), PDF je Kreis, Teil D Bau- und Kunstdenkmale
            (`sources/bldam.py`, Stand 01.01.2026: 14.393 Nummern) – Nummer, Ort, Gemeinde, Anschrift, Bezeichnung
  Wikipedia Listen mit der Vorlage „Denkmalliste Brandenburg Tabellenzeile“ (434 Gemeindelisten): Koordinate,
            Bild, Commons-Kategorie, Artikel, Wikidata. `Id-Anzeige` ≠ `Id` = Teilobjekt der BLDAM-Datenbank
            (nicht in der amtlichen Liste) → bleibt draußen.

Stand 25.12.2026 haben rund 4.400 Nummern ein Item (P2081), etwa 10.000 amtliche Nummern keins.

Ergänzungen (`run`) für Items mit genau einer amtlichen Nummer (Gegenprobe wie Sachsen/Berlin: Abstand Item ↔
Listenkoordinate > MAX_M oder Wikidata-Feld der Zeile nennt ein anderes Item → Prüfdatei):
  P18    Bild der Wikipedia-Zeile, nur wenn das Item keins hat, die Datei existiert und nur in einer Zeile steht
  P625   Koordinate der Wikipedia-Zeile (Beleg Wikipedia-Liste)
  P6375  amtliche Anschrift „Straße Nr.“ + „, <Gemeinde>“ (Beleg Denkmalliste S248 Q1188463 + S2081)
  P2081  Wikipedia-Zeile nennt ein Item ohne P2081 (Nummer noch ohne Item) → Nummer dort nachtragen
Bericht: Wikidata-Nummern, die nicht (mehr) in der amtlichen Liste stehen.

Neuanlagen (`create`, wie `sachsen.create`): amtliche Nummern ohne Item (alle Ränge), mit Wikipedia-Zeile
(Koordinate) und Bild auf Commons oder eigenem Artikel; Label nach der Konvention aus `denkmale.new_label`
(Namenskern der amtlichen Bezeichnung), P131 = Ortsteil (Ort der amtlichen Liste, sonst Gemeinde), volle
Bezeichnung als P1810 an P1435 (Q85101354, P2868 Bautyp). Gegenprobe: Items im Umkreis ohne P2081, gleiches
Label im Ort, Artikel mit passendem Titel → Prüfdatei; Artikel der Zeile mit Item → P2081 dort (Prüfdatei)."""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter, defaultdict

from . import denkmale, export, geo, sachsen
from .http import CachedClient
from .sachsen import Row
from .sources import bldam, wplisten
from .sources.wikidata import Wikidata

log = logging.getLogger(__name__)

BRANDENBURG = "Q1208"
PROP = "P2081"
TEMPLATE = "Denkmalliste Brandenburg Tabellenzeile"
MAX_M = 300.0
_TMPL = re.compile(r"\{\{\s*" + re.escape(TEMPLATE) + r"\s*(.*?)\n\s*\}\}", re.S)
SAMMEL = re.compile(r"^(?:Alle|Sämtliche)\b|^Denkmalbereich|Teilabschnitt im Landkreis|\(siehe auch Landkreis")


def parse_rows(text: str, page: str) -> list[Row]:
    """Zeilen einer Liste; `gruppe` = `Id`, wenn die Zeile ein Teilobjekt (`Id-Anzeige`) zeigt."""
    rows = []
    for m in _TMPL.finditer(text):
        d = wplisten._fields(m.group(1))
        gid = d.get("Id", "").strip()
        shown = d.get("Id-Anzeige", "").strip() or gid
        if not re.fullmatch(r"\d{8}", shown):
            continue
        q = d.get("Wikidata", "").strip()
        ns, ew = d.get("NS", "").strip(), d.get("EW", "").strip()
        rows.append(Row(id=shown, page=page, name=sachsen._tidy(d.get("Bezeichnung", "")),
                        adresse=sachsen._tidy(d.get("Adresse", "")),
                        commonscat=d.get("Commonscat", "").replace("_", " ").strip(),
                        ortsteil=sachsen._tidy(d.get("Ortsteil", "")),
                        artikel=sachsen._article({"Artikel": d.get("Artikel", ""), "Name": d.get("Bezeichnung", "")}),
                        gruppe=gid if gid != shown else "",
                        bild=d.get("Bild", "").replace("_", " ").strip(),
                        wikidata=q if re.fullmatch(r"Q\d+", q) else "",
                        lat=wplisten._float(ns) if ns else None, lon=wplisten._float(ew) if ew else None))
    return rows


def address_of(e: bldam.Entry) -> str:
    """Amtliche Anschrift als P6375-Wert „Straße Nr., Gemeinde“, nur bei genau einer Hausnummer(-folge)."""
    a = e.adresse.strip()
    if not a or not e.gemeinde or not sachsen.address_ok(a) or re.search(r"[,;(/]|\bund\b|\bbis\b", a) \
            or len(a) > 60 or not re.search(r"[a-zäöüß]{3}.*\s\d", a):
        return ""
    return f"{a}, {e.gemeinde}"


def _ref_wp(page: str, date: str) -> str:
    return sachsen._ref(page, date)


def _ref_list(i: str, date: str) -> str:
    return f'\tS248\tQ1188463\tS2081\t"{i}"\tS813\t+{date}T00:00:00Z/11'


def _load(client: CachedClient) -> tuple[dict[str, bldam.Entry], dict[str, list[Row]], int]:
    official = {e.id: e for e in bldam.entries(client)}
    pages = sachsen.list_pages(client, TEMPLATE)
    texts = wplisten._wikitexts(client, pages)
    by_id: dict[str, list[Row]] = defaultdict(list)
    n = 0
    for t, x in texts.items():
        for r in parse_rows(x, t):
            by_id[r.id].append(r)
            n += 1
    log.info("Brandenburg: %d amtliche Nummern, %d Listen, %d Zeilen", len(official), len(texts), n)
    return official, by_id, len(texts)


def _main_rows(rows: list[Row]) -> list[Row]:
    return [r for r in rows if not r.gruppe]


def run(client: CachedClient, date: str | None = None) -> dict:
    date = date or export.today()
    wd = Wikidata(client, patient=True)
    official, by_id, n_lists = _load(client)
    items_of: dict[str, set[str]] = defaultdict(set)
    ids_of: dict[str, set[str]] = defaultdict(set)
    for q, v in wd.all_values(PROP):
        items_of[v].add(q)
        ids_of[q].add(v)
    numbers = sachsen._all_numbers(wd, PROP)
    lack = {p: sachsen._missing(wd, p, PROP) for p in ("P18", "P625", "P6375")}
    coords: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for b in wd.query(f"SELECT ?i ?c WHERE {{ ?i wdt:{PROP} [] ; wdt:P625 ?c }}"):
        if m := re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", b["c"]):
            coords[b["i"].rsplit("/", 1)[-1]].append((float(m.group(2)), float(m.group(1))))
    all_rows = [r for rs in by_id.values() for r in rs]
    img_use = Counter(r.bild for r in all_rows if r.bild)
    want_img = [r for i, rs in by_id.items() for r in _main_rows(rs) if r.bild and img_use[r.bild] == 1
                and any(q in lack["P18"] for q in items_of.get(i, ()))]
    files_ok = wplisten.commons_existing(client, ["File:" + r.bild for r in want_img])
    out: dict[str, list[list[str]]] = defaultdict(list)
    report, stats = [], Counter()
    for i, e in sorted(official.items()):
        rs = _main_rows(by_id.get(i, []))
        r = rs[0] if len(rs) == 1 or len({(x.lat, x.lon, x.bild) for x in rs}) == 1 and rs else None
        qs = items_of.get(i, set())
        if not qs:
            stats["kein_item"] += 1
            continue
        if len(qs) > 1 or any(len(ids_of[q]) > 1 for q in qs):
            stats["mehrdeutig"] += 1
            report.append({"id": i, "qid": ",".join(sorted(qs)), "status": "mehrdeutig", "name": e.bezeichnung[:120],
                           "adresse": e.adresse, "gemeinde": e.gemeinde, "hinweis": "", "seite": r.page if r else ""})
            continue
        q = next(iter(qs))
        notes = []
        if r and r.lat and r.lon and coords.get(q):
            dist = min(geo.distance_m((r.lat, r.lon), p) for p in coords[q])
            if dist > MAX_M:
                notes.append(f"Item {round(dist)} m entfernt")
        if r and r.wikidata and r.wikidata != q:
            notes.append(f"Liste nennt {r.wikidata}")
        st = "pruefen" if notes else "frei"
        hdr = f"## {i} {e.bezeichnung[:100]} – {e.adresse or e.ort}" + (" – " + "; ".join(notes) if notes else "")
        props = []
        if r and q in lack["P18"] and r.bild and img_use[r.bild] == 1 \
                and (bild := files_ok.get("File:" + r.bild, "")) and export.qs_safe(bild):
            out[f"P18|{st}"].append([hdr, f'{q}\tP18\t"{bild}"'])
            props.append("P18")
        if r and q in lack["P625"] and r.lat and r.lon:
            out[f"P625|{st}"].append([hdr, f"{q}\tP625\t@{r.lat:.6f}/{r.lon:.6f}" + _ref_wp(r.page, date)])
            props.append("P625")
        if q in lack["P6375"] and (a := address_of(e)):
            out["P6375|frei"].append([hdr.split(" – Item ")[0], f'{q}\tP6375\tde:"{a}"' + _ref_list(i, date)])
            props.append("P6375")
        stats["pruefen" if notes else "zugeordnet"] += 1
        report.append({"id": i, "qid": q, "status": "pruefen" if notes else "zugeordnet", "name": e.bezeichnung[:120],
                       "adresse": e.adresse, "gemeinde": e.gemeinde, "hinweis": "; ".join(notes + props),
                       "seite": r.page if r else ""})
    # Wikipedia-Zeile nennt ein Item ohne P2081 für eine amtliche Nummer ohne Item
    named = {r.wikidata for i, rs in by_id.items() if i in official and i not in numbers
             for r in _main_rows(rs) if r.wikidata}
    ent = wd.entity_claims(named, (PROP, "P625", "P31")) if named else {}
    cls = wd.labels_of({c["value"] for x in ent.values() for c in x.get("claims", {}).get("P31", [])
                        if isinstance(c["value"], str)}) if ent else {}
    named_use = Counter(r.wikidata for rs in by_id.values() for r in rs if r.wikidata)
    for i, rs in sorted(by_id.items()):
        if i not in official or i in numbers:
            continue
        for r in _main_rows(rs)[:1]:
            if not r.wikidata:
                continue
            c = ent.get(r.wikidata, {}).get("claims", {})
            pts = [x["value"] for x in c.get("P625", []) if isinstance(x["value"], dict)]
            d = min(geo.distance_m((r.lat, r.lon), (p["latitude"], p["longitude"])) for p in pts) \
                if pts and r.lat and r.lon else None
            p31 = ", ".join(cls.get(x["value"], x["value"]) for x in c.get("P31", []) if isinstance(x["value"], str))
            notes = ([f"Item hat schon P2081 {', '.join(x['value'] for x in c[PROP])}"] if c.get(PROP) else []) \
                + ([f"{round(d)} m entfernt"] if d is not None and d > MAX_M else []) \
                + (["Item ohne Koordinate"] if d is None else []) \
                + ([f"Item in {named_use[r.wikidata]} Zeilen"] if named_use[r.wikidata] > 1 else []) \
                + ([f"Klasse {p31}"] if sachsen.NOT_SAME_CLASS.search(p31) else [])
            st = "pruefen" if notes else "frei"
            e = official[i]
            line = f'{r.wikidata}\tP2081\t"{i}"' + _ref_wp(r.page, date)  # Zuordnung stammt aus der Liste
            out[f"P2081|liste_wikidata_{st}"].append(
                [f"## {i} {e.bezeichnung[:100]} – {e.adresse or e.ort} → {r.wikidata} ({p31 or 'ohne P31'})"
                 + (" – " + "; ".join(notes) if notes else ""), line])
    # Wikidata-Nummern außerhalb der amtlichen Liste (gestrichen, Teilobjekt oder Tippfehler)
    for v, qs in sorted(numbers.items()):
        if v not in official:
            stats["wd_nicht_amtlich"] += 1
            teil = any(r.gruppe for r in by_id.get(v, []))
            report.append({"id": v, "qid": ",".join(sorted(qs)), "status": "nicht_amtlich", "name": "", "adresse": "",
                           "gemeinde": "", "hinweis": "Teilobjekt der Wikipedia-Liste" if teil else "",
                           "seite": by_id[v][0].page if by_id.get(v) else ""})
    files = []
    for key, groups in sorted(out.items()):
        prop, st = key.split("|")
        if st.endswith("pruefen"):
            groups = [[g[0]] + ["#" + x for x in g[1:]] for g in groups]
        groups = [[g[0].replace("|", "/")] + g[1:] for g in groups]
        if not st.endswith("pruefen"):  # freie Dateien ohne Kommentarzeilen (Nutzerwunsch 25.12.2026)
            groups = [g[1:] for g in groups]
        tag = st if st.startswith("liste_") else f"denkmale_{st}"
        files += export.write_qs_groups(groups, prop, BRANDENBURG, tag, date)
        stats[f"{prop} {st}"] = len(groups)
    p = export.out_path(date, f"denkmale_bericht_{BRANDENBURG}", ".csv")
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "qid", "status", "name", "adresse", "gemeinde", "hinweis", "seite"],
                           delimiter=";")
        w.writeheader()
        w.writerows(report)
    stats["amtlich"], stats["listen"], stats["nummern_wikipedia"] = len(official), n_lists, len(by_id)
    stats["teilobjekte_wikipedia"] = sum(1 for rs in by_id.values() if all(r.gruppe for r in rs))
    return {"stats": dict(stats), "files": [str(f) for f in files], "bericht": str(p)}


# --- Neuanlagen ---------------------------------------------------------------------------------------------

# Kreisschlüssel (AGS-Stellen 1–5) je Kürzel der BLDAM-Dateien
KREIS_AGS = {"BRB": "12051", "CB": "12052", "FF": "12053", "P": "12054", "BAR": "12060", "LDS": "12061",
             "EE": "12062", "HVL": "12063", "MOL": "12064", "OHV": "12065", "OSL": "12066", "LOS": "12067",
             "OPR": "12068", "PM": "12069", "PR": "12070", "SPN": "12071", "TF": "12072", "UM": "12073"}


def name_keys(name: str) -> set[str]:
    """Schreibvarianten eines Gemeindenamens: „Bad Freienwalde (Oder)“ → auch „bad freienwalde“,
    „Fürstenwalde/Spree“ → auch „fürstenwalde“, „Märkisch-Linden“ = „märkisch linden“."""
    n = denkmale.norm(name.replace("-", " "))
    out = {n, denkmale.norm(re.sub(r"\s*\([^)]*\)", "", name).replace("-", " "))}
    out.add(denkmale.norm(name.split("/")[0].replace("-", " ")))
    return {x for x in out if x}


def _places(wd: Wikidata, entries: list[bldam.Entry]) -> dict[str, tuple[str, str, str, str]]:
    """Nummer → (Orts-QID, Ort, Gemeinde-QID, Gemeinde). Gemeinde über Label, Alias oder dewiki-Titel (Varianten
    siehe name_keys) im richtigen Kreis (AGS), nicht aufgelöst; Ort = Item mit P131 Gemeinde und gleichem Label
    (Ortsteil oder Siedlung), sonst die Gemeinde."""
    keys: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for b in wd.query("""SELECT ?g ?ags ?l ?a ?t WHERE { ?g wdt:P439 ?ags FILTER(STRSTARTS(?ags, "12") && STRLEN(?ags) = 8)
        FILTER NOT EXISTS { ?g wdt:P576 [] } ?g rdfs:label ?l FILTER(lang(?l) = "de")
        OPTIONAL { ?g skos:altLabel ?a FILTER(lang(?a) = "de") }
        OPTIONAL { ?s schema:about ?g ; schema:isPartOf <https://de.wikipedia.org/> ; schema:name ?t } }"""):
        g = b["g"].rsplit("/", 1)[-1]
        for v in (b["l"], b.get("a", ""), b.get("t", "")):
            for k in name_keys(v):
                keys[k].add((g, b["ags"]))
    orte: dict[tuple[str, str], set[str]] = defaultdict(set)
    for b in wd.query("""SELECT ?o ?l ?g WHERE { ?g wdt:P439 ?ags FILTER(STRSTARTS(?ags, "12") && STRLEN(?ags) = 8)
        FILTER NOT EXISTS { ?g wdt:P576 [] } ?o wdt:P131 ?g ; rdfs:label ?l FILTER(lang(?l) = "de")
        { ?o wdt:P31 wd:Q253019 } UNION { ?o wdt:P31/wdt:P279* wd:Q486972 } }"""):
        orte[(b["g"].rsplit("/", 1)[-1], b["l"])].add(b["o"].rsplit("/", 1)[-1])
    out = {}
    for e in entries:
        kr = KREIS_AGS.get(e.kreis, "12")
        gs = {g for k in name_keys(e.gemeinde) for g, ags in keys.get(k, ()) if ags.startswith(kr)}
        if len(gs) != 1:
            continue
        g = next(iter(gs))
        os_ = orte.get((g, e.ort), set()) if e.ort and e.ort != e.gemeinde else set()
        # Namen wie in der amtlichen Liste (Wikidata-Labels: „Kolkwitz/Gołkojce“, „Ihlow, Fläming“)
        out[e.id] = (next(iter(os_)), e.ort, g, e.gemeinde) if len(os_) == 1 else (g, e.gemeinde, g, e.gemeinde)
    return out


def create(client: CachedClient, limit: int = 100, per_place: int = 3, date: str | None = None,
           tag: str = "denkmale_pilot") -> dict:
    """Bis zu `limit` Neuanlage-Vorschläge (je Gemeinde höchstens `per_place`), wichtige Bautypen zuerst."""
    date = date or export.today()
    wd = Wikidata(client, patient=True)
    denkmale.LAND = denkmale.LAENDER[BRANDENBURG]
    types = denkmale.load_types()
    official, by_id, _ = _load(client)
    numbers = sachsen._all_numbers(wd, PROP)
    places = _places(wd, [e for i, e in official.items() if i not in numbers])
    rows = [r for rs in by_id.values() for r in rs]
    cat_use = Counter(r.commonscat for r in rows if r.commonscat)
    name_use = Counter(denkmale.norm(sachsen.short_name(e.bezeichnung)) for e in official.values())
    art_use = Counter(r.artikel for r in rows if r.artikel)
    stats: Counter = Counter()
    no_qid: Counter = Counter()
    pool = []
    for i, e in sorted(official.items()):
        if i in numbers:
            continue
        stats["ohne_item"] += 1
        rs = _main_rows(by_id.get(i, []))
        r = rs[0] if rs else None
        name = e.bezeichnung
        typ = denkmale.type_from_name(sachsen.short_name(name), types) or denkmale.type_from_name(name, types)
        if sachsen.WAR.search(name) and denkmale.norm(typ) in ("", "denkmal", "gedenkstein"):
            typ = "Kriegerdenkmal"
        t = types.get(denkmale.norm(typ), {})
        why = ("sammeleintrag" if SAMMEL.search(name) or not e.gemeinde else
               "ohne_wikipedia_zeile" if r is None else
               "ohne_koordinate" if not (r.lat and r.lon) else
               "ohne_ort" if i not in places else
               "ohne_bild_artikel" if not (r.bild or r.artikel) else
               "zurueckgestellt" if t.get("zurueckstellen") and not r.artikel else
               "bautyp_ohne_qid" if not t.get("qid") else "")
        if why:
            stats[why] += 1
            if why == "bautyp_ohne_qid":
                no_qid[(typ or sachsen.short_name(name))[:40]] += 1
            continue
        stats["kandidat"] += 1
        low = denkmale.norm(typ + " " + name)
        pool.append((0 if any(w in low for w in denkmale.CREATE_FIRST) else 1, i, r, typ))
    pool.sort(key=lambda x: (x[0], x[1]))
    per: Counter = Counter()
    chosen = []
    for _, i, r, typ in pool:
        g = places[i][2]
        if per[g] >= per_place:
            continue
        per[g] += 1
        chosen.append((i, r, typ))
        if len(chosen) >= limit * 2:  # Reserve für Artikel-Items und fehlende Bilder
            break
    commons = wplisten.commons_existing(client, [f"File:{r.bild}" for _, r, _ in chosen if r.bild]
                                        + [f"Category:{r.commonscat}" for _, r, _ in chosen if r.commonscat])
    arts = wplisten.sitelinks(client, [r.artikel for _, r, _ in chosen if r.artikel])
    free_pages = sachsen._pages_without_item(client, [r.artikel for _, r, _ in chosen
                                                      if r.artikel and r.artikel not in arts])
    art_ent = wd.entity_claims({q for q in arts.values() if q}, (PROP, "P625", "P31"))
    pq = sorted({places[i][0] for i, _, _ in chosen} | {places[i][2] for i, _, _ in chosen})
    taken_q: dict[str, str] = {}
    for k in range(0, len(pq), 50):
        vals = " ".join("wd:" + q for q in pq[k:k + 50])
        for b in wd.query(f"""SELECT ?i ?l WHERE {{ VALUES ?p {{ {vals} }} ?i wdt:P131 ?p ;
            rdfs:label ?l FILTER(lang(?l)="de") }}"""):
            taken_q.setdefault(denkmale.norm(b["l"]), b["i"].rsplit("/", 1)[-1])
    # gleichartige Denkmale je Ort (ganze amtliche Liste), damit „Dorfkirche <Ort>“ eindeutig bleibt
    peers: Counter = Counter()
    for e in official.values():
        peers[(denkmale.norm(denkmale.type_from_name(e.bezeichnung, types)), e.ort or e.gemeinde)] += 1
    groups: dict[str, list[list[str]]] = defaultdict(list)
    report = []
    entries, info = [], {}
    for i, r, typ in chosen:
        e = official[i]
        pqid, place, gqid, gname = places[i]
        bild_ok = bool(r.bild and commons.get("File:" + r.bild) and export.qs_safe(commons.get("File:" + r.bild, "")))
        aq = arts.get(r.artikel) if r.artikel else None
        url = "https://de.wikipedia.org/wiki/" + r.page.replace(" ", "_")
        denkmale.WIKI_URL[i] = url
        if aq:  # Artikel hat ein Item: vermutlich das Denkmal → P2081 nachtragen statt anlegen
            c = art_ent.get(aq, {}).get("claims", {})
            pts = [x["value"] for x in c.get("P625", []) if isinstance(x["value"], dict)]
            d = min(geo.distance_m((r.lat, r.lon), (p["latitude"], p["longitude"])) for p in pts) if pts else None
            notes = [f"Artikel {r.artikel}"] + ([f"Artikel in {art_use[r.artikel]} Zeilen"] if art_use[r.artikel] > 1 else []) \
                + ([f"Item hat schon P2081 {', '.join(x['value'] for x in c[PROP])}"] if c.get(PROP) else []) \
                + ([f"{round(d)} m entfernt"] if d is not None else ["Item ohne Koordinate"])
            groups["P2081|artikel_item_pruefen"].append(
                [f"## {i} {e.bezeichnung[:80]} – {e.adresse} → {aq} – " + "; ".join(notes),
                 f'#{aq}\tP2081\t"{i}"' + _ref_wp(r.page, date)])
            stats["artikel_mit_item"] += 1
            continue
        sitelink = r.artikel in free_pages
        if not bild_ok and not sitelink:
            stats["bild_fehlt_auf_commons"] += 1
            continue
        if len(entries) >= limit:
            break
        short = sachsen.short_name(e.bezeichnung)
        adr = e.adresse if address_of(e) else ""
        mon = denkmale.Monument(i, i, name="" if name_use[denkmale.norm(short)] >= 3 or sachsen.descriptive(short) else short,
                                addresses=[adr] if adr else [], joint_community=gname, area=place, building_type=typ,
                                legal_state="Einzeldenkmal", dating="", point=(r.lat, r.lon), link=url)
        entries.append((mon, place))
        info[i] = (r, typ, pqid, place, gqid, gname, sitelink)
    cats = {m.adabweb_id: c for m, _ in entries
            if (c := commons.get("Category:" + info[m.adabweb_id][0].commonscat, ""))
            and sachsen._cat_fits(c, m.building_type, types)
            and cat_use[info[m.adabweb_id][0].commonscat] == 1}  # geteilte Kategorie ist kein Name
    labels = denkmale.unique_labels(entries, types, set(taken_q), cats, peers)
    twice = Counter((labels[m.adabweb_id], p) for m, p in entries)
    for m, p in entries:
        if twice[(labels[m.adabweb_id], p)] > 1:
            labels[m.adabweb_id] += f" ({m.adabweb_id})"
    guesses = {m.adabweb_id: sachsen._title_guesses(labels[m.adabweb_id], official[m.adabweb_id].bezeichnung,
                                                    info[m.adabweb_id][3], info[m.adabweb_id][5],
                                                    info[m.adabweb_id][1]) for m, _ in entries}
    found = wplisten.sitelinks(client, [t for ts in guesses.values() for t in ts])
    for mon, place in entries:
        i = mon.adabweb_id
        e = official[i]
        r, typ, pqid, place, gqid, gname, sitelink = info[i]
        lab = labels[i]
        notes, alt = [], []
        own = (sachsen._words(sachsen.short_name(e.bezeichnung)) | sachsen._words(lab)) \
            - sachsen._words(place) - sachsen._words(gname)
        head = denkmale.norm(denkmale.raw_type(mon))[-6:]
        addr = denkmale.norm(e.adresse.split(",")[0]) if e.adresse else ""
        near = [x for x in sachsen._near(wd, r.lat, r.lon, id_prop=PROP) if not x[3]]
        cls = wd.entity_claims({q for _, q, _, _ in near}, ("P31",)) if near else {}
        cl = wd.labels_of({c["value"] for x in cls.values() for c in x["claims"].get("P31", [])
                           if isinstance(c["value"], str)}) if cls else {}
        for d, q, l, _ in near:
            shared = sachsen._words(l) & own
            if d <= sachsen.CLOSE_M or shared:
                notes.append(f"Item {q} „{l}“ {round(d)} m entfernt")
            p31 = " ".join(cl.get(c["value"], "") for c in cls.get(q, {}).get("claims", {}).get("P31", [])
                           if isinstance(c["value"], str))
            one_word = " " not in l.strip() and not (sachsen._words(l) & sachsen._words(sachsen.short_name(e.bezeichnung)))
            if d > 30 or one_word or sachsen.NOT_SAME.search(l) or sachsen.NOT_SAME_CLASS.search(p31) \
                    or re.search(r"(straße|weg|platz|gasse|ring|allee|markt|damm|chaussee)$", l.lower()):
                continue
            if shared or (head and head in denkmale.norm(l) and d <= 25) or (addr and denkmale.norm(l).startswith(addr)):
                alt.append((q, l, d))
                notes.append(f"Item {q} „{l}“ {round(d)} m entfernt")
        if (dq := taken_q.get(denkmale.norm(lab))):
            notes.append(f"Item gleichen Labels {dq} in {place}")
        for t in guesses[i]:
            if (q := found.get(t)) and q:
                notes.append(f"Artikel „{t}“ mit Item {q}")
        cat_ok = bool(r.commonscat) and cat_use[r.commonscat] == 1 and sachsen._cat_fits(r.commonscat, typ, types)
        block = denkmale.create_block(mon, r, types, pqid, place, gname, commons, "", date, sitelink,
                                      label=lab, cat_ok=cat_ok)
        block = sachsen._with_listed_name(block, e.bezeichnung)
        for q, l, d in alt[:1]:
            block += [f"## Alternative: vermutlich dasselbe Objekt wie {q} „{l}“ ({round(d)} m) → P2081 dort statt CREATE",
                      f'#{q}\tP2081\t"{i}"' + _ref_wp(r.page, date)]
            stats["alternative_p2081"] += 1
        st = "pruefen" if notes else "frei"
        block[0] = (block[0] + (" – " + "; ".join(dict.fromkeys(notes)) if notes else "")).replace("|", "/")
        if st == "frei":  # freie Dateien ohne Kommentarzeilen (Nutzerwunsch 25.12.2026)
            block = [x[1:] for x in block[1:]]
        groups[f"CREATE|{tag}_{st}"].append(block)
        stats[f"create_{st}"] += 1
        stats["mit_sitelink"] += sitelink
        report.append({"id": i, "status": st, "label": lab, "bautyp": typ, "ort": place, "gemeinde": gname,
                       "artikel": r.artikel, "hinweise": "; ".join(notes), "seite": r.page})
    files = []
    for key, gs in sorted(groups.items()):
        prop, label = key.split("|")
        files += export.write_qs_groups(gs, prop, BRANDENBURG, label, date)
    p = export.out_path(date, f"{tag}_bericht_{BRANDENBURG}", ".csv")
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "status", "label", "bautyp", "ort", "gemeinde", "artikel", "hinweise",
                                           "seite"], delimiter=";")
        w.writeheader()
        w.writerows(report)
    stats["bautypen_ohne_qid (Top 25)"] = ", ".join(f"{k} {v}" for k, v in no_qid.most_common(25))
    return {"stats": dict(stats), "files": [str(f) for f in files], "bericht": str(p)}
