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


# --- the incisos, which is where the licences actually are ---------------

#: `Artículo 78°` as the document prints it, lines and all. Six licences
#: in one article, each one a sheet of the Manual, and the four headings
#: in mixed case that say what each run is about.
ART_78 = (
    "LICENCIAS POR ASUNTOS FAMILIARES\n"
    "A) De la licencia por asuntos de familia\n"
    "Artículo 78°.- Desde el día de su ingreso el agente tendrá derecho a usar de licencia\n"
    "remunerada en los casos y por el término de días laborables siguientes:\n"
    "Por Matrimonio\n"
    "a) Del agente: diez (10) días;\n"
    "b) De sus hijos: un (1) día;\n"
    "Por Nacimiento\n"
    "c) De hijos del agente varón: dos (2) días.\n"
    "Por fallecimiento\n"
    "d) Del cónyuge o parientes consanguíneos de primer grado cinco (5) días.\n"
    "e) De parientes afines de primer grado, consanguíneos y afines de segundo"
    " grado: dos (2) días.\n"
    "Por enfermedad de un miembro del grupo familiar\n"
    "f) Para consagrarse a la atención de un miembro enfermo del grupo familiar"
    " constituidos en el\n"
    "hogar hasta veinte (20) días continuos o discontinuos por año calendario."
)


def test_an_enumerated_article_opens_one_record_per_inciso():
    """Six licences of the Manual live in `Artículo 78°`, and while it was

    one record the six sheets grounded in one node: entering it reached
    all six, no column agreed, and the ficha came out with 2 of 12.
    """
    found, _ = parse_articles(paged("CAPITULO VI\n" + ART_78), [("VI", "LICENCIAS")])
    assert [i.letter for i in found[0].incisos] == ["a", "b", "c", "d", "e", "f"]


def test_the_article_keeps_its_lead_and_not_the_items():
    """The lead is what the items hang from — «tendrá derecho a usar de

    licencia remunerada» is said once for the six — so it stays a record
    of its own, and is the fallback for a citation naming no inciso.
    """
    found, _ = parse_articles(paged("CAPITULO VI\n" + ART_78), [("VI", "LICENCIAS")])
    assert found[0].text.endswith("días laborables siguientes:")
    assert "diez (10) días" not in found[0].text


def test_the_heading_above_a_run_travels_with_each_item_of_it():
    """Without it the item is unanswerable: `a) Del agente: diez (10) días`

    never says «matrimonio», and the sheet it grounds is called
    `LICENCIA POR MATRIMONIO DEL AGENTE`. It travels on a line of its
    own because only the first item of a run follows it on the page.
    """
    found, _ = parse_articles(paged("CAPITULO VI\n" + ART_78), [("VI", "LICENCIAS")])
    items = {i.letter: i for i in found[0].incisos}
    assert items["a"].passage == "Por Matrimonio\na) Del agente: diez (10) días;"
    assert items["e"].passage.startswith("Por fallecimiento\n")
    assert items["f"].grouping == "Por enfermedad de un miembro del grupo familiar"


def test_each_item_becomes_a_record_that_names_its_inciso():
    """So the citation is the unit the Manual cites — `Art. 78 Inc. a)` —

    and not the article that holds six different answers.
    """
    from rag.ingestion.sources import EPCAPP

    found, _ = parse_articles(paged("CAPITULO VI\n" + ART_78), [("VI", "LICENCIAS")])
    records = found[0].to_records(EPCAPP)
    assert [r.inciso for r in records] == [None, "a", "b", "c", "d", "e", "f"]
    assert records[1].citation.endswith("Art. 78° inciso a)")
    assert records[1].text.endswith("a) Del agente: diez (10) días;")


def test_a_wrapped_sentence_above_an_item_is_not_a_heading():
    """Measured over the 60 lines that precede an inciso in the statute:

    `justifique, y` is a sentence broken by the typesetter, and taking
    it for a heading would hang it on the item below as if it said what
    the item is about.
    """
    found, _ = parse_articles(
        paged(
            "CAPITULO VI\nArtículo 80°.- en los casos siguientes:\n"
            "a) cuando la autoridad lo\njustifique, y\nb) por fuerza mayor."
        ),
        [("VI", "LICENCIAS")],
    )
    items = {i.letter: i for i in found[0].incisos}
    assert items["b"].grouping is None
    assert items["a"].text.endswith("justifique, y"), "the line belongs to the item above it"


