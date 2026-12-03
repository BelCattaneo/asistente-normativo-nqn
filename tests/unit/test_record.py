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
    page_count=66,
)
MANUAL_II = Source(
    norm="Manual de Procedimientos",
    document="Manual_parte_II.pdf",
    url="https://example.org/Manual_parte_II.pdf",
    harvested_on=date(2026, 11, 15),
    volume="tomo II",
    printed_page_offset=65,
    page_count=84,
)
ESTATUTO = Source(
    norm="Ley 14.473",
    document="Estatuto.pdf",
    url="https://example.org/Estatuto.pdf",
    harvested_on=date(2026, 11, 15),
    printed_page_offset=0,
    page_count=240,
)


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
    assert cited == "Ley 14.473 ANEXO II · Art. 3° inciso h), pág. 9"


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


def test_whitespace_is_not_a_passage():
    """`min_length` counts spaces, so a blank record would validate.

    It is then retrieved and shown as a citation to nothing.
    """
    with pytest.raises(ValidationError):
        record(text="   \n  ")


def test_text_is_stored_without_its_surrounding_blanks():
    assert record(text="  h) La licencia...  ").text == "h) La licencia..."


def test_a_page_past_the_end_of_the_document_is_refused():
    """The Regimen has 66 pages; page 67 points at nothing."""
    with pytest.raises(ValidationError):
        record(pdf_page=67)


def test_the_last_page_is_still_inside():
    assert record(pdf_page=66).pdf_page == 66


def test_a_source_needs_a_real_url():
    """The link is built from it, so a broken one is a broken citation."""
    with pytest.raises(ValidationError):
        Source(
            norm="Decreto 1.429/73",
            document="Regimen.pdf",
            url="no-es-una-url",
            harvested_on=date(2026, 11, 15),
        )


def test_every_known_source_is_valid_and_states_its_numbering():
    """The offsets are measurements, so a wrong one is a wrong citation."""
    from rag.ingestion import sources

    assert sources.REGIMEN.printed_page(9) is None
    assert sources.ESTATUTO.printed_page(22) == 22
    assert sources.MANUAL_I.printed_page(43) == 43
    assert sources.MANUAL_II.printed_page(49) == 114
    assert {s.document for s in sources.ALL} == {
        "RegimenLicenciasJustificacionesFranquicias.pdf",
        "Estatuto-del-Docente-Ley-14473.pdf",
        "Manual_de_procedimientos.pdf",
        "Manual_de_procedimientos_parte_II.pdf",
        # The statute of the escalafón general, added last because it came
        # in with the harvest of the hundred norms rather than with the
        # four fetched by name — which is how it stayed unread.
        "EPCAPP-1.pdf",
    }


def test_the_harvest_date_comes_from_the_file_not_a_constant():
    """A hand-written stamp goes stale the next time the corpus is fetched.

    That is the same silent ageing the project exists to call out, so the
    date is read from the file and falls back to something unmissable.
    """
    from rag.ingestion import sources

    assert sources.harvested("no-existe.pdf") == sources.UNKNOWN_HARVEST
    if (sources.RAW / sources.REGIMEN.document).exists():
        assert sources.REGIMEN.harvested_on > date(2026, 1, 1)


def test_an_undeclared_norm_is_not_a_conflict():
    """`conflict` means the source contradicts itself; this is an absence.

    Mixing them makes the one real contradiction invisible among the
    hundred routine ones.
    """
    shown = record(norm=None, norm_declared=False).citation
    assert "norma no declarada" in shown
    assert record(norm=None, norm_declared=False).conflict is None


# --- the Manual's output: the ficha itself, not a passage ----------------

def licence(**overrides):
    from rag.ingestion.record import Licence

    base = {
        "source": MANUAL_II,
        "pdf_page": 49,
        "title": "LICENCIA POR VACACIONES (ORDINARIA)",
        "code": "21405",
        "paid": "Con sueldo",
    }
    return Licence(**{**base, **overrides})


def test_a_licence_cites_its_volume_and_printed_page():
    """The Manual is two volumes and the director has one in hand."""
    cited = licence().citation
    assert "tomo II" in cited
    assert "pág. 114" in cited
    assert "VACACIONES" in cited


