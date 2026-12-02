"""Tests for the contract of the answer.

The rule the architecture rests on is that the model does not decide, it
writes. That only means something if a field cannot exist without
something holding it up, and if a column nobody could settle says so
instead of going quiet. Both are enforced here rather than hoped for.
"""

import pytest
from pydantic import ValidationError

from kg.ficha import Case, Ficha, Supported, escalafon_of, fill
from kg.graph import Graph
from kg.query import closure
from kg.vocabulary import Edge
from rag.ingestion.record import LICENCE_FIELDS


def sheet(page, row=0, **columns):
    return {
        "kind": "sheet", "title": "LICENCIA", "page": page, "row": row,
        **dict.fromkeys(LICENCE_FIELDS), **columns,
    }


def test_a_field_cannot_exist_without_support():
    """A value nobody can trace back is one the model could have invented."""
    with pytest.raises(ValidationError):
        Supported(value="Treinta (30) días", support=())


def test_a_support_of_blanks_is_not_support():
    """It would pass a length check and name nothing."""
    with pytest.raises(ValidationError, match="name a node"):
        Supported(value="30", support=("  ",))


def test_a_ficha_refuses_a_field_the_template_does_not_have():
    """A consumer reading the twelve columns would ignore it silently."""
    with pytest.raises(ValidationError, match="not columns of the template"):
        Ficha(
            case=Case(asked="x"), licence="licence:A:Docente",
            fields={"dias": Supported(value="30", support=("sheet:M:1:0",))},
        )


def test_a_column_cannot_be_answered_and_unanswered_at_once():
    with pytest.raises(ValidationError, match="at once"):
        Ficha(
            case=Case(asked="x"), licence="licence:A:Docente",
            fields={"days": Supported(value="30", support=("sheet:M:1:0",))},
            unanswered={"days": "blank"},
        )


def test_the_case_asks_for_the_escalafon_first():
    """Without it the question has two answers and picking one is the

    failure the Manual's own index is organised to prevent.
    """
    assert Case(asked="x").missing[0] == "escalafon"
    assert "escalafon" not in Case(asked="x", escalafon="Docente").missing


def test_a_licence_no_sheet_documents_answers_nothing_and_says_why():
    """Silence on every column would read as a licence with no conditions."""
    graph = Graph({"licence:A:Docente": {"kind": "licence"}}, ())
    made = fill(graph, closure(graph, "licence:A:Docente"), Case(asked="x"))
    assert not made.fields
    assert made.complete
    assert set(made.unanswered) == set(LICENCE_FIELDS)
    assert "no sheet" in made.unanswered["paid"]


def test_one_sheet_fills_every_column_it_carries():
    graph = Graph(
        {"sheet:M:43:0": sheet(43, days="Treinta (30)", paid="Con sueldo")},
        (),
    )
    made = fill(graph, closure(graph, "sheet:M:43:0"), Case(asked="x"))
    assert made.fields["days"].value == "Treinta (30)"
    assert made.fields["paid"].support == ("sheet:M:43:0",)
    assert made.unanswered["code"] == "the sheets leave it blank"


def test_sheets_that_disagree_leave_the_column_unanswered():
    """The same licence is printed for the capital and for the interior.

    Picking one is deciding which governs, which is a decision about
    norms and not something to do quietly while filling a form.
    """
    graph = Graph(
        {
            "sheet:M:58:0": sheet(58, days="Treinta (30)", paid="Con sueldo"),
            "sheet:M:59:0": sheet(59, days="Sesenta (60)", paid="Con sueldo"),
            "provision:A:4:b": {"kind": "provision", "article": 4, "inciso": "b"},
        },
        (
            Edge("grounded_in", "sheet:M:58:0", "provision:A:4:b", "l.json"),
            Edge("grounded_in", "sheet:M:59:0", "provision:A:4:b", "l.json"),
        ),
    )
    made = fill(graph, closure(graph, "provision:A:4:b"), Case(asked="x"))
    assert "disagree" in made.unanswered["days"]
    assert made.fields["paid"].value == "Con sueldo", "agreement is still an answer"


