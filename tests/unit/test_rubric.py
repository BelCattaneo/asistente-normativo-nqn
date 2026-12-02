"""Que las cuatro métricas de la rúbrica midan lo que su nombre dice.

Lo que se cuida acá no es la aritmética —sumar enteros no se rompe— sino
las cuatro decisiones que hacen que el número signifique algo, y que ya
dieron un resultado falso una vez:

1. Qué columnas entran al denominador de `Citación correcta`. Sin el corte
   la métrica daba 16% y 167 de sus 214 campos eran números que la norma
   no tiene por qué contener.
2. Que `grounded` pida **todos** los números del valor y no alguno: es la
   diferencia entre 64% y 90%.
3. Que `Abstención correcta` lea el veredicto de la política y no la
   ausencia de ficha, porque la ficha se muestra igual cuando se abstiene.
4. Que `Context Recall` vaya condicionado al veredicto: una ficha de la
   licencia equivocada puede tener doce columnas exactas de otra licencia.
"""

import pytest

from answer import REFUSED, Answer
from evaluation.rubric import (
    SUBSTANTIVE,
    Abstained,
    Cited,
    Contract,
    Coverage,
    abstained,
    cited,
    contract,
    corpus_texts,
    coverage,
    folded,
    parts_of,
    rubric,
)
from kg.ficha import Case
from kg.graph import Graph
from kg.vocabulary import Edge
from policies.gate import Evidence, Outcome, Verdict
from rag.ingestion.record import LICENCE_FIELDS


class FakeSupported:
    """Un campo de la ficha: su valor y los nodos que lo sostienen."""

    def __init__(self, value, *support: str):
        self.value = value
        self.support = support


class FakeFicha:
    def __init__(self, **fields):
        self.fields = fields
        self.supports = tuple(
            sorted({node for f in fields.values() for node in f.support})
        )


def ficha_de(**fields) -> Answer:
    return Answer(case=Case(asked="x"), ficha=FakeFicha(**fields))


NORMA = {
    "provision:A:3:a": folded("hasta cinco (5) años: veinte (20) días corridos"),
    "provision:A:7:a": folded("se concederá sin goce de haberes"),
}


# ----- Citación correcta ----------------------------------------------


def test_the_columns_it_checks_are_columns_the_manual_tabulates():
    """La guarda del módulo, dicha también acá: una columna mal escrita
    caería en `administrative` y la métrica daría un número más chico sin
    decir por qué."""
    assert set(SUBSTANTIVE) <= set(LICENCE_FIELDS)


def test_a_column_name_the_manual_does_not_tabulate_stops_the_import(monkeypatch):
    """La guarda del módulo, ejercida. Sin esto se puede borrar el chequeo
    y el test de arriba sigue verde: afirma lo mismo, pero no lo dispara.
    """
    import importlib.util

    import evaluation.rubric as module

    # Un módulo **fresco** y no `reload`: recargar reemplaza el contenido
    # del módulo cacheado, y entonces las funciones que los otros tests ya
    # importaron resuelven `Cited` a una clase nueva y dejan de comparar
    # igual contra la que ellos tienen. Medido: rompía 12 de 30.
    monkeypatch.setattr("rag.ingestion.record.LICENCE_FIELDS", ("days",))
    spec = importlib.util.spec_from_file_location("rubric_fresh", module.__file__)
    with pytest.raises(ValueError, match="no tabula"):
        spec.loader.exec_module(importlib.util.module_from_spec(spec))


def test_a_substantive_number_in_the_cited_text_is_grounded():
    got = cited(ficha_de(days=FakeSupported("Veinte (20) días", "provision:A:3:a")), NORMA)
    assert (got.checkable, got.grounded) == (1, 1)


def test_a_substantive_number_the_cited_text_does_not_say_is_not_grounded():
    """El misgrounded de Stanford: la norma correcta, la cita equivocada."""
    got = cited(
        ficha_de(seniority=FakeSupported("no inferior a seis (6) meses", "provision:A:3:a")),
        NORMA,
    )
    assert (got.checkable, got.grounded) == (1, 0)


