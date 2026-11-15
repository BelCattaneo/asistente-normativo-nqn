"""Tests for gutter detection and column assignment.

The gutter detector is the piece both parsers share, so a silent mistake
here corrupts every downstream record. The failure modes worth pinning:
inventing a split on a page that has none, letting page furniture pass as
a column, and losing or duplicating a word while assigning sides.
"""

from hypothesis import given
from hypothesis import strategies as st

from rag.ingestion.columns import (
    MAX_COLUMN_GAPS,
    MIN_GUTTER_WIDTH,
    Gutter,
    Word,
    assign_sides,
    find_gutter,
    group_lines,
    split_words,
    valid_gutters,
)

# The real pages are landscape A4 with the gutter near the middle.
PAGE_WIDTH = 842.0


def column(x0, x1, rows, *, first_top=60.0, leading=14.0, per_row=4):
    """Fill a column with `rows` lines of `per_row` words spanning x0..x1."""
    width = (x1 - x0) / per_row
    return [
        Word(
            f"w{r}_{c}",
            x0 + c * width,
            x0 + (c + 1) * width - 2.0,
            first_top + r * leading,
            first_top + r * leading + 10.0,
        )
        for r in range(rows)
        for c in range(per_row)
    ]


def two_column_page(rows=20):
    """A realistic page: text to the margins, a 40pt gutter at the centre."""
    return column(60.0, 400.0, rows) + column(440.0, 780.0, rows)


def test_finds_the_gutter_between_two_full_columns():
    gutter = find_gutter(two_column_page(), PAGE_WIDTH)
    assert gutter is not None
    assert 400.0 <= gutter.x <= 440.0
    assert gutter.width >= MIN_GUTTER_WIDTH


def test_margins_are_never_chosen_as_the_gutter():
    """The margins are wider empty strips than the real gutter.

    Left margin 60pt, right margin 62pt, gutter 40pt — so picking the
    widest strip alone would split at a margin and move the whole page to
    one side. What rules them out is that a margin leaves one side empty.
    """
    gutter = find_gutter(two_column_page(), PAGE_WIDTH)
    assert gutter is not None
    assert 400.0 <= gutter.x <= 440.0


def test_single_column_page_has_no_gutter():
    """A full-width paragraph must not be split: guessing would shred it."""
    assert find_gutter(column(60.0, 780.0, 20, per_row=12), PAGE_WIDTH) is None


def test_a_word_crossing_the_middle_blocks_the_gutter():
    words = two_column_page()
    words.append(Word("spanning", 100.0, 740.0, 400.0, 410.0))
    assert find_gutter(words, PAGE_WIDTH) is None


def test_page_number_alone_is_not_a_column():
    """Regression: a lone page number used to pass as a second column.

    The widest empty strip on a single-column page runs from the end of the
    text to the page number in the corner, and splitting there moved real
    text to the wrong side.
    """
    body = column(60.0, 400.0, 20)
    page_number = [Word("240", 760.0, 775.0, 560.0, 570.0)]
    assert find_gutter(body + page_number, PAGE_WIDTH) is None


def test_a_short_but_real_second_column_is_kept():
    """Counterpart to the test above: marginal references are a real column.

    Pages 49-50 of the Regimen carry a narrow right column of references
    that is only a few lines long. It must survive the furniture filter.
    """
    body = column(60.0, 380.0, 25)
    refs = column(600.0, 780.0, 2, per_row=3)
    gutter = find_gutter(body + refs, PAGE_WIDTH)
    assert gutter is not None
    assert 380.0 < gutter.x < 600.0


def test_empty_page_has_no_gutter():
    assert find_gutter([], PAGE_WIDTH) is None


def test_group_lines_keeps_words_and_orders_them():
    scrambled = [
        Word("world", 200.0, 240.0, 100.0, 110.0),
        Word("hello", 60.0, 100.0, 101.0, 111.0),
        Word("second", 60.0, 100.0, 300.0, 310.0),
    ]
    lines = group_lines(scrambled)
    assert [ln.text for ln in lines] == ["hello world", "second"]


