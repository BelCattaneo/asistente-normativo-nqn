"""Table reconstruction against the re-OCRed Manual.

Needs `scripts/reocr_manual.sh` to have run: the original text layer is
the 1995 Readiris output and the cells come back unreadable from it.
"""

from pathlib import Path

import pytest

from rag.ingestion.tables import CANONICAL_COLUMNS, read_tables

MANUAL = Path("data/interim/Manual_de_procedimientos.reocr.pdf")

# The licence tables of volume I, found by looking for the header words.
LICENCE_PAGES = [36, 38, 39, 40, 41, 42, 43, 53, 64, 68, 71, 72]

pytestmark = pytest.mark.corpus


@pytest.fixture(autouse=True)
def _require_reocr():
    if not MANUAL.exists():
        pytest.skip(f"missing {MANUAL.name} — run scripts/reocr_manual.sh")


@pytest.fixture(scope="module")
def tables():
    return read_tables(MANUAL, LICENCE_PAGES)


def test_every_licence_table_is_found(tables):
    assert {t.page for t in tables} == set(LICENCE_PAGES)


def test_the_whole_pages_repair_the_damaged_ones(tables):
    """Read alone, only four of twelve come back with every rule.

    The design is the same on every page, so the ones the scan showed
    completely say where the others' missing rules sat.
    """
    assert all(t.grid.shape[1] == CANONICAL_COLUMNS for t in tables)


def test_the_swimlane_below_the_table_stays_out_of_it(tables):
    """Its boxes are drawn lines too, and sweeping them into the grid

    chops the diagram into table cells and the footnotes into columns.

    The marker has to be swimlane-only: `Solicitud licencia Form 002`
    appears in both, because the diagram names the document the table's
    `DOCUMENTACION QUE AVALA` column also names.
    """
    page43 = next(t for t in tables if t.page == 43)
    inside = " ".join(cell for row in page43.cells for cell in row)
    assert "Carga Sistema" not in inside
    assert "Archiva en" not in inside
    assert page43.grid.rows[-1] < 300, "the band must stop above the diagram"


def test_the_tables_whose_cells_did_not_read_are_held_back(tables):
    """Three fail, and for a reason upstream of this module.

    Page 43 has no `21405` and no `Con sueldo` — not because the grid
    misplaced them but because the re-OCR never read them. The gate is
    what keeps that from reaching a school as a licence with no answer
    about pay.
    """
    held = {t.page: t.problems for t in tables if not t.usable}
    assert set(held) == {43, 53, 64}
    assert "CON O SIN SUELDO" in held[43][0]