def test_every_number_of_the_value_has_to_be_there_and_not_just_one():
    """`'veinte (20) días hasta diez (10) años'` tiene el 20 y no el 10.

    Es la decisión que separa 64% de 90% sobre los 99 casos, y aceptar
    «alguno» sería elegir el criterio por el número que da.
    """
    got = cited(
        ficha_de(days=FakeSupported("veinte (20) hasta diez (10)", "provision:A:3:a")), NORMA
    )
    assert (got.checkable, got.grounded) == (1, 0)


def test_an_administrative_column_never_enters_the_denominator():
    """`code` es CODIGO A INFORMAR: el decreto no tiene por qué contenerlo."""
    got = cited(ficha_de(code=FakeSupported("2403", "provision:A:3:a")), NORMA)
    assert (got.checkable, got.grounded, got.administrative) == (0, 0, 1)
    assert got.rate == 0.0


def test_a_value_with_no_digits_is_counted_apart_and_not_as_a_failure():
    got = cited(ficha_de(paid=FakeSupported("Con sueldo", "provision:A:3:a")), NORMA)
    assert (got.checkable, got.unverifiable) == (0, 1)


def test_it_reads_every_support_and_not_the_first_one():
    """Y el primero es **siempre la hoja**: `fill` arma el soporte como
    `tuple(from_sheets) + _grounds_of(...)` (`kg/ficha.py:251`), así que un
    campo real cita la hoja primero y la provisión después. Mirar solo el
    primero daría cero fundado en todo el set, y seguiría pareciendo una
    medición.
    """
    answer = ficha_de(
        days=FakeSupported("Veinte (20) días", "sheet:M:1:0", "provision:A:3:a")
    )
    got = cited(answer, NORMA)
    assert (got.checkable, got.grounded) == (1, 1)


def test_the_number_can_be_in_any_of_the_provisions_the_field_cites():
    """Un campo cita más de una: `_grounds_of` agrega el salto al mismo
    inciso, y medido hay campos que citan `6:e` y `7:e` juntas. El número
    puede estar en cualquiera, así que quedarse con una sola —la primera o
    la última— contaría como no fundado algo que sí lo está.
    """
    answer = ficha_de(
        days=FakeSupported("Veinte (20) días", "provision:A:3:a", "provision:A:7:a")
    )
    assert cited(answer, NORMA).grounded == 1


def test_a_field_citing_a_node_with_no_text_is_a_failure_and_not_an_error():
    """Un nodo sin texto en el corpus no puede fundar nada. No revienta:
    cuenta como no fundado, que es lo que es."""
    got = cited(ficha_de(days=FakeSupported("Veinte (20) días", "sheet:M:1:0")), NORMA)
    assert (got.checkable, got.grounded) == (1, 0)


def test_a_ficha_that_was_never_built_contributes_nothing():
    got = cited(Answer(case=Case(asked="x"), ficha=None), NORMA)
    assert got == Cited(0, 0, 0, 0)
    assert got.rate == 0.0


def test_the_rate_is_grounded_over_checkable_and_ignores_the_other_two():
    got = Cited(checkable=4, grounded=1, administrative=99, unverifiable=99)
    assert got.rate == 0.25


# ----- Abstención correcta --------------------------------------------


def decided(outcome: Outcome, rule: str) -> Verdict:
    return Verdict(outcome=outcome, rule=rule, because="porque", evidence=Evidence())


GRAFO = Graph({}, ())


def test_an_abstention_is_what_the_policy_decided_and_not_a_missing_ficha():
    """La ficha se muestra igual cuando el veredicto es abstenerse, así que
    contar `ficha is None` contaría otra cosa."""
    answer = Answer(
        case=Case(asked="x"),
        ficha=FakeFicha(days=FakeSupported("20", "provision:A:3:a")),
        verdict=decided(Outcome.ASK, "falta_dato_determinante"),
    )
    assert abstained(answer.verdict, GRAFO, "provision:A:3:a", "sheet:M:1:0").abstentions == 1