@given(
    st.lists(
        st.tuples(
            st.floats(min_value=0, max_value=800),
            st.floats(min_value=1, max_value=60),
            st.floats(min_value=0, max_value=600),
        ),
        max_size=60,
    ),
    st.floats(min_value=100, max_value=700),
)
def test_assign_sides_never_loses_or_duplicates_a_word(boxes, gutter_x):
    """Every word must land on exactly one side, on the side it belongs to.

    Dropping a word would silently delete normative text; duplicating one
    would make the same sentence cite two different articles; and putting a
    word on the wrong side would file the decree text as its regulation.
    """
    words = [Word(f"w{i}", x, x + w, y, y + 10) for i, (x, w, y) in enumerate(boxes)]
    left, right = assign_sides(words, Gutter(x=gutter_x, width=20.0))

    assert len(left) + len(right) == len(words)
    assert not ({w.text for w in left} & {w.text for w in right})
    assert {w.text for w in left} | {w.text for w in right} == {w.text for w in words}

    assert all(w.x1 > gutter_x for w in right if w.x0 < gutter_x or w.x1 > gutter_x)
    for w in words:
        if w.x1 <= gutter_x:
            assert w in left
        elif w.x0 >= gutter_x:
            assert w in right


def test_unsplit_page_returns_every_word_on_the_left():
    """Callers that ignore `gutter` must still see the whole page."""
    words = column(60.0, 780.0, 5, per_row=12)
    page = split_words(words, PAGE_WIDTH, 1)
    assert not page.is_split
    assert page.right == ()
    assert sum(len(ln.words) for ln in page.left) == len(words)


# --- a grid is not a two-column page ------------------------------------

def salary_table(columns=5, rows=12):
    """A grid: several narrow columns with a gap between each pair."""
    words = []
    for c in range(columns):
        x0 = 60.0 + c * 150.0
        words += column(x0, x0 + 110.0, rows, per_row=1)
    return words


def test_a_grid_is_not_split_in_two():
    """The widest gap in a table is not a gutter.

    Splitting there returns two halves of a table that read as prose and
    are false — the exact damage the Manual suffered when its 11-column
    pages were flattened to one dimension.
    """
    words = salary_table()
    assert len(valid_gutters(words, PAGE_WIDTH)) >= MAX_COLUMN_GAPS
    assert find_gutter(words, PAGE_WIDTH) is None


def test_a_grid_is_labelled_so_a_caller_can_route_it():
    """Unsplit has two causes and a caller must not confuse them.

    A single column reads top to bottom; a grid does not. Reading a table
    linearly is what destroyed the Manual.
    """
    page = split_words(salary_table(), PAGE_WIDTH, 107)
    assert page.layout == "grid"
    assert not page.is_split


def test_nothing_is_lost_on_a_grid_page():
    words = salary_table()
    page = split_words(words, PAGE_WIDTH, 107)
    assert sum(len(ln.words) for ln in (*page.left, *page.right)) == len(words)


def test_two_gaps_still_count_as_a_two_column_page():
    """Measured: pages 2 and 178 of the Estatuto have two valid strips.

    One is a legend beside prose, the other prose beside a table. Both
    have a correct top-level split, so the grid guard must not take them.
    """
    words = column(60.0, 180.0, 20, per_row=1) + column(220.0, 380.0, 20, per_row=1)
    words += column(440.0, 780.0, 20)
    assert len(valid_gutters(words, PAGE_WIDTH)) == 2
    assert split_words(words, PAGE_WIDTH, 2).layout == "two-column"


def test_an_ordinary_page_keeps_its_layout_name():
    assert split_words(two_column_page(), PAGE_WIDTH, 9).layout == "two-column"
    assert split_words(column(60.0, 780.0, 20, per_row=12), PAGE_WIDTH, 1).layout == "single-column"


def test_a_letter_spaced_title_is_not_two_columns():
    """`A N E X O II` has gaps wide enough to look like a gutter.

    Splitting it yields `A N E` and `X O II`, and the annex heading stops
    matching anything — a segment boundary vanishes. A column is a stack
    of lines, so one line on a side rules the split out.
    """
    title = [
        Word(letter, 280.0 + i * 22.0, 280.0 + i * 22.0 + 11.0, 60.0, 72.0)
        for i, letter in enumerate(["A", "N", "E", "X", "O", "II"])
    ]
    assert find_gutter(title, PAGE_WIDTH) is None
    page = split_words(title, PAGE_WIDTH, 4)
    assert page.layout == "single-column"
    assert page.left[0].text == "A N E X O II"