def test_every_field_names_the_nodes_it_rests_on():
    """So the verifier can check the support against the graph."""
    graph = Graph({"sheet:M:43:0": sheet(43, paid="Con sueldo")}, ())
    made = fill(graph, closure(graph, "sheet:M:43:0"), Case(asked="x"))
    assert made.supports == ("sheet:M:43:0",)
    assert made.fields["paid"].assumption


def test_a_field_names_only_the_sheets_that_say_it():
    """Support that covers every sheet the closure reached cannot be

    checked against anything, which is the one job it has.
    """
    graph = Graph(
        {
            "licence:A:Docente": {"kind": "licence"},
            "sheet:M:58:0": sheet(58, paid="Con sueldo", code="2000"),
            "sheet:M:59:0": sheet(59, paid="Con sueldo"),
        },
        (
            Edge("processed_by", "licence:A:Docente", "sheet:M:58:0", "i.json"),
            Edge("processed_by", "licence:A:Docente", "sheet:M:59:0", "i.json"),
        ),
    )
    made = fill(graph, closure(graph, "licence:A:Docente"), Case(asked="x"))
    assert made.fields["code"].support == ("sheet:M:58:0",), "only 58 says the code"
    assert set(made.fields["paid"].support) == {"sheet:M:58:0", "sheet:M:59:0"}


def test_asking_about_one_sheet_answers_about_that_sheet():
    """Its siblings document the same licence for another region, and

    merging them turns a question that had an answer into a disagreement.
    """
    graph = Graph(
        {
            "sheet:M:58:0": sheet(58, days="Treinta (30)"),
            "sheet:M:59:0": sheet(59, days="Sesenta (60)"),
            "provision:A:4:b": {"kind": "provision"},
        },
        (
            Edge("grounded_in", "sheet:M:58:0", "provision:A:4:b", "l.json"),
            Edge("grounded_in", "sheet:M:59:0", "provision:A:4:b", "l.json"),
        ),
    )
    made = fill(graph, closure(graph, "sheet:M:58:0"), Case(asked="x"))
    assert made.fields["days"].value == "Treinta (30)"
    assert "provision:A:4:b" in made.fields["days"].support, "its ground still holds it up"


def test_the_ground_of_another_licence_is_not_support():
    """The closure reaches a neighbouring provision; it holds up nothing here."""
    graph = Graph(
        {
            "sheet:M:58:0": sheet(58, paid="Con sueldo"),
            "provision:A:4:b": {"kind": "provision"},
            "provision:A:4:e": {"kind": "provision"},
        },
        (
            Edge("grounded_in", "sheet:M:58:0", "provision:A:4:b", "l.json"),
            Edge("conditions", "provision:A:4:b", "provision:A:4:e", "r.json"),
        ),
    )
    made = fill(graph, closure(graph, "sheet:M:58:0"), Case(asked="x"))
    assert "provision:A:4:e" not in made.fields["paid"].support


# --- el escalafón, que es el supuesto bajo el que vale cada campo --------
#
# Medido: de los 61 títulos de hoja, **4 existen en los dos escalafones**, y
# en los cuatro difieren los días y la antigüedad. `LICENCIA POR ADOPCION` son
# 45 días sin requisito para un docente y 60 con diez meses para un agente
# del escalafón general. Una respuesta de la mitad equivocada no es
# aproximadamente correcta.


def test_the_ficha_says_which_escalafon_it_answered_for():
    """Without it, a ficha built from docente sheets for a case that never

    said its escalafón looks identical to one built for a known docente —
    and nothing in it says which half of the staff it applies to.
    """
    graph = Graph(
        {"sheet:M:43:0": {"kind": "sheet", "escalafon": "Docente", "days": "Diez (10)"}}, ()
    )
    made = fill(graph, closure(graph, "sheet:M:43:0"), Case(asked="x"))
    assert made.answered_for == "Docente"