def test_the_second_sheet_of_a_page_says_so_in_its_citation():
    """**Dos hojas de la misma página no pueden citarse igual.**

    Medido sobre las 86 hojas antes de este cambio: 6 citas las
    compartían 12 hojas, y las que comparten difieren en antigüedad o en
    días. Mandar al directivo a «pág. 56» cuando esa página tabula dos
    licencias es dejarlo elegir la que no es.
    """
    primera, segunda = licence().citation, licence(row=1).citation
    assert primera != segunda
    assert "2ª hoja" in segunda
    # Y la primera no dice nada: la página tiene una sola fila hasta que
    # se demuestre lo contrario, y «1ª hoja» en las 74 que no comparten
    # página sería ruido en la línea que el directivo copia.
    assert "ª hoja" not in primera


def test_a_licence_needs_a_title():
    """Without it the record names no licence at all."""
    with pytest.raises(ValidationError):
        licence(title="")


def test_an_untranscribed_procedure_says_so():
    """A licence whose procedure nobody read must not look like one

    that has none: the table says what corresponds, the diagram says who
    does what, and half an answer reading as whole is the failure mode.
    """
    from rag.ingestion.record import Procedure

    pending = Procedure(source=MANUAL_II, pdf_page=49, crop="x.png")
    assert not pending.transcribed

    done = Procedure(
        source=MANUAL_II, pdf_page=49, crop="x.png",
        steps=({"number": 1, "actor": "AGENTE", "text": "Solicitud"},),
    )
    assert done.transcribed


def test_the_sheet_s_own_number_beats_the_offset():
    """The Manual's second volume drifts from +65 to +60 against the file.

    Page 58 prints 119, not the 123 the offset would compute, and a
    citation built by arithmetic names a sheet the director cannot find.
    """
    drifting = MANUAL_II.model_copy(update={"printed_pages": {58: 119}})
    assert drifting.printed_page(58) == 119
    assert drifting.printed_page(49) == 114  # falls back to the offset


def test_a_document_that_prints_nothing_stays_unnumbered():
    """An offset of None is not a page zero."""
    assert REGIMEN.model_copy(update={"printed_pages": {}}).printed_page(9) is None


# --- the index as a record ----------------------------------------------

def test_a_catalogued_entry_without_a_sheet_is_valid():
    """15 of the 76 entries are sanctions, documented outside the licences.

    Refusing them would hide that the index promises more than the
    Manual's licence section documents.
    """
    from rag.ingestion.record import Catalogued

    entry = Catalogued(source=MANUAL_II, name="Amonestación", escalafon="Ambos")
    assert not entry.located
    assert "sin hoja" in entry.citation


def test_a_sheet_needs_both_its_volume_and_its_page():
    """Either alone names nowhere: the two volumes both have a page 58."""
    from rag.ingestion.record import Catalogued

    with pytest.raises(ValidationError, match="together or not at all"):
        Catalogued(source=MANUAL_II, name="Licencia", escalafon="Docente", volume="tomo II")
    with pytest.raises(ValidationError, match="together or not at all"):
        Catalogued(source=MANUAL_II, name="Licencia", escalafon="Docente", pdf_page=58)


def test_the_manual_declares_where_each_escalafon_starts():
    """Page 45 of volume I opens the docente part, 46 of volume II the general.

    What comes before the first is common to both, and saying `None`
    there is what keeps it from being guessed either way.
    """
    from rag.ingestion.sources import escalafon

    assert escalafon("tomo I", 44) is None
    assert escalafon("tomo I", 45) == "Docente"
    assert escalafon("tomo II", 45) == "Docente"
    assert escalafon("tomo II", 46) == "General"


def test_a_procedure_can_be_cited_and_opened():
    """The circuit is the half of the answer a director has to justify

    in writing, and one without a citation is taken on faith.
    """
    from rag.ingestion.record import Procedure

    drawn = Procedure(source=MANUAL_II, pdf_page=43, crop="x.png")
    assert "circuito" in drawn.citation and "sin transcribir" in drawn.citation
    assert drawn.link.endswith("#page=43")

    read = Procedure(source=MANUAL_II, pdf_page=43, crop="x.png", steps=({"number": 1},))
    assert "1 pasos" in read.citation


def test_an_index_entry_links_to_the_volume_that_holds_its_sheet():
    """The index is printed in tomo II and a third of what it catalogues

    lives in tomo I. Linking to the index's own volume opens the wrong
    document at the right page, which is worse than not linking.
    """
    from rag.ingestion.record import Catalogued

    tomo_i = Source(
        norm="Manual de Procedimientos", document="Manual_de_procedimientos.pdf",
        url="https://example.org/Manual.pdf", harvested_on=date(2026, 11, 18),
        volume="tomo I", printed_page_offset=0, page_count=72,
    )
    entry = Catalogued(
        source=tomo_i, name="Licencia ordinaria", escalafon="Docente",
        claimed_page=53, volume="tomo I", pdf_page=53,
    )
    assert entry.link == "https://example.org/Manual.pdf#page=53"
    assert entry.source.volume == entry.volume


