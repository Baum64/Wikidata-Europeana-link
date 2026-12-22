"""Nach dem Einspielen: Was aus den QuickStatements-Dateien ist in Wikidata angekommen? (`eingespielt`)

Liest die Dateien eines oder mehrerer Ordner out/<datum>/ (Standard: alle nicht auskommentierten Befehle, also
`_neu_`, `_sicher_`, `_frei_`, Nachträge; wahlweise auch die auskommentierten Befehle der Prüfdateien) und vergleicht jede Befehlszeile live mit Wikidata (Cache für
Wikidata wird für diesen Lauf abgeschaltet). Schreibt nur einen Bericht, nie in Wikidata.

Befehle: Aussage `Q…<Tab>P…<Tab>Wert [Qualifikatoren] [S…-Fundstelle]`, Label/Beschreibung/Alias
(`Lde`, `Dde`, `Ade`, `Lmul` …), Entfernen (`-Q…`), `CREATE` + `LAST`-Zeilen, `MERGE`. Trenner Tab oder `|`
(ältere Dateien). Sitelinks werden nicht geprüft.

Status je Zeile:
  angekommen    Wert da (Aussage: mit allen Qualifikatoren und einer Fundstelle mit denselben Angaben, S813
                ausgenommen); Entfernen: Wert weg; CREATE: ein Item trägt die Kennung des Blocks; MERGE: ein Item
                leitet auf das andere weiter
  teilweise     Aussage da, aber Qualifikator oder Fundstelle fehlt
  fehlt         nichts davon
  weiterleitung das Item ist eine Weiterleitung – QuickStatements verwirft solche Zeilen; Hinweis nennt das Ziel
                und ob der Wert dort steht
  geloescht     Item gibt es nicht mehr
  ungeprueft    Sitelink oder Befehl ohne prüfbare Form
Eine Datei, in der keine Zeile angekommen ist, gilt als „vermutlich nicht eingespielt“.
"""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import config, export
from . import http as H

log = logging.getLogger(__name__)

ANGEKOMMEN, TEILWEISE, FEHLT = "angekommen", "teilweise", "fehlt"
WEITERLEITUNG, GELOESCHT, UNGEPRUEFT = "weiterleitung", "geloescht", "ungeprueft"
STATUS = (ANGEKOMMEN, TEILWEISE, FEHLT, WEITERLEITUNG, GELOESCHT, UNGEPRUEFT)
NAME = re.compile(r"^\d{4}-\d{2}-\d{2}_.+_part\d+\.txt$")
TERM = re.compile(r"^([LDA])([a-z][a-z-]*)$")
SITELINK = re.compile(r"^S[a-z_]+wiki\w*$")
# Kennungen, über die ein CREATE-Block wiedergefunden wird: erste LAST-Zeile mit Zeichenkette, ohne diese
NOT_KEYS = {"P281", "P856", "P6375", "P1448", "P1705", "P2561", "P1329", "P968", "P973", "P953", "P2699"}


@dataclass
class Command:
    datei: str
    zeile: int
    qid: str
    prop: str
    value: str
    qualifiers: list[tuple[str, str]] = field(default_factory=list)
    refs: list[tuple[str, str]] = field(default_factory=list)
    commented: bool = False
    remove: bool = False
    create_key: tuple[str, str] | None = None  # CREATE: (Property, Wert) der ersten Kennung
    other: str = ""  # MERGE: zweites Item


def _split(line: str) -> list[str]:
    return line.split("\t") if "\t" in line else line.split("|")