def test_answering_the_other_escalafon_is_refused():
    """The failure the Manual's thematic index exists to prevent."""
    graph = Graph(
        {"sheet:M:43:0": {"kind": "sheet", "escalafon": "Docente", "days": "Diez (10)"}}, ()
    )
    with pytest.raises(ValidationError, match="escalafón General and answered from Docente"):
        fill(graph, closure(graph, "sheet:M:43:0"), Case(asked="x", escalafon="General"))


def test_sheets_that_disagree_on_the_escalafon_answer_for_neither():
    """Not resolvable by picking one: the four licences both escalafones

    document disagree on the days in all four, so choosing would invent
    an answer for half the staff. The graph cannot produce this today —
    no edge crosses the escalafones — which is why the ficha is where it
    is caught rather than assumed away.
    """
    from kg.ficha import _escalafon_of

    graph = Graph(
        {
            "sheet:M:1:0": {"kind": "sheet", "escalafon": "Docente"},
            "sheet:M:2:0": {"kind": "sheet", "escalafon": "General"},
        },
        (),
    )
    assert _escalafon_of(graph, ["sheet:M:1:0", "sheet:M:2:0"]) is None


def test_a_sheet_with_no_escalafon_answers_for_none():
    """Six of the 86 sheets sit before the Manual splits into its two

    parts, so they are common to both and the section cannot say.
    """
    from kg.ficha import _escalafon_of

    graph = Graph({"sheet:M:1:0": {"kind": "sheet"}}, ())
    assert _escalafon_of(graph, ["sheet:M:1:0"]) is None


def test_the_other_half_of_the_same_licence_is_support():
    """The Régimen splits a licence over two articles of the same inciso.

    `6:g` sets the days and `7:g` the pay. The Manual's sheet cites the
    second, so a `days` of «Diez (10) días» cited an article where no ten
    appears. Measured: 13 of 34 day-counts cited no article holding their
    own number.
    """
    graph = Graph(
        {
            "sheet:M:63:0": sheet(63, days="Diez (10) días"),
            "provision:ANEXO_II:7:g": {"kind": "provision"},
            "provision:ANEXO_II:6:g": {"kind": "provision"},
        },
        (
            Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:7:g", "l.json"),
            Edge("conditions", "provision:ANEXO_II:6:g", "provision:ANEXO_II:7:g", "r.json"),
        ),
    )
    made = fill(graph, closure(graph, "sheet:M:63:0"), Case(asked="x"))
    assert "provision:ANEXO_II:6:g" in made.fields["days"].support


def test_the_same_inciso_rule_is_what_separates_the_two():
    """Same inciso, different article is one licence; same article,
    different inciso is two."""
    from kg.ficha import _same_inciso

    assert _same_inciso("provision:ANEXO_II:6:g", "provision:ANEXO_II:7:g")
    assert not _same_inciso("provision:ANEXO_II:4:b", "provision:ANEXO_II:4:e")
    assert not _same_inciso("provision:ANEXO_II:6:g", "provision:EPCAPP:6:g")
    assert not _same_inciso("provision:ANEXO_II:6:g", "provision:ANEXO_II:6:g")


# --- una licencia partida en filas, que el OCR hace parecer un desacuerdo ---


def rows(title, column, *values, escalafon="Docente"):
    """Varias filas del Manual para la misma licencia, cada una con su valor."""
    nodes = {"provision:ANEXO_II:6:g": {"kind": "provision"}}
    edges = []
    for i, value in enumerate(values):
        name = f"sheet:M:{50 + i}:0"
        nodes[name] = {"kind": "sheet", "title": title, "escalafon": escalafon, column: value}
        edges.append(Edge("grounded_in", name, "provision:ANEXO_II:6:g", "l.json"))
    return Graph(nodes, tuple(edges))


def test_the_same_value_with_a_lost_accent_is_not_a_disagreement():
    """Seis filas de una licencia; dos las escaneó mal. Abstenerse ahí
    pierde un dato que seis filas acuerdan."""
    graph = rows(
        "LICENCIA PARA TRATAMIENTO", "days",
        "Treinta (30) días", "Treinta (30) días", "Treinta (30) dias",
    )
    made = fill(graph, closure(graph, "provision:ANEXO_II:6:g"), Case(asked="x"))
    assert "days" in made.fields
    assert made.fields["days"].value == "Treinta (30) días"  # gana la grafía mayoritaria


