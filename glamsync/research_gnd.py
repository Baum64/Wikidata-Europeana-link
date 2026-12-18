"""GND-Vorschläge (P227) für Universitäten und Forschungsinstitute ohne GND. Nur auskommentierte Prüfdateien.

Gesucht wird in allen Körperschaften des GND-Dumps (nicht nur den typisierten Forschungssätzen):
  Name        Label/Alias des Items = GND-Name oder -Variante; auch bei anderer Wortfolge („Institut für X der
              Universität Y“ ↔ „Universität Y. Institut für X“) und mit vorangestelltem Namen des Trägers
  Kennung     VIAF/ISNI am Item = VIAF/ISNI im GND-Satz
  Website     P856 = Homepage im GND-Satz (ganze Adresse, nicht nur die Domain)
Widerspricht der Ort (Item und GND-Satz nennen verschiedene), entfällt der Kandidat. Bleiben mehrere, gibt es
nur einen Berichtseintrag. `stark` = VIAF/ISNI, oder Vorzugsname (auch andere Wortfolge) gleich und Ort
bestätigt – jeweils nur ohne Widerspruch bei Ort, Träger, Gründung oder Auflösung; sonst `pruefen`. Eine gleiche
Website allein reicht nicht (Untereinheiten teilen sich Adressen). Eine GND, die schon an einem Item steht, wird nicht vorgeschlagen (mögliche Dublette).
"""

from __future__ import annotations

import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .orgs import norm_name
from .registry import norm_url

log = logging.getLogger(__name__)

STARK, PRUEFEN, MEHRDEUTIG, VERGEBEN, ORT = "stark", "pruefen", "mehrdeutig", "gnd_vergeben", "ort_widerspricht"
STOP = {"der", "die", "das", "des", "dem", "den", "fur", "an", "am", "in", "im", "zu", "zur", "zum", "und", "and",
        "of", "the", "for", "de", "von", "bei", "e", "v", "ev", "gmbh", "la", "et"}
NAME_LANGS = ("de", "mul", "en", "fr", "it")
MIN_KEY = 10


def bag(name: str) -> frozenset[str]:
    return frozenset(t for t in norm_name(name).split() if t not in STOP)


def name_keys(name: str) -> tuple[str, frozenset[str]]:
    """(Vergleichsform, Wortmenge); zu kurze oder einwortige Namen zählen nicht (Kürzel sind mehrdeutig)."""
    exact = norm_name(name)
    words = bag(name)
    if len(exact) < MIN_KEY or len(words) < 2:
        return "", frozenset()
    return exact, words


@dataclass
class Item:
    qid: str
    label: str
    names: list[str]
    places: set[str] = field(default_factory=set)  # Vergleichsform der Ortsnamen
    viaf: set[str] = field(default_factory=set)
    isni: set[str] = field(default_factory=set)
    urls: set[str] = field(default_factory=set)
    inception: int | None = None
    dissolved: bool = False
    parents: list[str] = field(default_factory=list)  # Namen der Träger (P749/P361)


def isni_key(v: str) -> str:
    return re.sub(r"[^0-9X]", "", v.upper())


@dataclass
class Candidate:
    item: Item
    body: object  # GndBody
    how: list[str]
    preferred: bool = False
    place: str = ""  # "gleich" | "verschieden" | "" (nicht vergleichbar)


class Index:
    """Nachschlagewerk über die Namen/Kennungen der Items; `match` prüft einen GND-Satz dagegen."""

    def __init__(self, items: list[Item]):
        self.exact: dict[str, set[str]] = defaultdict(set)
        self.bags: dict[frozenset, set[str]] = defaultdict(set)
        self.viaf: dict[str, set[str]] = defaultdict(set)
        self.isni: dict[str, set[str]] = defaultdict(set)
        self.urls: dict[str, set[str]] = defaultdict(set)
        for it in items:
            for n in it.names:
                exact, words = name_keys(n)
                if exact:
                    self.exact[exact].add(it.qid)
                    self.bags[words].add(it.qid)
            for v in it.viaf:
                self.viaf[v].add(it.qid)
            for v in it.isni:
                self.isni[isni_key(v)].add(it.qid)
            for u in it.urls:
                self.urls[u].add(it.qid)

    def match(self, names: list[str], viaf: list[str], isni: list[str], homepages: list[str]) -> dict[str, list[str]]:
        """QID → Gründe. names[0] ist der Vorzugsname."""
        out: dict[str, list[str]] = defaultdict(list)

        def add(qids, why):
            for q in qids:
                if why not in out[q]:
                    out[q].append(why)

        for i, n in enumerate(names):
            kind = "Vorzugsname" if i == 0 else "Namensvariante"
            for form in dict.fromkeys((n, re.sub(r"\s*\([^()]*\)\s*$", "", n))):
                exact, words = name_keys(form)
                if exact:
                    add(self.exact.get(exact, ()), kind)
                    add(self.bags.get(words, set()) - self.exact.get(exact, set()), f"{kind} (andere Wortfolge)")
        for v in viaf:
            add(self.viaf.get(v, ()), "VIAF")
        for v in isni:
            add(self.isni.get(isni_key(v), ()), "ISNI")
        for u in homepages:
            add(self.urls.get(norm_url(u), ()), "Website")
        return out


