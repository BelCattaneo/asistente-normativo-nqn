"""Tests for turning a read table into the licences it tabulates.

The table says what is on the page; this is where it becomes a record a
school is answered with. What matters is which rows enter, which are
held back, and that a cell nobody could read is answered by a person
rather than guessed.
"""

import json
from datetime import date

import pytest

from rag.ingestion.manual import _licences, load_cell_fixes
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
    made, held, _ = _licences(MANUAL, 57, "LICENCIA", table([row(), row(**{"4": "Art. 89°"})]), {})
    assert held == []
    assert [licence.regulation for licence in made] == ["c4", "Art. 89°"]


def test_a_row_missing_a_column_a_licence_must_answer_is_held_back():
    made, held, _ = _licences(MANUAL, 70, "LICENCIA", table([row(**{"1": ""})]), {})
    assert made == []
    assert held == ["tomo I p70: nothing read under CODIGO A INFORMAR"]


def test_only_the_row_that_fails_is_held_back():
    """The page's other licence is correct and enters."""
    made, held, _ = _licences(MANUAL, 56, "LICENCIA", table([row(), row(**{"10": ""})]), {})
    assert [licence.code for licence in made] == ["c1"]
    assert held == ["tomo I p56 row 1: nothing read under CON O SIN SUELDO"]


def test_a_cell_read_off_the_page_lets_the_row_in():
    fixes = {"Manual_de_procedimientos:70:0": {"code": "2000"}}
    made, held, _ = _licences(MANUAL, 70, "LICENCIA", table([row(**{"1": ""})]), fixes)
    assert held == []
    assert made[0].code == "2000"


def test_a_cell_the_sheet_leaves_empty_is_an_answer():
    """Page 56 of tomo I really prints nothing under CON O SIN SUELDO.

    Held back it would mean losing a licence because the page has
    nothing to read there, which is not a failure to read.
    """
    fixes = {"Manual_de_procedimientos:56:1": {"paid": None}}
    made, held, _ = _licences(MANUAL, 56, "LICENCIA", table([row(), row(**{"10": ""})]), fixes)
    assert held == []
    assert made[1].paid is None


def test_a_fix_for_one_row_does_not_answer_for_another():
    fixes = {"Manual_de_procedimientos:56:0": {"paid": "Con sueldo"}}
    made, held, _ = _licences(MANUAL, 56, "LICENCIA", table([row(), row(**{"10": ""})]), fixes)
    assert len(made) == 1
    assert held == ["tomo I p56 row 1: nothing read under CON O SIN SUELDO"]


def test_a_table_whose_rules_were_not_all_found_is_held_back_whole():
    """Nobody can say which column its text belongs to, so no cell is readable."""
    made, held, _ = _licences(MANUAL, 67, "LICENCIA", table([row()], columns=26), {})
    assert made == []
    assert "26 columns" in held[0]


def test_an_unreadable_table_may_be_transcribed_by_hand():
    """What enters is then the person's row, not the one nobody could read."""
    fixes = {
        "Manual_de_procedimientos:67:0": {
            "article": "78 Inc e)", "code": "2278 E", "paid": "Con sueldo"
        }
    }
    made, held, _ = _licences(MANUAL, 67, "LICENCIA", table([row()], columns=26), fixes)
    assert held == []
    assert (made[0].article, made[0].code) == ("78 Inc e)", "2278 E")
    assert made[0].level is None


def test_a_half_transcribed_row_does_not_enter():
    fixes = {"Manual_de_procedimientos:67:0": {"article": "78 Inc e)"}}
    made, held, _ = _licences(MANUAL, 67, "LICENCIA", table([row()], columns=26), fixes)
    assert made == []
    assert held == ["tomo I p67: nothing read under CODIGO A INFORMAR, CON O SIN SUELDO"]


def test_no_file_of_hand_read_cells_is_not_an_error(tmp_path):
    """The pipeline has to run on a clean checkout."""
    assert load_cell_fixes(tmp_path / "celdas.json") == {}


def test_a_cell_read_by_hand_that_matches_no_row_is_reported():
    """Otherwise the transcription sits in the file unused and unnoticed.

    It is the same silent loss the gate exists to prevent, on the other
    side of it: a person read the page and nothing used what they read.
    """
    fixes = {"Manual_de_procedimientos:56:7": {"paid": "Con sueldo"}}
    made, held, used = _licences(MANUAL, 56, "LICENCIA", table([row(), row()]), fixes)
    assert len(made) == 2
    assert used == set()


def test_a_field_the_template_does_not_have_is_refused_on_load(tmp_path):
    """`codigo` for `code` would be dropped without a word.

    The record model ignores what it does not know, so the row would be
    held back for the very cell somebody had just read off the page.
    """
    path = tmp_path / "celdas.json"
    path.write_text(json.dumps({"Manual_de_procedimientos:70:0": {"codigo": "2000"}}))
    with pytest.raises(ValueError, match="codigo"):
        load_cell_fixes(path)


def test_a_key_that_is_not_document_page_row_is_refused_on_load(tmp_path):
    path = tmp_path / "celdas.json"
    path.write_text(json.dumps({"Manual_de_procedimientos:70": {"code": "2000"}}))
    with pytest.raises(ValueError, match="document"):
        load_cell_fixes(path)