def test_an_entry_that_landed_nowhere_links_nowhere():
    """Linking to the index would send a director to the page that made

    the promise, not to one that keeps it.
    """
    from rag.ingestion.record import Catalogued

    assert Catalogued(source=MANUAL_II, name="Amonestación", escalafon="Ambos").link is None


def test_the_regimen_is_marked_docente_by_how_the_manual_uses_it():
    """Not by its own scope article, which says something else.

    `Art. 1°` fixes the regime for the national civil service; it is its
    regulation of `Art. 1° inciso a)` that extends it to teachers. What
    settles it is measured: of the 31 sheets that ground in the Regimen,
    31 are docente and none are general.
    """
    from rag.ingestion.sources import DOCUMENT_ESCALAFON

    assert DOCUMENT_ESCALAFON["RegimenLicenciasJustificacionesFranquicias.pdf"] == "Docente"
    assert DOCUMENT_ESCALAFON["Estatuto-del-Docente-Ley-14473.pdf"] == "Docente"


def test_a_harvested_norm_claims_no_escalafon():
    """Nothing in the file says which it serves, and a guess there is a

    filter quietly dropping the right answer.
    """
    from rag.ingestion.sources import DOCUMENT_ESCALAFON

    assert DOCUMENT_ESCALAFON.get("r_1405_88.pdf") is None


def test_the_documents_that_settle_their_escalafon_are_the_ones_named():
    """Renaming a document in `sources` and not here loses the escalafón

    of every record it produces, and a filter would then drop them all
    without a word. The coupling is pinned so the rename breaks loudly.

    Three, and the third is why this matters. Until the EPCAPP was read,
    the retrievable corpus held 763 docente passages and **none** of the
    escalafón general, so `keep(escalafon == "General")` emptied it and
    0 of the Manual's 24 general sheets rested on any norm (§M14).
    """
    from rag.ingestion import sources

    assert set(sources.DOCUMENT_ESCALAFON) == {
        sources.REGIMEN.document,
        sources.ESTATUTO.document,
        sources.EPCAPP.document,
    }
    assert sources.DOCUMENT_ESCALAFON[sources.EPCAPP.document] == "General"


def test_a_misspelt_escalafon_is_refused():
    """`escalafon == "Docente"` matches nothing when the record says

    `docente`, and nothing in the pipeline would say so.
    """
    for wrong in ("docente", "DOCENTE", "Ambos", "Teacher"):
        with pytest.raises(ValidationError):
            Record(
                source=REGIMEN, nature="norma", text="t",
                regulation_status="unpaired", pdf_page=1, escalafon=wrong,
            )


def test_every_record_is_citable_the_same_way():
    """Four models owed the same two lines, and they drifted once: when

    the index turned out to be printed in one volume and to catalogue
    sheets of the other, only its own copy was fixed.
    """
    from rag.ingestion.record import Catalogued, Cited, Licence, Procedure

    assert all(issubclass(model, Cited) for model in (Record, Licence, Procedure, Catalogued))

    drawn = Procedure(source=MANUAL_II, pdf_page=43, crop="x.png")
    assert drawn.link.endswith("#page=43")
    assert drawn.printed_page == MANUAL_II.printed_page(43)


def test_the_index_carries_both_what_it_claims_and_what_the_sheet_prints():
    """They agree on 28 of the 74 entries that land, and the rest are off

    by a page or two — which is why the match runs on the title.
    """
    from rag.ingestion.record import Catalogued

    entry = Catalogued(
        source=MANUAL_II, name="Licencia", escalafon="Docente",
        claimed_page=115, volume="tomo II", pdf_page=51,
    )
    assert entry.claimed_page == 115
    assert entry.printed_page == MANUAL_II.printed_page(51)


def test_a_document_is_looked_for_where_it_is_declared_to_be():
    """And not wherever a file of that name happens to turn up.

    The harvest holds a file called `RegimenLicenciasJustificaciones
    Franquicias.pdf` that is **a different edition** — 71 pages against
    the 66 `REGIMEN.page_count` records. A `raw_path` that fell back to
    the harvest when the fetched copy was missing would parse that one
    and cite pages the director cannot find.
    """
    from rag.ingestion import sources

    assert sources.raw_path(sources.REGIMEN.document).parent == sources.RAW
    assert sources.raw_path(sources.EPCAPP.document).parent == sources.HARVESTED_DIR
    assert sources.EPCAPP.document in sources.IN_HARVEST
    assert sources.REGIMEN.document not in sources.IN_HARVEST


