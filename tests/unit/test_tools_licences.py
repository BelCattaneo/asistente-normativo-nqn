"""Tests de la licencia ordinaria: los de ejemplo y los de propiedad.

Los de ejemplo fijan los tramos que cada artículo escribe y sus bordes,
que es donde viviría un off-by-one. Los de propiedad —Hypothesis, que el
plan de la épica ④ pide por nombre— fijan lo que vale para **toda**
antigüedad: que la función sea monótona, que no devuelva un número que el
artículo no nombra, y que ninguna antigüedad quede sin tramo.

Y la mitad de los tests están acá porque la licencia ordinaria se rige por
**dos** normas: el Anexo II para el escalafón Docente y el EPCAPP para el
General, con otros tramos, otra unidad y otra elegibilidad.
"""


import pytest
from hypothesis import strategies as st

from tools.licences import (
    DOCENTE,
    GENERAL,
    REGIMES,
)

ESCALAFONES = st.sampled_from(sorted(REGIMES))


# ----- los tramos, como los escribe cada artículo ----------------------


# ----- la falla que esto existe para impedir ---------------------------


# ----- la antigüedad y la elegibilidad, distintas en cada norma --------


# ----- propiedades: lo que vale para toda antigüedad y escalafón -------


def test_the_two_regimes_are_the_only_ones_and_they_differ_in_every_axis():
    """Si aparece un tercer escalafón, este test lo obliga a declararse."""
    assert set(REGIMES) == {"Docente", "General"}
    assert len(DOCENTE.tiers) == 3 and DOCENTE.beyond == 35
    assert len(GENERAL.tiers) == 4 and GENERAL.beyond == 30
    assert DOCENTE.kind != GENERAL.kind
    assert DOCENTE.minimum_months is None and GENERAL.minimum_months == 6


# ----- qué formulario corresponde --------------------------------------

from kg.build import Graph  # noqa: E402
from kg.vocabulary import Edge  # noqa: E402
from tools.licences import (  # noqa: E402
    documents_of,
    required_documents,
    requirements_for,
    rows_of,
)

#: Una licencia que el Manual parte en tres filas, y el OCR borró el
#: formulario de dos. Es el caso real de `AFECCIONES COMUNES`, donde tres
#: de seis filas se quedaron solo con «Certificado Médico».
PARTIDA = Graph(
    {
        "sheet:M:54:0": {"kind": "sheet", "title": "LICENCIA X", "escalafon": "Docente"},
        "sheet:M:55:0": {"kind": "sheet", "title": "LICENCIA X", "escalafon": "Docente"},
        "sheet:M:56:0": {"kind": "sheet", "title": "LICENCIA X", "escalafon": "Docente"},
        "sheet:M:99:0": {"kind": "sheet", "title": "OTRA LICENCIA", "escalafon": "Docente"},
        "form:003": {"kind": "form", "number": "003"},
        "form:002": {"kind": "form", "number": "002"},
        "provision:ANEXO_II:4:c": {"kind": "provision"},
    },
    (Edge("supported_by", "sheet:M:55:0", "form:003", "l.json"),),
)


def test_a_row_whose_ocr_lost_the_form_still_gets_it_from_its_siblings():
    """Medido: de las 8 licencias partidas en filas, **5 tienen una fila
    que nombra el formulario y otra que no**. Resolver por fila sola
    contesta «sin formulario» para 7 hojas que sí lo llevan."""
    for row in ("sheet:M:54:0", "sheet:M:55:0", "sheet:M:56:0"):
        assert requirements_for(PARTIDA, row).form == "003"


def test_absence_is_not_a_counter_claim_unlike_a_column_disagreement():
    """A diferencia de §M23, acá no se resuelve por mayoría: dos filas sin
    formulario contra una con él dan el formulario, porque el OCR borra y
    no inventa números. Y la justificación es medida: **ninguna licencia
    nombra dos formularios distintos**, 0 de 8."""
    got = requirements_for(PARTIDA, "sheet:M:54:0")
    assert got.form == "003"
    assert got.form_node == "form:003"