def parse_file(path: Path, with_commented: bool = False) -> list[Command]:
    """Befehle einer Datei; `## `-Zeilen sind Beschreibungen, `#` davor = auskommentierter Befehl."""
    out: list[Command] = []
    create: Command | None = None
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.startswith("## "):
            continue
        commented = raw.startswith("#")
        if commented and not with_commented:
            continue
        line = raw[1:] if commented else raw
        if line.strip() == "CREATE":
            create = Command(path.name, n, "", "CREATE", "", commented=commented)
            out.append(create)
            continue
        f = _split(line)
        if len(f) < 2:
            continue
        if f[0] == "LAST":
            if create and create.create_key is None and len(f) >= 3 and f[1].startswith("P") \
                    and f[1] not in NOT_KEYS and f[2].startswith('"'):
                create.create_key = (f[1], f[2].strip('"'))
            continue
        create = None
        if f[0] == "MERGE" and len(f) >= 3:
            out.append(Command(path.name, n, f[1], "MERGE", "", commented=commented, other=f[2]))
            continue
        remove = f[0].startswith("-")
        qid = f[0].lstrip("-")
        if not re.fullmatch(r"Q\d+", qid) or len(f) < 3:
            continue
        c = Command(path.name, n, qid, f[1], f[2], commented=commented, remove=remove)
        rest = f[3:]
        for k, v in zip(rest[0::2], rest[1::2]):
            if re.fullmatch(r"S\d+", k):
                c.refs.append(("P" + k[1:], v))
            elif re.fullmatch(r"P\d+", k):
                c.qualifiers.append((k, v))
        out.append(c)
    return out


# --- Werte vergleichen ------------------------------------------------------------------------------
_QUANTITY = re.compile(r"^([+-]?\d+(?:\.\d+)?)(?:~)?(?:U\d+)?$")


def match(wd_value, v: str) -> bool:
    """Wert aus Wikidata (kompakte Form von scientists.entities) ↔ QuickStatements-Wert."""
    from .scientists import statements

    v = v.strip()
    if v.startswith("@"):
        try:
            a, b = map(float, v[1:].split("/"))
            x, y = map(float, str(wd_value).split(","))
        except (ValueError, TypeError):
            return False
        return abs(a - x) < 1e-4 and abs(b - y) < 1e-4
    m = re.fullmatch(r'([a-z][a-z-]*):"(.*)"', v, re.S)
    if m:
        return wd_value == f"{m.group(1)}:{m.group(2)}"
    if v.startswith('"'):
        return wd_value == v[1:-1] if v.endswith('"') else wd_value == v[1:]
    q = _QUANTITY.match(v)
    if q and isinstance(wd_value, str) and _QUANTITY.match(wd_value):
        return float(q.group(1)) == float(_QUANTITY.match(wd_value).group(1))
    return statements.equal(wd_value, v)


def check(c: Command, e: dict) -> tuple[str, str]:
    """(Status, Hinweis) für einen Befehl an einem vorhandenen Item."""
    from .scientists import entities

    t = TERM.match(c.prop)
    if t:
        kind, lang = t.groups()
        want = c.value.strip()
        want = want[1:-1] if want.startswith('"') and want.endswith('"') else want
        if kind == "A":
            have = (e.get("aliases") or {}).get(lang, [])
            there = want in have
        else:
            have = (e.get("labels" if kind == "L" else "descriptions") or {}).get(lang)
            there = have == want
        if c.remove:
            return (FEHLT, "noch vorhanden") if there else (ANGEKOMMEN, "")
        if there:
            return ANGEKOMMEN, ""
        if kind == "A":
            return FEHLT, ""
        return FEHLT, (f"anderer Text: {have}" if have else "leer")
    if SITELINK.match(c.prop) or not re.fullmatch(r"P\d+", c.prop):
        return UNGEPRUEFT, ""
    sts = [s for s in entities.statements(e, c.prop, deprecated=True) if match(s["v"], c.value)]
    if c.remove:
        return (FEHLT, "Aussage noch vorhanden") if sts else (ANGEKOMMEN, "")
    if not sts:
        have = [s["v"] for s in entities.statements(e, c.prop)]
        return FEHLT, (f"anderer Wert: {', '.join(map(str, have[:3]))}" if have else "")
    missing: list[str] = []
    for s in sts:
        miss = [f"{p}={v}" for p, v in c.qualifiers if not any(match(x, v) for x in (s.get("q") or {}).get(p, []))]
        ref_ok = not c.refs or any(all(any(match(x, v) for x in r.get(p, [])) for p, v in c.refs if p != "P813")
                                   for r in s.get("refs") or [])
        if not miss and ref_ok:
            return ANGEKOMMEN, "Rang veraltet" if s.get("rank") == "deprecated" else ""
        missing = miss + ([] if ref_ok else ["Fundstelle"])
    return TEILWEISE, "fehlt: " + ", ".join(missing)