# --- la situación de revista, normalizada a un conjunto cerrado ---------


def test_the_scan_damage_measured_on_the_column_still_maps():
    """Las formas que el escaneo del 95 dejó, una por una.

    No son hipótesis: son los valores que `status` trae en las 86 hojas.
    Por eso el reconocimiento va por **raíz** y no por palabra entera —
    `titu` caza `Titular`, `Titutar` y `Titulares`— y por eso este test
    enumera el daño en vez de describirlo.
    """
    from rag.ingestion.record import situaciones

    assert situaciones("Titutar Interino") == ("titular", "interino")
    assert situaciones("Permante o Temporario") == ("permanente", "temporario")
    assert situaciones("Permanente lo) Temporario") == ("permanente", "temporario")
    assert situaciones("Todas") == ("todos",)
    assert situaciones("Escatfón Docente: Titulares Interinos Escalafón General: Permanente"
                       " Temporario") == ("titular", "interino", "permanente", "temporario")


def test_a_cell_that_names_none_is_empty_and_not_all():
    """Vacío es un hallazgo, no «todas».

    Tratar lo ilegible como «sirve para todos» haría que una hoja sin
    columna legible pase cualquier filtro y conteste a cualquiera, que es
    el modo de falla caro: afirmar con confianza algo de otra situación de
    revista. El build lo reporta en vez de asumirlo.
    """
    from rag.ingestion.record import situaciones

    assert situaciones("") == ()
    assert situaciones(None) == ()
    assert situaciones("una celda que el escaneo perdió") == ()


def test_the_situations_come_back_in_a_fixed_order():
    """Tupla y no conjunto, y en el orden del vocabulario.

    Esto termina en un nodo del grafo que se serializa y que
    `verify-determinism` difiere byte a byte entre dos corridas: un
    `set` de strings sale en el orden que Python quiera entre procesos, y
    §M32 ya se equivocó una vez por el orden de iteración de un conjunto.
    """
    from rag.ingestion.record import SITUACIONES, situaciones

    got = situaciones("Suplente interino Titular")
    assert isinstance(got, tuple)
    assert got == ("titular", "interino", "suplente")
    assert list(got) == [name for name in SITUACIONES if name in got]


# --- el título, normalizado a un conjunto cerrado ----------------------


def test_the_title_says_what_the_licence_is_about():
    """El evento sale del título y los valores son los del Manual.

    No son categorías inventadas: `topic` en los 76 nodos `licence` del
    índice ya agrupa «LICENCIAS POR MATRIMONIO», «LICENCIAS POR
    MATERNIDAD», «LICENCIAS POR ENFERMEDAD». Esto es ese mismo
    vocabulario leído de la hoja, que es donde el índice no llega: 27 de
    las 86 no tienen nodo `licence`.
    """
    from rag.ingestion.record import facets

    assert facets("LICENCIA POR MATERNIDAD").event == "maternidad"
    assert facets("LICENCIA POR MATRIMONIO DEL AGENTE").event == "matrimonio"
    # `[!]` **Y no «nacimiento».** Nace un hijo es un solo hecho, y el
    # Manual lo separa en dos hojas por **el género de quién lo pide**:
    # una para la madre y otra para el agente varón. Contarlo como dos
    # eventos distintos deja que `contradict` descarte la hoja correcta
    # antes de que el género tenga chance de decidir — es exactamente lo
    # que le pasaba a «una maestra tuvo un bebé», que entraba por la del
    # varón porque el ranking la pone primero y el evento solo nunca
    # dejaba llegar a la de la madre. El género es quien separa.
    assert facets("LICENCIA POR NACIMIENTO DE HIJOS DEL AGENTE VARON").event == "maternidad"
    assert facets("JUSTIFICACIÓN POR FALLECIMIENTO DE PARIENTES").event == "fallecimiento"


