"""Geometrie ohne Zusatzpakete: UTM 32N (EPSG:25832) → WGS84, Punkt in Fläche, Abstand in Metern.

ETRS89 und WGS84 unterscheiden sich in Deutschland um weniger als einen Meter – für Wikidata-Koordinaten
(5 Nachkommastellen ≈ 1 m) unerheblich.
"""

from __future__ import annotations

import math

_A = 6378137.0  # GRS80
_F = 1 / 298.257222101
_E2 = _F * (2 - _F)
_EP2 = _E2 / (1 - _E2)
_K0 = 0.9996


def utm_to_wgs84(easting: float, northing: float, zone: int = 32) -> tuple[float, float]:
    """UTM (Nordhalbkugel) → (lat, lon) in Grad; Reihenentwicklung nach Snyder (USGS PP 1395), Fehler < 1 m."""
    x = easting - 500000.0
    m = northing / _K0
    mu = m / (_A * (1 - _E2 / 4 - 3 * _E2**2 / 64 - 5 * _E2**3 / 256))
    e1 = (1 - math.sqrt(1 - _E2)) / (1 + math.sqrt(1 - _E2))
    phi1 = (mu + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu)
            + (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
            + (151 * e1**3 / 96) * math.sin(6 * mu) + (1097 * e1**4 / 512) * math.sin(8 * mu))
    s, c, t = math.sin(phi1), math.cos(phi1), math.tan(phi1)
    n1 = _A / math.sqrt(1 - _E2 * s * s)
    t1 = t * t
    c1 = _EP2 * c * c
    r1 = _A * (1 - _E2) / (1 - _E2 * s * s) ** 1.5
    d = x / (n1 * _K0)
    lat = phi1 - (n1 * t / r1) * (d**2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * _EP2) * d**4 / 24
                                  + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * _EP2 - 3 * c1**2) * d**6 / 720)
    lon = (d - (1 + 2 * t1 + c1) * d**3 / 6
           + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * _EP2 + 24 * t1**2) * d**5 / 120) / c
    return math.degrees(lat), (zone * 6 - 183) + math.degrees(lon)


def utm32_to_wgs84(easting: float, northing: float) -> tuple[float, float]:
    return utm_to_wgs84(easting, northing, 32)


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Großkreisabstand zweier (lat, lon) in Metern."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000.0 * math.asin(min(1.0, math.sqrt(h)))


def in_ring(p: tuple[float, float], ring: list[tuple[float, float]]) -> bool:
    """Strahlverfahren; p und ring in (lat, lon)."""
    y, x = p
    inside = False
    n = len(ring)
    for i in range(n):
        y1, x1 = ring[i]
        y2, x2 = ring[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def in_surface(p: tuple[float, float], rings: list[list[tuple[float, float]]]) -> bool:
    return any(len(r) >= 3 and in_ring(p, r) for r in rings)


def centroid(ring: list[tuple[float, float]]) -> tuple[float, float]:
    pts = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def parse_wkt_point(s: str) -> tuple[float, float] | None:
    """'Point(10.53 52.16)' (SPARQL) → (lat, lon)."""
    s = s.strip()
    if not s.lower().startswith("point("):
        return None
    try:
        lon, lat = s[6:-1].split()
        return float(lat), float(lon)
    except ValueError:
        return None