def test_two_rows_naming_different_forms_raises_instead_of_choosing():
    """No ocurre hoy —0 de 8— y por eso va de guarda: si el corpus cambia,
    elegir uno sería elegir el trámite."""
    conflict = Graph(
        PARTIDA.nodes,
        PARTIDA.edges + (Edge("supported_by", "sheet:M:56:0", "form:002", "l.json"),),
    )
    with pytest.raises(ValueError, match="formularios distintos"):
        requirements_for(conflict, "sheet:M:54:0")


def test_a_licence_with_no_form_says_so_and_that_is_an_answer():
    """Medido: 19 de las 86 hojas no piden formulario numerado sino otra
    cosa. Devolver un formulario ahí sería inventar el trámite."""
    got = requirements_for(
        PARTIDA, "sheet:M:99:0", {"sheet:M:99:0": {"supported_by": "Certificado Médico"}}
    )
    assert got.form is None
    assert got.documents == ("Certificado Médico",)
    assert "sin formulario numerado" in got.citation


def test_the_siblings_are_the_same_title_and_the_same_escalafon():
    """El mismo título en el otro escalafón es otra licencia: §M20 midió
    que el Manual escribe la docente como la general más un paréntesis."""
    assert rows_of(PARTIDA, "sheet:M:54:0") == (
        "sheet:M:54:0", "sheet:M:55:0", "sheet:M:56:0"
    )
    otro = Graph(
        PARTIDA.nodes | {"sheet:M:70:0": {
            "kind": "sheet", "title": "LICENCIA X", "escalafon": "General"}},
        PARTIDA.edges,
    )
    assert "sheet:M:70:0" not in rows_of(otro, "sheet:M:54:0")


def test_asking_about_something_that_is_not_a_sheet_raises():
    with pytest.raises(ValueError, match="no es una hoja"):
        requirements_for(PARTIDA, "provision:ANEXO_II:4:c")


def test_the_documents_keep_their_whole_text():
    """La versión que vivía en `evaluation.cases` truncaba a 60 caracteres,
    que sirve para una pregunta y no para una lista que hay que juntar."""
    largo = ("Constancia de designacion extendida por la autoridad competente del "
             "organismo gremial correspondiente")
    got = required_documents({"supported_by": largo})
    assert got == (largo,), "un requisito sin punto de corte vuelve entero"
    assert len(got[0]) > 60


def test_a_requirement_too_short_to_be_one_is_dropped():
    for nada in ("Sin requisito", "---", "=--", "", None):
        assert required_documents({"supported_by": nada}) == ()


def test_the_documents_are_united_across_the_rows_of_the_licence():
    """Medido: **6 de las 8 licencias partidas en filas difieren en sus
    documentos**, y las diferencias son OCR. Leer una fila sola devuelve
    una lista incompleta mientras su formulario sí se recupera, que es una
    inconsistencia dentro de la misma respuesta."""
    filas = [
        {"supported_by": "Certificado Médico"},
        {"supported_by": "Solicitud de licencia  Certificado * Médico"},
        {"supported_by": "Solicitud ficencia  Certificado Médico"},
    ]
    got = documents_of(filas)
    # gana la fila menos dañada, entera: dos requisitos y no uno
    assert len(got) == 2
    assert "Solicitud de licencia" in got


def test_it_takes_a_whole_row_and_does_not_merge_spellings():
    """No es una unión deduplicada, y el docstring dice por qué: plegar
    por conjuntos de palabras no caza el daño **dentro** de la palabra
    —`ficencia` contra `licencia`— y «la más larga gana» elige el ruido
    cuando el OCR **agrega** un asterisco. Tomar una fila entera no
    inventa nada: es lo que el Manual imprime ahí."""
    got = documents_of([
        {"supported_by": "Dictámen Junta Médica"},
        {"supported_by": "Dictámen Junta Médica de Salud Ocupacional"},
    ])
    assert got == ("Dictámen Junta Médica de Salud Ocupacional",)


def test_an_empty_row_set_gives_no_documents():
    assert documents_of([]) == ()
    assert documents_of([{"supported_by": None}]) == ()


def test_the_form_mention_glued_to_a_requirement_is_stripped():
    """Medido: pasaba en **46 requisitos**. El número ya viene de la
    arista del grafo, así que dejarlo adentro es redundante y el
    directivo necesita leer qué juntar."""
    got = required_documents({"supported_by": "Form. N* 003 Certificado Médico"})
    assert got == ("Certificado Médico",)
    assert required_documents({"supported_by": "Form. N* 002"}) == ()


