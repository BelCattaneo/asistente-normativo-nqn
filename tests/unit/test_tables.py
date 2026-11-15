"""Tests for table reconstruction.

The grid is found from the rules drawn on the page, so the failures that
matter are the ones that move a cell's text into its neighbour: a rule
the scan lost, a rule it invented, and a page whose other ruled things —
the swimlane below the table — get swept into the same grid.
"""

from rag.ingestion.tables import (
    CANONICAL_COLUMNS,
    CANONICAL_HEADERS,
    Grid,
    _bucket,
    _fits,
    _matches,
    _merge,
    _relative,
    complete_with,
    templates,
)

# The layout measured on pages 38, 53 and 72, which agree to three decimals.
LAYOUT = (0.0, 0.07, 0.132, 0.213, 0.289, 0.381, 0.461, 0.537, 0.623, 0.716, 0.808, 0.877, 1.0)


def grid(fractions, left=68.0, right=744.0):
    span = right - left
    return Grid(tuple(left + f * span for f in fractions), rows=(156.0, 181.0, 265.0))


def test_a_thick_rule_counts_once():
    """Rules are several pixels wide; each would otherwise be a column."""
    assert _merge([154, 155, 156, 324, 325]) == [155, 324]


def test_a_word_outside_every_band_has_no_cell():
    """The title above the table is not a cell, and must not be forced into one."""
    assert _bucket(50.0, (156.0, 181.0, 265.0)) is None
    assert _bucket(200.0, (156.0, 181.0, 265.0)) == 1


def test_the_layout_is_learned_only_from_whole_tables():
    """A page missing rules cannot say where they went; a whole one can."""
    short = grid(LAYOUT[:6])
    assert templates([short]) == []

    learned = templates([grid(LAYOUT), short])
    assert len(learned) == 1
    assert _matches(learned[0], LAYOUT)


def test_a_table_missing_rules_is_restored_from_the_layout():
    """Page 39 shows eight of the twelve: the four it lost sat in the middle.

    Left short, four columns of text each sit in a neighbour's cell — a
    licence's day count reads as part of the column beside it.
    """
    short = grid((0.0, 0.07, 0.132, 0.213, 0.289, 0.716, 0.808, 0.877, 1.0))
    restored = complete_with(short, [LAYOUT])
    assert restored.shape[1] == CANONICAL_COLUMNS


def test_an_invented_rule_is_corrected_too():
    """Page 43 shows a rule at 0.243 the design does not have."""
    extra = grid((*LAYOUT[:4], 0.243, *LAYOUT[4:]))
    assert complete_with(extra, [LAYOUT]).shape[1] == CANONICAL_COLUMNS


def test_a_different_table_is_not_forced_into_the_layout():
    """Repairing a table that was never this design would invent its columns."""
    other = grid((0.0, 0.33, 0.66, 1.0))
    assert complete_with(other, [LAYOUT]).shape[1] == 3


def test_fit_is_measured_against_what_was_detected():
    """Judging it against the layout's length makes a short table unfixable.

    A page missing four rules can never explain thirteen positions, so
    the bar has to be what the page does show.
    """
    short = (0.0, 0.07, 0.132, 0.213, 0.289, 0.716, 0.808, 0.877, 1.0)
    assert _fits(short, LAYOUT)


def test_relative_positions_survive_a_shifted_table():
    """The same table lands ten points away from page to page."""
    assert _matches(
        _relative(grid(LAYOUT, 68.0, 744.0).columns),
        _relative(grid(LAYOUT, 73.0, 749.0).columns),
        slack=1e-9,
    )


def test_merging_keeps_rules_that_are_merely_close_apart():
    """Two columns of a narrow cell are not one rule seen twice."""
    assert _merge([100, 101, 140, 141, 142]) == [100, 141]


def test_merging_an_empty_page_finds_nothing():
    assert _merge([]) == []


# --- the gate: an unsafe table does not enter the corpus ----------------

def table(rows, columns=CANONICAL_COLUMNS):
    from rag.ingestion.tables import Table

    boundaries = tuple(float(i) for i in range(columns + 1))
    return Table(
        page=43,
        grid=Grid(boundaries, rows=tuple(float(i) for i in range(len(rows) + 1))),
        cells=tuple(rows),
        spilled=(),
    )


