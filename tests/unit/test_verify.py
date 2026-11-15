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
    check_articles_are_accounted_for,
    check_conservation,
    check_hierarchy,
    check_inciso_sequence,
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


def test_article_sequence_reports_a_repeated_article():
    """A repeat hides from a gap check because the run never decreases.

    It means a heading was counted twice, or a citation slipped past the
    heading pattern — both are defects worth a look.
    """
    report = Report()
    check_article_sequence([(3, 7), (3, 7)], report)
    assert len(report.findings) == 1
    assert "twice in a row" in report.findings[0].detail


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


def test_conservation_notices_a_word_lost_and_another_duplicated():
    """The count stays identical, which is why counting is not enough.

    A word landing on both sides of the gutter while another is dropped
    is the exact shape of a bad split, and a length comparison waves it
    through.
    """
    report = Report()
    kept = Word("a", 60.0, 80.0, 100.0, 110.0)
    dropped = Word("b", 90.0, 110.0, 100.0, 110.0)
    original = [kept, dropped]

    # `kept` ends up on both sides; `dropped` on neither. Two in, two out.
    page = PageColumns(1, (Line((kept,)),), (Line((kept,)),), None)
    check_conservation(page, original, report)

    assert len(report.findings) == 1
    assert "2 words in, 2 out" in report.findings[0].detail
    assert "1 lost" in report.findings[0].detail
    assert "1 duplicated" in report.findings[0].detail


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

def test_ok_means_no_findings_and_says_nothing_about_coverage():
    """`ok` is not "the document is fine" — it is "nothing was found".

    A report that skipped every check is still `ok`, which is why the
    renderer prints the skips rather than letting a caller read `ok` as a
    clean bill of health.
    """
    report = Report()
    report.skip("label_resolution", "no labels in this document")
    report.skip("article_sequence", "nothing normative to check")
    assert report.ok
    assert len(report.skipped) == 2


def test_an_excerpt_inciso_must_not_resolve_a_label():
    """Each annex restarts at Art. 1, so article numbers collide.

    Art. 6 exists in two annexes of the Regimen. If the incisos of both
    were merged, a label could resolve against an inciso belonging to a
    different law, and the check would pass when it should speak.
    """
    report = Report()
    normative_only = {6: {"a", "b"}}
    check_label_resolution({(6, "f")}, normative_only, report)
    assert len(report.findings) == 1
    assert "inciso not" in report.findings[0].detail


def test_inciso_sequence_reports_a_gap():
    """A missing inciso is a whole provision absent with nothing to announce it."""
    report = Report()
    check_inciso_sequence({6: ["a", "b", "d"]}, report)
    assert len(report.findings) == 1
    assert "missing c" in report.findings[0].detail


def test_inciso_sequence_accepts_a_complete_run():
    """The real Art. 3°: sixteen incisos ending in `ñ`."""
    report = Report()
    found = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "ll", "m", "n", "ñ"]
    check_inciso_sequence({3: found}, report)
    assert report.ok


def test_a_run_of_latin_letters_alone_is_a_gap_in_spanish():
    """`...k, l, m` skips `ll`, which is a letter and may be a provision."""
    report = Report()
    check_inciso_sequence({3: list("abcdefghijklmn")}, report)
    assert "missing ll" in report.findings[0].detail


def test_inciso_sequence_reports_a_repeat():
    report = Report()
    check_inciso_sequence({8: ["a", "b", "b"]}, report)
    assert "repeated" in report.findings[0].detail


def test_inciso_sequence_does_not_run_off_the_alphabet():
    """More incisos than letters is the finding, not a reason to emit `{|}~`.

    It only happens when the same article was entered several times, so
    the honest report is that the count is impossible.
    """
    report = Report()
    check_inciso_sequence({7: list("abc") * 20}, report)
    assert len(report.findings) == 1
    assert "more than the alphabet holds" in report.findings[0].detail
    assert "{" not in report.findings[0].detail


# --- the hierarchy of a compilation --------------------------------------

def test_a_gap_in_the_chapters_is_reported():
    """Every article under an unrecognised heading inherits the wrong place."""
    report = Report()
    check_hierarchy([("capítulo", "I"), ("capítulo", "II"), ("capítulo", "IV")], report)
    assert "missing 3" in report.findings[0].detail


def test_consecutive_chapters_pass():
    report = Report()
    check_hierarchy([("capítulo", n) for n in ("I", "II", "III", "IV", "V")], report)
    assert report.ok


def test_titles_and_chapters_are_counted_separately():
    """They number independently; mixing them invents gaps in both."""
    report = Report()
    check_hierarchy([("título", "I"), ("capítulo", "I"), ("capítulo", "II")], report)
    assert report.ok


def test_a_numeral_that_cannot_be_read_is_reported():
    report = Report()
    check_hierarchy([("capítulo", "XQ")], report)
    assert "not a roman numeral" in report.findings[0].detail


def test_an_article_absent_from_every_norm_is_reported():
    """Missing from the main law is normal — it was amended.

    Missing from all of them is a provision the corpus lacks.
    """
    report = Report()
    amended = {"L. 14.473": {1, 2, 4}, "L. 19.464": {3}}
    check_articles_are_accounted_for(amended, "L. 14.473", report)
    assert report.ok

    report = Report()
    check_articles_are_accounted_for({"L. 14.473": {1, 2, 4}}, "L. 14.473", report)
    assert "3 appear under no norm" in report.findings[0].detail


def test_hierarchy_out_of_order_says_so():
    """`run 1..2 in 3 steps` described nothing a reader could act on."""
    report = Report()
    check_hierarchy([("capítulo", n) for n in ("I", "III", "II")], report)
    assert "out of order" in report.findings[0].detail
