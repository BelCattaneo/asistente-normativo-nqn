"""The thematic index read against both scans of volume II.

The index is the only inventory the corpus gives itself, so what matters
here is that each of its two readings is used for the half it is good at
— the original scan for the page numbers, the re-OCR for the names — and
that where they disagree the entry says so instead of choosing quietly.

Needs `scripts/reocr_manual.sh` to have run.
"""

from pathlib import Path

import pytest

from rag.ingestion.index_tematico import INDEX_PAGES, cross_read, read_index

ORIGINAL = Path("data/raw/Manual_de_procedimientos_parte_II.pdf")
REOCRED = Path("data/interim/Manual_de_procedimientos_parte_II.reocr.pdf")

#: `[!]` **La guarda es de módulo y antes era un fixture `autouse`.**
#: Un `autouse` es de **función**, y pytest construye los fixtures de
#: módulo primero: el que parsea el PDF levantaba `FileNotFoundError`
#: antes de que la guarda llegara a correr. Medido sobre un clon limpio:
#: **29 errores** en estos cinco archivos, donde el README promete que
#: «se saltean solos si falta el corpus». Un `skipif` de módulo se evalúa
#: al colectar, así que la ausencia del corpus vuelve a ser un salteo.
pytestmark = [
    pytest.mark.corpus,
    pytest.mark.skipif(
        not (ORIGINAL.exists() and REOCRED.exists()),
        reason=f"missing {ORIGINAL.name} or {REOCRED.name}",
    ),
]


@pytest.fixture(scope="module")
def readings():
    return cross_read(ORIGINAL, REOCRED), read_index(REOCRED, *INDEX_PAGES)


def test_the_page_is_taken_from_the_scan_that_reads_digits(readings):
    """And it is not a formality: it changes a sixth of the entries.

    The re-OCR reads `Licencia por maternidad` on sheet 39 where the
    original reads 119, and 378 where the original reads nothing at all.
    A wrong page sends the check looking at another licence.
    """
    crossed, from_reocred = readings
    # Paired by position and not by name: the index lists one licence
    # once per escalafón, so a dict keyed by name drops half of them.
    moved = [c for c, r in zip(crossed, from_reocred, strict=True)
             if c.printed_page != r.printed_page]
    assert len(moved) >= 10, "the crossing stopped changing anything — check both scans parse"


def test_every_page_the_two_scans_dispute_is_declared(readings):
    """Choosing quietly would hide which pages rest on one reading only."""
    crossed, from_reocred = readings
    for entry, reocred in zip(crossed, from_reocred, strict=True):
        disputed = entry.printed_page != reocred.printed_page
        assert bool(entry.disagreement) == disputed, entry.name


def test_the_names_come_from_the_re_ocr(readings):
    """The original mangles them, and the name is what the match runs on."""
    crossed, from_reocred = readings
    assert [e.name for e in crossed] == [e.name for e in from_reocred]