def licence_row(**overrides):
    """A data row. It cites its norm, which is how the gate knows it is one."""
    row = [f"c{i}" for i in range(CANONICAL_COLUMNS)]
    row[0] = "Art. 6° inc. h)"
    for index, value in overrides.items():
        row[int(index)] = value
    return tuple(row)


def header_row():
    """The template's own names, which cite nothing."""
    return tuple(CANONICAL_HEADERS)


def test_a_complete_table_is_usable():
    assert table([header_row(), licence_row()]).usable


def test_a_row_missing_the_pay_column_is_held_back():
    """`CON O SIN SUELDO` is the answer a school is asking for.

    Page 43 comes back without it because the OCR never read `Con
    sueldo`, and a licence record that cannot say whether it pays is
    worse than no record.
    """
    short = table([header_row(), licence_row(**{"10": ""})])
    assert not short.usable
    assert "CON O SIN SUELDO" in short.problems[0]


def test_an_optional_column_may_be_empty():
    """A licence can require no seniority and carry no observations."""
    assert table([header_row(), licence_row(**{"7": "", "11": ""})]).usable


def test_a_table_short_of_columns_is_held_back():
    """Text then sits in its neighbour's cell and reads as data."""
    short = table([("Art. 1°", "b", "c", "d", "e")], columns=5)
    assert not short.usable
    assert "5 columns, not 12" in short.problems[0]


def test_the_header_row_is_not_checked_for_content():
    """Headers sit on a grey screen and the OCR reads them worst.

    Judging them would hold back every table for a defect that does not
    touch the data, so a row is only checked when it cites a norm.
    """
    assert table([("",) * CANONICAL_COLUMNS, licence_row()]).usable


def test_a_table_with_no_licence_row_is_held_back():
    """Pages 40 and 41 showed one row and it was dropped as a header.

    With nothing left to check they passed every test by holding no
    data — a clean verdict reached by looking at nothing.
    """
    empty = table([header_row()])
    assert not empty.usable
    assert "nothing here to check" in empty.problems[0]


def test_a_row_is_data_when_it_cites_its_norm():
    """Recognising the header instead fails: the OCR mangles it past

    matching, while every licence names the norm that grants it.
    """
    from rag.ingestion.tables import _is_data

    assert _is_data(("Res. N° 1405/88", "21405"))
    assert _is_data(("Art. 6° inc. h)", ""))
    assert not _is_data(("REGLAMENTACIÓN - VIGENTE", "DIAS HABILES O CORRIDOS"))


def test_the_full_width_threshold_leaves_room_for_a_faded_border():
    """A table's bottom rule fades in some scans.

    On pages 49 and 58 of volume II it covers 0.56 and 0.59 of the
    width. Demanding 0.6 stops the band at the header strip — 54 pixels
    tall, where every letter stroke passes for a column rule and the
    page comes back with 33 of them.
    """
    from rag.ingestion.tables import FULL_WIDTH

    assert FULL_WIDTH <= 0.56


# --- a band of the grid is not always a row of the table ---------------

def ruled(rows, *, crossed=None, joined=None, columns=CANONICAL_COLUMNS, heights=None):
    """A table whose bands can be given their own measurements."""
    from rag.ingestion.tables import Table, _share

    edges = [0.0]
    for height in heights or [10.0] * len(rows):
        edges.append(edges[-1] + height)
    grid = Grid(
        tuple(float(i) for i in range(columns + 1)),
        rows=tuple(edges),
        crossed=tuple(crossed or [1.0] * len(rows)),
        joined=tuple(joined or ()),
    )
    cells, displaced = _share(tuple(rows), grid.joined)
    return Table(page=43, grid=grid, cells=cells, spilled=displaced)


def test_the_footnotes_below_the_table_are_not_a_row():
    """They cite norms like a licence does, and the table's rules stop above them.

    Five pages of volume II end with a band of bullets reaching down to
    the swimlane. Read as rows they would enter the corpus as licences.
    """
    footnotes = licence_row(**{"0": "- Esta licencia Ley 1974 será acordada"})
    assert ruled([header_row(), licence_row(), footnotes]).rows_checked == 2
    held = ruled([header_row(), licence_row(), footnotes], crossed=[1.0, 1.0, 0.0])
    assert held.rows_checked == 1