def test_a_strict_majority_settles_it():
    graph = rows("LICENCIA X", "day_kind", "Hábiles", "Hábiles", "Hábites")
    made = fill(graph, closure(graph, "provision:ANEXO_II:6:g"), Case(asked="x"))
    assert made.fields["day_kind"].value == "Hábiles"


def test_a_tie_abstains_instead_of_guessing():
    """Dos filas que dicen cosas distintas y ninguna manda: el contrato
    dice abstenerse, no desempatar por largo — medido, desempatar por
    largo triplica los errores."""
    graph = rows("LICENCIA X", "days", "Diez (10) días", "Veinte (20) días")
    made = fill(graph, closure(graph, "provision:ANEXO_II:6:g"), Case(asked="x"))
    assert "days" not in made.fields
    assert "disagree" in made.unanswered["days"]


def test_sheets_of_different_licences_are_never_settled_by_counting():
    """Dos licencias que comparten artículo no son una partida en filas:
    la ambigüedad es real y la tiene que resolver la pregunta."""
    graph = rows(
        "LICENCIA X", "days", "Diez (10) días", "Diez (10) días", "Veinte (20) días"
    )
    graph.nodes["sheet:M:52:0"]["title"] = "LICENCIA Y"
    made = fill(graph, closure(graph, "provision:ANEXO_II:6:g"), Case(asked="x"))
    # hay mayoría 2-1, y no alcanza: son dos licencias distintas
    assert "days" not in made.fields
    assert "disagree" in made.unanswered["days"]


def test_the_support_names_only_the_rows_that_said_it():
    """Soporte que cubre todo no se puede chequear contra nada."""
    graph = rows("LICENCIA X", "day_kind", "Hábiles", "Hábiles", "Hábites")
    made = fill(graph, closure(graph, "provision:ANEXO_II:6:g"), Case(asked="x"))
    hojas = [s for s in made.fields["day_kind"].support if s.startswith("sheet:")]
    assert sorted(hojas) == ["sheet:M:50:0", "sheet:M:51:0"]


def test_two_rows_that_differ_only_in_an_accent_still_answer():
    """El caso que la mayoría estricta no puede: empate 1-1 entre dos

    grafías del mismo valor. Sin plegar tildes se abstiene, y lo que se
    pierde es un dato que las dos filas acuerdan.
    """
    from kg.ficha import folded

    graph = rows("LICENCIA X", "days", "Treinta (30) días", "Treinta (30) dias")
    made = fill(graph, closure(graph, "provision:ANEXO_II:6:g"), Case(asked="x"))
    assert "days" in made.fields, "un empate entre dos grafías no es un desacuerdo"
    assert folded(made.fields["days"].value) == folded("Treinta (30) dias")


# --- y nada de eso lo decide el orden de las aristas --------------------
#
# Invertirlas no es una permutación hipotética: es la diferencia entre el
# grafo recién construido y el que se lee del archivo, porque `graph.save`
# las ordena por `(kind, start, end)` y `kg.build` las deja como las armó.
# Medido sobre el grafo guardado, 100 columnas empatan en grafía.


def reversed_edges(graph):
    return Graph(graph.nodes, tuple(reversed(graph.edges)))


def both_ways(graph, entry="provision:ANEXO_II:6:g"):
    """La misma ficha con las aristas en los dos órdenes."""
    return tuple(
        fill(g, closure(g, entry), Case(asked="x")) for g in (graph, reversed_edges(graph))
    )


def test_the_spelling_a_tie_picks_does_not_depend_on_the_edges():
    """Empate 1-1 entre dos grafías del mismo valor: lo rompía el orden de

    inserción de `said`, que es el de las hojas, que es el de las aristas.
    """
    uno, otro = both_ways(
        rows("LICENCIA X", "days", "Treinta (30) dias", "Treinta (30) días")
    )
    assert uno.fields["days"].value == otro.fields["days"].value


