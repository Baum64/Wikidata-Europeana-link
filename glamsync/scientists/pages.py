"""Einzelne Fachquellen-Seiten lesen (HTML → Text), gecacht unter cache/<host>/.

Nur für einzeln freigegebene Seiten (Trockenlauf, Dossier-Belege). Kein Massenabruf: neue Quellen vor
größeren Abrufen mit Lizenz und Nutzungsbedingungen vorlegen. Die Texte bleiben im Cache (nicht versioniert);
übernommen werden nur Fakten mit Fundstelle.
"""

from __future__ import annotations

import hashlib
import json
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from .. import config
from ..http import CachedClient

SKIP_TAGS = {"script", "style", "noscript", "svg", "head"}
BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "dd", "dt",
              "table", "ul", "ol"}


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self.skip:
            self.skip -= 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_text(html: str) -> str:
    p = _Text()
    p.feed(html)
    text = "".join(p.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


_ROBOTS: dict[str, RobotFileParser] = {}


def robots(client: CachedClient, url: str) -> RobotFileParser:
    """robots.txt des Hosts (einmal je Lauf geladen, Umleitungen folgen)."""
    parts = urlsplit(url)
    host = parts.netloc
    if host not in _ROBOTS:
        rp = RobotFileParser()
        client._throttle(host)
        resp = client.session.get(f"{parts.scheme}://{host}/robots.txt", timeout=60)
        rp.parse(resp.text.splitlines() if resp.status_code == 200 else [])
        _ROBOTS[host] = rp
    return _ROBOTS[host]


def allowed(client: CachedClient, url: str) -> tuple[bool, float]:
    """(Abruf erlaubt?, verlangter Mindestabstand in s) laut robots.txt für unseren User-Agent."""
    rp = robots(client, url)
    ua = client.session.headers.get("User-Agent", "*")
    return rp.can_fetch(ua, url), float(rp.crawl_delay(ua) or 0)


def fetch(client: CachedClient, url: str, timeout: float = 60) -> dict:
    """{"url", "final_url", "status", "html"} – aus dem Cache, sonst einmal abrufen."""
    host = urlsplit(url).netloc
    digest = hashlib.sha256(url.encode()).hexdigest()
    path = config.CACHE_DIR / host / "pages" / f"{digest}.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    client._throttle(host)
    resp = client.session.get(url, timeout=timeout, headers={"Accept": "text/html,application/xhtml+xml,*/*"})
    if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
        resp.encoding = resp.apparent_encoding
    out = {"url": url, "final_url": resp.url, "status": resp.status_code, "html": resp.text}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out