# --- Lauf ---------------------------------------------------------------------------------------------
def select_files(days: list[str], patterns: list[str]) -> list[Path]:
    """QS-Dateien der Ordner samt Unterordnern (ohne ersetzt*/), deren Name alle Namensteile enthält.

    Welche Zeilen zählen, entscheidet parse_file."""
    out = []
    for d in days:
        base = config.PROJECT_ROOT / "out" / d
        out += [p for p in sorted(base.rglob("*_part*.txt"))
                if NAME.match(p.name) and all(x in p.name for x in patterns)
                and not any(x.startswith("ersetzt") for x in p.relative_to(base).parts[:-1])]
    return out


def label(path: Path) -> str:
    """Dateiname, in Unterordnern mit Ordner davor (gleiche Namen kommen oben und in Unterordnern vor)."""
    parts = path.parts
    i = max(i for i, x in enumerate(parts) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x))
    return "/".join(parts[i + 1:])


def _create_status(c: Command, found: dict) -> tuple[str, str]:
    qs = found.get(c.create_key[0], {}).get(c.create_key[1], [])
    return (ANGEKOMMEN, f"Item {', '.join(qs)}") if qs else (FEHLT, f"kein Item mit {c.create_key[0]} {c.create_key[1]}")


def _status(c: Command, ents: dict, targets: dict, tents: dict) -> tuple[str, str]:
    if c.prop == "MERGE":
        a, b = targets.get(c.qid, c.qid), targets.get(c.other, c.other)
        return (ANGEKOMMEN, f"→ {a}") if a == b else (FEHLT, "beide Items bestehen")
    e = ents.get(c.qid)
    if not e or e.get("missing"):
        return GELOESCHT, ""
    if c.qid in targets:
        t = targets[c.qid]
        there = check(c, tents[t])[0] == ANGEKOMMEN if tents.get(t) else False
        return WEITERLEITUNG, f"→ {t}" + (" (Wert dort vorhanden)" if there else " (Wert dort nicht vorhanden)")
    return check(c, e)