def test_the_support_names_the_rows_in_an_order_the_edges_do_not_decide():
    """Tres filas, dos que acuerdan: cuáles sostienen el valor es el

    mismo conjunto en los dos órdenes y **el mismo orden**, porque el
    soporte se serializa en la fila de la corrida y en la respuesta.
    """
    uno, otro = both_ways(
        rows("LICENCIA X", "days",
             "Treinta (30) dias", "Treinta (30) días", "Treinta (30) dias")
    )
    assert uno.fields["days"].support == otro.fields["days"].support


# --- el tercer camino: contestar desde la ley cuando no hay ficha --------
#
# Medido: de las 284 provisiones del grafo, **231 no llegan a ninguna hoja**
# — 79 del Anexo II y 152 del EPCAPP — y las 231 tienen texto propio. O sea
# que el 81% de las provisiones enruta por acá. Y hasta este bloque no había
# un solo test: `grep` en `tests/` no encontraba nada.


def test_a_provision_no_sheet_documents_answers_from_the_law():
    """No es una licencia sin condiciones: es una sin ficha en el Manual.

    Las dos se verían igual con la ficha en blanco, y son cosas
    distintas para un directivo que tiene que decidir si tramitar.
    """
    graph = Graph({"provision:ANEXO_II:10:-": {"kind": "provision"}}, ())
    made = fill(graph, closure(graph, "provision:ANEXO_II:10:-"), Case(asked="x"))
    assert made.fields == {}
    assert set(made.unanswered) == set(LICENCE_FIELDS)
    assert all(why == "no sheet of the Manual documents this"
               for why in made.unanswered.values())
    assert made.licence == "provision:ANEXO_II:10:-"


def test_no_sheet_at_all_and_a_sheet_that_leaves_it_blank_say_different_things():
    """El primero es un hueco del corpus; el segundo, del Manual. Juntarlos
    pierde cuál de los dos se puede conseguir."""
    sin_ficha = Graph({"provision:ANEXO_II:10:-": {"kind": "provision"}}, ())
    vacia = Graph(
        {
            "provision:ANEXO_II:6:g": {"kind": "provision"},
            "sheet:M:63:0": {"kind": "sheet", "title": "LICENCIA X", "days": "Diez (10)"},
        },
        (Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),),
    )
    a = fill(sin_ficha, closure(sin_ficha, "provision:ANEXO_II:10:-"), Case(asked="x"))
    b = fill(vacia, closure(vacia, "provision:ANEXO_II:6:g"), Case(asked="x"))
    assert a.unanswered["paid"] == "no sheet of the Manual documents this"
    assert b.unanswered["paid"] == "the sheets leave it blank"
    assert a.unanswered["paid"] != b.unanswered["paid"]


def test_a_ficha_with_no_sheet_rests_on_nothing_and_says_so():
    """`supports` vacío es lo que hace que el veredicto sea abstención y no
    acierto: sin esto una ficha en blanco podría puntuar como completa."""
    graph = Graph({"provision:ANEXO_II:10:-": {"kind": "provision"}}, ())
    made = fill(graph, closure(graph, "provision:ANEXO_II:10:-"), Case(asked="x"))
    assert made.supports == ()
    assert made.answered_for is None


def test_complete_is_true_even_for_the_blank_ficha_and_is_not_a_coverage_signal():
    """**Trampa declarada.** `complete` solo dice que ninguna columna quedó

    sin clasificar, y `fill` siempre las clasifica todas, así que es
    verdadero por construcción — incluido el caso en que no contestó
    nada. No sirve como condición de emisión: `arquitectura.html` §8 ata
    una regla a `cobertura_completa` y esa regla pasaría siempre.
    """
    graph = Graph({"provision:ANEXO_II:10:-": {"kind": "provision"}}, ())
    made = fill(graph, closure(graph, "provision:ANEXO_II:10:-"), Case(asked="x"))
    assert made.fields == {}
    assert made.complete is True, "si esto cambia, revisar la regla de emisión de la épica ④"


# ----- la situación de revista, cuando el caso la trae ------------------