def test_an_item_letter_that_comes_back_is_kept_as_text_and_reported():
    """A citation inside the prose — «los apartados b) y c) precedentes» —

    opens a second `b)` if the line happens to start with it. The letter
    is already spent, so the line continues the open item instead, and
    the decision is reported rather than taken in silence.
    """
    found, repairs = parse_articles(
        paged(
            "CAPITULO VI\nArtículo 77°.- en los casos siguientes:\n"
            "a) cargos electivos.\nb) cargos gremiales.\n"
            "b) y c) precedentes, quedará supeditado a las comunicaciones."
        ),
        [("VI", "LICENCIAS")],
    )
    items = {i.letter: i for i in found[0].incisos}
    assert list(items) == ["a", "b"]
    assert items["b"].text.endswith("comunicaciones.")
    assert any("already read" in r and "b) y c) precedentes" in r for r in repairs)


def test_a_letter_missing_from_the_run_is_reported():
    """The statute enumerates in order, so a gap is a line the read lost —

    and nothing else would say so: the records that do exist all
    validate.
    """
    _, repairs = parse_articles(
        paged("CAPITULO VI\nArtículo 80°.- casos:\na) uno.\nc) tres."),
        [("VI", "LICENCIAS")],
    )
    assert any("Artículo 80" in r and "b" in r for r in repairs)


def test_an_article_with_no_items_is_one_record_as_before():
    """Most of the statute is prose, and splitting it would be inventing

    a structure the document does not print.
    """
    from rag.ingestion.sources import EPCAPP

    found, repairs = parse_articles(
        paged("CAPITULO VI\nArtículo 51°.- gozará de licencias"), [("VI", "LICENCIAS")]
    )
    assert found[0].incisos == ()
    assert len(found[0].to_records(EPCAPP)) == 1
    assert repairs == []


def test_an_enumerated_article_outside_the_licence_chapter_is_left_whole():
    """Because two of them restart their lettering under a second heading

    —`Artículo 110°` and `Artículo 111°` run a) to g) twice, once «de
    orden común» and once «de orden disciplinario»— and splitting that
    would file the two runs as one and collide in the graph. No sheet
    cites an inciso outside this chapter, so the split goes where the
    citations go.
    """
    found, _ = parse_articles(
        paged("CAPITULO VII\nREGIMEN DISCIPLINARIO\nArtículo 111°.- casos:\na) uno.\nb) dos."),
        [("VII", "REGIMEN DISCIPLINARIO")],
    )
    assert found[0].incisos == ()
    assert found[0].text.endswith("b) dos."), "the items stay in the article's own text"


def test_the_articles_left_whole_are_counted_and_reported():
    """Leaving 35 articles unsplit is a decision, and a parser that takes

    it without saying so is the silent loss this corpus is full of.
    """
    _, repairs = parse_articles(
        paged("CAPITULO VII\nDISCIPLINA\nArtículo 111°.- casos:\na) uno."),
        [("VII", "DISCIPLINA")],
    )
    assert any("1 articles enumerate incisos outside CAPITULO VI" in r for r in repairs)


def test_a_capital_licence_heading_is_still_a_topic_and_not_a_grouping():
    """`LICENCIA POR VACACIONES (ORDINARIA)` sits above an enumerated

    article, so it matches both shapes. It has to stay a `topic`: it
    names the licence the next articles are about, and reading it as the
    heading of one run would leave those articles with no topic at all —
    and nothing would say so.
    """
    found, _ = parse_articles(
        paged(
            "CAPITULO VI\nLICENCIA POR VACACIONES (ORDINARIA)\n"
            "Artículo 53°.- será de:\na) quince (15) días."
        ),
        [("VI", "LICENCIAS")],
    )
    assert found[0].topic == "LICENCIA POR VACACIONES (ORDINARIA)"
    assert found[0].incisos[0].grouping is None



def test_a_run_that_does_not_start_at_a_is_a_section_title_of_the_chapter():
    """Eleven of the fourteen false items are this shape: the chapter

    letters its own sections —«d) De las licencias no utilizadas»— and
    prints them between two articles, so a lone `d)` under an article of
    prose reads as that article's fourth item. An enumeration starts at
    its first letter; this does not.
    """
    found, repairs = parse_articles(
        paged("CAPITULO VI\nArtículo 58°.- no son acumulables.\nd) De las licencia no utilizadas"),
        [("VI", "LICENCIAS")],
    )
    assert found[0].incisos == ()
    assert found[0].text.endswith("d) De las licencia no utilizadas"), "the line is not lost"
    assert any("section titles" in r for r in repairs)