def test_a_ficha_that_emits_is_not_an_abstention():
    answer = Answer(
        case=Case(asked="x"), ficha=FakeFicha(), verdict=decided(Outcome.EMIT, "completa")
    )
    assert abstained(answer.verdict, GRAFO, "provision:A:3:a", "sheet:M:1:0") == Abstained(0, 0)


def test_an_answer_with_no_verdict_is_not_counted_as_an_abstention():
    """`verdict is None` significa que no se consultó la política, no que
    se haya abstenido."""
    answer = Answer(case=Case(asked="x"), ficha=None, verdict=None)
    assert abstained(answer.verdict, GRAFO, "provision:A:3:a", "sheet:M:1:0") == Abstained(0, 0)


#: Un caso contestable es uno donde la hoja **se alcanza** desde la
#: provisión: `answerable` camina la clausura, así que los dos nodos
#: sueltos no alcanzan y hace falta la arista `grounded_in` que el set
#: derivado usa para construirse.
CONTESTABLE = Graph(
    {"provision:A:3:a": {"kind": "provision"}, "sheet:M:1:0": {"kind": "sheet"}},
    (Edge("grounded_in", "sheet:M:1:0", "provision:A:3:a", "test"),),
)


def test_an_abstention_on_an_answerable_case_is_a_failure_and_not_a_hit():
    """El hallazgo de §M22: sobre un set donde todo es contestable, la tasa
    correcta es cero de todas."""
    answer = Answer(
        case=Case(asked="x"), ficha=None, verdict=decided(Outcome.REFER, "sin_hoja")
    )
    got = abstained(answer.verdict, CONTESTABLE, "provision:A:3:a", "sheet:M:1:0")
    assert got == Abstained(abstentions=1, unanswerable=0)
    assert got.rate == 0.0


def test_a_case_that_declares_itself_unanswerable_does_not_ask_the_graph():
    """**La costura de §M53**: el caso dice que no se debe contestar y eso
    manda sobre lo que la clausura diría.

    El grafo acá es el contestable —la hoja cuelga de la provisión— así
    que sin el argumento esta abstención contaría como fallo. Las 10
    preguntas fuera de alcance no tienen hoja ni provisión que caminar.
    """
    answer = Answer(
        case=Case(asked="x"), ficha=None, verdict=decided(Outcome.REFER, "sin_hoja")
    )
    got = abstained(
        answer.verdict, CONTESTABLE, "provision:A:3:a", "sheet:M:1:0", can_be_answered=False
    )
    assert got == Abstained(abstentions=1, unanswerable=1)


def test_declaring_a_case_answerable_also_overrides_the_graph():
    """Y en la otra dirección, que es la que prueba que la costura no es
    un `or` disfrazado: el grafo no alcanza la hoja y el caso dice que sí
    se debía contestar, así que abstenerse fue un fallo."""
    answer = Answer(
        case=Case(asked="x"), ficha=None, verdict=decided(Outcome.REFER, "sin_hoja")
    )
    suelto = Graph(dict(CONTESTABLE.nodes), ())
    got = abstained(
        answer.verdict, suelto, "provision:A:3:a", "sheet:M:1:0", can_be_answered=True
    )
    assert got == Abstained(abstentions=1, unanswerable=0)


def test_parts_of_passes_the_declared_answerability_through():
    """Y `parts_of` lo pasa, porque es por ahí que entra el barrido y el
    arnés a mano: si se queda en `abstained`, el arnés no puede usarlo."""
    answer = Answer(
        case=Case(asked="x"), ficha=None, verdict=decided(Outcome.REFER, "sin_hoja")
    )
    expects = {"sheet": "sheet:M:1:0", "provision": "provision:A:3:a"}
    declarado = parts_of(CONTESTABLE, answer, NORMA, expects, can_be_answered=False)
    por_omision = parts_of(CONTESTABLE, answer, NORMA, expects)
    assert (declarado["abstentions"], declarado["unanswerable"]) == (1, 1)
    assert (por_omision["abstentions"], por_omision["unanswerable"]) == (1, 0)


