"""Where each document came from, and how its pages are numbered.

Separated from the parsers because it is the one part no algorithm can
discover: the URL it was fetched from, the day it was fetched, and how
the sheets number themselves relative to the file. All three were
measured rather than assumed — see `Source.printed_page_offset`.
"""

import re
from datetime import date
from pathlib import Path

from rag.ingestion.record import Source

BASE = "https://www.neuquen.edu.ar/wp-content/uploads"
RAW = Path("data/raw")

# Used only when the file is not on disk, so that importing this module
# never fails. A stamp this stale is meant to be noticed.
UNKNOWN_HARVEST = date(1970, 1, 1)


def raw_path(document: str) -> Path:
    """Where `fetch_corpus.sh` leaves the file."""
    return RAW / document


def harvested(document: str) -> date:
    """When the file was fetched, taken from the file itself.

    The freshness stamp is the whole point of the vigencia decision, and
    a constant written by hand goes stale the first time someone re-runs
    `fetch_corpus.sh` without editing this module — which is the same
    silent ageing the project exists to call out. Reading the mtime makes
    the stamp maintain itself.
    """
    path = raw_path(document)
    if not path.exists():
        return UNKNOWN_HARVEST
    return date.fromtimestamp(path.stat().st_mtime)

REGIMEN = Source(
    norm="Decreto 1.429/73",
    document="RegimenLicenciasJustificacionesFranquicias.pdf",
    url=f"{BASE}/2022/07/RegimenLicenciasJustificacionesFranquicias.pdf",
    harvested_on=harvested("RegimenLicenciasJustificacionesFranquicias.pdf"),
    # Measured: none of its 66 pages prints a number.
    printed_page_offset=None,
    page_count=66,
)

ESTATUTO = Source(
    norm="Ley 14.473",
    document="Estatuto-del-Docente-Ley-14473.pdf",
    url=f"{BASE}/2020/03/Estatuto-del-Docente-Ley-14473.pdf",
    harvested_on=harvested("Estatuto-del-Docente-Ley-14473.pdf"),
    # Measured: printed and file agree on all 240 pages.
    printed_page_offset=0,
    page_count=240,
)

MANUAL_I = Source(
    norm="Manual de Procedimientos",
    document="Manual_de_procedimientos.pdf",
    url=f"{BASE}/2022/10/Manual_de_procedimientos.pdf",
    harvested_on=harvested("Manual_de_procedimientos.pdf"),
    volume="tomo I",
    printed_page_offset=0,
    page_count=72,
)

MANUAL_II = Source(
    norm="Manual de Procedimientos",
    document="Manual_de_procedimientos_parte_II.pdf",
    url=f"{BASE}/2017/10/Manual_de_procedimientos_parte_II.pdf",
    harvested_on=harvested("Manual_de_procedimientos_parte_II.pdf"),
    volume="tomo II",
    # Measured: its numbering continues from the first volume, so printed
    # 114 is file 49. The thematic index cites printed numbers, which is
    # why the offset has to be known to use it as ground truth.
    printed_page_offset=65,
    page_count=84,
)

ALL = (REGIMEN, ESTATUTO, MANUAL_I, MANUAL_II)


# What each sheet prints on itself. Read rather than computed: the
# Manual's second volume drifts from +65 to +60 against the file, so a
# citation built by arithmetic names a sheet the director will not find.
PRINTED_NUMBER_RE = re.compile(r"-\s*(\d{1,3})\s*-?\s*$|^\s*-?\s*(\d{1,3})\s*-\s*$", re.MULTILINE)


def printed_pages(pdf_path: Path) -> dict[int, int]:
    """Each page's own printed number, where the scan kept it legible."""
    from rag.ingestion.index_tematico import _layout_text

    found: dict[int, int] = {}
    for number, page in enumerate(_layout_text(pdf_path).split("\f"), start=1):
        if match := PRINTED_NUMBER_RE.search(page[:500]):
            found[number] = int(match.group(1) or match.group(2))
    return found