def place_check(item: Item, body) -> str:
    theirs = {norm_name(n) for n in body.place_names} - {""}
    if not theirs:
        return ""
    words = " " + " ".join(norm_name(n) for n in item.names) + " "
    if theirs & item.places or any(f" {p} " in words for p in theirs):
        return "gleich"
    # Ortsteil/Stadtname: „Frankfurt am Main“ ↔ „Frankfurt“
    if any(a.startswith(b + " ") or b.startswith(a + " ") for a in theirs for b in item.places):
        return "gleich"
    return "verschieden" if item.places else ""


def strong(c: Candidate) -> tuple[bool, list[str]]:
    notes = []
    if c.item.inception and c.body.start_year and abs(c.item.inception - c.body.start_year) > 3 \
            and not c.body.predecessors:
        notes.append(f"Gründung {c.item.inception} ↔ GND {c.body.start_year}")
    if c.body.historical and not c.item.dissolved:
        notes.append("GND-Satz historisch, Item ohne P576")
    if c.place == "verschieden":
        notes.append("Ort verschieden")
    mine = [bag(n) for n in c.item.parents]
    theirs = [bag(s["name"]) for s in c.body.superior if s.get("name")]
    if mine and theirs and not any(a and b and (a <= b or b <= a) for a in mine for b in theirs):
        notes.append(f"Träger am Item: {', '.join(c.item.parents)}")
    ids = {"VIAF", "ISNI"} & set(c.how)
    named = {"Vorzugsname", "Vorzugsname (andere Wortfolge)"} & set(c.how) and c.place == "gleich"
    return bool(ids or named) and not notes, notes


def classify(candidates: list[Candidate], holders: dict[str, list[str]]) -> list[tuple[str, Candidate, str]]:
    """[(Status, Kandidat, Hinweis)] – höchstens ein Vorschlag je Item und je GND."""
    by_item: dict[str, list[Candidate]] = defaultdict(list)
    for c in candidates:
        by_item[c.item.qid].append(c)
    out, proposed = [], defaultdict(list)
    for qid, cs in by_item.items():
        fitting = [c for c in cs if c.place != "verschieden" or {"VIAF", "ISNI"} & set(c.how)]
        if not fitting:
            out += [(ORT, c, "") for c in cs[:3]]
            continue
        # beste Belege zuerst: Kennung/Website, Vorzugsname, bestätigter Ort
        def rank(c):
            return (bool({"VIAF", "ISNI"} & set(c.how)), "Website" in c.how, c.place == "gleich",
                    "Vorzugsname" in c.how, not c.body.historical)

        top = max(rank(c) for c in fitting)
        best = [c for c in fitting if rank(c) == top]
        if len(best) > 1:
            out.append((MEHRDEUTIG, best[0], "GND " + ", ".join(c.body.gnd for c in best[:8])))
            continue
        proposed[best[0].body.gnd].append(best[0])
    for gnd, cs in proposed.items():
        for c in cs:
            taken = [q for q in holders.get(gnd, []) if q != c.item.qid]
            if taken:
                out.append((VERGEBEN, c, f"GND steht schon an {', '.join(taken)} – Dublette oder falscher Treffer"))
            elif len(cs) > 1:
                out.append((MEHRDEUTIG, c, "gleiche GND auch für " + ", ".join(x.item.qid for x in cs if x is not c)))
            else:
                ok, notes = strong(c)
                out.append((STARK if ok else PRUEFEN, c, "; ".join(notes)))
    return out


def commands(rows: list[tuple[str, Candidate, str]], status: str, date: str) -> list[list[str]]:
    groups = []
    for st, c, note in sorted(rows, key=lambda r: int(r[1].item.qid[1:])):
        if st != status:
            continue
        b = c.body
        sup = ", ".join(s["name"] for s in b.superior if s.get("name"))
        info = " · ".join(x for x in (", ".join(b.place_names), sup, b.period_raw) if x)
        hint = (f"## {c.item.qid} „{c.item.label}“ ↔ „{b.name}“ ({info or '–'}) https://d-nb.info/gnd/{b.gnd} – "
                f"{', '.join(c.how)}" + (f", Ort {c.place}" if c.place else "") + (f" – {note}" if note else ""))
        groups.append([hint.replace("\n", " "),
                       f'#{c.item.qid}\tP227\t"{b.gnd}"\tS248\tQ36578\tS813\t+{date}T00:00:00Z/11'])
    return groups


