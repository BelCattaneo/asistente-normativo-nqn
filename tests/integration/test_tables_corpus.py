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
        not MANUAL.exists(), reason=f"missing {MANUAL.name} — run scripts/reocr_manual.sh"
    ),
]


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


def test_every_licence_table_has_its_procedure_below_it():
    """The table says what corresponds; the diagram says who does what.

    A licence with a table and no procedure answers half the question
    the director came with.
    """
    from rag.ingestion.swimlanes import find_diagram

    assert all(find_diagram(MANUAL, page) is not None for page in LICENCE_PAGES)


def test_the_diagram_is_found_below_the_table_not_inside_it():
    """They are both ruled, and sweeping one into the other ruins both."""
    from rag.ingestion.swimlanes import find_diagram
    from rag.ingestion.tables import RENDER_DPI, horizontal_rules, render

    table_bottom = horizontal_rules(render(MANUAL, 43, RENDER_DPI))[-1]
    top, _ = find_diagram(MANUAL, 43)
    assert top > table_bottom


def test_the_transcribed_procedures_are_sound():
    """Every hand transcription in the repo loads and validates."""
    from pathlib import Path

    from rag.ingestion.swimlanes import load_transcriptions

    loaded = load_transcriptions(Path("data/transcriptions/swimlanes.json"))
    assert len(loaded) >= 7
    assert all(diagram.usable for diagram in loaded.values())


# --- the cell two rows share, read off the rules ------------------------

SHARED_CELL_PAGES = [56, 57, 58]


def test_the_rule_between_two_licence_rows_skips_the_shared_columns():
    """Page 57 prints `4° a` once for two situaciones de revista.

    Nothing in the text says the cell is shared — it is simply blank
    below. The only evidence is the rule, and it is not drawn there:
    measured, it covers 0.00 of the first two columns and 0.94 to 1.00
    of the other ten. Reading that blank as text the OCR lost is what
    held this page and page 58 out of the corpus.
    """
    from rag.ingestion.tables import find_grid

    grid = find_grid(MANUAL, 57)
    shared = [tuple(c for c, joined in enumerate(band) if joined) for band in grid.joined]
    assert shared == [(), (), (0, 1)]


def test_a_shared_cell_carries_its_value_down_to_the_second_licence():
    """Both rows are licences of the same article, with different rules.

    Without this the second row has no article and no code, the gate
    holds the page back, and three licences leave the corpus.
    """
    from rag.ingestion.tables import merge, read_tables

    block = MANUAL.with_name(MANUAL.name.replace(".reocr", ".reocr-block"))
    by_page: dict[int, list] = {}
    for pdf in (MANUAL, block):
        if pdf.exists():
            for read in read_tables(pdf, SHARED_CELL_PAGES):
                by_page.setdefault(read.page, []).append(read)

    table = merge(by_page[57])
    assert len(table.data_rows) == 2
    article, code = table.data_rows[0][0], table.data_rows[0][1]
    assert (table.data_rows[1][0], table.data_rows[1][1]) == (article, code)
    assert table.problems == ()