def _partidas():
    """Una provisión que funda dos filas de la misma licencia, una por
    situación de revista, discrepando en los días — que es la forma que
    `provision:ANEXO_II:4:a` tiene en el corpus real con cuatro."""
    return Graph(
        {
            "sheet:M:54:0": {**sheet(54, days="Treinta (30)"),
                             "situaciones": ["titular", "interino"]},
            "sheet:M:55:0": {**sheet(55, days="Sesenta (60)"),
                             "situaciones": ["suplente"]},
            "provision:A:4:a": {"kind": "provision", "article": 4, "inciso": "a"},
        },
        (
            Edge("grounded_in", "sheet:M:54:0", "provision:A:4:a", "l.json"),
            Edge("grounded_in", "sheet:M:55:0", "provision:A:4:a", "l.json"),
        ),
    )


def test_the_situacion_the_case_brings_picks_the_row_that_serves_it():
    """**La otra mitad de `answer._gaps`**: sin esto, preguntar la
    situación de revista no cambiaría nada y la columna seguiría en
    blanco por discrepancia."""
    graph = _partidas()
    made = fill(graph, closure(graph, "provision:A:4:a"),
                Case(asked="x", situacion_de_revista="Suplente"))
    assert made.fields["days"].value == "Sesenta (60)"
    assert "days" not in made.unanswered


def test_without_the_datum_the_column_still_says_the_rows_disagree():
    """Y el comportamiento de antes queda intacto donde el dato no está:
    elegir una fila sin saber cuál corresponde es la decisión que esto
    existe para no tomar en silencio."""
    graph = _partidas()
    made = fill(graph, closure(graph, "provision:A:4:a"), Case(asked="x"))
    assert "disagree" in made.unanswered["days"]


def test_a_situacion_that_no_row_serves_keeps_every_row():
    """**Inclusivo**: §M16 midió que un filtro estricto saca la hoja
    correcta del pozo cuando la etiqueta falta. Quedarse sin hojas
    convertiría una respuesta parcial en «ninguna hoja documenta esto»,
    que es falso."""
    graph = _partidas()
    made = fill(graph, closure(graph, "provision:A:4:a"),
                Case(asked="x", situacion_de_revista="Permanente"))
    assert "disagree" in made.unanswered["days"], "las dos filas siguen en juego"


def test_a_row_that_serves_everyone_is_never_filtered_out():
    """La hoja que dice `todos` sirve a cualquiera, así que ninguna
    respuesta la puede dejar afuera.

    `[!]` **Con dos filas y no con una, y lo decidió un mutante que
    sobrevivió.** La primera versión ponía una sola hoja `todos` y pedía
    «Interino»: sacar la cláusula de `todos` dejaba el filtro vacío, el
    `or sheets` devolvía esa única hoja igual, y el test pasaba sin que
    la cláusula existiera. Con una fila `todos` y otra `titular` la
    diferencia se ve: o queda la de `todos` y contesta, o quedan las dos
    y discrepan.
    """
    graph = Graph(
        {
            "sheet:M:60:0": {**sheet(60, days="Dos (2) años"), "situaciones": ["todos"]},
            "sheet:M:61:0": {**sheet(61, days="Tres (3) años"), "situaciones": ["titular"]},
            "provision:A:4:c": {"kind": "provision", "article": 4, "inciso": "c"},
        },
        (
            Edge("grounded_in", "sheet:M:60:0", "provision:A:4:c", "l.json"),
            Edge("grounded_in", "sheet:M:61:0", "provision:A:4:c", "l.json"),
        ),
    )
    made = fill(graph, closure(graph, "provision:A:4:c"),
                Case(asked="x", situacion_de_revista="Interino"))
    assert made.fields["days"].value == "Dos (2) años"
    assert "days" not in made.unanswered


def test_a_field_the_case_does_not_know_is_refused_and_not_dropped():
    """**El endpoint toma un `Case` como cuerpo**, así que un campo mal
    escrito entraba y se perdía.

    `{"asked": …, "escalafón": "Docente"}` —con tilde, que es como lo
    escribe cualquiera— devolvía 200 y el sistema contestaba sin el
    escalafón, o lo repreguntaba teniéndolo delante. Ahora sale 422
    nombrando el campo.
    """
    with pytest.raises(ValidationError):
        Case(asked="x", **{"escalafón": "Docente"})
    assert Case(asked="x", escalafon="Docente").escalafon == "Docente"


