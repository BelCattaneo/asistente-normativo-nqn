"""Tests for the EPCAPP parser.

The document's three real defects are what this pins, because each one
silently corrupts a different field: the appended decrees restart their
numbering and would merge with the statute's own articles, two chapter
numerals are misprinted and would file 40 articles of `DERECHOS` under
`DEBERES`, and the chapter that matters prints no title at all.
"""

from rag.ingestion.epcapp import declared, parse_articles, statute_of


def paged(*pages: str) -> list[tuple[int, str]]:
    return list(enumerate(pages, start=1))


# --- the boundary ---------------------------------------------------------


def test_the_appendix_is_where_a_decree_announces_itself():
    """And that is a line of its own: the city and date land on the next

    one, so a pattern asking for both on one line finds nothing — which
    is how the first version of this parser read 173 articles for 160
    numbers.
    """
    pages = paged("Artículo 1°.- del estatuto", "DECRETO N° 1945.-\nNEUQUEN, 1958.-")
    statute, appendix = statute_of(pages)
    assert appendix == 2
    assert len(statute) == 1


def test_a_file_with_no_appendix_keeps_every_page():
    pages = paged("Artículo 1°.- uno", "Artículo 2°.- dos")
    statute, appendix = statute_of(pages)
    assert appendix == 0
    assert len(statute) == 2


def test_prose_mentioning_a_decree_is_not_a_boundary():
    """The statute names a decree eleven times in its text. Measured: never

    at the start of a line, which is what makes the marker safe.
    """
    pages = paged("Artículo 1°.- El personal del Decreto N° 16767/56 queda excluido")
    _, appendix = statute_of(pages)
    assert appendix == 0


# --- the chapters ---------------------------------------------------------


def test_a_misprinted_chapter_numeral_is_taken_from_the_index():
    """The body prints CAPITULO IV twice, so the fifth is never announced.

    Reading the body alone files 40 articles of DERECHOS under DEBERES.
    """
    found, repairs = parse_articles(
        paged("CAPITULO I\nAMBITO\nArtículo 1°.- uno", "CAPITULO I\nOTRA\nArtículo 2°.- dos"),
        [("I", "AMBITO"), ("II", "ESTABILIDAD")],
    )
    assert [a.capitulo for a in found] == ["I", "II"], "the second heading takes the index's"
    assert any("prints CAPITULO I" in r and "II" in r for r in repairs)


def test_the_chapter_that_matters_gets_its_title_from_the_index():
    """Page 8 runs `CAPITULO VI` straight into `Artículo 51°`, so the word

    LICENCIAS exists only in the index.
    """
    found, _ = parse_articles(
        paged("CAPITULO VI\nArtículo 51°.- gozará de las licencias siguientes"),
        [("VI", "LICENCIAS")],
    )
    assert found[0].capitulo_title == "LICENCIAS"


def test_the_body_wins_on_a_title_it_actually_prints():
    """The index says `EGRESO` for the third chapter and the body says

    `INGRESO`. The body is right — ingreso comes before egreso, and the
    eighth chapter is the one about leaving.
    """
    found, repairs = parse_articles(
        paged("CAPITULO III\nINGRESO\nArtículo 5°.- requisitos"), [("III", "EGRESO")]
    )
    assert found[0].capitulo_title == "INGRESO"
    assert any("INGRESO" in r and "EGRESO" in r for r in repairs)


def test_a_variant_spelling_is_not_reported_as_a_disagreement():
    """`APLICACION` against `APLICACIÓN` is an accent and `DISCIPLINARIO`

    against `REGIMEN DISCIPLINARIO` is the index abbreviating. Reporting
    those next to INGRESO/EGRESO buries the one that matters.
    """
    _, accented = parse_articles(
        paged("CAPITULO I\nAMBITO DE APLICACION\nArtículo 1°.- x"),
        [("I", "AMBITO DE APLICACIÓN")],
    )
    _, shortened = parse_articles(
        paged("CAPITULO VII\nREGIMEN DISCIPLINARIO\nArtículo 2°.- x"),
        [("VII", "DISCIPLINARIO")],
    )
    assert accented == []
    assert shortened == []


def test_the_index_is_read_off_the_first_page():
    pages = paged("Capitulo I.- AMBITO DE APLICACION Capitulo VI.- LICENCIAS", "cuerpo")
    assert declared(pages) == [("I", "AMBITO DE APLICACION"), ("VI", "LICENCIAS")]


def test_no_first_page_means_no_chapters_claimed():
    assert declared([]) == []


# --- the licence headings ------------------------------------------------