def run(client, days: list[str], patterns: list[str], with_review: bool = False, max_age: int = 0,
        block: int = 2000) -> dict:
    from .scientists import entities
    from .sources.wikidata import Wikidata

    # live prüfen: Wikidata-Antworten aus dem Cache wären womöglich älter als das Einspielen
    for host in ("www.wikidata.org", "query.wikidata.org"):
        H.MAX_AGE[host] = max_age
    parsed = {p: parse_file(p, with_commented=with_review) for p in select_files(days, patterns)}
    files = [p for p, cs in parsed.items() if cs]
    if not files:
        raise SystemExit(f"eingespielt: keine Befehle in out/{','.join(days)} mit {patterns or 'beliebigem Namen'}"
                         + ("" if with_review else " (Prüfdateien nur mit --mit-pruefen)"))
    for p in files:
        for c in parsed[p]:
            c.datei = label(p)
    cmds = [c for p in files for c in parsed[p]]
    log.info("%d Dateien, %d Befehle", len(files), len(cmds))
    wd = Wikidata(client, patient=True)
    keys: dict[str, set[str]] = {}
    for c in cmds:
        if c.create_key:
            keys.setdefault(c.create_key[0], set()).add(c.create_key[1])
    found = {p: wd.lookup(p, vs) for p, vs in keys.items()}

    # Items blockweise holen und gleich prüfen: bei 100 000+ Items passt nicht alles auf einmal in den Speicher
    results: dict[int, tuple[str, str]] = {}
    by_qid: dict[str, list[int]] = {}
    for i, c in enumerate(cmds):
        if c.prop == "CREATE":
            results[i] = (UNGEPRUEFT, "CREATE ohne Kennung") if not c.create_key else _create_status(c, found)
        elif c.qid:
            by_qid.setdefault(c.qid, []).append(i)
    order = sorted(by_qid, key=lambda q: int(q[1:]))
    for b in range(0, len(order), block):
        chunk = order[b:b + block]
        need = set(chunk) | {cmds[i].other for q in chunk for i in by_qid[q] if cmds[i].other}
        ents = entities.fetch(client, need)
        targets = {q: e["id"] for q, e in ents.items() if not e.get("missing") and e.get("id", q) != q}
        tents = entities.fetch(client, set(targets.values()) - set(ents)) if targets else {}
        tents.update({t: ents[t] for t in targets.values() if t in ents})
        for q in chunk:
            for i in by_qid[q]:
                results[i] = _status(cmds[i], ents, targets, tents)
        log.info("geprüft: %d/%d Items", min(b + block, len(order)), len(order))
        del ents, tents

    rows = []
    for i, c in enumerate(cmds):
        st, note = results[i]
        rows.append({"datei": c.datei, "zeile": c.zeile, "auskommentiert": "ja" if c.commented else "",
                     "qid": c.qid, "befehl": ("-" if c.remove else "") + c.prop, "wert": c.value,
                     "status": st, "hinweis": note})

    date = export.today()
    tag = "eingespielt" + ("_" + re.sub(r"[^\w-]+", "-", "_".join(patterns)).strip("-") if patterns else "")
    out = export.out_path(date, tag, ".csv")
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), delimiter=";")
        w.writeheader()
        w.writerows(rows)
    per_file = {label(f): Counter() for f in files if any(not c.commented for c in parsed[f])}
    for r in rows:
        if not r["auskommentiert"]:
            per_file[r["datei"]][r["status"]] += 1
    per_file_c = {label(f): Counter() for f in files}
    for r in rows:
        if r["auskommentiert"]:
            per_file_c[r["datei"]][r["status"]] += 1
    not_applied = [f for f, c in per_file.items() if sum(c.values()) and not c[ANGEKOMMEN] and not c[TEILWEISE]]
    s = {"date": date, "days": days, "patterns": patterns, "with_review": with_review, "files": per_file,
         "commented": per_file_c, "total": Counter(r["status"] for r in rows if not r["auskommentiert"]),
         "not_applied": not_applied, "csv": out.name, "rows": rows,
         "summary": export.out_path(date, tag, ".md").name}
    write_summary(s, export.out_path(date, tag, ".md"))
    return s


def write_summary(s: dict, path: Path) -> None:
    cols = [x for x in STATUS if s["total"][x] or x in (ANGEKOMMEN, FEHLT)]
    out = [f"# Kontrolle nach dem Einspielen ({s['date']})", "",
           f"Ordner: {', '.join(s['days'])}; Namensteile: {', '.join(s['patterns']) or '–'}; "
           f"{'mit' if s['with_review'] else 'ohne'} auskommentierte Befehle der Prüfdateien. Live gegen Wikidata.", "",
           "| Datei | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
    for f, c in s["files"].items():
        out.append(f"| `{f}` | " + " | ".join(str(c[x]) for x in cols) + " |")
    out += ["", "Direkte Zeilen gesamt: " + ", ".join(f"{k} {v}" for k, v in s["total"].most_common()), ""]
    if s["with_review"]:
        ck = Counter()
        for c in s["commented"].values():
            ck.update(c)
        out += ["Auskommentierte Zeilen (von Hand freigegeben?): " + (", ".join(f"{k} {v}" for k, v in ck.most_common()) or "keine"), ""]
    if s["not_applied"]:
        out += ["## Vermutlich nicht eingespielt", ""] + [f"- `{f}`" for f in s["not_applied"]] + [""]
    bad = [r for r in s["rows"] if not r["auskommentiert"] and r["status"] not in (ANGEKOMMEN,)
           and r["datei"] not in s["not_applied"]]
    out += ["## Übrige Abweichungen (direkte Zeilen)", ""]
    out += [f"- `{r['datei']}` Z. {r['zeile']}: {r['qid']} {r['befehl']} {r['wert']} – {r['status']}"
            + (f" ({r['hinweis']})" if r["hinweis"] else "") for r in bad[:500]] or ["- keine"]
    if len(bad) > 500:
        out.append(f"- … {len(bad) - 500} weitere, siehe `{s['csv']}`")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
