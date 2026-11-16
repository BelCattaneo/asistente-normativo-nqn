"""Tests for the thematic index, the corpus's only ground truth.

What it must not do is report a mismatch that is its own fault. Two ways
that happens: trusting the printed page number, which does not keep a
constant distance from the file's, and treating a wrapped line as a
licence of its own.
"""

from rag.ingestion.index_tematico import Entry, contrast, title_words


def entry(name, page=None, escalafon="Docente"):
    return Entry(name=name, escalafon=escalafon, printed_page=page)


def test_a_title_keeps_only_what_tells_licences_apart():
    """`LICENCIA` and `POR` distinguish nothing: every title has them."""
    assert title_words("LICENCIA POR MATERNIDAD") == {"maternidad"}
    assert "licencia" not in title_words("Licencia por adopción")


def test_accents_do_not_stop_a_match():
    """The index and the page are two readings of the same scan."""
    assert title_words("adopción") == title_words("ADOPCION")


def test_an_entry_matches_the_page_that_documents_it():
    found = contrast(
        [entry("Licencia por maternidad")],
        {("tomo II", 58): "LICENCIA POR MATERNIDAD"},
    )
    assert len(found.matched) == 1
    assert not found.missing_table


def test_a_single_distinguishing_word_is_enough():
    """`maternidad` is the only word left once the shared ones go.

    Asking for two leaves it unmatched against the page that says
    exactly that, and reports a gap the corpus does not have.
    """
    found = contrast([entry("Licencia por adopción")], {("tomo II", 59): "LICENCIA POR ADOPCION"})
    assert len(found.matched) == 1


def test_a_page_the_index_does_not_list_is_reported():
    """A licence the index fails to catalogue is worth knowing about."""
    found = contrast([], {("tomo I", 43): "LICENCIA ESPECIAL DEPORTIVA"})
    assert found.unlisted_pages == (("tomo I", 43),)


def test_an_entry_with_no_page_is_matched_by_name_anyway():
    """The page is a second opinion, not the key.

    Volume II's printed numbering drifts from the file's, so arithmetic
    on it produces mismatches that belong to the mapping rather than to
    the corpus.
    """
    found = contrast(
        [entry("Licencia por vacaciones (Ordinaria)", page=None)],
        {("tomo II", 49): "LICENCIA POR VACACIONES (ORDINARIA)"},
    )
    assert len(found.matched) == 1


def test_the_best_page_wins_not_the_first_one_found():
    """`MATERNIDAD Y ADOPCION` shares every word the entry has.

    Taking whichever came first in the file pairs the entry with that
    page instead of the one that names only it, and then reports the
    right page as a licence the index does not list.
    """
    found = contrast(
        [entry("Licencia por maternidad")],
        {
            ("tomo II", 9): "LICENCIA POR MATERNIDAD Y ADOPCION",
            ("tomo II", 58): "LICENCIA POR MATERNIDAD",
        },
    )
    assert found.unlisted_pages == (("tomo II", 9),)


def test_a_page_is_claimed_by_one_entry_only():
    """Two entries naming the same thing must not both take one page."""
    found = contrast(
        [entry("Licencia por maternidad"), entry("Licencia por maternidad")],
        {("tomo II", 58): "LICENCIA POR MATERNIDAD"},
    )
    assert len(found.matched) + len(found.missing_table) == 2


# --- the pairing is the edge, so it has to come back ---------------------

def test_the_match_says_which_page_it_landed_on():
    """It used to record only that an entry had found one.

    The pairing is what the contrast is for: it is the edge from the
    licence the index names to the sheet that documents it.
    """
    found = contrast(
        [entry("Licencia por maternidad")],
        {("tomo II", 58): "LICENCIA POR MATERNIDAD"},
    )
    assert (found.matched[0].volume, found.matched[0].page) == ("tomo II", 58)
    assert found.matched[0].entry.name == "Licencia por maternidad"


def test_an_entry_claims_every_sheet_that_documents_it():
    """The Manual prints the same licence once per region and escalafón.

    Measured: 15 titles occupy 34 sheets. Keeping one made the other
    three look like sheets the index forgot.
    """
    found = contrast(
        [entry("Licencia por accidente de trabajo")],
        {
            ("tomo I", 60): "LICENCIA POR ACCIDENTE DE TRABAJO",
            ("tomo I", 61): "LICENCIA POR ACCIDENTE DE TRABAJO",
            ("tomo II", 54): "LICENCIA POR ACCIDENTE DE TRABAJO",
        },
    )
    assert {(m.volume, m.page) for m in found.matched} == {
        ("tomo I", 60), ("tomo I", 61), ("tomo II", 54)
    }
    assert not found.unlisted_pages


def test_a_sheet_that_fits_worse_is_still_left_out():
    """`MATERNIDAD Y ADOPCION` shares every word `maternidad` has.

    Claiming every sheet must not become claiming every sheet that
    merely fits: the worse one scores strictly lower and stays out.
    """
    found = contrast(
        [entry("Licencia por maternidad")],
        {
            ("tomo II", 58): "LICENCIA POR MATERNIDAD",
            ("tomo II", 59): "LICENCIA POR MATERNIDAD Y ADOPCION",
        },
    )
    assert {(m.volume, m.page) for m in found.matched} == {("tomo II", 58)}
    assert found.unlisted_pages == (("tomo II", 59),)
