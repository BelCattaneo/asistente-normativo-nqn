"""Tests for the IR metrics.

They are copied from the cátedra's `raglib/metrics.py`, so what these pin is
that the copy behaves like the original — and the edge cases, which is where
a metric silently returns zero and a report reads it as a bad result instead
of a missing one.
"""

import pytest

from evaluation.metrics import (
    EVERY,
    REPORTED_AT,
    hit_rate_at_k,
    interval,
    means_by_form,
    mrr,
    ndcg_at_k,
    paired,
    place,
    precision_at_k,
    recall_at_k,
    said,
)

RANKED = ["a", "b", "c", "d"]
ONE = {"c"}
TWO = {"a", "c"}


def test_precision_counts_over_k_and_not_over_what_came_back():
    """Dividing by the length of the list would reward returning less."""
    assert precision_at_k(RANKED, ONE, 4) == 0.25
    assert precision_at_k(RANKED[:1], ONE, 4) == 0.0, "k is k even if the list is shorter"


def test_recall_counts_over_how_much_was_relevant():
    assert recall_at_k(RANKED, ONE, 4) == 1.0
    assert recall_at_k(RANKED, TWO, 4) == 1.0
    assert recall_at_k(RANKED, TWO, 1) == 0.5, "found one of the two"


def test_ndcg_rewards_the_relevant_one_being_higher():
    assert ndcg_at_k(["c", "a"], ONE, 2) > ndcg_at_k(["a", "c"], ONE, 2)


def test_ndcg_is_one_when_the_order_is_ideal():
    assert ndcg_at_k(["a", "c", "b"], TWO, 3) == 1.0


def test_mrr_is_the_position_of_the_first_hit():
    assert mrr(RANKED, ONE) == 1 / 3
    assert mrr(RANKED, TWO) == 1.0


def test_hit_rate_is_whether_any_arrived():
    """Which differs from recall as soon as a case has more than one relevant

    passage: lámina 44 names them apart, so both are reported.
    """
    assert hit_rate_at_k(RANKED, TWO, 1) == 1.0, "one of two is a hit"
    assert recall_at_k(RANKED, TWO, 1) == 0.5, "and half the recall"


def test_hit_rate_asks_for_any_and_not_for_all_of_the_top_k():
    """`[!]` **`any` y `all` eran indistinguibles para este test, y el

    número se publica.** La pasada de mutación de `#120` cambió el `any`
    por `all` y la suite siguió verde, porque lo de arriba sólo prueba
    `k=1` — y sobre un solo elemento las dos cuantificaciones son la misma.

    Con `k` mayor no lo son, y la diferencia es grande en la dirección
    peligrosa: `all` pide que **los diez** del top-10 sean relevantes, y
    con un relevante por caso —que es lo que el set derivado tiene— daría
    **cero en todos** y el brazo se leería como si no recuperara nada.

    `hit@k` no es decorativo: `sweep.py:682` lo escribe en cada artefacto
    y §M32 publica `0,51 · 0,55 · 0,73` para sostener que la ventaja a
    igual contexto es de +0,11 a +0,16 puntos. Ese argumento descansa en
    esta línea.
    """
    assert hit_rate_at_k(RANKED, ONE, 4) == 1.0, "uno de cuatro alcanza: es «≥1 válido»"
    assert hit_rate_at_k(RANKED, TWO, 4) == 1.0
    assert hit_rate_at_k(RANKED, {"zzz"}, 4) == 0.0, "y ninguno es cero"


def test_nothing_relevant_gives_zero_and_not_a_crash():
    """A case whose target is not in the corpus must not take the run down,

    and must not be read as a bad result either — the sweep counts those
    apart.
    """
    for metric in (precision_at_k, recall_at_k, ndcg_at_k, hit_rate_at_k):
        assert metric(RANKED, set(), 4) == 0.0
    assert mrr(RANKED, set()) == 0.0


def test_an_empty_ranking_gives_zero():
    assert recall_at_k([], ONE, 4) == 0.0
    assert mrr([], ONE) == 0.0


# ----- place ------------------------------------------------------------


def test_place_is_one_based_and_finds_the_first_of_several():
    assert place([7, 3, 9], {9, 3}) == 2


def test_place_is_none_when_nothing_wanted_appears():
    assert place([7, 3, 9], {11}) is None


def test_place_on_an_empty_order_is_none():
    assert place([], {3}) is None


