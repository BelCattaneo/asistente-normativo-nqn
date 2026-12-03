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

from pydantic import ValidationError

from agents.verifier import Checked, check, chooses
from answer import CONSIDERED, Answer, _evidence, resolve
from kg.ficha import Case, fill
from kg.graph import Graph
from kg.query import closure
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

#: Los nodos que anotan su paso. Declarados y no escritos en cada
#: `append` porque son **la clave con que se busca en la traza**:
#: `interfaces.steps` pide `SORTING` y una cadena suelta escrita en dos
#: lugares se separa en silencio. Los otros tres hoy sólo se escriben,
#: y van declarados igual para que el vocabulario esté en un solo lugar.
NORMATIVE, SORTING, VERIFIER, POLICY = "normativo", "desambigua", "verificador", "politica"

#: Cómo puede terminar la desambiguación. **Seis desenlaces y no uno**:
#: hasta acá los seis llegaban al borde como la misma ausencia de hoja
#: elegida, así que el panel no podía distinguir «el verificador está
#: apagado» de «miró los títulos y no pudo elegir» ni de «la entrada
#: traía un marcador del protocolo», que es el control de seguridad
#: disparando. Acá van los cuatro que decide este módulo; los otros dos
#: los nombra `agents.verifier`, que es donde ocurren: `SMUGGLED` y
#: `BROKE`.
RESOLVED = "elegida"
NO_MODEL = "sin modelo"
NO_CHOICE = "sin elegir"
REJECTED = "el contrato rechazó la elegida"


@dataclass(frozen=True)
class Transition:
    """Una transición del recorrido: qué nodo corrió y en qué terminó.

    `[!]` **Un registro y no una cadena formateada.** La traza eran
    `f"..."` y **nadie las leía**: el único lector del repo era un test
    que pedía que no estuvieran vacías. El panel que el directivo abre se
    arma aparte, en `interfaces.steps`, derivándolo otra vez del estado
    final. Dos escrituras del mismo recorrido, que es lo que la regla 9
    cobró en `derived()`, y la que se podía leer no se leía.

    Con el desenlace en un campo, `steps` lo lee en vez de volver a
    deducirlo y el registro de auditoría lo escribe sin parsear prosa. La
    Clase 5 lo pide con ese nombre, en la fila «Logging / Trazabilidad»
    de las preguntas de diseño de statecharts: *«¿Cómo representar
    transiciones en un grafo histórico?»*.

    `__str__` conserva **la forma** que la API ya publicaba —
    `nodo(detalle, desenlace)`— así que `Reply.trace` se sigue leyendo
    igual. Un texto sí cambió y va dicho: la elección limpia era
    `desambigua(2 hojas → 1)` y ahora es `desambigua(2 hojas, elegida)`,
    porque la flecha describía el efecto y no el desenlace, y era la
    única de las seis que no se podía nombrar con una palabra.
    """

    #: Qué nodo del recorrido, de los cuatro declarados arriba.
    node: str
    #: En qué terminó. **Es la clave y no la prosa**: lo que el directivo
    #: lee se traduce en el borde, igual que los motivos de la ficha.
    outcome: str
    #: El número que acompaña al desenlace, cuando hay uno.
    detail: str = ""

    def __str__(self) -> str:
        return f"{self.node}({', '.join(x for x in (self.detail, self.outcome) if x)})"


def ended(trace: list[Transition], node: str) -> Transition | None:
    """En qué terminó ese nodo, o `None` si no corrió.

    **La última y no la primera.** `normativo` corre de nuevo cuando el
    reintento tiene presupuesto, y lo que describe al recorrido es en qué
    terminó y no cómo empezó.
    """
    return next((paso for paso in reversed(trace) if paso.node == node), None)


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
    trace: list[Transition] = field(default_factory=list)


def normative(state: State, graph: Graph, hybrid: Hybrid, *, top: int = CONSIDERED) -> State:
    """Recupera, mapea al grafo, entra y llena la ficha.

    Es `answer.resolve`, que ya existe y ya está medido. El agente no es
    código nuevo: es el nombre que el plan le da a esta etapa.
    """
    state.answer = resolve(state.case, graph, hybrid, top=top)
    state.trace.append(Transition(NORMATIVE, f"top={top}"))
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