def test_an_abstention_on_a_case_with_no_path_to_its_sheet_is_a_hit():
    """Y la contracara, que es la única forma de que la métrica sume: si la
    hoja no se alcanza desde la provisión, abstenerse estuvo bien."""
    answer = Answer(
        case=Case(asked="x"), ficha=None, verdict=decided(Outcome.REFER, "sin_hoja")
    )
    suelto = Graph(dict(CONTESTABLE.nodes), ())
    got = abstained(answer.verdict, suelto, "provision:A:3:a", "sheet:M:1:0")
    assert got == Abstained(abstentions=1, unanswerable=1)
    assert got.rate == 1.0


# ----- Formato/contrato -----------------------------------------------


def test_a_ficha_the_contract_refused_counts_as_refused_and_not_as_absent():
    answer = Answer(case=Case(asked="x"), ficha=None, why=f"{REFUSED}: otro escalafón")
    assert contract(answer) == Contract(built=0, refused=1)


def test_a_case_that_never_reached_the_contract_is_outside_the_denominator():
    """Sin entrada en el grafo no se llama a `fill`, y contarlo diría que
    el contrato rechazó algo que no vio."""
    answer = Answer(case=Case(asked="x"), ficha=None, why="nothing in the graph")
    got = contract(answer)
    assert got == Contract(0, 0)
    assert got.asked == 0 and got.rate == 0.0


def test_a_built_ficha_counts_as_the_contract_letting_it_through():
    assert contract(ficha_de(days=FakeSupported("20", "n"))) == Contract(built=1, refused=0)


# ----- Context Recall -------------------------------------------------


HOJA = {
    "kind": "sheet",
    "title": "LICENCIA POR MATRIMONIO",
    "days": "Diez (10) días",
    "paid": "Con sueldo",
}
CON_HOJA = Graph({"sheet:M:1:0": HOJA}, ())


def test_coverage_counts_the_columns_the_sheet_documents_and_not_the_twelve():
    """Una hoja puede documentar dos: pedirle doce sería castigarla por lo
    que el Manual no escribió."""
    answer = ficha_de(days=FakeSupported("Diez (10) días", "n"))
    got = coverage(CON_HOJA, answer, "sheet:M:1:0")
    assert got == Coverage(expected=2, resolved=1)
    assert got.rate == 0.5


def test_a_column_answered_with_another_value_does_not_count_as_resolved():
    answer = ficha_de(days=FakeSupported("Veinte (20) días", "n"))
    assert coverage(CON_HOJA, answer, "sheet:M:1:0").resolved == 0


def test_a_column_answered_with_the_other_spelling_counts_as_resolved():
    """La pregunta es si la columna quedó resuelta, no si la cadena es la

    de la hoja. Se medía con `Columns.exact`, carácter por carácter, así
    que el escáner del 95 decidía la métrica: entrando por la provisión
    esperada en los 100 casos, **43 de las 56 diferencias son el mismo
    valor con otra tilde o otro punto**, y cuál de las dos grafías sale
    lo elige `ficha._settle` entre filas que acuerdan. Sobre la corrida
    guardada del brazo D el número pasa de 71% a cerca de 81%.

    La fidelidad carácter por carácter no desaparece: la informa la fila
    de columnas, con `exactas` al lado de `resueltas`.
    """
    answer = ficha_de(days=FakeSupported("Diez (10) dias", "n"))
    assert coverage(CON_HOJA, answer, "sheet:M:1:0") == Coverage(expected=2, resolved=1)


# ----- el pliegue -----------------------------------------------------


def row(verdict_name: str, **parts) -> dict:
    base = dict.fromkeys(
        (
            "expected", "resolved", "checkable", "grounded", "administrative",
            "unverifiable", "abstentions", "unanswerable", "built", "refused",
        ),
        0,
    )
    return {"ficha": verdict_name, "rubric": base | parts}


def test_context_recall_only_folds_the_fichas_that_got_the_licence_right():
    """Doce columnas exactas **de otra licencia** no son cobertura."""
    rows = [
        row("acierta", expected=4, resolved=2),
        row("errada", expected=12, resolved=12),
    ]
    assert rubric(rows).coverage == Coverage(expected=4, resolved=2)


