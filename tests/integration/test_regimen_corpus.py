"""The Regimen parser against the real decree.

These pin the counts that were cross-checked by hand, so a change that
quietly starts losing provisions fails here rather than months later when
someone notices a licence is missing.
"""

from pathlib import Path

import pytest

from rag.ingestion.columns import split_document
from rag.ingestion.patterns import squash
from rag.ingestion.regimen import _normative_pages, parse_regimen

REGIMEN = Path("data/raw/RegimenLicenciasJustificacionesFranquicias.pdf")

#: `[!]` **La guarda es de módulo y antes era un fixture `autouse`.**
#: Un `autouse` es de **función**, y pytest construye los fixtures de
#: módulo primero: el que parsea el PDF levantaba `FileNotFoundError`
#: antes de que la guarda llegara a correr. Medido sobre un clon limpio:
#: **29 errores** en estos cinco archivos, donde el README promete que
#: «se saltean solos si falta el corpus». Un `skipif` de módulo se evalúa
#: al colectar, así que la ausencia del corpus vuelve a ser un salteo.
pytestmark = [
    pytest.mark.corpus,
    pytest.mark.skipif(
        not REGIMEN.exists(), reason=f"missing {REGIMEN.name} — run scripts/fetch_corpus.sh"
    ),
]


@pytest.fixture(scope="module")
def result():
    return parse_regimen(REGIMEN)


@pytest.fixture
def provisions(result):
    return result.provisions


def test_no_regulation_is_left_unattached(result):
    """All 60 blocks find their inciso. Anything else is a defect."""
    assert result.unpaired == []


def test_every_inciso_of_the_decree_is_a_record(provisions):
    """69 incisos, including the three written with Spanish letters.

    An earlier hand tally said 66 and so did this parser, which looked
    like confirmation and was not: both counted with an `[a-z]` alphabet
    and both missed `ll)` and `ñ)`. Two methods sharing an assumption
    agree about the assumption, not about the document.
    """
    assert sum(1 for p in provisions if p.inciso) == 69


def test_the_decree_body_runs_from_article_1_to_17(provisions):
    assert sorted({p.article for p in provisions}) == list(range(1, 18))


def test_incisos_per_article_match_the_decree(provisions):
    """Art. 3° runs to `ñ` and Art. 5° to `ll`; the rest stop inside a-k."""
    counts = {}
    for p in provisions:
        if p.inciso:
            counts[p.article] = counts.get(p.article, 0) + 1
    assert counts == {1: 2, 3: 16, 4: 5, 5: 14, 6: 11, 7: 11, 8: 7, 9: 3}


def test_the_incisos_written_with_spanish_letters_are_present(provisions):
    """`ll` and `ñ` are letters. Dropping them loses three provisions."""
    spanish = sorted(p.citation for p in provisions if p.inciso in ("ll", "ñ"))
    assert spanish == [
        "Art. 3° inciso ll)",
        "Art. 3° inciso ñ)",
        "Art. 5° inciso ll)",
    ]


def test_every_regulation_label_lands_on_a_record(provisions):
    """66 labels; 38 carry text and 28 say the inciso is unregulated."""
    regulated = sum(1 for p in provisions if p.regulation_status == "regulated")
    unregulated = sum(1 for p in provisions if p.regulation_status == "unregulated")
    assert regulated == 38
    assert unregulated == 28


def test_the_one_known_defect_is_flagged_and_only_that_one(provisions):
    flagged = [(p.citation, p.conflict) for p in provisions if p.conflict]
    assert len(flagged) == 1
    citation, conflict = flagged[0]
    assert citation == "Art. 3° inciso i)"
    assert "Art. 4°" in conflict


def test_no_provision_loses_the_half_that_sat_on_the_next_page(provisions):
    """Accounted to the character: nothing drops but the annex front matter.

    Each record joins its lines with one space, so the records hold the
    left column plus one space per join, minus the four title lines that
    precede the first article.
    """
    pages = _normative_pages(split_document(REGIMEN))
    lines = [squash(ln.text) for page in pages for ln in page.left if squash(ln.text)]

    kept = " ".join(p.text for p in provisions)
    dropped = [ln for ln in lines if ln not in kept]

    assert [ln[:12] for ln in dropped] == [
        "A N E X O II",
        "RÉGIMEN DE L",
        "(Decreto N° ",
        "R E G I M E ",
    ]
    joins = len(lines) - len(dropped) - len(provisions)
    assert sum(len(p.text) for p in provisions) == (
        sum(map(len, lines)) - sum(map(len, dropped)) + joins
    )


def test_page_furniture_never_leaks_into_a_record(provisions):
    """A running head inside an article would be quoted as if it were law."""
    for marker in ("SECRETARIA", "DIRECCION GENERAL", "R E G I M E N"):
        assert not [p.citation for p in provisions if marker in p.text]


def test_the_decree_becomes_citable_records(provisions):
    """One record per text, not per provision.

    The decree and its regulation are different legal texts, so each is
    its own citable passage; 86 provisions carry 38 regulations.
    """
    from datetime import date

    from rag.ingestion.record import Source

    source = Source(
        norm="Decreto 1.429/73",
        document=REGIMEN.name,
        url=f"https://www.neuquen.edu.ar/wp-content/uploads/2022/07/{REGIMEN.name}",
        harvested_on=date(2026, 11, 15),
        printed_page_offset=None,
        page_count=66,
    )
    records = [r for p in provisions for r in p.to_records(source, annex="ANEXO II")]

    assert sum(1 for r in records if r.nature == "norma") == 86
    assert sum(1 for r in records if r.nature == "reglamentacion") == 38

    flagged = [r for r in records if r.conflict]
    assert {r.citation for r in flagged} == {
        "Decreto 1.429/73 ANEXO II · Art. 3° inciso i)",
        "Decreto 1.429/73 ANEXO II · Art. 3° inciso i) (reglamentación)",
    }