def test_an_item_that_ends_in_a_colon_and_announces_the_next_article_is_a_title():
    """The twelfth, and the only one the lettering cannot catch:

    `c) de la antigüedad:` sits between the real `a)` and `b)` of
    `Artículo 54°` and the heading of `Artículo 55°`, so it opens in
    sequence. What gives it away is the pair — a colon, and the next
    article right below.
    """
    found, _ = parse_articles(
        paged(
            "CAPITULO VI\nArtículo 54°.- inclúyese a:\na) al personal transitorio.\n"
            "b) el personal a jornal.\nc) de la antigüedad:\nArtículo 55°.- para establecer"
        ),
        [("VI", "LICENCIAS")],
    )
    assert [i.letter for i in found[0].incisos] == ["a", "b"]


def test_the_last_item_of_an_article_survives_the_next_article_heading():
    """Which is the limit of that guard, and the reason it asks for both

    halves: `d) Si está obligado a compensar después de horario.` is the
    last item of `Artículo 99°` and also precedes an article heading.
    It ends its own sentence, so it stays.
    """
    found, _ = parse_articles(
        paged(
            "CAPITULO VI\nArtículo 99°.- en el que constará:\na) causal invocada;\n"
            "b) hora de salida.\nc) firmas del interesado.\n"
            "d) Si está obligado a compensar después de horario.\n"
            "Artículo 100°.- cuando las necesidades"
        ),
        [("VI", "LICENCIAS")],
    )
    assert [i.letter for i in found[0].incisos] == ["a", "b", "c", "d"]


def test_the_letters_the_runs_skip_are_not_reported_as_missing():
    """`ch` and `ll` are letters of the alphabet the decrees use, and the

    runs skip them: `Artículo 78°` goes a) to f) with no `ch` between
    `c` and `d`. Counting them as absent would report a gap in every
    article that enumerates past the third letter.
    """
    _, repairs = parse_articles(
        paged("CAPITULO VI\nArtículo 78°.- casos:\na) uno.\nb) dos.\nc) tres.\nd) cuatro."),
        [("VI", "LICENCIAS")],
    )
    assert repairs == []


def test_a_capitalised_line_with_no_item_below_it_stays_in_the_text():
    """A heading is known by what follows it. Without that half, any short

    line in capitals is read as the heading of a run that does not
    exist, and it leaves the article's text for a field nothing reads.
    """
    found, _ = parse_articles(
        paged(
            "CAPITULO VI\nArtículo 72°.- En los casos de licencia\n"
            "De la asistencia médica\nel agente deberá presentarse."
        ),
        [("VI", "LICENCIAS")],
    )
    assert "De la asistencia médica" in found[0].text


def test_a_lead_that_wraps_into_a_capital_and_a_colon_is_not_a_heading():
    """`Artículo 99°` wraps onto «Oficina de Personal en el que constará:»

    — a capital, under seventy characters, sitting right above `a)`:
    everything a heading looks like except the punctuation, which is
    what tells the two apart. A heading names a run; this finishes the
    sentence that announces it, and reading it as a heading takes it out
    of the article and hangs it on the item below.
    """
    found, _ = parse_articles(
        paged(
            "CAPITULO VI\nArtículo 99°.- podrá conceder permiso con constancia en la\n"
            "Oficina de Personal en el que constará:\na) Causal invocada;"
        ),
        [("VI", "LICENCIAS")],
    )
    assert found[0].text.endswith("en el que constará:")
    assert found[0].incisos[0].grouping is None


def test_an_article_with_items_and_no_lead_keeps_neither_and_says_so():
    """No pasa en este documento —el `Artículo 78°` encabeza sus seis— y

    está reportado en vez de guardado por si acaso: un artículo sin texto
    propio se descarta, y descartarlo se llevaría sus incisos con él.
    Los registros que quedaran validarían todos, así que nada más lo
    diría.
    """
    found, repairs = parse_articles(
        paged("CAPITULO VI\nArtículo 80°.-\na) uno.\nb) dos."), [("VI", "LICENCIAS")]
    )
    assert found == []
    assert any("2 incisos and no lead text" in r for r in repairs)


def test_an_item_that_closes_a_page_still_opens():
    """El adelanto es de una línea y no cruza la página, que es el límite

    de las dos guardas: en el borde no hay línea siguiente, así que un
    ítem ahí se abre como cualquiera. Medido: los cuatro subtítulos del
    estatuto están en medio de su página.
    """
    found, _ = parse_articles(
        paged("CAPITULO VI\nArtículo 78°.- casos:\na) Del agente: diez (10) días;",
              "b) De sus hijos: un (1) día;"),
        [("VI", "LICENCIAS")],
    )
    assert [i.letter for i in found[0].incisos] == ["a", "b"]