def test_place_does_not_confuse_position_with_identity():
    """`order` holds corpus indices; a wanted index equal to a position is
    not a hit at that position."""
    assert place([5, 1], {1}) == 2


# --- el intervalo, que es lo que convierte un número en una medición ----


def test_the_interval_of_a_small_count_does_not_leave_the_unit_range():
    """Por esto es de Wilson y no la normal simple: con `9 de 10` la
    normal propone un límite superior de 1,086 —una probabilidad mayor que
    uno— y acá el informe estaría afirmando algo imposible."""
    low, high = interval(9, 10)
    assert 0.0 <= low <= high <= 1.0
    assert high < 1.0


def test_the_interval_narrows_with_the_cases_and_not_with_the_rate():
    """Cuatro veces los casos, la mitad del ancho: es la cuenta que dice
    que crecer el set de 60 a 240 compra ±6 puntos en vez de ±12, y que
    por eso no se crece el total sin una razón."""
    ancho = lambda k, n: interval(k, n)[1] - interval(k, n)[0]  # noqa: E731
    assert ancho(30, 60) > ancho(60, 120) > ancho(120, 240)
    assert ancho(30, 60) / ancho(120, 240) == pytest.approx(2, abs=0.1)


def test_an_empty_population_has_no_interval_and_says_so():
    """Cero de cero no es 0%: es que la pregunta no se puede hacer. Es el
    mismo criterio que `Tally.precision`, que devuelve `None` cuando no se
    emitió nada."""
    assert interval(0, 0) == (0.0, 0.0)
    assert said(0, 0).endswith("—")


def test_the_reported_form_carries_the_count_the_rate_and_the_interval():
    """Las tres cosas juntas, porque el informe copia esta línea: la tasa
    sola invita a leer «50%» como un número exacto sobre 60 casos."""
    assert said(30, 60) == "30/60 50% [38-62%]"


# --- el test apareado, que es la convención para comparar dos sistemas --


def test_only_the_discordant_pairs_count():
    """Los casos donde los dos sistemas coinciden no informan cuál es
    mejor, y por eso 53 de 60 iguales no mueven el `p`."""
    before = [False] * 6 + [True] + [True] * 53
    after = [True] * 6 + [False] + [True] * 53
    assert paired(before, after) == (6, 1, 0.125)


def test_a_change_that_moves_nothing_has_no_evidence_either_way():
    assert paired([True, False, True], [True, False, True]) == (0, 0, 1.0)


def test_the_same_net_gain_can_be_significant_or_not():
    """**+5 neto no es un resultado**: 6-1 da p = 0,125 y 5-0 da 0,063 —
    los dos con la misma diferencia neta y distinta evidencia. Es la razón
    por la que el titular lleva el `p` al lado y no sólo el delta."""
    seis_uno = paired([False] * 6 + [True] + [True] * 53, [True] * 6 + [False] + [True] * 53)
    cinco_cero = paired([False] * 5 + [True] * 55, [True] * 5 + [True] * 55)
    assert seis_uno[0] - seis_uno[1] == cinco_cero[0] - cinco_cero[1] == 5
    assert seis_uno[2] > cinco_cero[2]


def test_comparing_runs_of_different_length_breaks():
    """Apareado quiere decir **los mismos casos**: con listas de distinto
    largo el test no existe, es la misma guarda que `objectives.decides`
    tiene un nivel más arriba."""
    with pytest.raises(ValueError, match="los mismos"):
        paired([True], [True, False])


def test_the_reporting_cut_is_not_the_operating_point():
    """**Son dos preguntas distintas y confundirlas es el error de §M19.**

    `REPORTED_AT` es el corte al que las §M reportan —«cuántos casos caen
    en los primeros diez»— y `answer.CONSIDERED` es cuántos pasajes entran
    de verdad a la clausura, que §M19 fijó en 5 midiendo fichas
    equivocadas y no posiciones. Mientras fueron el mismo número, una
    tabla de recuperación parecía describir el producto.

    `[!]` **Y este test existe porque un mutante sobrevivió**: cambiar
    `REPORTED_AT` de 10 a 20 no ponía rojo nada, y ese número le da
    sentido a media docena de tablas de §M. Afirmar su valor sería una
    constante comparada consigo misma; lo que se fija es la **relación**
    que el docstring promete, que es lo que se rompió una vez.
    """
    from answer import CONSIDERED

    assert REPORTED_AT != CONSIDERED, (
        "el corte de reporte volvió a coincidir con el punto de operación: "
        "una tabla de recuperación vuelve a leerse como el producto"
    )
    assert REPORTED_AT > CONSIDERED, (
        "reportar por debajo del punto de operación esconde los casos que el "
        "producto sí mira"
    )


