"""Tests for gutter detection and column assignment.

The gutter detector is the piece both parsers share, so a silent mistake
here corrupts every downstream record. These tests pin the two failure
modes that matter: inventing a split on a single-column page, and losing
or duplicating a word while assigning sides.
"""

from hypothesis import given
from hypothesis import strategies as st

from rag.ingestion.columns import (
    MIN_GUTTER_WIDTH,
    Gutter,
    Word,
    assign_sides,
    find_gutter,
    group_lines,
)

PAGE_WIDTH = 842.0


def row(texts, x_start, width=40.0, gap=5.0, top=100.0):
    """Lay words out left to right from x_start."""
    out, x = [], x_start
    for t in texts:
        out.append(Word(t, x, x + width, top, top + 10))
        x += width + gap
    return out


def test_finds_the_gutter_between_two_columns():
    words = row(["a", "b", "c"], 60.0) + row(["d", "e", "f"], 460.0)
    gutter = find_gutter(words, PAGE_WIDTH)
    assert gutter is not None
    # The empty strip runs from the end of the left column to the start of
    # the right one, so its centre sits between them.
    assert 190.0 < gutter.x < 460.0
    assert gutter.width >= MIN_GUTTER_WIDTH


def test_single_column_page_has_no_gutter():
    """A full-width paragraph must not be split: guessing would shred it."""
    words = [Word(f"w{i}", 60.0 + i * 20, 60.0 + i * 20 + 18, 100.0, 110.0) for i in range(35)]
    assert find_gutter(words, PAGE_WIDTH) is None


def test_a_word_crossing_the_middle_blocks_the_gutter():
    words = row(["a"], 60.0) + row(["b"], 700.0)
    wide = Word("spanning", 100.0, 740.0, 200.0, 210.0)
    assert find_gutter(words + [wide], PAGE_WIDTH) is None


def test_margins_are_not_mistaken_for_the_gutter():
    """Both margins are empty strips and wider than the real gutter."""
    words = row(["a", "b"], 300.0) + row(["c", "d"], 500.0)
    gutter = find_gutter(words, PAGE_WIDTH)
    assert gutter is not None
    assert 380.0 < gutter.x < 500.0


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
    """Every word must land on exactly one side.

    Dropping a word would silently delete normative text, and duplicating
    one would make the same sentence cite two different articles.
    """
    words = [Word(f"w{i}", x, x + w, y, y + 10) for i, (x, w, y) in enumerate(boxes)]
    left, right = assign_sides(words, Gutter(x=gutter_x, width=20.0))
    assert len(left) + len(right) == len(words)
    assert {w.text for w in left} | {w.text for w in right} == {w.text for w in words}
    assert not ({w.text for w in left} & {w.text for w in right})
