"""Gutter detection against the real corpus.

These pin what was verified by eye on the rendered pages, so a future
change to the detector cannot quietly break either layout. They need the
PDFs, so they skip when the corpus has not been fetched.
"""

from pathlib import Path

import pytest

from rag.ingestion.columns import split_page

RAW = Path("data/raw")
REGIMEN = RAW / "RegimenLicenciasJustificacionesFranquicias.pdf"
ESTATUTO = RAW / "Estatuto-del-Docente-Ley-14473.pdf"

pytestmark = pytest.mark.corpus


@pytest.fixture(autouse=True)
def _require_corpus():
    missing = [p.name for p in (REGIMEN, ESTATUTO) if not p.exists()]
    if missing:
        pytest.skip(f"missing {', '.join(missing)} — run scripts/fetch_corpus.sh")


@pytest.mark.parametrize("pdf", [REGIMEN, ESTATUTO])
@pytest.mark.parametrize("page", [9, 10, 11])
def test_both_layouts_share_the_same_gutter(pdf, page):
    """Both documents are laid out at the same gutter, near the page centre."""
    gutter = split_page(pdf, page).gutter
    assert gutter is not None
    assert 400 <= gutter.x <= 445


def test_regimen_right_column_holds_the_regulation():
    """Side-by-side layout: the right column is the regulation, self-labelled."""
    page = split_page(REGIMEN, 9)
    assert page.right[0].text.startswith("Art. 3°- inciso h)")
    assert page.left[2].text.startswith("h) La licencia no podrá ser utilizada")


def test_regimen_carries_a_mislabelled_regulation():
    """Next to inciso i) of Art. 3°, the regulation is labelled Art. 4°.

    Pinned because it is why the parser pairs by vertical overlap and only
    cross-checks the label: trusting the label alone files this record
    under the wrong article.
    """
    page = split_page(REGIMEN, 9)
    labels = [ln.text for ln in page.right if ln.text.startswith("Art.")]
    assert any(ln.startswith("Art. 4°- inciso i)") for ln in labels)


def test_estatuto_columns_are_a_flow_not_a_pair():
    """The left column continues into the right one mid-sentence.

    Pinned because pairing these two columns, as the Regimen requires,
    would join unrelated halves of the same list.
    """
    page = split_page(ESTATUTO, 22)
    assert page.left[-1].text.endswith("Saavedra,")
    assert page.right[0].text.startswith("Salliqueló")


def test_regimen_verifies_with_only_the_known_defect():
    """Pins the baseline: one finding, and it is a defect in the source.

    If a parser change makes this number move, something either broke or
    got fixed, and either way a human should look.
    """
    from rag.ingestion.verify import verify_document

    report = verify_document(REGIMEN)
    assert report.counts["layout"] == "side-by-side"
    assert report.counts["two_column_pages"] == 58
    # 66 and not the 64 of before, because the verifier used to split a
    # page on its own: the fifteen pages whose heading crosses the gutter
    # came back as one column, and the labels in their right-hand column
    # were invisible to it. Both of the two it had been missing resolve,
    # which is why the findings below did not move.
    assert report.counts["regulation_labels"] == 66
    assert not report.skipped
    assert [f.detail for f in report.findings] == [
        "Art. 4° inciso i): article found, inciso not"
    ]


def test_estatuto_says_which_checks_could_not_run():
    """A clean report has to say what it did not look at.

    Two checks still cannot apply to a flow: the sequence of incisos
    piles up because each article is re-entered, and there are no
    regulation labels to resolve. The hierarchy, which the parser does
    supply, is checked rather than skipped.
    """
    from rag.ingestion.verify import verify_document

    report = verify_document(ESTATUTO)
    assert report.counts["layout"] == "flow"
    assert report.counts["main_norm"] == "L. 14.473"
    assert set(report.skipped) == {
        "inciso_sequence",
        "label_resolution",
        "grid_pages",
    }
    assert report.ok


def test_estatuto_salary_tables_are_recognised_as_grids():
    """Eight pages are salary tables and index listings, not prose.

    They used to be split in two at the widest gap, which produced two
    halves of a table. Now they are set aside for the table work in #13.
    """
    from rag.ingestion.columns import split_document

    grids = [p.number for p in split_document(ESTATUTO) if p.layout == "grid"]
    assert grids == [64, 107, 137, 138, 179, 201, 204, 228]


def test_regimen_annex_headings_survive_intact():
    """Page 4 is just `A N E X O II`, and it used to be split in half.

    The heading is a segment boundary: lose it and the articles of one
    annex are read as a continuation of the previous one.
    """
    from rag.ingestion.columns import split_page

    page = split_page(REGIMEN, 4)
    assert page.layout == "single-column"
    assert page.left[0].text == "A N E X O II"


def test_regimen_has_no_grid_pages():
    from rag.ingestion.columns import split_document

    assert not [p.number for p in split_document(REGIMEN) if p.layout == "grid"]