# --- el escalafón que la consulta ya dice -----------------------------


def test_the_question_names_the_escalafon_and_it_is_not_asked_for():
    """Lo que el directivo escribió no se le vuelve a pedir.

    Es una regla del Manual y no una heurística: su índice temático existe
    para que un agente del escalafón general no termine en la hoja
    docente, y `sources.escalafon` ya la aplica del lado del documento.
    """
    assert escalafon_of("una maestra tuvo un bebe, que licencia le toca") == "Docente"
    assert escalafon_of("puedo echar a un portero que llega tarde siempre") == "General"
    assert escalafon_of("un preceptor pide licencia") == "Docente"
    assert escalafon_of("una administrativa se casa") == "General"


def test_a_question_that_names_nobody_leaves_the_datum_missing():
    """Y entonces sí corresponde preguntarlo: «licencia por mudanza» no
    dice de quién, y los días cambian según el puesto."""
    assert escalafon_of("me corresponde licencia por mudanza") is None
    assert escalafon_of("cuantos dias de licencia te dan por casamiento?") is None


def test_a_question_that_names_both_does_not_choose():
    """**No es prudencia genérica.** Una consulta que nombra una maestra y
    un portero pregunta por dos personas, y elegir una sería adivinar
    justo donde el Manual separa. Medido: de las 19 preguntas del set sin
    escalafón declarado, 6 nombran un rol y **ninguna nombra los dos**, así
    que esta rama no se ejercita sobre el corpus real — y por eso va acá.
    """
    assert escalafon_of("la maestra pregunta por el portero de la escuela") is None


def test_the_plural_and_the_capital_are_the_same_role():
    """El plural se reconoce igual, que es lo que la subcadena daba gratis
    y el límite de palabra tenía que conservar."""
    assert escalafon_of("las maestras tienen licencia por examen") == "Docente"
    assert escalafon_of("LOS PORTEROS cobran el presentismo?") == "General"


def test_a_role_that_contains_another_does_not_steal_it():
    """`[!]` **`maestranza` caía en Docente, y es el escalafón contrario.**

    La primera versión comparaba por **subcadena** y su docstring afirmaba
    —sin medirlo— que «ninguno de estos diez es prefijo de otra cosa que
    aparezca en una consulta de licencias». `maestra` es prefijo de
    `maestranza`, que es personal de servicios de una escuela y por lo
    tanto **General**. La consecuencia era que `_gaps` dejaba de pedir el
    dato que §M16 midió como decisivo, por una inferencia al revés.
    """
    assert escalafon_of("una señora de maestranza se casa") == "General"
    assert escalafon_of("el personal de maestranza pide licencia") == "General"


def test_a_word_that_merely_starts_like_a_role_is_not_one():
    """`profesorado` no es `profesor`: es el cuerpo docente como
    institución, y una pregunta sobre él no dice de quién se trata."""
    assert escalafon_of("el profesorado tiene licencia por examen") is None


def test_naming_a_role_of_each_escalafon_chooses_neither():
    """`[v]` **Y esto es la regla trabajando, no un hueco**: «auxiliar
    docente» nombra uno de cada lado, y elegir sería adivinar justo donde
    el Manual separa."""
    assert escalafon_of("una auxiliar docente pide licencia") is None


# ----- la columna que la hoja no contesta, calculada por la tool -------


def _ordinaria(escalafon, dias="Los que correspondan de acuerdo ala antiguedad"):
    """Un grafo con la hoja de licencia ordinaria y la provisión que la funda."""
    nodes = {
        "sheet:M:53:0": sheet(53, title="LICENCIA ORDINARIA", escalafon=escalafon, days=dias),
        "provision:ANEXO_II:3:-": {"kind": "provision", "article": 3, "inciso": None},
    }
    edges = (Edge("grounded_in", "sheet:M:53:0", "provision:ANEXO_II:3:-", "licencias.json"),)
    return Graph(nodes, edges)