def test_a_hand_transcribed_row_is_named_by_the_key_it_was_written_under():
    """Keys need not run 0, 1, 2, and calling key `2` "row 1" sends a

    person looking at the wrong row of the page.
    """
    fixes = {
        "Manual_de_procedimientos:67:0": {
            "article": "78 Inc e)", "code": "2278 E", "paid": "Con sueldo"
        },
        "Manual_de_procedimientos:67:2": {"article": "79"},
    }
    made, held, used = _licences(MANUAL, 67, "LICENCIA", table([row()], columns=26), fixes)
    assert [licence.article for licence in made] == ["78 Inc e)"]
    assert held == ["tomo I p67 row 2: nothing read under CODIGO A INFORMAR, CON O SIN SUELDO"]
    assert used == set(fixes)


# --- la metadata que el recuperador necesita ----------------------------

def test_a_sheet_in_the_common_part_claims_no_escalafon():
    """Before either specific section opens, the Manual serves both.

    `None` and not a guess: a filter would quietly drop the right answer.
    """
    made, _, _ = _licences(MANUAL, 43, "DEPORTIVA", table([row()]), {})
    assert made[0].escalafon is None

    made, _, _ = _licences(MANUAL, 58, "LARGO TRATAMIENTO", table([row()]), {})
    assert made[0].escalafon == "Docente"


def test_a_sheet_carries_the_thematic_group_it_was_given():
    made, _, _ = _licences(MANUAL, 58, "x", table([row()]), {}, topic="LICENCIAS POR ENFERMEDAD")
    assert made[0].topic == "LICENCIAS POR ENFERMEDAD"


def test_a_sheet_two_entries_file_under_different_groups_gets_none():
    """The index files a licence once, so two groups on one sheet means

    two entries matched it and only one of them can be right.
    """
    from rag.ingestion.cli import _topics
    from rag.ingestion.record import Catalogued

    def entry(topic):
        return Catalogued(
            source=MANUAL, name="Licencia", escalafon="Docente",
            topic=topic, volume="tomo I", pdf_page=58,
        )

    assert _topics([entry("ENFERMEDAD")]) == {("tomo I", 58): "ENFERMEDAD"}
    assert _topics([entry("ENFERMEDAD"), entry("MATERNIDAD")]) == {}


def test_an_entry_that_landed_nowhere_files_no_sheet():
    """It has no volume and no page, so it would file under `(None, None)`

    — a key no sheet can match, sitting in the map pretending to be one.
    """
    from rag.ingestion.cli import _topics
    from rag.ingestion.record import Catalogued

    homeless = Catalogued(
        source=MANUAL, name="Amonestación", escalafon="Ambos", topic="RÉGIMEN DISCIPLINARIO"
    )
    assert _topics([homeless]) == {}


# ----- el articulado cosechado que se promueve a provisiones ------------


def _harvested_page(norm: str, text: str) -> dict:
    """Una página cosechada como queda en `cosechadas.json`."""
    return {
        "source": {
            "norm": norm,
            "document": "x.pdf",
            "url": "https://example.org/x.pdf",
            "harvested_on": "2026-11-15",
        },
        "pdf_page": 1,
        "norm": norm,
        "norm_declared": True,
        "text": text,
        "nature": "norma",
        "regulation_status": "unpaired",
    }


def test_the_articulated_file_is_written_even_when_it_comes_back_empty(tmp_path):
    """`load_corpus` **levanta** una excepción cuando falta el archivo de
    una capa, así que un corpus parseado antes de cosechar dejaría al
    recuperador sin poder arrancar en vez de simplemente sin esos
    pasajes. El archivo vacío es la diferencia entre las dos cosas."""
    from rag.ingestion.cli import build_articulated

    build_articulated(tmp_path, [])
    assert json.loads((tmp_path / "articuladas.json").read_text(encoding="utf-8")) == []


def test_a_declared_norm_the_harvest_does_not_hold_is_reported(tmp_path):
    """Regla 10: lo que no se puede ubicar se devuelve y se informa. Es el
    único fallo que el parser no puede ver solo — devolver `[]` para una
    norma que nadie cosechó se ve igual que una sin artículos."""
    from rag.ingestion.cli import build_articulated

    lines = build_articulated(tmp_path, [_harvested_page("Ley 404", "Artículo 1° Algo.")])
    assert any("Ley 2622 is declared and the harvest holds no page of it" in line
               for line in lines), lines


def test_what_it_writes_round_trips_back_into_the_model(tmp_path):
    """El archivo se vuelve a leer como `Record` en `kg.build` y en el
    recuperador: un volcado que no revalida es una copia de los datos con
    el contrato arrancado."""
    from rag.ingestion.cli import build_articulated
    from rag.ingestion.record import Record

    build_articulated(tmp_path, [_harvested_page("Ley 2622", "Artículo 8° Derógase la Ley 1492.")])
    written = json.loads((tmp_path / "articuladas.json").read_text(encoding="utf-8"))
    again = [Record.model_validate(record) for record in written]
    assert [(r.article, r.text, r.citation) for r in again] == [
        (8, "Derógase la Ley 1492.", "Ley 2622 · Art. 8°, pág. 1")
    ]
