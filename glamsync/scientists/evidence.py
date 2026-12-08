"""Belegstärke und Sichtbarkeitslücke einer Person (ohne Netz, getestet).

Belegstärke: Punkte je unabhängiger Quellenklasse (Profil `belegstaerke`), je Klasse höchstens `deckel`
verschiedene Quellen. Gezählt wird nur, was auf einen eigenen Eintrag der Quelle zeigt (Kennung, P1343) oder
eine Aussage mit echter Referenz (nicht nur P143-Import). Alles andere wird als Hinweis geführt (Lehre 1).

Sichtbarkeitslücke: Grundgewicht je fehlender Angabe × Anteil der Kohorte, der die Angabe hat; dazu der
Anteil der Aussagen ohne Referenz × `unbelegt_anteil`. Normiert auf 0–100. `luecke_belegbar` zählt nur
Lücken, für die eine vorliegende Quelle (GND-Datensatz, CC0) einen Wert liefert.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import entities as E

COUNTED_CLASSES = ("fachlexikon", "akademie", "benennung", "preis", "professorenkatalog", "nachlass",
                   "gnd_inhalt", "scholarly_autor")
GAP_PROPS = ("P106", "P101", "P108", "P69", "P569", "P570", "P27", "P19", "P20")
ID_PROPS = ("P227", "P214", "P7902", "P7704")
WORK_PROPS = ("P800", "P184", "P185", "P1066", "P802")    # notable work, doctoral advisor/student, student of/student
TERM_KEYS = ("label_de", "label_en", "label_land", "desc_de", "desc_en", "desc_land")


@dataclass(frozen=True)
class Evidence:
    cls: str            # Belegklasse oder "hinweis"
    source: str         # Property oder Item der Quelle (z. B. P6194, Q222784)
    key: str            # Schlüssel gegen Doppelzählung (Werk/Akademie)
    value: str          # Kennung, Item oder Text
    counted: bool
    note: str = ""


def collect(entity: dict, sources: dict, named: list[dict] | None = None, scholarly: bool = False,
            gnd: dict | None = None, subject_of: dict[str, str] | None = None) -> list[Evidence]:
    """Alle Belege und Hinweise einer Person.

    `named`: Items mit P138 = Person, je {"item", "types", "real_ref"}; `subject_of`: Kennungs-Property → Werk
    oder Einrichtung (P1629), damit Kennung und P463/P1343 derselben Quelle nur einmal zählen."""
    subject_of = subject_of or {}
    out: list[Evidence] = []
    for cls in ("fachlexikon", "akademie", "professorenkatalog", "nachlass"):
        src = sources[cls]
        for p in sorted(src["kennungen"]):
            for v in E.values(entity, p):
                out.append(Evidence(cls, p, subject_of.get(p, p), str(v), True))
        for st in E.statements(entity, "P1343"):
            if st["v"] in src["beschrieben_in"]:
                out.append(Evidence(cls, "P1343", st["v"], st["v"], True))
        for p in sorted(src["aussagen"]):
            for st in E.statements(entity, p):
                if isinstance(st["v"], str) and st["v"].startswith("Q"):
                    out.append(Evidence(cls, p, st["v"], st["v"], True))
        for st in E.statements(entity, "P463"):
            if st["v"] in src["mitglied_in"]:
                ok = E.has_real_reference(st)
                out.append(Evidence(cls if ok else "hinweis", "P463", st["v"], st["v"], ok,
                                    "" if ok else f"{cls}: P463 ohne Referenz"))
    for st in E.statements(entity, "P166"):
        if not (isinstance(st["v"], str) and st["v"].startswith("Q")):
            continue
        ok = E.has_real_reference(st)
        out.append(Evidence("preis" if ok else "hinweis", "P166", st["v"], st["v"], ok,
                            "" if ok else "preis: P166 ohne Referenz"))
    for n in named or ():
        if not n["types"] & sources["benennung_klassen"]:
            continue
        ok = bool(n.get("real_ref"))
        out.append(Evidence("benennung" if ok else "hinweis", "P138", n["item"], n["item"], ok,
                            "" if ok else "benennung: P138 ohne Referenz"))
    for p in sorted(sources["nur_hinweis"]):
        for v in E.values(entity, p):
            out.append(Evidence("hinweis", p, p, str(v), False, "Normdaten-/Registerverknüpfung"))
    if gnd and "DifferentiatedPerson" in gnd.get("types", []) and (
            gnd.get("professions") or gnd.get("biographicalOrHistoricalInformation")):
        out.append(Evidence("gnd_inhalt", "P227", "gnd", gnd["gnd"], True))
    if scholarly:
        out.append(Evidence("scholarly_autor", "P50", "scholarly", "", True))
    return out


def strength(evidence: list[Evidence], weights: dict) -> tuple[int, dict[str, int]]:
    """(Belegstärke, gezählte Quellen je Klasse nach Deckel)."""
    keys: dict[str, set[str]] = {}
    for ev in evidence:
        if ev.counted:
            keys.setdefault(ev.cls, set()).add(ev.key)
    per = {c: min(len(k), int(weights[c]["deckel"])) for c, k in keys.items() if c in weights}
    return sum(int(weights[c]["punkte"]) * n for c, n in per.items()), per


# --- Lücke ---------------------------------------------------------------------------------------
def features(entity: dict, langs: set[str], has_work_link: bool) -> dict[str, bool]:
    """Vorhandene Angaben (True) je Lückenschlüssel. `langs`: Landessprachen ohne de/en (leer = entfällt)."""
    f = {p: bool(E.statements(entity, p)) for p in GAP_PROPS}
    f.update({f"id:{p}": bool(E.statements(entity, p)) for p in ID_PROPS})
    f["wirken"] = has_work_link or any(E.statements(entity, p) for p in WORK_PROPS)
    labels, descs = entity.get("labels") or {}, entity.get("descriptions") or {}
    mul = "mul" in labels
    f["label_de"] = mul or "de" in labels
    f["label_en"] = mul or "en" in labels
    f["label_land"] = (not langs) or mul or any(x in labels for x in langs)
    f["desc_de"] = "de" in descs
    f["desc_en"] = "en" in descs
    f["desc_land"] = (not langs) or any(x in descs for x in langs)
    f["sitelinks"] = bool(entity.get("sitelinks"))
    return f


def weight_key(k: str) -> str:
    if k.startswith("id:"):
        return "kennung"
    if k in TERM_KEYS:
        return "label_beschreibung"
    if k == "sitelinks":
        return "keine_sitelinks"
    return k


def shares(all_features: list[dict[str, bool]]) -> dict[str, float]:
    n = len(all_features) or 1
    keys = all_features[0].keys() if all_features else ()
    return {k: sum(1 for f in all_features if f[k]) / n for k in keys}


def gap(feat: dict[str, bool], share: dict[str, float], weights: dict, unref: float,
        fillable: set[str] = frozenset(), unref_fillable: float = 0.0) -> tuple[float, float, list[str]]:
    """(luecke, luecke_belegbar, fehlende Schlüssel). `unref` = Anteil Aussagen ohne Referenz (0–1),
    `unref_fillable` = Anteil, den eine vorliegende Quelle belegen kann."""
    w = {k: float(weights[weight_key(k)]) * share.get(k, 1.0) for k in feat}
    w_unref = float(weights["unbelegt_anteil"])
    total = sum(w.values()) + w_unref
    missing = [k for k, ok in feat.items() if not ok]
    lu = sum(w[k] for k in missing) + w_unref * unref
    lb = sum(w[k] for k in missing if k in fillable) + w_unref * min(unref_fillable, unref)
    return round(100 * lu / total, 1), round(100 * lb / total, 1), missing


def unreferenced(entity: dict, external_ids: set[str]) -> tuple[int, int]:
    """(Aussagen ohne echte Referenz, Aussagen gesamt), Kennungen ausgenommen."""
    good, total = E.reference_share(entity, external_ids)
    return total - good, total
