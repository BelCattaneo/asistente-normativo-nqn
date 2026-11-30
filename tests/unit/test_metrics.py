"""Tests for the IR metrics.

They are copied from the cátedra's `raglib/metrics.py`, so what these pin is
that the copy behaves like the original — and the edge cases, which is where
a metric silently returns zero and a report reads it as a bad result instead
of a missing one.
"""

import pytest

from evaluation.metrics import (
    REPORTED_AT,
    hit_rate_at_k,
    interval,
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
