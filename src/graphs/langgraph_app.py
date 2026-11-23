"""El mismo recorrido, armado con LangGraph.

Existe porque el plan lo pide por nombre y porque es lo que la rúbrica
llama «agentes que se comunican»: nodos, aristas condicionales y un objeto
de estado que viaja. Lo que **no** trae es un supervisor, por la razón que
`graphs.caso` documenta.

`graphs.caso.run` es la misma máquina escrita a mano, y existe para que el
halting se pueda leer en tres líneas seguidas. Un test fija que las dos
dan el mismo estado: si alguna vez divergen, es que el grafo declarado
dejó de describir lo que el sistema hace, y eso es peor que no tenerlo.
"""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langgraph.graph import END, StateGraph

from graphs.caso import RETRIES, WIDER, normativo, politica, retries, verificador
from kg.build import Graph
from kg.ficha import Case
from rag.retrievers.hybrid import Hybrid


def last(_: Any, new: Any) -> Any:  # noqa: ANN401
    """Reductor: gana lo último que escribió un nodo."""
    return new


class Flow(TypedDict, total=False):
    """El estado del grafo, con la misma forma que `graphs.caso.State`."""

    case: Annotated[Case, last]
    answer: Annotated[Any, last]
    checked: Annotated[Any, last]
    verdict: Annotated[Any, last]
    tries: Annotated[int, last]
    trace: Annotated[list[str], last]


def build(
    graph: Graph, hybrid: Hybrid, *, budget: int = RETRIES, ask: bool = True
) -> Any:  # noqa: ANN401
    """El grafo compilado: `normativo → [reintento] → verificador → política`.

    Las dos aristas condicionales son las del plan. La primera puede
    volver al Normativo y está acotada por `budget`; la segunda, la del
    Verificador, es incondicional hacia la política porque el plan dice
    que **no manda a re-draft**.
    """
    from graphs.caso import State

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

    def node_normativo(flow: Flow) -> Flow:
        state = as_state(flow)
        top = WIDER if state.tries else None
        state = normativo(state, graph, hybrid, **({"top": top} if top else {}))
        return as_flow(state)

    def node_verificador(flow: Flow) -> Flow:
        return as_flow(verificador(as_state(flow), graph, ask=ask))

    def node_politica(flow: Flow) -> Flow:
        return as_flow(politica(as_state(flow)))

    def again(flow: Flow) -> str:
        """Punto de decisión 1, acotado: el contador crece antes de volver."""
        state = as_state(flow)
        if retries(state, budget):
            flow["tries"] = state.tries + 1
            return "normativo"
        return "verificador"

    flow = StateGraph(Flow)
    flow.add_node("normativo", node_normativo)
    flow.add_node("verificador", node_verificador)
    flow.add_node("politica", node_politica)
    flow.set_entry_point("normativo")
    flow.add_conditional_edges(
        "normativo", again, {"normativo": "normativo", "verificador": "verificador"}
    )
    flow.add_edge("verificador", "politica")
    flow.add_edge("politica", END)
    return flow.compile()
