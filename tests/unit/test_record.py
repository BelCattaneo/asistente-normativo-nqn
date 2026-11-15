"""Tests for the record contract.

This is the boundary where reading stops and truth begins, so what
matters is what it refuses. A record that slips through malformed is
quoted to a school as if it were law.
"""

from datetime import date

import pytest
from pydantic import ValidationError

from rag.ingestion.record import Record, Source

REGIMEN = Source(
    norm="Decreto 1.429/73",
    document="Regimen.pdf",
    url="https://example.org/Regimen.pdf",
    harvested_on=date(2026, 11, 15),
    printed_page_offset=None,
)
MANUAL_II = REGIMEN.model_copy(update={"volume": "tomo II", "printed_page_offset": 65})
ESTATUTO = REGIMEN.model_copy(update={"printed_page_offset": 0})


def record(**overrides):
    base = {
        "source": REGIMEN,
        "article": 3,
        "inciso": "h",
        "nature": "norma",
        "text": "h) La licencia...",
        "regulation_status": "unregulated",
        "pdf_page": 9,
    }
    return Record(**{**base, **overrides})


# --- the two page numbers are not one field -----------------------------

def test_a_document_that_prints_no_page_numbers_reports_none():
    """The Regimen prints none on any of its 66 pages."""
    assert record(pdf_page=9).printed_page is None


def test_a_document_whose_sheets_agree_with_the_file():
    assert record(source=ESTATUTO, pdf_page=22).printed_page == 22


def test_a_volume_that_continues_the_numbering_of_the_previous_one():
    """The Manual's second volume runs 65 ahead: printed 114 is file 49."""
    assert record(source=MANUAL_II, pdf_page=49).printed_page == 114


def test_the_link_points_at_the_page_inside_the_file():
    """Not the printed one — a viewer counts from the first sheet."""
    assert record(source=MANUAL_II, pdf_page=49).link.endswith("#page=49")


# --- what the citation says ---------------------------------------------

def test_a_citation_omits_the_page_when_the_document_prints_none():
    assert record().citation == "Decreto 1.429/73 · Art. 3° inciso h)"


def test_a_citation_names_the_annex_and_the_printed_page():
    cited = record(source=ESTATUTO, annex="ANEXO II", pdf_page=9).citation
    assert cited == "Decreto 1.429/73 ANEXO II · Art. 3° inciso h), pág. 9"


def test_a_regulation_citation_says_so():
    """An answer resting on the regulation must not read as the decree."""
    cited = record(nature="reglamentacion", regulation_status="regulated").citation
    assert "(reglamentación)" in cited


# --- what it refuses ----------------------------------------------------

def test_an_inciso_outside_the_alphabet_is_refused():
    with pytest.raises(ValidationError):
        record(inciso="1")


@pytest.mark.parametrize("letter", ["ll", "ñ"])
def test_the_spanish_letters_the_decree_uses_are_accepted(letter):
    assert record(inciso=letter).inciso == letter


def test_an_article_number_must_be_positive():
    with pytest.raises(ValidationError):
        record(article=0)


def test_empty_text_is_refused():
    """A record with no text cites a passage that does not exist."""
    with pytest.raises(ValidationError):
        record(text="")


def test_a_regulation_record_without_regulation_is_refused():
    """`unregulated` says the decree adds nothing — it is not a text.

    Letting it through would quote the absence of regulation as if it
    were regulation.
    """
    with pytest.raises(ValidationError):
        record(nature="reglamentacion", regulation_status="unregulated")


def test_a_record_is_frozen():
    """Nothing downstream may edit a passage after it was validated."""
    with pytest.raises(ValidationError):
        record().article = 4