def test_the_subject_separates_two_licences_that_share_an_event():
    """Lo que el `topic` del Manual no separa.

    Medido sobre el grafo: `LICENCIAS POR MATRIMONIO` cubre la del agente
    y la de sus hijos, y `provision:ANEXO_II:6:g` funda las dos en un solo
    inciso — que es el caso que `graphs.flow.siblings` llama el que más
    duele. El evento no las distingue y el sujeto sí.
    """
    from rag.ingestion.record import facets

    assert facets("LICENCIA POR MATRIMONIO DEL AGENTE").subjects == ("agente",)
    assert facets("LICENCIA POR MATRIMONIO DE HIJOS DEL AGENTE").subjects == ("hijo",)
    assert facets(
        "LICENCIA POR FALLECIMIENTO DEL CONYUGE O PARIENTES CONSANGUIÍNEOS DE 1” GRADO"
    ).subjects == ("conyuge", "familiar"), "el título nombra los dos"
    assert facets(
        "LICENCIA POR ENFERMEDAD DE UN MIEMBRO DEL GRUPO FAMILIAR"
    ).subjects == ("familiar",)


def test_a_title_that_names_nobody_leaves_the_subject_empty():
    """Vacío y no «agente», que es la regla 10 en este campo.

    Rellenar con «agente» por omisión haría que una hoja cuyo título no
    nombra a nadie pase cualquier chequeo de sujeto y conteste a
    cualquiera, que es el mismo modo de falla que tratar una celda de
    situación de revista ilegible como «todas».
    """
    from rag.ingestion.record import facets

    assert facets("LICENCIA ORDINARIA PARA DESCANSO ANUAL").subjects == ()
    assert facets("LICENCIA ESPECIAL DEPORTIVA").subjects == ()


def test_the_gender_is_set_only_where_the_norm_distinguishes_it():
    """El género no es un atributo de la persona, es de la norma.

    El Manual escribe dos hojas por el mismo hecho —nace un hijo— y las
    separa por el género del agente, porque las normas que las conceden
    son distintas. Fuera de esas, el título no lo dice y la faceta no lo
    inventa.
    """
    from rag.ingestion.record import facets

    assert facets("LICENCIA POR NACIMIENTO DE HIJOS DEL AGENTE VARON").gender == "masculino"
    assert facets("LICENCIA POR MATERNIDAD").gender == "femenino"
    assert facets("LICENCIA POR MATRIMONIO DEL AGENTE").gender is None


def test_a_title_the_vocabulary_does_not_know_comes_back_empty():
    """Dos de los 69 títulos no caen en ningún evento, y eso se reporta.

    `JUSTIFICACION DE AUSENCIA` no dice de qué. Adivinarle un evento sería
    construir donde hay que buscar, y el build lo saca por `missing` igual
    que las hojas sin situación de revista legible.
    """
    from rag.ingestion.record import facets

    assert facets("JUSTIFICACION DE AUSENCIA").event is None
    assert facets("").event is None
    assert facets(None).event is None


def test_the_order_of_the_patterns_decides_two_titles_that_overlap():
    """El primero que caza gana, y en tres pares eso importa.

    `LICENCIA POR ENFERMEDAD PROFESIONAL O ACCIDENTE DE TRABAJO` contiene
    la palabra «enfermedad» y es un accidente de trabajo. Me costó un
    caso en la simulación antes de que este orden existiera: la consulta
    «a una portera el médico le dijo que la enfermedad es profesional»
    daba `enfermedad` contra una hoja `accidente` y la faceta descartaba
    la hoja correcta.

    Lo mismo con maternidad antes que nacimiento, y con hijo antes que
    familiar: `MATRIMONIO DE HIJOS DEL AGENTE` no es un pariente
    cualquiera.
    """
    from rag.ingestion.record import facets

    assert facets(
        "LICENCIA POR ENFERMEDAD PROFESIONAL O ACCIDENTE DE TRABAJO"
    ).event == "accidente"
    assert facets("FRANQUICIA POR LACTANCIA").event == "maternidad"
    assert facets(
        "LICENCIA POR FALLECIMIENTO DEL CONYUGE O PARIENTES CONSANGUIÍNEOS DE 1” GRADO"
    ).subjects == ("conyuge", "familiar"), "el título nombra los dos"


def test_the_first_word_of_the_title_says_what_instrument_it_is():
    """El Manual ya clasifica el instrumento y lo dice en la primera palabra.

    No es lo mismo pedir una licencia por razones particulares, que es un
    año sin sueldo, que pedir que te justifiquen una inasistencia por
    razones particulares, que son unas horas. El título las separa con su
    primera palabra y el sistema las confunde: son dos de los casos que
    fallan en el set a mano.

    `instrument` y no `kind`: el nodo del grafo ya usa `kind` para decir
    que es una hoja, y dos sentidos de la misma clave en el mismo
    diccionario es el error que muerde tres meses después.
    """
    from rag.ingestion.record import facets

    assert facets("LICENCIA POR RAZONES PARTICULARES").instrument == "licencia"
    assert facets(
        "JUSTIFICACION DE INASISTENCIA POR RAZONES PARTICULARES - CARGOS -"
    ).instrument == "justificacion"
    assert facets("FRANQUICIA POR LACTANCIA").instrument == "franquicia"
    assert facets(
        "NO COMPUTO DE ¡NASISTENCIA POR CURSO DE PERFECCIONAMIENTO"
    ).instrument == "no_computo"


