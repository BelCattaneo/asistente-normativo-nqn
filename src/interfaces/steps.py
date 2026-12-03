"""Qué hizo el sistema, paso a paso, dicho para que una persona lo lea.

`#80` pide poder ver el razonamiento del agente. Y casi todo lo que hace
**ya está registrado**: la afinidad y las columnas en `Evidence`, los
pasajes y la entrada en `Answer`, el juicio y su motivo en `Checked`. Lo
que no existía era quién lo cuenta.

**Se deriva del estado final y no se observa mientras corre.** Un
generador que cediera cada paso sería una segunda escritura del recorrido
—dos que se pueden desincronizar, que es lo que la regla 9 cobró en
`derived()`— y no hace falta: los pasos salen del mismo estado sobre el
que se construyó la respuesta, así que no pueden contar otra cosa que lo
que pasó. Lo que la interfaz hace con ellos es revelarlos de a uno.

**En castellano y acá, no en el dominio.** Es el borde de nuevo, igual que
`in_spanish` para los motivos de la ficha y `warning_in_spanish` para los
reparos: el dominio queda en inglés y lo que el directivo lee se traduce
en un solo lugar.

**Y sin identificadores de nodo.** Un paso que dijera «entré por
`provision:ANEXO_II:6:g`» sería `#103` otra vez, con más pasos. La cita
del nodo la tiene el grafo; el id queda sólo cuando no hay cita, que es la
dirección en la que esto puede fallar sin mentir.
"""

from __future__ import annotations

from collections import Counter

from pydantic import BaseModel, Field

from agents.verifier import BROKE, SMUGGLED
from answer import NO_ENTRY, NOT_CLOSE, REFUSED
from graphs.flow import NO_CHOICE, NO_MODEL, REJECTED, RESOLVED, SORTING, ended
from kg.graph import Graph
from policies.gate import FLOOR

#: Cómo se llama cada capa del corpus cuando se la nombra en voz alta.
#: Declaradas y no derivadas del nombre del archivo: `cosechadas` se lee
#: solo, `epcapp` no.
LAYERS = {
    "regimen": "del Régimen de Licencias",
    "estatuto": "del Estatuto del Docente",
    "epcapp": "del EPCAPP",
    "cosechadas": "de las normas cosechadas",
}

#: Por qué no se pudo armar la ficha, **en castellano**. El `why` de
#: `Answer` es del dominio y está en inglés; mostrarlo crudo es el mismo
#: defecto que `IN_SPANISH` arregló en las columnas, y lo encontró correr
#: la aplicación y no los tests.
WHY = {
    NO_ENTRY: ("Ninguno de los pasajes que recuperé está en el grafo, así que no hay "
               "de dónde partir para armar la ficha."),
    NOT_CLOSE: "Nada en el corpus se parece lo suficiente a la consulta.",
    REFUSED: "El contrato de la ficha se negó a contestar con hojas del otro escalafón.",
}


def why_in_spanish(why: str) -> str:
    """El motivo en castellano, y el original si no lo conoce.

    Devolver el inglés y no una cadena vacía: un motivo sin traducir sigue
    siendo un motivo, y tragárselo deja el paso diciendo que no pudo y no
    por qué.
    """
    if why.startswith(NOT_CLOSE[:34]):
        return WHY[NOT_CLOSE]
    return WHY.get(why, why)


#: Qué hizo cada etapa, para que la interfaz pueda ponerle un ícono o un
#: color sin parsear el texto.
#:
#: `[!]` **`desambiguacion` faltaba, y es la etapa que más explica.**
#: `graphs.flow` la anotaba en la traza y la traza no la leía nadie, así
#: que el panel mostraba el síntoma —«Llené 2 de 12 columnas»— y no la
#: causa. Medido sobre las 60 consultas en registro real, **3 fichas
#: quedan apoyadas en hojas de más de un título**, y en las tres se le
#: preguntó al modelo y no se pudo elegir.
#:
#: `[i]` **Y las tres son el mismo par de hojas, con preguntas que no
#: tratan de eso**: las dos justificaciones por fallecimiento, alcanzadas
#: por un traslado del cónyuge y por dos consultas fuera del alcance del
#: Manual. O sea que el número mide un problema de recuperación y no de
#: elección. Va dicho porque leerlo al revés convierte tres fallas de
#: otra etapa en tres ambigüedades genuinas, que es la clase de lectura
#: que esta etapa existe para evitar.
#:
#: Va **antes** de `ficha` porque ése es el orden en que pasa: elegir una
#: hermana vuelve a llenar la ficha (`graphs/flow.py:234`, `258-265`), así
#: que las columnas que el paso siguiente informa son las de después de
#: elegir.
STAGES = ("corpus", "recuperacion", "grafo", "entrada", "desambiguacion",
          "ficha", "verificador", "politica")

