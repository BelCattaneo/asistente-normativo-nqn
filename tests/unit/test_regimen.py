"""Tests for the Regimen parser.

The record is the unit of citation, so the failures that matter are the
ones that would make a citation false: text from one inciso filed under
another, a regulation attached to the wrong article, or a provision that
quietly loses the half of its text that sat on the next page.
"""

from rag.ingestion.columns import Gutter, Line, PageColumns, Word
from rag.ingestion.regimen import Provision, parse_pages

GUTTER = Gutter(x=420.0, width=16.0)


def line(text, top, x0=60.0):
    return Line((Word(text, x0, x0 + 300.0, top, top + 10.0),))


def page(number, left, right=()):
    """A two-column page. `left` is the decree, `right` its regulation."""
    return PageColumns(number, tuple(left), tuple(right), GUTTER, "two-column")


def label(text, top):
    """A regulation label. Its presence is what marks a segment normative."""
    return line(text, top, x0=440.0)


# --- what a record claims -----------------------------------------------

def test_citation_names_the_inciso():
    assert Provision(3, "h", "...", 9).citation == "Art. 3° inciso h)"


def test_citation_of_an_article_without_inciso():
    assert Provision(1, None, "...", 5).citation == "Art. 1°"


def test_no_conflict_when_label_and_position_agree():
    p = Provision(3, "h", "...", 9, label_article=3, label_inciso="h")
    assert p.conflict is None


def test_conflict_when_the_label_names_another_article():
    """The real defect: beside inciso i) of Art. 3° sits a regulation

    labelled `Art. 4°- inciso i)`, and Art. 4° has no inciso i). Picking
    either side in silence is what the record must not do.
    """
    p = Provision(3, "i", "...", 9, label_article=4, label_inciso="i")
    assert p.conflict is not None
    assert "Art. 4°" in p.conflict


def test_conflict_when_the_label_names_another_inciso():
    p = Provision(3, "h", "...", 9, label_article=3, label_inciso="k")
    assert p.conflict is not None


def test_an_unpaired_provision_claims_no_conflict():
    """No label is not a disagreement — it is an absence."""
    assert Provision(3, "h", "...", 9).conflict is None


# --- the three states of regulation -------------------------------------

def test_unregulated_is_an_answer_not_a_missing_value():
    """`Sin reglamentación` says nothing further applies.

    That is a different thing to tell a school than "we could not find
    it", so the two cannot collapse into `regulation is None`.
    """
    stated = Provision(3, "h", "...", 9, regulation_status="unregulated")
    unknown = Provision(3, "h", "...", 9, regulation_status="unpaired")
    assert stated.regulation is None
    assert unknown.regulation is None
    assert stated.regulation_status != unknown.regulation_status


# --- the parsing itself -------------------------------------------------

def test_an_inciso_keeps_the_text_that_sat_on_the_next_page():
    """The half on page 10 belongs to the inciso that opened on page 9.

    Losing it would leave a provision that reads as complete and is not,
    which is worse than losing it visibly.
    """
    result = parse_pages([
        page(
            9,
            [line("Art. 3°- La licencia", 100.0), line("h) Primera parte", 200.0)],
            [label("Art. 3°- inciso h) Sin reglamentación.", 200.0)],
        ),
        page(10, [line("y su continuación.", 100.0)]),
    ])
    inciso = [p for p in result.provisions if p.inciso == "h"][0]
    assert inciso.text == "h) Primera parte y su continuación."
    assert inciso.page == 9


def test_a_regulation_attaches_to_the_inciso_on_its_line():
    result = parse_pages([
        page(
            9,
            [line("Art. 3°- Texto", 100.0), line("h) Norma del inciso", 200.0)],
            [label("Art. 3°- inciso h) Su reglamentación.", 200.2)],
        )
    ])
    inciso = [p for p in result.provisions if p.inciso == "h"][0]
    assert inciso.regulation_status == "regulated"
    assert "Su reglamentación" in inciso.regulation
    assert not result.unpaired


def test_sin_reglamentacion_is_recorded_as_such():
    result = parse_pages([
        page(
            9,
            [line("Art. 3°- Texto", 100.0), line("h) Norma", 200.0)],
            [label("Art. 3°- inciso h) Sin reglamentación.", 200.0)],
        )
    ])
    inciso = [p for p in result.provisions if p.inciso == "h"][0]
    assert inciso.regulation_status == "unregulated"
    assert inciso.regulation is None


def test_a_regulation_with_no_inciso_beside_it_is_reported_not_dropped():
    """Regulation text that attaches nowhere must not vanish.

    Dropping it removes law from the corpus with nothing to say so —
    the failure we refused to accept from an off-the-shelf parser.
    """
    result = parse_pages([
        page(
            9,
            [line("Art. 3°- Sólo el artículo", 100.0)],
            [label("Art. 3°- inciso h) Huérfana.", 600.0)],
        )
    ])
    assert result.unpaired == ["Art. 3°- inciso h) Huérfana."]


def test_two_regulations_claiming_one_inciso_do_not_overwrite():
    """The second must not silently replace the first."""
    result = parse_pages([
        page(
            9,
            [line("Art. 3°- Texto", 100.0), line("h) Norma", 200.0)],
            [
                label("Art. 3°- inciso h) Primera.", 200.0),
                label("Art. 3°- inciso h) Segunda.", 200.1),
            ],
        )
    ])
    inciso = [p for p in result.provisions if p.inciso == "h"][0]
    assert "Primera" in inciso.regulation
    assert result.unpaired == ["Art. 3°- inciso h) Segunda."]


def test_only_the_annex_carrying_labels_is_parsed():
    """ANEXO I approves the decree; ANEXO II is the decree.

    An annex of excerpts has articles too, and reading them as if they
    were the Regimen files another law's text under its articles.
    """
    result = parse_pages([
        page(1, [line("A N E X O I", 40.0), line("Art. 1°- De la resolución", 100.0)]),
        page(
            2,
            [line("A N E X O II", 40.0), line("Art. 1°- Del régimen", 100.0),
             line("a) Su inciso", 200.0)],
            [label("Art. 1°- inciso a) Sin reglamentación.", 200.0)],
        ),
    ])
    assert [p.text for p in result.provisions if p.inciso is None] == ["Art. 1°- Del régimen"]


def test_an_inciso_before_any_article_is_not_invented():
    """Without an article in scope there is nothing to file it under."""
    result = parse_pages([
        page(9, [line("h) Suelto", 100.0)], [label("Art. 3°- inciso h) Algo.", 200.0)])
    ])
    assert result.provisions == []
    # The regulation had nowhere to go either, and says so.
    assert result.unpaired == ["Art. 3°- inciso h) Algo."]
