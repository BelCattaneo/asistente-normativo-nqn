"""The EPCAPP parser against the real file.

Pins what the document actually holds, because every number here was a
surprise: 160 articles and not the 173 headings a naive read finds, an
appendix of decrees that restart their numbering, and two chapter
numerals the statute misprints.
"""

from pathlib import Path

import pytest

from rag.ingestion.epcapp import parse_epcapp

EPCAPP = Path("data/raw/rrhh/EPCAPP-1.pdf")

#: `[!]` **La guarda es de módulo y antes era un fixture `autouse`.**
#: Un `autouse` es de **función**, y pytest construye los fixtures de
#: módulo primero: el que parsea el PDF levantaba `FileNotFoundError`
#: antes de que la guarda llegara a correr. Medido sobre un clon limpio:
#: **29 errores** en estos cinco archivos, donde el README promete que
#: «se saltean solos si falta el corpus». Un `skipif` de módulo se evalúa
#: al colectar, así que la ausencia del corpus vuelve a ser un salteo.
pytestmark = [
    pytest.mark.corpus,
    pytest.mark.skipif(not EPCAPP.exists(), reason=f"missing {EPCAPP.name} — run `cli harvest`"),
]


@pytest.fixture(scope="module")
def reading():
    return parse_epcapp(EPCAPP)


def test_it_reads_one_hundred_and_sixty_articles_with_no_gap(reading):
    """A naive read finds 173 headings for 160 numbers, because the

    appended decrees restart at 1. A complete run with no repeats is the
    evidence that the boundary held.
    """
    numbers = [article.number for article in reading.articles]
    assert numbers == sorted(numbers), "the statute is read in order"
    assert sorted(set(numbers)) == list(range(1, 161))
    assert len(numbers) == 160, "no article read twice"


def test_the_appendix_starts_where_the_decrees_do(reading):
    """Four pages of regulation left unread, and said so rather than

    silently dropped: they are separate norms with their own numbering.
    """
    assert reading.appendix_from == 25


def test_it_reports_the_three_defects_of_the_source(reading):
    """Two misprinted chapter numerals and one title the index gets wrong.

    Each corrupts a different field, and all three are the document
    disagreeing with itself rather than the parser guessing. Counted by
    shape and no longer by length: reading the chapter on licences by
    inciso added two reports that are **decisions** and not defects —
    what was left whole, and what was not read as an item — and a
    total that mixes the two says nothing about either.
    """
    assert any("CAPITULO IV" in r and "V (DERECHOS)" in r for r in reading.repairs)
    assert any("CAPITULO VII" in r and "VIII (EGRESO)" in r for r in reading.repairs)
    assert any("'INGRESO'" in r and "'EGRESO'" in r for r in reading.repairs)


def test_what_the_inciso_split_declined_to_read_is_reported(reading):
    """Both halves of the decision, on the real file. The split is

    confined to `CAPITULO VI` —15 articles enumerate outside it and
    keep their items in their own text— and inside it 11 inciso-shaped
    lines are section titles of the chapter rather than items of the
    article above them.
    """
    assert any("15 articles enumerate incisos outside CAPITULO VI" in r for r in reading.repairs)
    assert any("11 inciso-shaped lines are section titles" in r for r in reading.repairs)


def test_the_six_licences_of_article_seventy_eight_are_six_records(reading):
    """The article the Manual cites item by item —`Art. 78 Inc. a)` …

    `Inc. f`— and the reason this parser was rewritten: while it was one
    record its six sheets grounded in one node, and the ficha the
    directivo received had 2 of its 12 columns filled.
    """
    article = next(a for a in reading.articles if a.number == 78)
    assert [i.letter for i in article.incisos] == ["a", "b", "c", "d", "e", "f"]
    assert article.incisos[0].passage == "Por Matrimonio\na) Del agente: diez (10) días;"
    assert "diez (10) días" not in article.text, "the lead announces the items, it is not them"


def test_the_licences_chapter_holds_the_articles_the_manual_cites(reading):
    """The 24 general sheets cite articles 42 to 80; the ones that are

    really the statute's land in `CAPITULO VI`, which is what lets the
    one belonging to the Ley 1159 be told apart.
    """
    licences = {a.number for a in reading.articles if a.capitulo == "VI"}
    assert licences == set(range(51, 109))
    cited = {52, 53, 54, 58, 60, 62, 65, 73, 76, 78, 80}
    assert cited <= licences
    assert 42 not in licences, "the Ley 1159's article is not one of the licences"


def test_the_chapter_titles_come_out_right(reading):
    """Including the one the body never prints."""
    titles = {a.capitulo: a.capitulo_title for a in reading.articles}
    assert titles["VI"] == "LICENCIAS"
    assert titles["III"] == "INGRESO", "the body's, not the index's EGRESO"
    assert titles["V"] == "DERECHOS", "the chapter the body never announces"


def test_every_licence_article_says_which_licence_it_is_under(reading):
    """`Artículo 53°.- El término de la licencia anual será:` never says

    «vacaciones», so without the heading it cannot be retrieved by
    anyone asking about vacaciones.
    """
    licences = [a for a in reading.articles if a.capitulo == "VI"]
    without = [a.number for a in licences if not a.topic]
    assert len(without) <= 1, f"articles with no licence heading: {without}"
    assert any(a.topic == "LICENCIA POR VACACIONES (ORDINARIA)" for a in licences)