@pytest.mark.parametrize(
    ("escalafon", "unidad", "primero"),
    [("Docente", "corridos", "hasta 5 años, 20"), ("General", "laborales", "hasta 5 años, 10")],
)
def test_the_sheet_that_points_at_the_norm_gets_the_table_the_norm_fixes(
    escalafon, unidad, primero
):
    """`[!]` **Es la única columna del Manual que no contesta, y falla
    medido.** Las 86 hojas tabulan un número, y las dos de licencia
    ordinaria dicen «los que correspondan de acuerdo ala antiguedad». Las
    dos preguntas de los 60 por esa licencia fallaban las dos, llegando a
    la hoja correcta: lo que faltaba no era recuperación."""
    g = _ordinaria(escalafon)
    ficha = fill(g, closure(g, "provision:ANEXO_II:3:-"),
                 Case(asked="cuántos días", escalafon=escalafon))
    dias = ficha.fields["days"]
    assert unidad in dias.value and primero in dias.value


def test_the_support_moves_to_the_provision_that_fixes_the_tiers():
    """La hoja no dice los tramos, así que no puede sostenerlos. El
    soporte pasa a la provisión, que es lo que el Verificador va a poder
    chequear contra el grafo."""
    g = _ordinaria("Docente")
    ficha = fill(g, closure(g, "provision:ANEXO_II:3:-"),
                 Case(asked="cuántos días", escalafon="Docente"))
    assert ficha.fields["days"].support == ("provision:ANEXO_II:3:a",)


def test_the_assumption_says_why_there_is_no_single_number():
    """Sin fecha de ingreso no hay un número, y darlo igual sería inventar
    el dato que nadie dijo. El supuesto lo deja escrito en la ficha."""
    g = _ordinaria("Docente")
    ficha = fill(g, closure(g, "provision:ANEXO_II:3:-"),
                 Case(asked="cuántos días", escalafon="Docente"))
    assert "fecha de ingreso" in (ficha.fields["days"].assumption or "")


def test_a_sheet_that_gives_a_number_is_left_alone():
    """La tool se llama **sólo** donde la hoja no contesta. Si corriera
    siempre, reemplazaría los treinta días tabulados de una licencia por
    enfermedad con la tabla de vacaciones."""
    g = _ordinaria("Docente", dias="Treinta (30) días por año calendario")
    ficha = fill(g, closure(g, "provision:ANEXO_II:3:-"),
                 Case(asked="cuántos días", escalafon="Docente"))
    assert ficha.fields["days"].value == "Treinta (30) días por año calendario"
    assert ficha.fields["days"].support[0].startswith("sheet:")


def test_without_an_escalafon_the_pointer_is_left_as_the_sheet_wrote_it():
    """`regime_for` levanta sin escalafón, y con razón: son dos tablas
    distintas. Acá eso no puede romper la ficha entera, así que se deja la
    celda como está y el sistema sigue pudiendo pedir el dato."""
    g = _ordinaria(None)
    ficha = fill(g, closure(g, "provision:ANEXO_II:3:-"),
                 Case(asked="cuántos días", escalafon=None))
    assert "correspondan" in ficha.fields["days"].value


def test_only_the_days_column_is_answered_by_the_tool():
    """`[!]` **Lo cazó una mutación.** Sin el chequeo de columna, cualquier
    celda que contenga esa frase se reemplaza por la tabla de días. Las
    observaciones de una hoja bien pueden decir «los días que correspondan
    de acuerdo a la antigüedad del agente» al explicar otra cosa, y ahí la
    ficha contestaría la antigüedad de vacaciones en la columna de
    observaciones."""
    g = _ordinaria("Docente", dias="Treinta (30) días")
    g.nodes["sheet:M:53:0"]["notes"] = "los que correspondan de acuerdo ala antiguedad"
    ficha = fill(g, closure(g, "provision:ANEXO_II:3:-"),
                 Case(asked="cuántos días", escalafon="Docente"))
    assert "correspondan" in ficha.fields["notes"].value
    assert "Según antigüedad" not in ficha.fields["notes"].value