#: Qué decir de cada desenlace de la desambiguación. En castellano y acá,
#: igual que `WHY`: las claves son del dominio y la prosa es del borde.
SORTED_OUT = {
    RESOLVED: ("La entrada funda {cuantas} y el verificador eligió una.",
               "La ficha sale de esa sola, así que las columnas no se mezclan."),
    NO_CHOICE: ("La entrada funda {cuantas} y el verificador no eligió ninguna.",
                "La ficha sale de todas, y donde discrepan queda en blanco."),
    NO_MODEL: ("La entrada funda {cuantas} y no había con qué elegir.",
               "El verificador está apagado, así que la ambigüedad queda sin resolver."),
    REJECTED: ("La entrada funda {cuantas} y la elegida no se pudo usar.",
               "El contrato de la ficha la rechazó por ser de otro escalafón."),
    BROKE: ("La entrada funda {cuantas} y no pude preguntar cuál.",
            "El verificador no respondió, así que esto es un instrumento caído y no un empate."),
    SMUGGLED: ("La entrada funda {cuantas} y no le pregunté al modelo.",
               "El texto traía un marcador del protocolo, así que el control de seguridad "
               "frenó la llamada."),
}


class Step(BaseModel):
    """Un paso del recorrido, con lo que el sistema puede decir de él."""

    model_config = {"frozen": True}

    stage: str = Field(description="qué etapa del recorrido fue")
    says: str = Field(description="qué hizo, en una línea y en castellano")
    detail: str = Field(default="", description="la letra chica, cuando hay")
    quoted: bool = Field(
        default=False,
        description="si el detalle son palabras del modelo y no del sistema",
    )


def cited(graph: Graph, node: str | None) -> str:
    """La cita del nodo, y el identificador sólo si el grafo no tiene cita.

    El `or node` importa: `form:001` y los `procedure:` no llevan cita, y
    una cadena vacía ahí sería un paso que no dice de dónde salió.
    """
    if not node:
        return ""
    return graph.nodes.get(node, {}).get("citation") or node


def _passages(how_many: int) -> str:
    """«1 pasaje» y no «1 pasajes». El panel se lee en voz alta.

    Con `top = 5` el singular casi no se ve, y «casi» es exactamente
    cuando se ve en una demo: el corte devuelve menos cuando el filtro
    de escalafón deja poco.
    """
    return "1 pasaje" if how_many == 1 else f"{how_many} pasajes"


def _number(value: float) -> str:
    """Con coma, que es como el resto de la prosa escribe los números."""
    return f"{value:.3f}".replace(".", ",")


def _layers(passages: tuple) -> str:
    """«3 del Régimen · 2 de las normas cosechadas», leído de los pasajes."""
    counted = Counter(p.record.get("corpus", "?") for p in passages)
    return " · ".join(
        f"{n} {LAYERS.get(layer, layer)}" for layer, n in sorted(counted.items())
    )


