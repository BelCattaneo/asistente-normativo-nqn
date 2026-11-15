"""Tests for the Estatuto parser.

Its two columns are a flow, not a pair, and it is a compilation rather
than one law. Both are easy to get wrong in ways that read as correct:
pairing joins halves of one sentence, and ignoring the norm marker quotes
an amended article as if it were the original.
"""

from rag.ingestion.columns import Gutter, Line, PageColumns, Word
from rag.ingestion.estatuto import UNMARKED, parse_articles, read_flow

GUTTER = Gutter(x=420.0, width=35.0)


def line(text, top, x0=60.0):
    return Line((Word(text, x0, x0 + 300.0, top, top + 10.0),))


def page(number, left, right=(), layout="two-column"):
    return PageColumns(number, tuple(left), tuple(right), GUTTER, layout)


def test_the_flow_reads_the_left_column_before_the_right():
    """The left column continues into the right one, mid-sentence."""
    flow = read_flow([page(22, [line("…Puán, Saavedra,", 100.0)],
                           [line("Salliqueló, San Cayetano…", 60.0)])])
    assert [text for _, text in flow] == ["…Puán, Saavedra,", "Salliqueló, San Cayetano…"]


def test_a_grid_page_is_left_out_of_the_flow():
    """A salary table has no reading order.

    The `Artículo N.-` that falls out of one flattened is an accident of
    the layout, and counting it files a column of figures as an article.
    """
    flow = read_flow([page(107, [line("Artículo 5.- CARGO Asig Dedic", 100.0)], layout="grid")])
    assert flow == []


def test_an_article_records_the_norm_that_gives_it_its_text():
    heading = line("Artículo 9°.- L. 19.464- En el Ministerio", 100.0)
    articles = parse_articles([page(20, [heading])])
    assert articles[0].norm == "L. 19.464"
    assert articles[0].text == "En el Ministerio"


def test_the_marker_is_not_part_of_the_article_text():
    """Leaving it in makes every passage open by quoting its own citation."""
    heading = line("Artículo 1°.- L. 14.473- Se considera docente", 100.0)
    articles = parse_articles([page(4, [heading])])
    assert articles[0].text == "Se considera docente"


def test_inline_regulation_is_not_an_article_of_the_decree():
    """`Artículo 5°.- D. 8.188/59- ...` is article 5's regulation.

    Opening a record for it files the regulation as a law of its own and
    leaves article 5 looking unregulated.
    """
    articles = parse_articles([
        page(7, [
            line("Artículo 5°.- L. 14.473- El ingreso", 100.0),
            line("Artículo 5°.- D. 8.188/59- Sin reglamentación.", 200.0),
        ])
    ])
    assert len(articles) == 1
    assert articles[0].norm == "L. 14.473"
    assert articles[0].regulation == ("Sin reglamentación.",)


def test_numbered_regulation_items_are_kept_apart():
    articles = parse_articles([
        page(5, [
            line("Artículo 2°.- L. 14.473- La presente ley", 100.0),
            line("Artículo 2°.- Reglamentación:", 200.0),
            line("I.- D. 8.188/59- Primero", 300.0),
            line("II.- D. 8.188/59- Segundo", 400.0),
        ])
    ])
    assert articles[0].regulation == ("D. 8.188/59- Primero", "D. 8.188/59- Segundo")


def test_a_heading_without_a_marker_still_opens_an_article():
    """Otherwise its text is appended to the article before it.

    That is how one provision ends up quoted as part of another — and
    `Artículo 167°- Derogado` would vanish rather than say so.
    """
    articles = parse_articles([
        page(205, [
            line("Artículo 166°.- L. 14.473- Texto del 166", 100.0),
            line("Artículo 167°- Derogado (L. 18.037).", 200.0),
        ])
    ])
    assert [a.number for a in articles] == [166, 167]
    assert articles[1].norm == UNMARKED
    assert "Derogado" in articles[1].text
    assert "Derogado" not in articles[0].text


def test_the_hierarchy_is_carried_on_each_article():
    articles = parse_articles([
        page(4, [
            line("TITULO I", 50.0),
            line("CAPITULO II", 80.0),
            line("Artículo 3°.- L. 14.473- El personal", 100.0),
        ])
    ])
    assert (articles[0].title, articles[0].chapter) == ("I", "II")


def test_a_letter_spaced_heading_is_still_a_title():
    """The document prints `T I T U L O I I`, numeral included."""
    articles = parse_articles([
        page(74, [
            line("T I T U L O I I", 50.0),
            line("Artículo 60°.- L. 14.473- Texto", 100.0),
        ])
    ])
    assert articles[0].title == "II"


def test_an_article_is_cited_under_its_own_norm():
    """The Estatuto is a compilation: article 9° is governed by L. 19.464.

    Citing it as Ley 14.473 — the document's main norm — states law that
    is not in force.
    """
    from rag.ingestion import sources

    heading = line("Artículo 9°.- L. 19.464- En el Ministerio", 100.0)
    articles = parse_articles([page(20, [heading])])
    record = articles[0].to_records(sources.ESTATUTO)[0]
    assert record.citation.startswith("L. 19.464")


def test_an_unmarked_article_says_so_without_claiming_a_norm():
    """An absence is not a contradiction, so it does not go in `conflict`.

    121 records are unmarked; routing them through the same field would
    bury the one place where the source really disagrees with itself.
    """
    from rag.ingestion import sources

    articles = parse_articles([page(3, [line("Artículo 2°.- Modifícase el decreto", 100.0)])])
    record = articles[0].to_records(sources.ESTATUTO)[0]
    assert record.norm_declared is False
    assert record.conflict is None
    assert "norma no declarada" in record.citation


def test_the_hierarchy_travels_with_the_record():
    """A chapter is not an annex, and the título was being dropped."""
    from rag.ingestion import sources

    articles = parse_articles([
        page(20, [
            line("TITULO I", 40.0),
            line("CAPITULO V", 60.0),
            line("Artículo 9°.- L. 19.464- En el Ministerio", 100.0),
        ])
    ])
    record = articles[0].to_records(sources.ESTATUTO)[0]
    assert (record.titulo, record.capitulo) == ("I", "V")
    assert record.annex is None


def test_each_regulation_item_is_its_own_passage():
    """One article can carry a dozen; merging them answers with a wall."""
    from rag.ingestion import sources

    articles = parse_articles([
        page(5, [
            line("Artículo 2°.- L. 14.473- La presente ley", 100.0),
            line("Artículo 2°.- Reglamentación:", 200.0),
            line("I.- D. 8.188/59- Primero", 300.0),
            line("II.- D. 8.188/59- Segundo", 400.0),
        ])
    ])
    records = articles[0].to_records(sources.ESTATUTO)
    assert [r.nature for r in records] == ["norma", "reglamentacion", "reglamentacion"]