def siblings(graph: Graph, entry: str) -> dict[str, str]:
    """Las hojas que la clausura alcanza, por título, cuando son más de una.

    Medido: **11 provisiones del grafo fundan más de una hoja**, y el caso
    que más duele es el `Art. 6° inciso g)`, que cubre el matrimonio del
    agente **y** el de sus hijos en un solo inciso. `fill` entra por la
    clausura, así que ve las dos, no puede elegir, y deja los días en
    blanco: la ficha sale con 2 de 12 columnas y la política la rechaza
    por fina. El directivo recibe «no contesto esto» sobre la licencia más
    básica del Manual.
    """
    titles: dict[str, str] = {}
    for sheet in sorted(closure(graph, entry).of("sheet")):
        if title := graph.nodes.get(sheet, {}).get("title"):
            titles.setdefault(title, sheet)
    return titles if len(titles) > 1 else {}


def disambiguate(state: State, graph: Graph, *, ask: bool = True) -> State:
    """Punto de decisión 3: cuál de las hojas hermanas es la del caso.

    **Es juzgar y no buscar**, que es la distinción que §M40 estableció
    midiendo las dos: un título sirve para contestar «¿es ésta la
    licencia?» y no para contestar «¿cuál es?». Elegir entre dos o seis
    títulos ya reunidos por la clausura es exactamente la primera
    pregunta, y es la que §M39 midió al Verificador contestando 4 de 4.

    Medido sobre las hermanas del `Art. 6° g)`:

        «una docente titular se casa»    AGENTE sí · DE HIJOS no
        «se casa el hijo de una maestra» AGENTE no · DE HIJOS sí

    **Una sola aceptada o no se toca nada.** Cero significa que ninguna
    contesta y la ficha ambigua es la respuesta honesta; más de una
    significa que el modelo no desambiguó, y elegir la primera sería
    inventar la decisión que no tomó.

    Sin modelo no hace nada y lo dice: la ambigüedad que no se resolvió
    tiene que verse en el recorrido y no desaparecer.
    """
    answer = state.answer
    if not answer or not answer.ficha or not answer.entry:
        return state
    hermanas = siblings(graph, answer.entry)
    if not hermanas:
        return state
    cuantas = f"{len(hermanas)} hojas"
    if not ask:
        state.trace.append(Transition(SORTING, NO_MODEL, cuantas))
        return state

    # **Elegir y no preguntar sí/no por cada una.** Esto era
    # `[t for t in hermanas if judges(asked, [t]) is True]` exigiendo una
    # sola aceptada, y medido no podía funcionar: las dos hermanas del
    # `Art. 8° b)` reciben «sí» porque las dos tratan de fallecimientos
    # —el motivo que el modelo daba lo decía: «trata de licencias por
    # fallecimiento de familiares»— así que nunca había una sola y la
    # ambigüedad quedaba sin resolver. `chooses` las ve juntas y elige, y
    # cuesta una llamada en vez de una por hermana.
    elegido, porque = chooses(answer.case.asked, list(hermanas))
    # `.get` y no `[...]`: lo que vuelve se **busca** entre las hermanas.
    # `chooses` ya lo garantiza pidiendo el número de la lista, y acá no se
    # depende de eso en silencio — con el índice directo, un título que la
    # clausura no alcanza era un `KeyError`, o sea un 500 en la cara del
    # directivo en vez de una ambigüedad sin resolver.
    sheet = hermanas.get(elegido) if elegido else None
    if sheet is None:
        # **Por qué no se eligió, y no sólo que no se eligió.** `porque`
        # es `None` cuando el modelo miró los títulos y no pudo, que es
        # el único de los tres desenlaces que no es una falla.
        state.trace.append(Transition(SORTING, porque or NO_CHOICE, cuantas))
        return state

    try:
        ficha = fill(graph, closure(graph, sheet), answer.case)
    except ValidationError:
        # El contrato se niega: la hoja elegida es del otro escalafón. Es
        # la misma red que `resolve` tiene, y acá la ambigüedad se queda
        # sin resolver en vez de volverse un 500.
        state.trace.append(Transition(SORTING, REJECTED, cuantas))
        return state

    # **Y no lo anota.** Una elección limpia no es un supuesto: el
    # Verificador aceptó una hermana y rechazó las otras con su motivo,
    # así que la pregunta no era ambigua. Aclarar «si fuera de un hijo
    # serían dos días» sobre una consulta que no lo preguntó es ruido —
    # la alternativa importa cuando el sistema **no** pudo decidir, y ahí
    # lo que corresponde es preguntar y no aclarar.
    # **Y la evidencia se recalcula.** `policy` decide sobre
    # `answer.verdict.evidence`, que `resolve` armó con la ficha ambigua:
    # dejarla haría que la política contara las columnas de la ficha que
    # esta elección acaba de descartar, y desde §M41 —donde la vigencia
    # sin verificar califica la respuesta en vez de cancelarla— decidiría
    # con la hoja descartada si la salvedad corresponde. Es `_evidence`
    # de `answer` y no una copia: lo que la política mira tiene que salir
    # de un solo lugar, que es la lección de `derived()` implementado dos
    # veces (regla 9).
    close = answer.verdict.evidence.affinity if answer.verdict else None
    state.answer = replace(
        answer,
        ficha=ficha,
        verdict=decide(_evidence(
            graph, answer.case, ficha, answer.entry, close,
            by_elimination=answer.by_elimination, sheets=[sheet],
        )),
    )
    state.trace.append(Transition(SORTING, RESOLVED, cuantas))
    return state


