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