def test_a_title_that_starts_with_something_else_has_no_instrument():
    """Verificado: los 86 títulos empiezan con una de las cuatro. Que hoy
    no falle ninguno es el motivo por el que esto tiene que poder fallar:
    un re-OCR que coma la primera palabra lo tiene que decir, no tratarlo
    como licencia por omisión."""
    from rag.ingestion.record import facets

    assert facets("PERMISO POR MUDANZA").instrument is None
    assert facets("").instrument is None


def test_the_purpose_separates_the_study_licences():
    """Dentro de `estudio` el Manual distingue para qué, y lo escribe.

    «Una preceptora tiene que rendir una materia» contesta hoy la de
    investigaciones científicas. Las dos son `estudio` y el título dice
    cuál es cuál.
    """
    from rag.ingestion.record import facets

    assert facets("LICENCIA PARA RENDIR EXAMEN").purpose == "examen"
    assert facets(
        "LICENCIA PARA REALIZAR ESTUDIOS O INVESTIGACIONES CIENTIFICAS, TECNICAS O CULT"
    ).purpose == "investigacion"
    assert facets(
        "NO COMPUTO DE ¡NASISTENCIA POR CURSO DE PERFECCIONAMIENTO"
    ).purpose == "perfeccionamiento"
    assert facets("LICENCIA POR MATERNIDAD").purpose is None


def test_the_duration_separates_short_from_long_treatment():
    """Las 18 hojas de `enfermedad` son el grupo más gordo, y lo que las
    parte es cuánto dura el tratamiento.

    `[!]` **Que `AFECCIONES COMUNES` sea corta es un juicio y no una
    lectura.** El título no dice «corta»: lo dice por oposición a `LARGO
    TRATAMIENTO`, que sí está escrito. Va declarado acá para que se
    discuta leyendo el test, y no escondido en una expresión regular.
    """
    from rag.ingestion.record import facets

    assert facets("LICENCIA PARA AFECCIONES O LESIONES DE LARGO TRATAMIENTO").duration == "larga"
    assert facets("LICENCIA POR CORTO TRATAMIENTO DE SALUD").duration == "corta"
    assert facets(
        "LICENCIA PARA TRATAMIENTO DE AFECCIONES COMUNES POR LESIONES Y OPERACIONES QUI"
    ).duration == "corta"
    assert facets("LICENCIA POR ENFERMEDAD DE UN MIEMBRO DEL GRUPO FAMILIAR").duration is None


def test_the_instrument_is_the_first_word_and_not_any_word():
    """El ancla al principio, y lo pidió un mutante que sobrevivió.

    Sacarle el `^` a `licencia` no hacía fallar ningún test, porque
    **ningún título de los 86 contiene «licencia» sin empezar con ella**
    —verificado sobre el grafo—. Así que el ancla estaba sin cubrir y
    parecía cubierta.

    Importa igual: el instrumento es lo que el Manual pone **adelante**, y
    una justificación que mencione una licencia en su nombre no es una
    licencia. Este título no existe hoy en el corpus y por eso el test lo
    escribe a mano: es la forma que el ancla protege.
    """
    from rag.ingestion.record import facets

    assert facets("JUSTIFICACION POR LICENCIA ESPECIAL").instrument == "justificacion"
    assert facets("FRANQUICIA POR LICENCIA GREMIAL").instrument == "franquicia"


def test_two_facets_that_both_say_something_different_contradict():
    """La regla, en una línea: contradice cuando **las dos** dicen algo y
    dicen distinto."""
    from rag.ingestion.record import Facets, contradict

    hoja = Facets(event="maternidad", subjects=("hijo",), gender="masculino",
                  instrument="licencia", purpose=None, duration=None)
    consulta = Facets(event="maternidad", subjects=("hijo",), gender="femenino",
                      instrument="licencia", purpose=None, duration=None)
    assert contradict(hoja, consulta), "el género dice masculino contra femenino"