def verifier(state: State, graph: Graph, *, ask: bool = True) -> State:
    """Juzga el trabajo del Normativo. No vuelve a redactar.

    Punto de decisión 2 del plan: «detecta una contradicción (…) **No
    manda a re-draft**: el Normativo ya agotó la búsqueda». Así que esta
    arista es incondicional hacia la política — lo que el Verificador
    produce es evidencia, y decidir es de la política.
    """
    state.checked = check(graph, state.answer, ask=ask)
    state.trace.append(Transition(
        VERIFIER,
        "contesta" if state.checked.answers else
        "no contesta" if state.checked.answers is False else "sin juicio",
    ))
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
    state.trace.append(Transition(POLICY, state.verdict.rule))
    return state


def run(
    case: Case,
    graph: Graph,
    hybrid: Hybrid,
    *,
    budget: int = RETRIES,
    ask: bool = True,
) -> State:
    """El recorrido entero, con sus dos aristas condicionales.

    Escrito a mano y no con `StateGraph` para que **el halting se pueda
    leer**: la condición, el contador y el presupuesto están en tres
    líneas seguidas.

    `[!]` **Y ahora es el único.** Hubo una segunda versión con LangGraph,
    con un test que fijaba que las dos dieran el mismo estado, y se borró
    junto con la dependencia. Este docstring la seguía nombrando, que es
    la clase de promesa que un lector no puede verificar.
    """
    # `[!]` **Desambiguar va después del ciclo y estaba antes.** Corría
    # una vez, sobre la primera recuperación, y el ciclo después
    # reemplazaba `state.answer` sin volver a pasar por acá: un caso que
    # entrara al grafo recién en el reintento llegaba a la política con la
    # ficha ambigua, que es exactamente lo que `disambiguate` existe para
    # deshacer —y la política la rechaza por fina, así que el directivo
    # lee «no contesto esto» sobre la licencia más básica del Manual—.
    #
    # Hoy no puede ocurrir, por **dos** razones medidas y no una:
    # `RETRIES` es cero, y aunque se le diera presupuesto el reintento no
    # puede traer una entrada nueva porque `resolve` ya busca la entrada
    # en la ventana entera (lo fija
    # `test_the_retry_cannot_widen_what_is_already_the_whole_window`). Se
    # ordena igual porque el orden es lo que el recorrido declara, y
    # porque la palanca del reintento es una de las tres que la medición
    # pendiente va a mover.
    #
    # Y mover la línea no cambia ninguna decisión de hoy: `retries` pide
    # `rule == "sin_entrada"`, que `resolve` sólo devuelve con
    # `ficha=None`, y `disambiguate` se va en la primera línea cuando no
    # hay ficha. Así que leer la condición antes o después de
    # desambiguar da lo mismo.
    state = State(case=case)
    state = normative(state, graph, hybrid)
    while retries(state, budget):
        state.tries += 1
        state = normative(state, graph, hybrid, top=WIDER)
    state = disambiguate(state, graph, ask=ask)
    state = verifier(state, graph, ask=ask)
    return policy(state)