def steps_of(graph: Graph, state) -> tuple[Step, ...]:  # noqa: ANN001 — graphs.flow.State
    """Los pasos del recorrido que acaba de correr, en orden.

    Cada etapa dice lo que pasó **también cuando no pasó nada**: un paso
    que se saltea en silencio deja al lector creyendo que el sistema hizo
    algo que no hizo, que es la regla 10 en la ventana de depuración.
    """
    answer, checked, verdict = state.answer, state.checked, state.verdict
    evidence = verdict.evidence if verdict else None
    found: list[Step] = []

    close = evidence.affinity if evidence else None
    if close is None:
        found.append(Step(
            stage="corpus",
            says="No se midió el parecido con el corpus.",
            detail="Pasa cuando el recorrido terminó antes de medirlo.",
        ))
    elif close < FLOOR:
        found.append(Step(
            stage="corpus",
            says=f"Lo más parecido del corpus da {_number(close)} y el piso es {_number(FLOOR)}.",
            detail="Por debajo del piso no es algo que el Manual y el Régimen cubran.",
        ))
    else:
        found.append(Step(
            stage="corpus",
            says=f"Lo más parecido del corpus da {_number(close)} · el piso es {_number(FLOOR)}.",
            detail="Pasa el piso, así que hay algo de qué hablar.",
        ))

    # **Los dos números del recorrido, y el denominador que los une.**
    # `passages` son los que se citan —`CONSIDERED`, el punto de
    # operación de §M19— y la entrada al grafo se busca sobre la ventana
    # entera, así que decir «de esos» sobre los citados contaba 18 de 5.
    # El denominador sale del recorrido (`looked`) y no de la constante.
    mirados = answer.looked if answer else 0

    if answer and answer.passages:
        found.append(Step(
            stage="recuperacion",
            says=(f"Recuperé {_passages(len(answer.passages))}."
                  if mirados == len(answer.passages)
                  else f"Miré {_passages(mirados)} y te cito "
                       + ("el primero." if len(answer.passages) == 1
                          else f"los {len(answer.passages)} primeros.")),
            detail=_layers(answer.passages),
        ))
    else:
        found.append(Step(
            stage="recuperacion",
            says="No llegué a recuperar pasajes.",
            detail="La consulta no pasó el piso de parecido, así que no gasté la búsqueda.",
        ))

    if answer and answer.considered:
        found.append(Step(
            stage="grafo",
            says=(f"De esos {mirados}, {len(answer.considered)} "
                  + ("está" if len(answer.considered) == 1 else "están")
                  + " en el grafo normativo."),
            detail="Los demás son texto que se puede leer y desde el que no se puede caminar.",
        ))
    else:
        found.append(Step(
            stage="grafo",
            says="Ninguno de los pasajes recuperados está en el grafo.",
            detail="Sin un nodo de dónde partir no hay clausura que recorrer.",
        ))

    if answer and answer.entry:
        says = f"Entré por {cited(graph, answer.entry)}."
        detail = ""
        if answer.found and answer.found != answer.entry:
            detail = (f"Lo que la consulta matcheó fue {cited(graph, answer.found)}, "
                      "que ninguna hoja del Manual funda.")
        found.append(Step(stage="entrada", says=says, detail=detail))
    else:
        found.append(Step(stage="entrada", says="No encontré por dónde entrar al grafo."))

    # **El paso sale de la traza y no se vuelve a deducir.** Es el único
    # lugar del recorrido cuyo desenlace no queda escrito en el estado
    # final: una ficha de dos hojas puede ser una ambigüedad sin resolver
    # o una licencia que de veras se apoya en dos, y desde afuera son
    # iguales. `graphs.flow.ended` devuelve en qué terminó el nodo.
    sorted_out = ended(state.trace, SORTING)
    if sorted_out is None:
        # **No afirma una causa que no conoce**, que es la misma regla
        # que el paso del verificador unas líneas más abajo. `disambiguate`
        # se va sin anotar nada por tres motivos distintos
        # (`graphs/flow.py:207-211`) y sólo uno de ellos es «hay una sola
        # hoja»: decir eso cuando lo que pasó es que no hubo ficha es una
        # explicación falsa en la ventana que existe para explicar.
        if not (answer and answer.entry):
            porque = "Sin entrada al grafo no hay hojas hermanas entre las que elegir."
        elif not answer.ficha:
            porque = "No hubo ficha que corregir, así que no hubo hojas que separar."
        else:
            porque = ""
        found.append(Step(
            stage="desambiguacion",
            says=("La entrada funda una sola licencia, así que no hubo nada que elegir."
                  if not porque else "No llegué a desambiguar."),
            detail=porque,
        ))
    else:
        # `.get` y no `[...]`, que es lo mismo que hace `why_in_spanish`
        # con un motivo que no sabe traducir: un desenlace sin prosa
        # sigue siendo un desenlace, y un `KeyError` acá es un 500 en la
        # cara del directivo el día que `graphs.flow` agregue el séptimo.
        says, detail = SORTED_OUT.get(
            sorted_out.outcome,
            ("La entrada funda {cuantas} y así terminó la elección.", sorted_out.outcome),
        )
        found.append(Step(stage="desambiguacion",
                          says=says.format(cuantas=sorted_out.detail), detail=detail))

    if answer and answer.ficha and evidence:
        found.append(Step(
            stage="ficha",
            says=f"Llené {evidence.answered} de {evidence.expected} columnas de la ficha.",
            detail="Cada columna contestada lleva el artículo que la sostiene.",
        ))
    elif answer and answer.why:
        found.append(Step(stage="ficha", says="No pude armar la ficha.",
                          detail=why_in_spanish(answer.why)))
    else:
        found.append(Step(stage="ficha", says="No pude armar la ficha."))

    if checked is None:
        found.append(Step(stage="verificador", says="No llegué a consultar al verificador."))
    elif checked.answers is None:
        # **No afirma una causa que no conoce.** Decir «el modelo no
        # respondió» cuando lo que pasó es que no había ficha que juzgar es
        # una explicación falsa en la ventana que existe para explicar, y
        # se nota apenas se corre con el modelo prendido.
        if answer is None or answer.ficha is None:
            porque = "No hubo ficha que juzgar, así que no le pregunté al modelo."
        elif checked.because:
            porque = checked.because
        else:
            porque = ("El modelo no opinó: está apagado, o la ficha no cita ninguna hoja "
                      "sobre la que preguntar.")
        found.append(Step(
            stage="verificador",
            says="El verificador no dio juicio.",
            detail=porque,
            quoted=bool(checked.because) and porque == checked.because,
        ))
    else:
        dijo = "sí" if checked.answers else "no"
        found.append(Step(
            stage="verificador",
            says=f"Le pregunté al modelo si la ficha contesta lo que preguntaste: dijo que {dijo}.",
            detail=checked.because or "",
            quoted=bool(checked.because),
        ))

    if verdict:
        found.append(Step(
            stage="politica",
            says=f"La política decidió: {verdict.outcome.value.replace('_', ' ')}.",
            detail=f"Regla «{verdict.rule}»: {verdict.because}",
        ))
    return tuple(found)
