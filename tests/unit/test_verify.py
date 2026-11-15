"""Tests for the invariant checks.

The point of these checks is to fail loudly, so the tests that matter are
the ones proving a check does not stay quiet when it should speak — and
that a check which cannot run says so instead of passing.
"""

from rag.ingestion.columns import Line, PageColumns, Word
from rag.ingestion.verify import (
    ARTICLE_RE,
    Report,
    _ascending_runs,
    check_article_sequence,
    check_conservation,
    check_label_resolution,
)


def line(text, x0=60.0, top=100.0):
    return Line(tuple(Word(w, x0 + i * 30, x0 + i * 30 + 28, top, top + 10)
                      for i, w in enumerate(text.split())))


# --- the notation the two documents actually use -------------------------

def test_article_heading_matches_every_measured_notation():
    for text in (
        "Art. 3°- La licencia",          # Regimen, dominant
        "Art. 10- De acuerdo",           # Regimen, no degree sign
        "Artículo 1°- Facúltase",        # Regimen annex
        "Artículo 9.- Los docentes",     # Estatuto, dominant
        "Artículo 9°.- Déjase",          # Estatuto, degree and period
    ):
        assert ARTICLE_RE.match(text), text


def test_a_citation_is_not_a_heading():
    """A narrow column wraps citations onto the start of a line.

    `Art. 3°, inciso b)` is a reference inside a sentence. Counting it as
    a heading invents articles and makes the sequence check cry wolf.
    """
    for text in ("Art. 3°, inciso b), segundo párrafo", "Art. 6° y 7°, incisos a)"):
        assert not ARTICLE_RE.match(text), text


# --- the checks themselves ----------------------------------------------

def test_ascending_runs_split_on_a_decrease():
    """A decrease means a new numbering scope, not a gap."""
    runs = _ascending_runs([(1, 1), (1, 2), (2, 3), (3, 1), (3, 2)])
    assert [[n for _, n in r] for r in runs] == [[1, 2, 3], [1, 2]]


def test_article_sequence_reports_a_missing_article():
    report = Report()
    check_article_sequence([(5, 9), (5, 11)], report)
    assert len(report.findings) == 1
    assert "missing 10" in report.findings[0].detail


def test_article_sequence_accepts_a_consecutive_run():
    report = Report()
    check_article_sequence([(1, 1), (1, 2), (2, 3)], report)
    assert report.ok


def test_label_resolution_catches_an_inciso_that_does_not_exist():
    """The real defect in the Regimen: a regulation labelled Art. 4°

    sits next to inciso i) of Art. 3°, and Art. 4° has no inciso i).
    """
    report = Report()
    check_label_resolution({(4, "i")}, {3: {"h", "i"}, 4: {"a", "b"}}, report)
    assert len(report.findings) == 1
    assert "inciso not" in report.findings[0].detail


def test_label_resolution_catches_a_missing_article():
    report = Report()
    check_label_resolution({(99, "a")}, {3: {"a"}}, report)
    assert "article not found" in report.findings[0].detail


def test_label_resolution_accepts_a_label_that_resolves():
    report = Report()
    check_label_resolution({(3, "h")}, {3: {"h"}}, report)
    assert report.ok


def test_conservation_notices_a_lost_word():
    report = Report()
    original = [Word(f"w{i}", 60.0, 80.0, 100.0, 110.0) for i in range(5)]
    page = PageColumns(7, (line("w0 w1"),), (line("w2"),), None)
    check_conservation(page, original, report)
    assert len(report.findings) == 1
    assert report.findings[0].page == 7


def test_conservation_accepts_a_complete_page():
    report = Report()
    left, right = line("uno dos"), line("tres")
    original = [w for ln in (left, right) for w in ln.words]
    check_conservation(PageColumns(1, (left,), (right,), None), original, report)
    assert report.ok


# --- a clean report must not hide a check that never looked --------------

def test_a_skipped_check_is_not_a_pass():
    report = Report()
    report.skip("label_resolution", "no labels in this document")
    assert report.ok
    assert report.skipped == {"label_resolution": "no labels in this document"}
