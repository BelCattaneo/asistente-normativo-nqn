"""Tests for turning a read table into the licences it tabulates.

The table says what is on the page; this is where it becomes a record a
school is answered with. What matters is which rows enter, which are
held back, and that a cell nobody could read is answered by a person
rather than guessed.
"""

from datetime import date

from rag.ingestion.cli import _licences, load_cell_fixes
from rag.ingestion.record import Source
from rag.ingestion.tables import CANONICAL_COLUMNS, Grid, Table

MANUAL = Source(
    norm="Manual de Procedimientos",
    document="Manual_de_procedimientos.pdf",
    url="https://example.org/Manual.pdf",
    harvested_on=date(2026, 11, 15),
    volume="tomo I",
    printed_page_offset=0,
    page_count=72,
)


def row(**overrides):
    """A data row of the template. It cites its norm, which is what makes it one."""
    cells = [f"c{i}" for i in range(CANONICAL_COLUMNS)]
    cells[0] = "Art. 4° a"
    for index, value in overrides.items():
        cells[int(index)] = value
    return tuple(cells)


def table(rows, columns=CANONICAL_COLUMNS):
    return Table(
        page=54,
        grid=Grid(
            tuple(float(i) for i in range(columns + 1)),
            rows=tuple(float(i) for i in range(len(rows) + 1)),
        ),
        cells=tuple(rows),
        spilled=(),
    )


def test_a_page_that_tabulates_two_licences_yields_two():
    """Four pages print the same article once per situación de revista.

    Each has its own regulation and its own day count, so keeping only
    the first row dropped the other without saying so.
    """
    made, held = _licences(MANUAL, 57, "LICENCIA", table([row(), row(**{"4": "Art. 89°"})]), {})
    assert held == []
    assert [licence.regulation for licence in made] == ["c4", "Art. 89°"]


def test_a_row_missing_a_column_a_licence_must_answer_is_held_back():
    made, held = _licences(MANUAL, 70, "LICENCIA", table([row(**{"1": ""})]), {})
    assert made == []
    assert held == ["tomo I p70: nada bajo CODIGO A INFORMAR"]


def test_only_the_row_that_fails_is_held_back():
    """The page's other licence is correct and enters."""
    made, held = _licences(MANUAL, 56, "LICENCIA", table([row(), row(**{"10": ""})]), {})
    assert [licence.code for licence in made] == ["c1"]
    assert held == ["tomo I p56 fila 1: nada bajo CON O SIN SUELDO"]


def test_a_cell_read_off_the_page_lets_the_row_in():
    fixes = {"Manual_de_procedimientos:70:0": {"code": "2000"}}
    made, held = _licences(MANUAL, 70, "LICENCIA", table([row(**{"1": ""})]), fixes)
    assert held == []
    assert made[0].code == "2000"


def test_a_cell_the_sheet_leaves_empty_is_an_answer():
    """Page 56 of tomo I really prints nothing under CON O SIN SUELDO.

    Held back it would mean losing a licence because the page has
    nothing to read there, which is not a failure to read.
    """
    fixes = {"Manual_de_procedimientos:56:1": {"paid": None}}
    made, held = _licences(MANUAL, 56, "LICENCIA", table([row(), row(**{"10": ""})]), fixes)
    assert held == []
    assert made[1].paid is None


def test_a_fix_for_one_row_does_not_answer_for_another():
    fixes = {"Manual_de_procedimientos:56:0": {"paid": "Con sueldo"}}
    made, held = _licences(MANUAL, 56, "LICENCIA", table([row(), row(**{"10": ""})]), fixes)
    assert len(made) == 1
    assert held == ["tomo I p56 fila 1: nada bajo CON O SIN SUELDO"]


def test_a_table_whose_rules_were_not_all_found_is_held_back_whole():
    """Nobody can say which column its text belongs to, so no cell is readable."""
    made, held = _licences(MANUAL, 67, "LICENCIA", table([row()], columns=26), {})
    assert made == []
    assert "26 columns" in held[0]


def test_an_unreadable_table_may_be_transcribed_by_hand():
    """What enters is then the person's row, not the one nobody could read."""
    fixes = {
        "Manual_de_procedimientos:67:0": {
            "article": "78 Inc e)", "code": "2278 E", "paid": "Con sueldo"
        }
    }
    made, held = _licences(MANUAL, 67, "LICENCIA", table([row()], columns=26), fixes)
    assert held == []
    assert (made[0].article, made[0].code) == ("78 Inc e)", "2278 E")
    assert made[0].level is None


def test_a_half_transcribed_row_does_not_enter():
    fixes = {"Manual_de_procedimientos:67:0": {"article": "78 Inc e)"}}
    made, held = _licences(MANUAL, 67, "LICENCIA", table([row()], columns=26), fixes)
    assert made == []
    assert held == ["tomo I p67: nada bajo CODIGO A INFORMAR, CON O SIN SUELDO"]


def test_no_file_of_hand_read_cells_is_not_an_error(tmp_path):
    """The pipeline has to run on a clean checkout."""
    assert load_cell_fixes(tmp_path / "celdas.json") == {}
