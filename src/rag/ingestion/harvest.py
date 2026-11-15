"""Fetch the normativa the CPE publishes, and notice when it changes.

The four documents of the base corpus answer what a licence is; they do
not say what amended it since 1973. The council's own index of Normativa
RRHH lists about a hundred more, and fetching them is what turns a
corpus frozen in 1995 into one that can state its own cutoff date.

Permitted: the site's `robots.txt` disallows only `/wp-admin/`. That is
what separates this from the CEDIE library, which forbids crawling with
a blanket `Disallow: /` and is therefore asked for an export instead.

Two things are deliberately not assumed. The topic pages live at
top-level URLs — `/maternidad/`, `/continuidad/` — and not under the
index's own path, so they are read off the index rather than guessed.
And the index is frozen: 98 of its 100 files were uploaded in one batch
in October 2022, so it says what the council has catalogued and not what
it has published. Watching for the rest is `changes_since`.
"""

from __future__ import annotations

import json
import re
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlparse

BASE = "https://www.neuquen.edu.ar"
INDEX = f"{BASE}/normativas-resoluciones-disposiciones/normativa-rrhh-personal-docente/"
SITEMAP = f"{BASE}/sitemap.xml"

# Identifies the crawler to whoever reads the logs, which is the least a
# crawl of someone else's site should do.
USER_AGENT = "asistente-normativo-nqn/0.1 (trabajo final FIUBA; uso academico)"

# A courtesy pause between requests. The whole harvest is a hundred
# files, so there is no reason to be in a hurry about it.
PAUSE = 0.3

LINK_RE = re.compile(r'<a href="(https://www\.neuquen\.edu\.ar/[^"]+/)"[^>]*>([^<]+)</a>')
PDF_RE = re.compile(r'href="(https?://[^"]+\.pdf)"', re.IGNORECASE)
LOC_RE = re.compile(r"<loc>([^<]+)</loc>")
URL_RE = re.compile(r"<url>\s*<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", re.DOTALL)


@dataclass(frozen=True)
class Document:
    """One published file, and the topic the index filed it under."""

    url: str
    topic: str

    @property
    def filename(self) -> str:
        return Path(urlparse(self.url).path).name