def test_a_header_mangled_into_citing_a_norm_is_not_a_row():
    """Page 60 of tomo I reads its header as `LOMO O —>$|.>7 e`, which cites one.

    The header is inside the table, so its columns cross it like any
    row; what it is not is as tall as a row of text.
    """
    mangled = licence_row(**{"0": "LOMO O —>$|.>7 e", "4": "|R EOLAMENTACIÓN Dto Ra RS"})
    assert ruled([mangled, licence_row()], heights=[50.0, 50.0]).rows_checked == 2
    held = ruled([mangled, licence_row()], heights=[6.0, 50.0])
    assert held.rows_checked == 1
    assert held.data_rows[0][0] == "Art. 6° inc. h)"


def test_a_band_with_no_measurement_is_still_a_row():
    """Unmeasured must not read as unsound: it would invent a failure."""
    assert ruled([licence_row(), licence_row()], crossed=[]).rows_checked == 2


# --- a cell shared with the row above ----------------------------------

def test_a_cell_the_rule_does_not_cross_continues_the_one_above():
    """Pages 57 and 58 print the article once for two situaciones de revista."""
    second = licence_row(**{"0": "", "1": "", "4": "Art. 89° Ley 14473"})
    rows = [header_row(), licence_row(**{"1": "2404 a"}), second]
    assert ruled(rows).problems == ("row 1: nothing read under ARTICULO, CODIGO A INFORMAR",)

    shared = ruled(rows, joined=[(False,) * CANONICAL_COLUMNS, (False,) * CANONICAL_COLUMNS,
                                 (True, True) + (False,) * (CANONICAL_COLUMNS - 2)])
    assert shared.rows_checked == 2
    assert shared.data_rows[1][0] == "Art. 6° inc. h)"
    assert shared.data_rows[1][1] == "2404 a"
    assert shared.problems == ()


def test_ink_inside_a_shared_cell_is_reported_not_dropped():
    """Page 56 of tomo I reads a `y` under a code of 2000."""
    shared = ruled(
        [licence_row(**{"1": "2000"}), licence_row(**{"1": "y"})],
        joined=[(False,) * CANONICAL_COLUMNS, (False, True) + (False,) * (CANONICAL_COLUMNS - 2)],
    )
    assert shared.data_rows[1][1] == "2000"
    assert "y" in shared.spilled


# --- two readings of the same scan -------------------------------------

def test_the_readings_are_merged_cell_by_cell():
    """Page 54 of tomo I loses the code under one mode and the pay under the other."""
    from rag.ingestion.tables import merge

    default = ruled([licence_row(**{"10": ""})])
    block = ruled([licence_row(**{"1": "", "10": "Con sueldo"})])
    both = merge([default, block])
    assert both.data_rows[0][1] == "c1"
    assert both.data_rows[0][10] == "Con sueldo"
    assert both.problems == ()


def test_a_reading_does_not_overwrite_what_another_already_read():
    """The merge adds what a reading missed; it does not arbitrate spelling."""
    from rag.ingestion.tables import merge

    assert merge([ruled([licence_row(**{"1": "2000"})]),
                  ruled([licence_row(**{"1": "20OO"})])]).data_rows[0][1] == "2000"


def test_readings_that_disagree_on_the_grid_are_not_merged():
    """Their cells would not be the same boxes, so merging would move text."""
    import pytest

    from rag.ingestion.tables import merge

    with pytest.raises(ValueError, match="grid"):
        merge([ruled([licence_row()]), ruled([licence_row()], columns=CANONICAL_COLUMNS - 1)])


def test_rules_invented_inside_one_cell_do_not_lose_the_layout():
    """Page 56 of tomo I draws seven of them in its last column.

    All thirteen of the design are there and exact, but they are only
    0.65 of what was read, so the proportion alone rejected the page.
    """
    invented = LAYOUT[:-1] + (0.917, 0.924, 0.936, 0.942, 0.945, 0.953, 0.96, 1.0)
    assert _fits(invented, LAYOUT)
    assert complete_with(grid(invented), [LAYOUT]).shape[1] == CANONICAL_COLUMNS


def test_a_different_table_is_still_rejected():
    """Containing most of the design is not containing it."""
    assert not _fits((0.0, 0.25, 0.5, 0.75, 1.0), LAYOUT)
