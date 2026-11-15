"""Tests for the Regimen parser.

The record is the unit of citation, so the failures that matter are the
ones that would make a citation false: text from one inciso filed under
another, a regulation attached to the wrong article, or a provision that
quietly loses the half of its text that sat on the next page.
"""

from rag.ingestion.columns import Line, PageColumns, Word
from rag.ingestion.regimen import Provision


def line(text, top):
    return Line((Word(text, 60.0, 400.0, top, top + 10.0),))


def page(number, left, right=(), gutter=object()):
    return PageColumns(number, tuple(left), tuple(right), gutter, "two-column")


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
