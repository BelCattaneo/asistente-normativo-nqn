"""Where each document came from, and how its pages are numbered.

Separated from the parsers because it is the one part no algorithm can
discover: the URL it was fetched from, the day it was fetched, and how
the sheets number themselves relative to the file. All three were
measured rather than assumed — see `Source.printed_page_offset`.
"""

from datetime import date

from rag.ingestion.record import Source

BASE = "https://www.neuquen.edu.ar/wp-content/uploads"

# The day `scripts/fetch_corpus.sh` last ran. It is the freshness stamp
# every answer carries, so it belongs beside the URLs rather than inside
# a parser.
HARVESTED_ON = date(2026, 11, 15)

REGIMEN = Source(
    norm="Decreto 1.429/73",
    document="RegimenLicenciasJustificacionesFranquicias.pdf",
    url=f"{BASE}/2022/07/RegimenLicenciasJustificacionesFranquicias.pdf",
    harvested_on=HARVESTED_ON,
    # Measured: none of its 66 pages prints a number.
    printed_page_offset=None,
    page_count=66,
)

ESTATUTO = Source(
    norm="Ley 14.473",
    document="Estatuto-del-Docente-Ley-14473.pdf",
    url=f"{BASE}/2020/03/Estatuto-del-Docente-Ley-14473.pdf",
    harvested_on=HARVESTED_ON,
    # Measured: printed and file agree on all 240 pages.
    printed_page_offset=0,
    page_count=240,
)

MANUAL_I = Source(
    norm="Manual de Procedimientos",
    document="Manual_de_procedimientos.pdf",
    url=f"{BASE}/2022/10/Manual_de_procedimientos.pdf",
    harvested_on=HARVESTED_ON,
    volume="tomo I",
    printed_page_offset=0,
    page_count=72,
)

MANUAL_II = Source(
    norm="Manual de Procedimientos",
    document="Manual_de_procedimientos_parte_II.pdf",
    url=f"{BASE}/2017/10/Manual_de_procedimientos_parte_II.pdf",
    harvested_on=HARVESTED_ON,
    volume="tomo II",
    # Measured: its numbering continues from the first volume, so printed
    # 114 is file 49. The thematic index cites printed numbers, which is
    # why the offset has to be known to use it as ground truth.
    printed_page_offset=65,
    page_count=84,
)

ALL = (REGIMEN, ESTATUTO, MANUAL_I, MANUAL_II)