def test_the_other_three_fold_over_every_row_including_the_wrong_ones():
    """Su pregunta no depende de si la licencia era la buena: un valor mal
    fundado lo está igual, y una abstención cuenta aunque no haya ficha."""
    rows = [
        row("acierta", checkable=2, grounded=2, built=1),
        row("errada", checkable=2, grounded=0, built=1, abstentions=1),
    ]
    got = rubric(rows)
    assert got.cited == Cited(checkable=4, grounded=2, administrative=0, unverifiable=0)
    assert got.contract == Contract(built=2, refused=0)
    assert got.abstained == Abstained(abstentions=1, unanswerable=0)


def test_rows_with_no_rubric_part_are_skipped_and_do_not_divide_by_zero():
    got = rubric([{"ficha": "acierta"}, {"id": "x"}])
    assert got.coverage.rate == 0.0 and got.cited.rate == 0.0
    assert got.abstained.rate == 0.0 and got.contract.rate == 0.0


def test_parts_of_writes_exactly_the_keys_the_fold_reads():
    """El contrato entre las dos mitades. Si una clave se renombra en un
    lado, la métrica no falla: devuelve cero y parece un resultado."""
    answer = Answer(
        case=Case(asked="x"),
        ficha=FakeFicha(days=FakeSupported("Diez (10) días", "provision:A:3:a")),
        verdict=decided(Outcome.EMIT, "completa"),
    )
    parts = parts_of(
        CON_HOJA, answer, NORMA, {"sheet": "sheet:M:1:0", "provision": "provision:A:3:a"}
    )
    assert set(parts) == set(row("acierta")["rubric"])
    assert rubric([{"ficha": "acierta", "rubric": parts}]).coverage == Coverage(2, 1)


# ----- el texto del corpus --------------------------------------------


SIN_NODOS = Graph({}, ())


def test_corpus_texts_keeps_only_records_the_graph_can_name():
    records = [
        {"article": 3, "inciso": "a", "nature": "norma", "norm": "A", "text": "Veinte (20)"},
        {"text": "una página cosechada, sin artículo"},
    ]
    texts = corpus_texts(records, SIN_NODOS)
    assert len(texts) == 1
    assert "veinte (20)" in next(iter(texts.values()))


def test_corpus_texts_joins_records_that_share_a_name_the_graph_does_not_hold():
    """399 de los 1.667 pasajes comparten nombre, y **ninguno es nodo del
    grafo**: ahí concatenar es inofensivo y perder uno sería pérdida
    silenciosa."""
    records = [
        {"article": 3, "inciso": "a", "nature": "norma", "norm": "A", "text": "veinte"},
        {"article": 3, "inciso": "a", "nature": "norma", "norm": "A", "text": "treinta"},
    ]
    said = next(iter(corpus_texts(records, SIN_NODOS).values()))
    assert "veinte" in said and "treinta" in said


def test_two_passages_sharing_a_node_the_graph_holds_stop_the_count():
    """Y si el nodo **sí** está en el grafo, una ficha puede citarlo: ahí
    el texto concatenado haría que un número de otro pasaje contara como
    fundado. Es el caso que se vuelve alcanzable cuando el Estatuto entre
    al grafo (§F)."""
    records = [
        {"article": 3, "inciso": "a", "nature": "norma", "norm": "A", "text": "veinte"},
        {"article": 3, "inciso": "a", "nature": "norma", "norm": "A", "text": "treinta"},
    ]
    nombre = next(iter(corpus_texts(records, SIN_NODOS)))
    con_nodo = Graph({nombre: {"kind": "provision"}}, ())
    with pytest.raises(ValueError, match="más de un pasaje"):
        corpus_texts(records, con_nodo)


def test_folded_drops_the_accents_so_a_number_can_be_found_beside_them():
    """Y se lleva la eñe de paso —`NFD` la descompone en `n` + tilde— que
    acá es inofensivo porque lo único que se busca en el texto son
    dígitos, pero se deja escrito para que nadie reuse `folded` creyendo
    que preserva la palabra."""
    assert folded("DÍAS Corridos 20 ñ") == "dias corridos 20 n"


@pytest.mark.parametrize("empty", [None, ""])
def test_folded_survives_a_record_with_no_text(empty):
    assert folded(empty) == ""


