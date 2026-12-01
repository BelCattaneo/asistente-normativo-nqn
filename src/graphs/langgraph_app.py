"""El mismo recorrido, armado con LangGraph.

Existe porque el plan lo pide por nombre y porque es lo que la rúbrica
llama «agentes que se comunican»: nodos, aristas condicionales y un objeto
de estado que viaja. Lo que **no** trae es un supervisor, por la razón que
`graphs.flow` documenta.

`graphs.flow.run` es la misma máquina escrita a mano, y existe para que el
halting se pueda leer en tres líneas seguidas. Un test fija que las dos
dan el mismo estado: si alguna vez divergen, es que el grafo declarado
dejó de describir lo que el sistema hace, y eso es peor que no tenerlo.
"""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langgraph.graph import END, StateGraph

from graphs.flow import (
    RETRIES,
    WIDER,
    disambiguate,
    normative,
    policy,
    retries,
    verifier,
)
from kg.ficha import Case
from kg.graph import Graph
from rag.retrievers.hybrid import Hybrid


def last(_: Any, new: Any) -> Any:
    """Reductor: gana lo último que escribió un nodo."""
    return new


class Flow(TypedDict, total=False):
    """El estado del grafo, con la misma forma que `graphs.flow.State`."""

    case: Annotated[Case, last]
    answer: Annotated[Any, last]
    checked: Annotated[Any, last]
    verdict: Annotated[Any, last]
    tries: Annotated[int, last]
    trace: Annotated[list[str], last]


def build(
    graph: Graph, hybrid: Hybrid, *, budget: int = RETRIES, ask: bool = True
) -> Any:
    """El grafo compilado: `normativo → [reintento] → verificador → política`.

    Las dos aristas condicionales son las del plan. La primera puede
    volver al Normativo y está acotada por `budget`; la segunda, la del
    Verificador, es incondicional hacia la política porque el plan dice
    que **no manda a re-draft**.
    """
    from graphs.flow import State

    def as_state(flow: Flow) -> State:
        state = State(case=flow["case"])
        state.answer = flow.get("answer")
        state.checked = flow.get("checked")
        state.verdict = flow.get("verdict")
        state.tries = flow.get("tries", 0)
        state.trace = list(flow.get("trace") or [])
        return state

    def as_flow(state: State) -> Flow:
        return {
            "case": state.case,
            "answer": state.answer,
            "checked": state.checked,
            "verdict": state.verdict,
            "tries": state.tries,
            "trace": state.trace,
        }

    def node_normative(flow: Flow) -> Flow:
        return as_flow(normative(as_state(flow), graph, hybrid))

    def node_disambiguate(flow: Flow) -> Flow:
        return as_flow(disambiguate(as_state(flow), graph, ask=ask))

    def node_retry(flow: Flow) -> Flow:
        """La vuelta del ciclo: **el contador crece acá**, no en el router.

        `[!]` **Y antes crecía en el router, que en LangGraph no escribe
        estado.** `again` hacía `flow["tries"] = state.tries + 1` sobre un
        diccionario local; lo que el router devuelve es el nombre de una
        arista y nada más, así que `tries` no avanzaba nunca y la condición
        volvía a dar verdadera. Medido con `budget=1`: la versión a mano
        para en `tries = 1`, ésta daba `GraphRecursionError` a las 10.007
        llamadas al Normativo.

        No rompía hoy porque `RETRIES = 0` y la arista nunca dispara, y el
        test de paridad comparaba con ese presupuesto — así que el halting
        que `flow.py:47` declara «implementado y testeado» lo estaba para
        una de las dos copias.
        """
        state = as_state(flow)
        state.tries += 1
        return as_flow(normative(state, graph, hybrid, top=WIDER))

    def node_verifier(flow: Flow) -> Flow:
        return as_flow(verifier(as_state(flow), graph, ask=ask))

    def node_policy(flow: Flow) -> Flow:
        return as_flow(policy(as_state(flow)))

    def again(flow: Flow) -> str:
        """Punto de decisión 1. **Sólo elige**: no toca el estado."""
        return "reintento" if retries(as_state(flow), budget) else "verificador"

    flow = StateGraph(Flow)
    flow.add_node("normativo", node_normative)
    # `[!]` **Faltaba, y el recorrido a mano lo tiene** (`flow.py:252`).
    # Con una provisión que funda dos hojas de títulos distintos —el
    # `Art. 6° g)`, que `flow.siblings` existe para resolver— los dos
    # trazos divergían y el test no lo veía porque su grafo de prueba
    # tiene una sola hoja, donde desambiguar es un no-op en los dos.
    flow.add_node("desambigua", node_disambiguate)
    flow.add_node("reintento", node_retry)
    flow.add_node("verificador", node_verifier)
    flow.add_node("politica", node_policy)
    flow.set_entry_point("normativo")
    # Desambigua **una vez** y después el ciclo, que es el orden de
    # `flow.run`: por eso la arista de reintento vuelve a `reintento` y no
    # a `normativo` — volver al principio desambiguaría de nuevo.
    flow.add_edge("normativo", "desambigua")
    flow.add_conditional_edges(
        "desambigua", again, {"reintento": "reintento", "verificador": "verificador"}
    )
    flow.add_conditional_edges(
        "reintento", again, {"reintento": "reintento", "verificador": "verificador"}
    )
    flow.add_edge("verificador", "politica")
    flow.add_edge("politica", END)
    return flow.compile()
