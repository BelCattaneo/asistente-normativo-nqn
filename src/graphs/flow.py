"""El grafo del caso: Normativo → Verificador → Política.

**Sin supervisor, y eso es una corrección al plan.** El plan pide
`create_supervisor` sobre Normativo + Verificador, y después le quita las
dos decisiones que un supervisor tomaría: el Verificador juzga **siempre**
la salida del Normativo, y el Tramitador «se abre con una acción explícita
del directivo, no por decisión del supervisor». Un coordinador sobre una
secuencia fija de dos nodos es un `for` que puede equivocarse, y el propio
plan nombra el costo: «el supervisor gana una tercera herramienta de
handoff, y elegir mal entre tres es un modo de falla real con un modelo
local chico». Las aristas van declaradas y deterministas.

Lo que sí es del plan y queda: **los dos puntos de decisión como aristas
condicionales, con halting**, y que la política decida al final sobre la
evidencia que los dos agentes produjeron.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from agents.verifier import Checked, check
from answer import CONSIDERED, Answer, resolve
from kg.build import Graph
from kg.ficha import Case
from policies.gate import Evidence, Verdict, decide
from rag.retrievers.hybrid import Hybrid

#: Cuántas veces el Normativo puede volver a buscar. **Cero, y es una
#: medición y no una omisión.**
#:
#: El plan define el punto de decisión 1 como «lo recuperado no cierra, así
#: que decide volver a buscar». Las dos formas de hacerlo están medidas y
#: las dos pierden:
#:
#: * **Buscar más pasajes** sobre los 22 casos que no llegan al grafo
#:   recupera 3 respuestas correctas y produce **14 fichas equivocadas**
#:   (`top=30`). Es §M19 otra vez: ampliar el corte destruye la precisión.
#: * **Volver a buscar la norma ausente**, que es la versión del
#:   recorrido, no puede funcionar: esa norma **no está en el corpus** en
#:   46 de 86 hojas, que es por qué la regla `norma_ausente` existe.
#:
#: Así que la arista existe, el halting está implementado y testeado, y el
#: presupuesto es cero. Subirlo es una línea y el número que cuesta está
#: escrito acá.
RETRIES = 0

#: Con cuántos pasajes reintenta, si se le da presupuesto.
WIDER = 20


@dataclass
class State:
    """Lo que viaja por el grafo.

    Un objeto de estado y no argumentos encadenados: es lo que permite que
    una arista condicional lea lo que el nodo anterior dejó, que es lo que
    LangGraph pide y lo que vuelve auditable al recorrido.
    """

    case: Case
    answer: Answer | None = None
    checked: Checked | None = None
    verdict: Verdict | None = None
    #: Cuántas veces se volvió a buscar. El halting se lee de acá.
    tries: int = 0
    trace: list[str] = field(default_factory=list)


def normative(state: State, graph: Graph, hybrid: Hybrid, *, top: int = CONSIDERED,
              among: int | None = None) -> State:
    """Recupera, mapea al grafo, entra y llena la ficha.

    Es `answer.resolve`, que ya existe y ya está medido. El agente no es
    código nuevo: es el nombre que el plan le da a esta etapa.
    """
    state.answer = resolve(state.case, graph, hybrid, top=top, among=among)
    state.trace.append(f"normativo(top={top}" + (f", entre={among})" if among else ")"))
    return state


def retries(state: State, budget: int = RETRIES) -> bool:
    """Punto de decisión 1: ¿vuelve a buscar?

    **Acotado por construcción.** `tries` solo crece y la condición lo
    compara contra un presupuesto fijo, así que el ciclo termina en a lo
    sumo `budget` vueltas — no hay estado del que dependa que pueda
    hacerlo girar de más. Es el halting que el plan pide, y se testea
    dándole presupuesto.
    """
    if state.tries >= budget:
        return False
    return bool(state.answer and state.answer.verdict
                and state.answer.verdict.rule == "sin_entrada")


def verifier(state: State, graph: Graph, *, ask: bool = True) -> State:
    """Juzga el trabajo del Normativo. No vuelve a redactar.

    Punto de decisión 2 del plan: «detecta una contradicción (…) **No
    manda a re-draft**: el Normativo ya agotó la búsqueda». Así que esta
    arista es incondicional hacia la política — lo que el Verificador
    produce es evidencia, y decidir es de la política.
    """
    state.checked = check(graph, state.answer, ask=ask)
    state.trace.append(
        "verificador(" + ("contesta" if state.checked.answers else
                          "no contesta" if state.checked.answers is False else "sin juicio") + ")"
    )
    return state


def policy(state: State) -> State:
    """Decide sobre la evidencia que los dos agentes produjeron."""
    base = state.answer.verdict.evidence if state.answer and state.answer.verdict else Evidence()
    state.verdict = decide(
        replace(
            base,
            answers_the_question=state.checked.answers if state.checked else None,
        )
    )
    state.trace.append(f"politica({state.verdict.rule})")
    return state


def run(
    case: Case,
    graph: Graph,
    hybrid: Hybrid,
    *,
    budget: int = RETRIES,
    ask: bool = True,
    among: int | None = None,
) -> State:
    """El recorrido entero, con sus dos aristas condicionales.

    Escrito a mano y no con `StateGraph` para que **el halting se pueda
    leer**: la condición, el contador y el presupuesto están en tres
    líneas seguidas. `graphs.langgraph_app` arma el mismo recorrido con
    LangGraph para el ítem que lo pide por nombre, y los dos tienen que
    dar el mismo estado — hay un test que lo fija.
    """
    state = State(case=case)
    state = normative(state, graph, hybrid, among=among)
    while retries(state, budget):
        state.tries += 1
        state = normative(state, graph, hybrid, top=WIDER, among=among)
    state = verifier(state, graph, ask=ask)
    return policy(state)