def fetch(url: str, timeout: int = 30) -> bytes:
    """Fetch a URL, encoding the characters the council puts in filenames.

    Three of the hundred are named with a `°` — `Decreto-N°-553-2000…` —
    and `urllib` refuses a URL that is not ASCII. Encoding only the path
    leaves the rest of the address alone.
    """
    parts = urlparse(url)
    safe = parts._replace(path=quote(parts.path)).geturl()
    request = urllib.request.Request(safe, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _text(url: str) -> str:
    return fetch(url).decode("utf-8", "replace")


def topic_pages(index_url: str = INDEX) -> list[tuple[str, str]]:
    """The index's topic pages, as (name, url), read from the index itself.

    They are linked from the page body and live at top-level paths, so a
    filter on the index's own URL prefix finds none of them — which is
    how a first attempt at this came back with two files instead of a
    hundred.
    """
    page = _text(index_url)
    start = page.find('class="entry-content"')
    body = page[start:] if start >= 0 else page
    end = body.find("</div>")
    return [(name.strip(), url) for url, name in LINK_RE.findall(body[:end] if end > 0 else body)]


def catalogue(index_url: str = INDEX, pause: float = PAUSE) -> list[Document]:
    """Every file the index lists, with its topic, deduplicated by URL."""
    seen: dict[str, Document] = {}
    for name, url in topic_pages(index_url):
        for pdf in PDF_RE.findall(_text(url)):
            seen.setdefault(pdf, Document(pdf, name))
        time.sleep(pause)
    return sorted(seen.values(), key=lambda d: (d.topic, d.filename))


def download(documents: list[Document], destination: Path, pause: float = PAUSE) -> dict:
    """Fetch what is not already there and record what was fetched.

    Skipping files already on disk makes the harvest resumable, which
    matters over a hundred requests to someone else's server.
    """
    destination.mkdir(parents=True, exist_ok=True)
    fetched, skipped, failed = [], [], []
    for document in documents:
        path = destination / document.filename
        if path.exists():
            skipped.append(document.filename)
            continue
        try:
            path.write_bytes(fetch(document.url))
            fetched.append(document.filename)
        except Exception as error:  # noqa: BLE001 — recorded, not swallowed
            failed.append({"file": document.filename, "error": f"{type(error).__name__}: {error}"})
        time.sleep(pause)
    return {"fetched": fetched, "skipped": skipped, "failed": failed}


def write_manifest(documents: list[Document], path: Path, result: dict) -> None:
    """What was harvested, so the next run can tell what changed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "harvested_on": time.strftime("%Y-%m-%d"),
                "index": INDEX,
                "documents": [
                    {"url": d.url, "topic": d.topic, "filename": d.filename} for d in documents
                ],
                "result": result,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )


def sitemap_urls(sitemap: str = SITEMAP) -> dict[str, str]:
    """Every page the site publishes, with the day it last changed.

    This is the mechanism for noticing new normativa, and the index is
    not: the index is a curated list frozen in October 2022, while the
    sitemap carries a `lastmod` for each of some 4,600 URLs.
    """
    found: dict[str, str] = {}
    for sub in LOC_RE.findall(_text(sitemap)):
        for url, modified in URL_RE.findall(_text(sub)):
            found[url] = modified[:10]
        time.sleep(PAUSE)
    return found


def changes_since(previous: dict[str, str], current: dict[str, str]) -> dict[str, list[str]]:
    """What appeared or moved since the last run.

    Returned rather than acted on: a new page is a candidate for the
    corpus, not an addition to it. Someone has to look at whether it
    carries normativa.
    """
    return {
        "new": sorted(set(current) - set(previous)),
        "changed": sorted(u for u in set(current) & set(previous) if current[u] != previous[u]),
        "gone": sorted(set(previous) - set(current)),
    }


# How the council names its files. Measured over the hundred: the bare
# `r_1405_88` form is the most common, but decrees, ministerial
# resolutions and laws each have their own, and a dozen files are named
# in prose. A name that matches none of these is not forced into one.
NAME_PATTERNS = (
    (re.compile(r"^(?:\d+-)?r_(\d+)_(\d+)", re.I), "Res."),
    (re.compile(r"^(?:\d+-)?rm_(\d+)_(\d+)", re.I), "Res. Min."),
    (re.compile(r"^(?:\d+-)?d_?(\d+)_(\d+)", re.I), "Decreto"),
    (re.compile(r"^(?:\d+-)?Dto\.?-?N?[oº°]?-?(\d+)[_-](\d+)", re.I), "Decreto"),
    (re.compile(r"^(?:\d+-)?Decreto-N?[oº°]?-?(\d+)[-_](\d+)", re.I), "Decreto"),
    (re.compile(r"^(?:\d+-)?RES(?:OLUCION)?[-_]?N?[oº°]?[-_]?(\d+)[-_](\d+)", re.I), "Res."),
    (re.compile(r"^(?:\d+-)?LEY[-_](\d+)", re.I), "Ley"),
    (re.compile(r"^(?:\d+-)?CIRCULAR[-_]N?[oº°]?[-_]?(\d+)", re.I), "Circular"),
    # `135-10-inc-mtros-especiales` is Resolución 135 of 2010 — verified
    # by opening it. Kept last so the explicit forms win first.
    (re.compile(r"^(\d{3,4})-(\d{2})-[a-z]", re.I), "Res."),
)


def norm_identity(filename: str) -> str | None:
    """The norm a file holds, read off its name, or None when unreadable.

    `r_1405_88.pdf` is Resolución 1405/88. A dozen files are named in
    prose instead — `RESERVAS-DE-CARGO.pdf` — and those keep no identity
    rather than being given a made-up one: a citation to `Res. 0/0` is
    worse than a citation that admits it does not know.
    """
    stem = Path(filename).stem
    for pattern, kind in NAME_PATTERNS:
        if match := pattern.match(stem):
            groups = [g for g in match.groups() if g]
            if kind in ("Ley", "Circular"):
                return f"{kind} {int(groups[0])}"
            number, year = int(groups[0]), groups[1]
            return f"{kind} {number}/{year[-2:]}"
    return None