def test_a_licence_heading_becomes_the_topic_of_what_follows():
    """`Artículo 53°.- El término de la licencia anual será:` never says

    «vacaciones». Without its heading nobody asking about vacaciones
    finds it.
    """
    found, _ = parse_articles(
        paged(
            "CAPITULO VI\n"
            "LICENCIA POR VACACIONES (ORDINARIA)\n"
            "Artículo 53°.- El término de la licencia anual será"
        ),
        [("VI", "LICENCIAS")],
    )
    assert found[0].topic == "LICENCIA POR VACACIONES (ORDINARIA)"


def test_a_heading_wrapped_onto_a_second_line_is_one_heading():
    """Three of the twelve are wrapped by the typesetter."""
    found, _ = parse_articles(
        paged(
            "CAPITULO VI\n"
            "LICENCIAS PARA DESEMPEÑAR CARGOS ELECTIVOS O DE REPRESENTACIÓN\n"
            "POLITICA EN EL ORDEN NACIONAL, PROVINCIAL O MUNICIPAL\n"
            "Artículo 77°.- texto"
        ),
        [("VI", "LICENCIAS")],
    )
    assert found[0].topic and found[0].topic.endswith("MUNICIPAL")


def test_a_new_chapter_drops_the_licence_heading():
    """Carrying it forward would file an article on discipline under

    «licencia por vacaciones».
    """
    found, _ = parse_articles(
        paged(
            "CAPITULO VI\nLICENCIA POR VACACIONES (ORDINARIA)\nArtículo 53°.- uno",
            "CAPITULO VII\nREGIMEN DISCIPLINARIO\nArtículo 109°.- dos",
        ),
        [("VI", "LICENCIAS"), ("VII", "REGIMEN DISCIPLINARIO")],
    )
    assert [a.topic for a in found] == ["LICENCIA POR VACACIONES (ORDINARIA)", None]


def test_capitals_outside_the_licence_chapter_are_not_a_topic():
    """The statute's prose carries section headings in capitals too, and

    naming those a thematic group would be inventing one.
    """
    found, _ = parse_articles(
        paged("CAPITULO V\nDERECHOS\nDE LAS REMUNERACIONES\nArtículo 20°.- texto"),
        [("V", "DERECHOS")],
    )
    assert found[0].topic is None


# --- the records ---------------------------------------------------------


def test_the_records_carry_the_escalafon_general():
    """Which is the whole point: 763 of the 1.507 retrievable passages are

    docente and, before this parser, none were general — a filter by
    escalafón would have returned an empty corpus.
    """
    from rag.ingestion.sources import EPCAPP

    found, _ = parse_articles(
        paged("CAPITULO VI\nArtículo 51°.- gozará de licencias"), [("VI", "LICENCIAS")]
    )
    record = found[0].to_records(EPCAPP)[0]
    assert record.escalafon == "General"
    assert record.article == 51
    assert record.capitulo == "VI"


# --- the alignment, which fails silently if nobody counts ----------------


def test_more_headings_in_the_body_than_the_index_declares_is_reported():
    """The alignment is sequential, so a count that does not match means

    every chapter after the first difference may carry the wrong numeral.
    The surplus falls through to the printed numeral and says nothing on
    its own, which is why the count is checked at the end.
    """
    pages = paged(
        "CAPITULO I\nUNO\nArtículo 1°.- a",
        "CAPITULO II\nDOS\nArtículo 2°.- b",
        "CAPITULO III\nTRES\nArtículo 3°.- c",
    )
    _, repairs = parse_articles(pages, [("I", "UNO"), ("II", "DOS")])
    assert any("3 chapter headings" in r and "declares 2" in r for r in repairs)


def test_fewer_headings_than_declared_is_reported_too():
    """The index's tail is simply never consumed — the quietest of the two."""
    pages = paged("CAPITULO I\nUNO\nArtículo 1°.- a", "CAPITULO II\nDOS\nArtículo 2°.- b")
    _, repairs = parse_articles(pages, [("I", "U"), ("II", "D"), ("III", "T"), ("IV", "C")])
    assert any("2 chapter headings" in r and "declares 4" in r for r in repairs)


def test_an_index_that_declares_nothing_is_said_out_loud():
    """Then the body's numerals are all there is, misprints included — and

    the two this document misprints would pass unnoticed.
    """
    _, repairs = parse_articles(paged("CAPITULO IV\nX\nArtículo 1°.- a"), [])
    assert any("declares no chapters" in r for r in repairs)


def test_a_matching_count_reports_nothing_extra():
    _, repairs = parse_articles(paged("CAPITULO I\nUNO\nArtículo 1°.- a"), [("I", "UNO")])
    assert repairs == []
