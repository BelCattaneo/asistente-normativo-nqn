"""Tests del grafo: las dos aristas condicionales, el halting, y que las
dos implementaciones del recorrido digan lo mismo.

El halting es lo que más importa fijar: un ciclo que puede volver al
Normativo y no termina es el modo de falla de un grafo con aristas
condicionales, y el plan lo pide por nombre.
"""

from dataclasses import dataclass

import pytest

from graphs.flow import RETRIES, State, policy, retries, run
from kg.build import Graph
from kg.ficha import Case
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
    "norm:ley:1878:-": {"kind": "norm", "held": True, "citation": "Ley 1878"},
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
    assert state.trace.count("normativo(top=5)") == 1
    assert state.trace[-2].startswith("verificador")
    assert state.trace[-1].startswith("politica")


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


def test_langgraph_and_the_hand_written_run_agree():
    """Si divergen, el grafo declarado dejó de describir el sistema, y eso
    es peor que no tenerlo."""
    from graphs.langgraph_app import build

    caso = Case(asked="me caso", escalafon="Docente")
    hybrid = Returning(records=[passage(6, "g")])
    a = run(caso, GRAPH, hybrid, ask=False)
    b = build(GRAPH, Returning(records=[passage(6, "g")]), ask=False).invoke(
        {"case": caso, "tries": 0, "trace": []}
    )
    assert a.trace == b["trace"]
    assert a.verdict.rule == b["verdict"].rule
    assert a.verdict.outcome is b["verdict"].outcome


def test_the_declared_graph_has_every_node_the_hand_written_run_has():
    """`[!]` **Y faltaba uno.** El grafo declaraba `normativo`,
    `verificador` y `politica`; `flow.run` pasa además por
    `disambiguate` (`flow.py:252`). Con una provisión que funda dos hojas
    de títulos distintos los dos trazos divergían, y el test de paridad no
    lo veía porque su grafo de prueba tiene **una** hoja, donde
    desambiguar es un no-op en las dos copias.
    """
    from graphs.langgraph_app import build

    app = build(GRAPH, Returning(records=[passage(6, "g")]), ask=False)
    drawn = app.get_graph()
    assert {"normativo", "desambigua", "reintento", "verificador", "politica"} <= set(drawn.nodes)
    vuelve = [e for e in drawn.edges if e.source == "reintento" and e.target == "reintento"]
    assert vuelve, "la arista que vuelve a buscar tiene que estar declarada"
    # `[!]` **Declarado no es recorrido.** La primera versión de esto
    # afirmaba sólo que el nodo estaba en el grafo, y sacarlo del camino
    # —dejándolo registrado y huérfano— la dejaba en verde. Lo que importa
    # es que el Normativo **desemboque** ahí.
    entra = [e for e in drawn.edges if e.source == "normativo" and e.target == "desambigua"]
    assert entra, "el Normativo tiene que desembocar en desambigua"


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


def test_the_two_copies_agree_where_disambiguate_actually_does_something():
    """El caso que el fixture de una sola hoja no puede forzar.

    `Art. 6° g)` funda **dos** hojas de títulos distintos —es para eso que
    `flow.siblings` existe— así que acá `disambiguate` deja su paso en el
    trazo. Si una de las dos copias no lo recorre, los trazos difieren.
    """
    from graphs.langgraph_app import build

    caso = Case(asked="me caso", escalafon="Docente")
    a = run(caso, SIBLINGS, Returning(records=[passage(6, "g")]), ask=False)
    b = build(SIBLINGS, Returning(records=[passage(6, "g")]), ask=False).invoke(
        {"case": caso, "tries": 0, "trace": []}
    )
    assert any("desambigua" in paso for paso in a.trace), a.trace
    assert a.trace == b["trace"]
    assert a.verdict.rule == b["verdict"].rule


def test_the_declared_graph_halts_on_the_budget_like_the_hand_written_one_does():
    """`[!]` **No paraba, y el test de paridad no podía verlo** porque

    comparaba con el presupuesto por omisión —`RETRIES = 0`, donde la
    arista nunca dispara—. El contador crecía en el router, que en
    LangGraph elige la arista y **no escribe estado**, así que la
    condición volvía a dar verdadera para siempre: medido, 10.007
    llamadas al Normativo antes de `GraphRecursionError`.

    Con presupuesto 1 las dos copias tienen que parar en `tries = 1`.
    """
    from graphs.langgraph_app import build

    caso = Case(asked="algo que no entra al grafo", escalafon="Docente")
    sin_nodo = Returning(records=[{"text": "no es un nodo", "corpus": "cosechadas"}])
    a = run(caso, GRAPH, sin_nodo, budget=1, ask=False)
    b = build(GRAPH, sin_nodo, ask=False, budget=1).invoke(
        {"case": caso, "tries": 0, "trace": []}
    )
    assert a.tries == b["tries"] == 1, "las dos paran en el presupuesto"
    assert a.trace == b["trace"]
    assert a.verdict.rule == b["verdict"].rule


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
