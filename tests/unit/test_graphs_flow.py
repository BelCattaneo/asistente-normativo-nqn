"""Tests del grafo: las dos aristas condicionales, el halting, y que las
dos implementaciones del recorrido digan lo mismo.

El halting es lo que más importa fijar: un ciclo que puede volver al
Normativo y no termina es el modo de falla de un grafo con aristas
condicionales, y el plan lo pide por nombre.
"""

from dataclasses import dataclass

import pytest

from graphs import flow
from graphs.flow import RETRIES, State, policy, retries, run
from kg.ficha import Case
from kg.graph import Graph
from kg.vocabulary import Edge
from policies.gate import Evidence, Outcome, Verdict
from rag.retrievers.hybrid import Retrieved

NODES = {
    "provision:ANEXO_II:6:g": {"kind": "provision"},
    "sheet:M:63:0": {
        "kind": "sheet",
        "title": "LICENCIA POR MATRIMONIO DEL AGENTE",
        "days": "Diez (10) días",
        "paid": "Con sueldo",
        "code": "21405",
        "ruled_by": "norm:ley:1878:-",
    },
    "norm:ley:1878:-": {"kind": "norm", "held": True, "citation": "Ley 1878",
                       "rank": 3, "year": None},
}
GRAPH = Graph(
    NODES, (Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),)
)


@dataclass
class Returning:
    """Un `Hybrid` de juguete, que devuelve lo que se le dio."""

    records: list[dict]
    tops: list[int] | None = None

    def affinity(self, question, keep=None):  # noqa: ANN001, ANN201, ARG002
        return 0.9

    def search(self, question, top=10, keep=None, also=()):  # noqa: ANN001, ANN201, ARG002
        if self.tops is not None:
            self.tops.append(top)
        kept = [r for r in self.records if keep is None or keep(r)]
        return [Retrieved(record=r, rank=i) for i, r in enumerate(kept[:top], start=1)]


def passage(article, inciso=None):
    return {
        "article": article, "inciso": inciso, "nature": "norma", "annex": "ANEXO II",
        "corpus": "regimen", "text": "x", "escalafon": "Docente",
    }


# ----- el halting, que es lo que no puede fallar -----------------------


def with_rule(name):
    state = State(case=Case(asked="x"))
    state.answer = type("A", (), {"verdict": Verdict(Outcome.REFER, name, "", Evidence())})()
    return state


def test_the_retry_budget_is_zero_and_that_is_a_measurement():
    """Medido: reintentar con más pasajes recupera 3 correctas y produce
    **14 equivocadas**. La arista existe, el presupuesto es cero."""
    assert RETRIES == 0
    assert not retries(with_rule("sin_entrada"), RETRIES)


def test_with_budget_the_edge_fires_only_for_the_rule_it_is_for():
    assert retries(with_rule("sin_entrada"), budget=1)
    for otra in ("norma_ausente", "completa", "fuera_de_dominio"):
        assert not retries(with_rule(otra), budget=1)


def test_the_loop_halts_because_the_counter_only_grows():
    """El halting no depende del caso: `tries` crece y se compara contra un
    presupuesto fijo, así que a lo sumo da `budget` vueltas."""
    state = with_rule("sin_entrada")
    vueltas = 0
    while retries(state, budget=3):
        state.tries += 1
        vueltas += 1
        assert vueltas <= 3, "el ciclo no terminó"
    assert vueltas == 3


def test_the_retry_cannot_widen_what_is_already_the_whole_window():
    """`[!]` **El reintento quedó inerte, y es una consecuencia medida.**

    Ensanchaba `top`, que era a la vez cuánto se cita y entre cuántos se
    busca la entrada. Desde que `resolve` busca la entrada **en la ventana
    entera** —porque el corte se llenaba de capas sin nodo— volver a
    pedir con un `top` mayor no puede cambiar la entrada: ya se miraron
    los 30.

    Así que el presupuesto en cero tiene ahora dos razones y no una: la
    medición de §M19 y que el ciclo no tiene nada nuevo que traer. Lo que
    este test sigue cuidando es el halting, que es lo que el plan pide.
    """
    tops: list[int] = []
    hybrid = Returning(records=[{"text": "pagina cosechada", "corpus": "cosechadas"}], tops=tops)
    run(Case(asked="x"), GRAPH, hybrid, budget=2, ask=False)
    assert len(tops) == 3, "una búsqueda inicial y dos reintentos, y ahí para"
    assert len(set(tops)) == 1, "las tres miran la misma ventana: el ciclo no puede cambiar nada"


# ----- las dos aristas, y quién decide ---------------------------------


def test_the_verificador_never_sends_back_to_redraft():
    """Punto de decisión 2 del plan: «No manda a re-draft: el Normativo ya
    agotó la búsqueda». Así que su arista es incondicional."""
    state = run(Case(asked="x"), GRAPH, Returning(records=[passage(6, "g")]), ask=False)
    assert [paso.node for paso in state.trace].count(flow.NORMATIVE) == 1
    assert state.trace[-2].node == flow.VERIFIER
    assert state.trace[-1].node == flow.POLICY