def test_the_event_alone_contradicts_too():
    """El veto por evento, sin que ninguna otra faceta tenga que fallar.

    Sacar `event` de `VETOING` no rompía ningún test: el único caso que
    ejercitaba dos eventos distintos variaba el género a la vez, así que
    el género solo ya explicaba el resultado. Lo cazó un mutante y no una
    revisión.
    """
    from rag.ingestion.record import Facets, contradict

    hoja = Facets(event="matrimonio", subjects=(), gender=None,
                  instrument=None, purpose=None, duration=None)
    consulta = Facets(event="fallecimiento", subjects=(), gender=None,
                      instrument=None, purpose=None, duration=None)
    assert contradict(hoja, consulta), "matrimonio y fallecimiento no son lo mismo"


def test_what_nobody_says_contradicts_nothing():
    """`None` es desconocido y no un valor.

    Es la mitad que sostiene todo lo demás: 71 de las 86 hojas no nombran
    sujeto y 79 no nombran género. Si lo desconocido contradijera,
    descartaríamos casi todo el Manual en cada consulta.
    """
    from rag.ingestion.record import Facets, contradict

    vacia = Facets(None, (), None, None, None, None)
    algo = Facets(event="matrimonio", subjects=("hijo",), gender="femenino",
                  instrument="licencia", purpose=None, duration=None)
    assert not contradict(vacia, algo)
    assert not contradict(algo, vacia)
    assert not contradict(vacia, vacia)


def test_the_subject_only_contradicts_where_it_separates_two_licences():
    """En maternidad el hijo es el objeto del hecho y la licencia es del
    agente igual —de la madre o del padre, que es lo que decide el
    género—, así que un sujeto distinto ahí no dice nada. En matrimonio
    sí: el del agente y el de sus hijos son dos hojas."""
    from rag.ingestion.record import Facets, contradict

    def con(event, subjects):
        return Facets(event=event, subjects=subjects, gender=None,
                      instrument=None, purpose=None, duration=None)

    assert contradict(con("matrimonio", ("agente",)), con("matrimonio", ("hijo",)))
    assert not contradict(con("maternidad", ("agente",)), con("maternidad", ("hijo",)))


def test_the_same_facets_never_contradict():
    """El control: si esto diera `True`, la regla descartaría la hoja
    correcta siempre y el efecto se vería como «no contesta nada»."""
    from rag.ingestion.record import Facets, contradict

    una = Facets(event="enfermedad", subjects=("agente",), gender=None,
                 instrument="licencia", purpose=None, duration="larga")
    assert not contradict(una, una)


def test_facets_read_from_a_sheet_node_and_not_recomputed_from_its_title():
    """El nodo es la fuente y no se recalcula del título.

    `_sheets` ya puso las seis facetas al construir el grafo. Leerlas del
    nodo y no recomputarlas acá es la lección de `derived()`: dos lugares
    que pueden decir cosas distintas sobre el mismo título se separan en
    silencio el día que uno se corrige y el otro no.
    """
    from rag.ingestion.record import Facets

    nodo = {
        "kind": "sheet", "title": "LICENCIA POR MATERNIDAD",
        "event": "maternidad", "subjects": [], "gender": "femenino",
        "instrument": "licencia", "purpose": None, "duration": None,
        "days": "Noventa (90) días",
    }
    assert Facets.of_node(nodo) == Facets(
        event="maternidad", subjects=(), gender="femenino",
        instrument="licencia", purpose=None, duration=None,
    )


def test_a_node_missing_a_facet_reads_as_unknown_and_not_as_an_error():
    """Un nodo de antes de esta tanda, o uno a mano en un test, no tiene
    las seis claves. Leer con `.get` y no con `[...]` es lo que distingue
    «no se sabe» de un `KeyError` que tira abajo la consulta."""
    from rag.ingestion.record import Facets

    assert Facets.of_node({"kind": "sheet", "title": "x"}) == Facets(
        None, (), None, None, None, None
    )


def test_a_title_that_names_two_subjects_keeps_both():
    """`[!]` **Y no sólo el primero, que era el defecto.**

    `FALLECIMIENTO DEL CONYUGE O PARIENTES` nombra los dos y paga cinco
    días; su hermana `DE PARIENTES AFINES` paga dos. Guardando sólo
    `conyuge`, una consulta por el padre de alguien extrae `familiar`,
    **veta la hoja de cinco días** y se queda con la de dos: la faceta no
    fallaba en no decidir, fallaba decidiendo al revés.

    Tupla y no conjunto, por la misma razón que `situaciones`: esto
    termina en un nodo que se serializa y `verify-determinism` difiere
    byte a byte.
    """
    from rag.ingestion.record import facets

    assert facets(
        "JUSTIFICACION POR FALLECIMIENTO DEL CONYUGE O PARIENTES"
    ).subjects == ("conyuge", "familiar")
    assert facets(
        "LICENCIA POR FALLECIMIENTO DE PARIENTES AFINES DE 1? GRADO"
    ).subjects == ("familiar",)
    assert facets("LICENCIA ORDINARIA PARA DESCANSO ANUAL").subjects == ()


