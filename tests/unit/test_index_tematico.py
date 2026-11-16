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


# --- the two escalafones are not interchangeable ------------------------

def docente_sheets(volume, page):
    """Volume I from page 45 is the docente part; volume II from 46, the general."""
    if volume == "tomo I":
        return "Docente" if page >= 45 else None
    return "General" if page >= 46 else "Docente"


def test_an_entry_does_not_claim_the_other_escalafon_sheet():
    """Both sections print the same titles, so the title alone pairs them wrong.

    Sending an agent of the escalafón general to the docente sheet is
    the one thing this index exists to stop.
    """
    found = contrast(
        [entry("Licencia por maternidad", escalafon="General")],
        {("tomo I", 64): "LICENCIA POR MATERNIDAD", ("tomo II", 58): "LICENCIA POR MATERNIDAD"},
        docente_sheets,
    )
    assert {(m.volume, m.page) for m in found.matched} == {("tomo II", 58)}


def test_a_sheet_set_aside_is_reported_not_dropped():
    """And the sheet it was claiming goes back to being unclaimed.

    Filtering outside the contrast left three sheets orphaned with
    nothing saying so, because the unclaimed list was already computed.
    """
    found = contrast(
        [entry("Licencia por maternidad", escalafon="General")],
        {("tomo I", 64): "LICENCIA POR MATERNIDAD", ("tomo II", 58): "LICENCIA POR MATERNIDAD"},
        docente_sheets,
    )
    assert [(m.volume, m.page) for m in found.other_escalafon] == [("tomo I", 64)]
    assert found.unlisted_pages == (("tomo I", 64),)


def test_an_entry_whose_only_sheet_is_the_other_escalafon_lands_nowhere():
    """It is a promise the Manual does not keep for that escalafón."""
    found = contrast(
        [entry("Licencia por maternidad", escalafon="General")],
        {("tomo I", 64): "LICENCIA POR MATERNIDAD"},
        docente_sheets,
    )
    assert not found.matched
    assert [e.name for e in found.missing_table] == ["Licencia por maternidad"]


def test_an_entry_for_both_escalafones_claims_either_sheet():
    found = contrast(
        [entry("Licencia especial deportiva", escalafon="Ambos")],
        {
            ("tomo I", 43): "LICENCIA ESPECIAL DEPORTIVA",
            ("tomo II", 58): "LICENCIA ESPECIAL DEPORTIVA",
        },
        docente_sheets,
    )
    assert len(found.matched) == 2


def test_a_sheet_in_the_common_part_serves_both():
    """Before either specific section opens, the Manual documents both."""
    found = contrast(
        [entry("Licencia ordinaria", escalafon="General")],
        {("tomo I", 20): "LICENCIA ORDINARIA PARA DESCANSO ANUAL"},
        docente_sheets,
    )
    assert len(found.matched) == 1


def test_two_entries_of_one_escalafon_on_a_sheet_are_reported():
    """The index wraps its long lines and the OCR makes the tail an entry.

    A sheet serving the docente and the general entry of one licence is
    legitimate; two of the same escalafón is a fragment.
    """
    found = contrast(
        [entry("Licencia por razones particulares"), entry("Po razones particulares")],
        {("tomo II", 2): "LICENCIA POR RAZONES PARTICULARES"},
        docente_sheets,
    )
    assert found.contested == (("tomo II", 2),)