def test_the_wilson_correction_is_what_widens_the_interval_at_the_extremes():
    """`[!]` **El término que hace que esto sea Wilson no estaba testeado.**

    La pasada de mutación de `#120` sacó el `z²/4n²` de abajo de la raíz y
    la suite siguió verde. Y no es un detalle de cuarta cifra: es lo que
    ensancha el intervalo justo donde el proyecto lo necesita.

    Medido sobre `9 de 10`, que es el tamaño de las celdas flacas de este
    set —6 conversaciones, 10 preguntas fuera de alcance—:

        con el término (Wilson)   [59,6% · 98,2%]   ancho 0,386
        sin el término            [65,5% · 92,3%]   ancho 0,269

    O sea que el mutante **subestima la incertidumbre en 12 puntos** y lo
    hace en la dirección peligrosa: un informe que publica `[65-92]`
    cuando corresponde `[60-98]` afirma una precisión que diez casos no
    sostienen.

    Y el docstring de `interval` nombra otra cosa como alternativa —la
    normal cruda, que para `9/10` da un límite superior de **1,086**, una
    probabilidad mayor que uno—. Eso lo cubre el test de al lado. Este
    cubre el caso intermedio que el mutante destapó: una versión **a
    medias** de Wilson, que no da un número imposible y por eso no se nota.
    """
    bajo, alto = interval(9, 10)
    assert (round(bajo, 4), round(alto, 4)) == (0.5958, 0.9821)
    assert round(alto - bajo, 3) == 0.386, "el ancho es lo que el término corrige"


# ----- la agregación, que vivía en `scripts/` sin red ------------------


def _fila(form, recall, ndcg, mrr_):
    """Una fila de corrida con lo que la tabla del informe promedia.

    Quien la use tiene que pasar `recall` y `ndcg` **distintos**: con el
    mismo número, intercambiar las dos columnas no se ve. Lo cazó una
    pasada de mutación sobre esta misma tabla.
    """
    return {
        "form": form, "mrr": mrr_,
        **{f"recall@{k}": recall for k in (5, 10, 20)},
        **{f"ndcg@{k}": ndcg for k in (5, 10, 20)},
    }


def test_each_form_is_averaged_apart_and_the_total_comes_last():
    """§M11 midió que las muestras fáciles y las difíciles miden tareas
    distintas, y el set lo heredó: la forma «por título» comparte el 88%
    de sus palabras con la respuesta y la «por documento» el 24%. Por eso
    el total va **además** de las formas y no en su lugar."""
    filas = [_fila("titulo", 1.0, 0.8, 1.0), _fila("titulo", 0.0, 0.2, 0.0),
             _fila("nota", 0.5, 0.3, 0.5)]
    salida = means_by_form(filas, (5, 10, 20))
    assert [m.form for m in salida] == ["nota", "titulo", EVERY]
    assert [m.cases for m in salida] == [1, 2, 3]
    nota, titulo, total = salida
    assert titulo.recall == (0.5, 0.5, 0.5), "las dos de título, promediadas entre sí"
    assert titulo.ndcg == (0.5, 0.5, 0.5)
    assert nota.recall == (0.5, 0.5, 0.5)
    assert nota.ndcg == (0.3, 0.3, 0.3), "cada columna promedia la suya"
    assert total.cases == 3, "el total cuenta todas las filas y no las formas"


def test_the_total_is_over_the_cases_and_not_over_the_forms():
    """Promediar los promedios le daría a una forma de un caso el mismo
    peso que a una de cuarenta y ocho, que es como un set desbalanceado
    miente sin que se vea."""
    filas = [_fila("titulo", 1.0, 1.0, 1.0)] * 9 + [_fila("nota", 0.0, 0.0, 0.0)]
    total = means_by_form(filas, (5,))[-1]
    assert total.form == EVERY
    assert total.recall == (0.9,), "nueve de diez, no el promedio de 1,0 y 0,0"


def test_a_form_with_no_cases_is_not_a_row_of_zeros():
    """Una fila de ceros se lee como un resultado y es una ausencia: la
    regla 10 pide que lo que no hay no se invente."""
    assert [m.form for m in means_by_form([_fila("nota", 0.2, 0.2, 0.2)], (5,))] == [
        "nota", EVERY
    ]