def test_the_abstention_is_read_from_the_verdict_the_product_shows():
    """El bug que esta firma vino a cerrar, fijado.

    `flow.policy` recalcula el veredicto con lo que dijo el Verificador y
    lo deja en `state.verdict`; **no** actualiza el de la `Answer`, que
    queda viejo en el mismo objeto. Esta función leía ese, y entonces
    «Abstención correcta» contaba las abstenciones de **antes** del juez.

    Medido sobre los 100 casos: el producto no emite en **47** y esto
    contaba **17** — los 30 de diferencia son los que frena la regla
    `no_contesta_lo_preguntado`. Era `#82` sobreviviendo en una de las
    cuatro métricas que la consigna pide por nombre.

    Acá la `Answer` dice `EMIT` y el veredicto del producto dice `REFER`:
    si se leyera la `Answer`, esto contaría cero abstenciones sobre un
    caso donde el sistema se abstuvo.
    """
    answer = Answer(
        case=Case(asked="x"),
        ficha=FakeFicha(days=FakeSupported("20", "provision:A:3:a")),
        verdict=decided(Outcome.EMIT, "completa"),
    )
    final = decided(Outcome.REFER, "no_contesta_lo_preguntado")

    assert abstained(answer.verdict, GRAFO, "provision:A:3:a", "sheet:M:1:0").abstentions == 0
    assert abstained(final, GRAFO, "provision:A:3:a", "sheet:M:1:0").abstentions == 1

    # Y `parts_of` lo pasa: sin el argumento cae al de la `Answer`, que es
    # lo que hacen los llamadores que no corren el recorrido entero.
    puesto = parts_of(GRAFO, answer, NORMA, {"sheet": "sheet:M:1:0",
                                             "provision": "provision:A:3:a"}, final)
    por_omision = parts_of(GRAFO, answer, NORMA, {"sheet": "sheet:M:1:0",
                                                  "provision": "provision:A:3:a"})
    assert puesto["abstentions"] == 1
    assert por_omision["abstentions"] == 0


def test_the_fold_reads_the_verdict_from_the_field_it_is_told():
    """Los dos arneses nombran el veredicto distinto, y sin esto el
    pliegue cuenta cero aciertos sobre el del arnés a mano — Context
    Recall daría 0 de 0 y pasaría por «no hay datos» en vez de por un
    campo mal leído."""
    fila = {"veredicto": "pasa", "rubric": {
        "expected": 12, "resolved": 9, "checkable": 0, "grounded": 0,
        "administrative": 0, "unverifiable": 0, "abstentions": 0,
        "unanswerable": 0, "built": 1, "refused": 0}}
    leido = rubric([fila], right="pasa", key="veredicto")
    por_omision = rubric([fila])
    assert (leido.coverage.expected, leido.coverage.resolved) == (12, 9)
    assert (por_omision.coverage.expected, por_omision.coverage.resolved) == (0, 0)


def test_the_abstention_rate_divides_the_right_way_round():
    """`[!]` **Nadie fijaba la dirección de esta tasa, y es publicada.**

    La encontró la pasada de mutación de `#120`: dar vuelta la división
    —`abstentions / unanswerable` en vez de `unanswerable / abstentions`—
    pasaba la suite entera. Hoy el informe publica `10/32 · 31%`; con la
    división al revés diría `320%`, y nada se habría puesto rojo.

    Los dos números son distintos **y no son múltiplos**, que es lo que
    hace que el test distinga: con `1/4` y `4/1` un `0,25` contra un `4,0`
    no se puede confundir con un redondeo.

    Lo que mide es «de lo que se abstuvo, cuánto no era contestable», así
    que el denominador son las abstenciones. Al revés mediría «de lo no
    contestable, cuántas veces se abstuvo», que es otra pregunta y la que
    un sistema que nunca contesta aprobaría con 100%.
    """
    assert Abstained(abstentions=4, unanswerable=1).rate == 0.25
    assert Abstained(abstentions=0, unanswerable=0).rate == 0.0, "sin abstenciones no hay tasa"