def scan(dump, index: Index) -> tuple[dict[str, tuple], dict[str, str]]:
    """Alle Körperschaften des Dumps gegen den Index. → (GND → (GndBody, {QID: Gründe}), GND → Name)."""
    from .sources import gnd as G

    stats: Counter = Counter()
    places = G.load_places(G.sibling_dump(dump, "geografikum"), stats)
    names: dict[str, str] = {}
    found: dict[str, tuple] = {}
    successors: dict[str, set[str]] = defaultdict(set)
    predecessors: dict[str, set[str]] = defaultdict(set)
    n = 0
    for node in G.iter_nodes(dump, stats):
        if not G.is_record(node):
            continue
        n += 1
        if n % 250_000 == 0:
            log.info("GND-Dump: %d Sätze, %d Treffer", n, len(found))
        try:
            gid = G._gnd(node["@id"])
            preferred = (G._vals(node, G.GNDO + "preferredNameForTheCorporateBody") or [""])[0]
            names[gid] = G._nfc(preferred)
            for u in G._ids(node, G.GNDO + "precedingCorporateBody"):
                successors[G._gnd(u)].add(gid)
                predecessors[gid].add(G._gnd(u))
            for u in G._ids(node, G.GNDO + "succeedingCorporateBody"):
                predecessors[G._gnd(u)].add(gid)
                successors[gid].add(G._gnd(u))
            same = G._ids(node, G.SAMEAS)
            hits = index.match([preferred, *G._vals(node, G.GNDO + "variantNameForTheCorporateBody")],
                               [G._short(u) for u in same if "viaf.org/viaf/" in u],
                               [G._short(u) for u in same if "isni.org/isni/" in u],
                               G._ids(node, G.GNDO + "homepage"))
            if hits and (body := G.parse_body(node, {}, {}, places, require_type=False)):
                found[body.gnd] = (body, hits)
        except Exception as exc:  # defekter Satz: zählen, weiter
            stats["defekt_datensatz"] += 1
            log.warning("GND-Satz %s nicht auswertbar: %s", node.get("@id"), exc)
    for gnd, (body, _) in found.items():
        for s in body.superior:
            s["name"] = names.get(s["gnd"], "")
        body.predecessors = sorted(predecessors.get(gnd, set()) | set(body.predecessors))
        body.successors = sorted(successors.get(gnd, set()) | set(body.successors))
        body.historical = body.closed and not body.successors
    return found, names


def items_of(client, ents: dict[str, dict]) -> list[Item]:
    """Items ohne P227 mit Namen (auch mit Träger davor), Orten (P159/P131/P276 und eine Ebene darüber)."""
    from .scientists import dates
    from .scientists import entities as E

    todo = {q: e for q, e in ents.items() if not E.values(e, "P227")}
    refs = {v for e in todo.values() for p in ("P159", "P131", "P276", "P749", "P361")
            for v in E.values(e, p) if isinstance(v, str) and v.startswith("Q")}
    refd = E.fetch(client, refs)
    up = E.fetch(client, {v for e in refd.values() for v in E.values(e, "P131")
                          if isinstance(v, str) and v.startswith("Q")})

    def labels(e: dict) -> list[str]:
        return [v for k, v in (e.get("labels") or {}).items() if k in NAME_LANGS]

    out = []
    for q, e in todo.items():
        lab = e.get("labels") or {}
        names = labels(e) + [a for k in ("de", "mul", "en") for a in (e.get("aliases") or {}).get(k, [])]
        parents = [refd[v] for p in ("P749", "P361") for v in E.values(e, p) if v in refd]
        for parent in parents:
            head = (parent.get("labels") or {}).get("de", "")
            if head and lab.get("de") and head.casefold() not in lab["de"].casefold():
                names.append(f"{head} {lab['de']}")
        places = set()
        for p in ("P159", "P131", "P276"):
            for v in E.values(e, p):
                if v not in refd:
                    continue
                chain = [refd[v]] + [up[x] for x in E.values(refd[v], "P131") if x in up]
                places |= {norm_name(x) for c in chain for k, x in (c.get("labels") or {}).items() if k in NAME_LANGS}
        years = [p[0] for p in (dates.wd_parts(v) for v in E.values(e, "P571")) if p]
        owners = [x for p in parents if (x := (p.get("labels") or {}).get("de", ""))]
        out.append(Item(q, lab.get("de") or lab.get("mul") or lab.get("en") or next(iter(lab.values()), ""),
                        list(dict.fromkeys(names)), places - {""},
                        set(E.values(e, "P214")), set(E.values(e, "P213")),
                        {norm_url(u) for u in E.values(e, "P856") if isinstance(u, str)},
                        min(years) if years else None, bool(E.values(e, "P576")), owners))
    return out