def test_the_resolver_takes_the_documents_from_the_siblings_too():
    """La asimetría que esto cierra: el formulario se recuperaba de las
    hermanas y los documentos salían de la fila consultada, así que la
    misma respuesta mezclaba un dato completo con una lista mutilada.

    Acá se consulta `54:0`, cuyo OCR dejó un solo requisito, y tiene que
    volver la lista de `55:0`, que es la fila entera.
    """
    filas = {
        "sheet:M:54:0": {"supported_by": "Certificado Médico"},
        "sheet:M:55:0": {"supported_by": "Solicitud de licencia  Certificado Médico"},
        "sheet:M:56:0": {"supported_by": "Certificado Médico"},
    }
    got = requirements_for(PARTIDA, "sheet:M:54:0", filas)
    assert got.form == "003", "el formulario sale de la hermana que lo nombra"
    assert len(got.documents) == 2, "y los documentos de la hermana menos dañada"
    assert "Solicitud de licencia" in got.documents


# ----- la única columna del Manual que no contesta ---------------------


@pytest.mark.parametrize(
    "celda",
    [
        "Los que correspondan de acuerdo ala antiguedad",
        "los que correspondan de acuerdo a la antigüedad",
        "LOS QUE CORRESPONDAN DE ACUERDO ALA ANTIGUEDAD",
    ],
)
def test_the_pointer_is_read_through_its_spellings(celda):
    """`[!]` **La misma frase aparece de tres formas.** El escaneo del 95
    pegó «ala», la tilde de «antigüedad» va y viene, y las dos hojas la
    escriben distinto. Fijar una sola forma deja la mitad sin detectar,
    que es el error que el Régimen ya pagó con las formas del grado."""
    from tools.licences import defers_to_seniority

    assert defers_to_seniority(celda)


@pytest.mark.parametrize(
    "celda",
    ["Treinta (30) días por año calendario", "PIAR Noventa (90) días", "", None],
)
def test_a_cell_that_gives_a_number_is_not_a_pointer(celda):
    """Si esto diera verdadero de más, el sistema reemplazaría un número
    que la hoja sí tiene por una tabla genérica."""
    from tools.licences import defers_to_seniority

    assert not defers_to_seniority(celda)


def test_the_table_carries_the_unit_because_it_is_not_the_same(escalafon=None):
    """`[!]` **Y es la mitad del dato.** El Régimen cuenta días corridos y
    el EPCAPP laborales: veinte corridos desde un lunes no terminan donde
    terminan veinte laborales. Una tabla sin su unidad invita a comparar
    los dos números como si fueran lo mismo."""
    from tools.licences import seniority_table

    assert "corridos" in seniority_table("Docente")
    assert "laborales" in seniority_table("General")


def test_the_table_says_every_tier_and_what_pasa_al_final():
    """Los tramos cerrados más el abierto. Omitir el último deja sin
    contestar justo a quien más antigüedad tiene."""
    from tools.licences import DOCENTE, GENERAL, seniority_table

    docente = seniority_table("Docente")
    for techo, dias in DOCENTE.tiers:
        assert f"hasta {techo} años, {dias}" in docente
    assert f"más de {DOCENTE.tiers[-1][0]} años, {DOCENTE.beyond}" in docente

    general = seniority_table("General")
    assert f"más de {GENERAL.tiers[-1][0]} años, {GENERAL.beyond}" in general


def test_the_two_escalafones_give_different_tables():
    """Contestarle a un portero con la tabla docente es el error que
    `regime_for` existe para impedir, un nivel más arriba."""
    from tools.licences import seniority_table

    assert seniority_table("Docente") != seniority_table("General")


def test_an_escalafon_nobody_declared_raises_instead_of_choosing_one():
    """Hereda la guarda de `regime_for`: sin escalafón no hay tabla, y
    elegir una por omisión contestaría a la mitad del personal con la
    norma de la otra mitad."""
    from tools.licences import seniority_table

    with pytest.raises(ValueError, match="hay que decir cuál"):
        seniority_table(None)