def test_the_cuts_decide_how_many_columns_come_back():
    """La tabla del informe tiene un par de columnas por corte, así que
    el largo de la tupla **es** el ancho de la tabla."""
    una = means_by_form([_fila("nota", 0.3, 0.7, 0.3)], (5, 20))[0]
    assert len(una.recall) == len(una.ndcg) == 2
    assert una.recall == (0.3, 0.3) and una.ndcg == (0.7, 0.7)


# ----- el contexto entregado, que es el titular de §M32 -----------------


def _entregada(**extra) -> dict:
    """Una fila del barrido con lo mínimo que estas cuentas leen."""
    return {"form": "titulo", **extra}


def test_the_delivered_context_is_the_mean_per_query():
    """`[!]` **Es la cuenta de «la mitad del contexto a igual recall»** y
    se hacía con un `statistics.mean` dentro de `scripts/sweep.py`, el
    archivo que arma los titulares y que no tenía un solo test."""
    from evaluation.metrics import context_delivered

    got = context_delivered(
        [_entregada(**{"chars@10": 1000, "chars@20": 3000}),
         _entregada(**{"chars@10": 2000, "chars@20": 5000})],
        (10, 20),
    )
    assert got is not None
    assert got.chars == (1500.0, 4000.0)


def test_an_arm_that_did_not_instrument_the_context_gives_none_and_not_zeros():
    """`None` y no ceros: un brazo sin `chars@k` no entregó cero
    caracteres, no se sabe cuántos entregó. Una tupla de ceros se lee
    como «entrega nada», que es un resultado, y es una ausencia."""
    from evaluation.metrics import context_delivered

    assert context_delivered([_entregada(), _entregada()], (10, 20)) is None
    assert context_delivered([], (10, 20)) is None


def test_half_a_measurement_raises_instead_of_moving_the_denominator():
    """El modo de falla que §M32 no podría ver: promediar sobre las filas
    que tienen el corte cambia el denominador y el número sigue
    pareciendo un promedio legítimo."""
    from evaluation.metrics import context_delivered

    with pytest.raises(ValueError, match="de 2 filas"):
        context_delivered([_entregada(**{"chars@10": 1000}), _entregada()], (10,))


def test_graph_nodes_are_counted_apart_from_characters():
    """Un nodo del grafo no es un pasaje del corpus y su contenido no son
    caracteres: sumarlos compararía cosas distintas a igual `k`."""
    from evaluation.metrics import context_delivered

    got = context_delivered(
        [_entregada(**{"chars@20": 1000, "nodes@20": 3}),
         _entregada(**{"chars@20": 1000, "nodes@20": 2})],
        (20,),
    )
    assert got is not None
    assert (got.chars, got.nodes) == ((1000.0,), 5)


# ----- las columnas exactas, por población ------------------------------


def _columnas(**extra) -> dict:
    base = {"exact": 0, "expected": 0, "answered": 0, "differs": 0, "missing": 0}
    return _entregada(columns={**base, **extra})


def test_the_columns_are_summed_over_the_rows_that_carry_them():
    from evaluation.metrics import exactness

    got = exactness([
        _columnas(exact=10, expected=12, answered=11, differs=1, missing=1),
        _columnas(exact=4, expected=12, answered=4, differs=0, missing=8),
        _entregada(),  # una fila sin columnas no entra ni como cero
    ])
    assert (got.cases, got.exact, got.expected) == (2, 14, 24)
    assert (got.answered, got.differs, got.missing) == (15, 1, 9)
    assert got.rate == pytest.approx(14 / 24)


def test_a_ficha_with_no_answered_column_counts_as_blank():
    """Son las fichas que el contrato dejó pasar vacías, y el informe las
    reporta aparte del porcentaje."""
    from evaluation.metrics import exactness

    vacia, llena = _columnas(expected=12), _columnas(exact=1, expected=1, answered=1)
    assert exactness([vacia, llena]).blank == 1


def test_nothing_expected_is_not_zero_percent_right():
    """`[!]` **El script imprimía 0% ahí** —`if esperado else 0`— y cero
    sobre cero no es un fracaso: es que no hubo nada que acertar."""
    from evaluation.metrics import exactness

    assert exactness([_columnas()]).rate is None
    assert exactness([]).rate is None