def test_two_subject_sets_that_share_one_do_not_contradict():
    """Intersección y no igualdad: la hoja que cubre cónyuge **y**
    parientes sirve a una consulta por cualquiera de los dos."""
    from rag.ingestion.record import Facets, contradict

    def con(subjects):
        return Facets(event="fallecimiento", subjects=subjects, gender=None,
                      instrument=None, purpose=None, duration=None)

    assert not contradict(con(("conyuge", "familiar")), con(("familiar",)))
    assert not contradict(con(("conyuge", "familiar")), con(("conyuge",)))
    assert contradict(con(("conyuge",)), con(("hijo",)))
    assert not contradict(con(()), con(("hijo",))), "vacío es desconocido"


def test_the_instrument_does_not_veto():
    """`[!]` **«Licencia» es la palabra genérica del dominio.**

    Un directivo escribe «¿qué licencia le corresponde?» para cualquier
    franquicia o justificación. Medido sobre el grafo: 14 de las 86 hojas
    **no** son `licencia` —9 justificaciones, 3 franquicias, 2 no
    cómputos— así que vetar por instrumento descarta justo esas catorce
    cada vez que alguien usa la palabra común. Y el respaldo de «si todas
    contradicen, gana la de siempre» no salva: siempre queda alguna
    licencia compatible, aunque sea la equivocada.

    Queda **en el nodo y fuera del veto**: sirve para explicar qué es lo
    que se encontró, no para descartar.
    """
    from rag.ingestion.record import VETOING, Facets, contradict

    assert "instrument" not in VETOING
    licencia = Facets(event="estudio", subjects=(), gender=None,
                      instrument="licencia", purpose=None, duration=None)
    no_computo = Facets(event="estudio", subjects=(), gender=None,
                        instrument="no_computo", purpose=None, duration=None)
    assert not contradict(no_computo, licencia)


def test_the_designation_sheet_is_classified_and_not_reported_as_a_gap():
    """`designad` no cazaba `DESIGNACIÓN`: plegado da `designacion`.

    `[!]` **Y por eso la guarda del build reportaba 2 hojas y una era mi
    bug**, no un título genuinamente inclasificable. Una guarda cuyo
    número incluye defectos propios enseña a ignorar el número.
    """
    from rag.ingestion.record import facets

    assert facets(
        "LICENCIA POR DESIGNACIÓN EN CARGOS DOCENTES DE ASESOR PEDAGÓGICO"
    ).event == "cargo"
    assert facets(
        "LICENCIA POR DESIGNACION PARA OCUPAR CARGO DE PROSECRETARIO"
    ).event == "cargo"


def test_the_purpose_only_vetoes_inside_its_own_event():
    """`[!]` **`purpose` y `duration` vetaban cruzando eventos.**

    `PURPOSES` dice «dentro de estudio» y `DURATIONS` dice «dentro de
    enfermedad», pero los dos estaban en `VETOING` sin condicionar, igual
    que `subjects` antes de `SUBJECT_SEPARATES`. Medido sobre el grafo de
    hoy es inofensivo —cero hojas con `purpose` fuera de estudio, cero
    con `duration` fuera de enfermedad— y **nada lo sostenía**: un título
    nuevo con «perfeccionamiento» bajo `cargo`, o un re-OCR, prendía un
    veto cruzado en silencio.
    """
    from rag.ingestion.record import Facets, contradict

    def con(event, purpose=None, duration=None):
        return Facets(event=event, subjects=(), gender=None,
                      instrument=None, purpose=purpose, duration=duration)

    assert contradict(con("estudio", purpose="examen"),
                      con("estudio", purpose="investigacion"))
    assert not contradict(con("cargo", purpose="examen"),
                          con("cargo", purpose="investigacion")), (
        "fuera de estudio el propósito no dice nada"
    )
    assert contradict(con("enfermedad", duration="larga"),
                      con("enfermedad", duration="corta"))
    assert not contradict(con("cargo", duration="larga"),
                          con("cargo", duration="corta"))