def test_the_policy_decides_last_and_sees_the_verificador():
    """El Verificador produce evidencia; decidir es de la política."""
    state = State(case=Case(asked="x"))
    state.answer = type(
        "A", (), {"verdict": Verdict(Outcome.EMIT, "completa", "", Evidence(answered=9,
                   governing="Ley 1878", governing_held=True))}
    )()
    state.checked = type("C", (), {"answers": False})()
    got = policy(state)
    assert got.verdict.rule == "no_contesta_lo_preguntado"
    assert not got.verdict.emits


def test_a_verificador_that_did_not_judge_does_not_abstain():
    """`None` no es «no»: si el modelo no está, el sistema sigue decidiendo
    con las señales estructurales."""
    state = State(case=Case(asked="x"))
    state.answer = type(
        "A", (), {"verdict": Verdict(Outcome.EMIT, "completa", "", Evidence(answered=9,
                   governing="Ley 1878", governing_held=True))}
    )()
    state.checked = type("C", (), {"answers": None})()
    assert policy(state).verdict.emits


def test_the_wrong_licence_outranks_the_unverifiable_norm():
    """El orden es la política: «esta ficha es de otra licencia» le sirve
    más al directivo que «no puedo verificar la vigencia»."""
    state = State(case=Case(asked="x"))
    state.answer = type(
        "A", (), {"verdict": Verdict(Outcome.REFER, "norma_ausente", "", Evidence(
            answered=9, governing="Ley X", governing_held=False))}
    )()
    state.checked = type("C", (), {"answers": False})()
    assert policy(state).verdict.rule == "no_contesta_lo_preguntado"


# ----- y que el grafo declarado describa lo que el sistema hace --------


SIBLINGS = Graph(
    {
        "provision:ANEXO_II:6:g": {"kind": "provision"},
        "sheet:M:63:0": {
            "kind": "sheet", "title": "LICENCIA POR MATRIMONIO DEL AGENTE",
            "days": "Diez (10) días", "paid": "Con sueldo", "code": "21405",
        },
        "sheet:M:64:0": {
            "kind": "sheet", "title": "LICENCIA POR MATRIMONIO DE HIJOS DEL AGENTE",
            "days": "Dos (2) días", "paid": "Con sueldo", "code": "21406",
        },
    },
    (
        Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),
        Edge("grounded_in", "sheet:M:64:0", "provision:ANEXO_II:6:g", "l.json"),
    ),
)


@dataclass
class ReturningLater:
    """Un `Hybrid` que no trae nada hasta la segunda búsqueda.

    Es la única forma de ejercitar el ciclo trayendo algo nuevo: en el
    sistema de hoy el reintento **no puede** cambiar la entrada, porque
    `resolve` ya busca sobre la ventana entera. Así que esto no simula
    una corrida posible, fija el orden del recorrido — lo mismo que hace
    `scoring.INVENTED` con un veredicto que hoy no puede dispararse.
    """

    records: list[dict]
    calls: int = 0

    def affinity(self, question, keep=None):  # noqa: ANN001, ANN201, ARG002
        return 0.9

    def search(self, question, top=10, keep=None, also=()):  # noqa: ANN001, ANN201, ARG002
        self.calls += 1
        if self.calls == 1:
            return []
        kept = [r for r in self.records if keep is None or keep(r)]
        return [Retrieved(record=r, rank=i) for i, r in enumerate(kept[:top], start=1)]


def test_what_the_retry_brings_back_also_gets_disambiguated():
    """Desambiguar corría una vez, antes del ciclo, y el ciclo después

    reemplazaba la respuesta: la ficha ambigua que el reintento trajera
    llegaba a la política sin pasar por la elección entre hermanas.
    """
    elegidos: list[list[str]] = []

    def juez(asked, titles):  # noqa: ANN001, ANN202
        elegidos.append(sorted(titles))
        return "LICENCIA POR MATRIMONIO DEL AGENTE", None

    antes = flow.chooses
    flow.chooses = juez
    try:
        state = run(
            Case(asked="x"), SIBLINGS,
            ReturningLater(records=[passage(6, "g")]),
            budget=1, ask=True,
        )
    finally:
        flow.chooses = antes

    assert state.tries == 1, "la primera búsqueda no trajo nada, así que reintentó"
    assert elegidos, "el reintento entró al grafo y nadie desambiguó lo que trajo"
    assert any(paso.outcome == flow.RESOLVED for paso in state.trace), state.trace


@pytest.mark.parametrize("budget", [0, 1, 2])
def test_the_run_always_ends_with_a_verdict(budget):
    state = run(
        Case(asked="x"),
        GRAPH,
        Returning(records=[{"text": "pagina", "corpus": "cosechadas"}]),
        budget=budget,
        ask=False,
    )
    assert state.verdict is not None
    assert state.tries <= budget
