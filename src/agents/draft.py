"""La respuesta fundada: texto breve, y sin modelo.

El plan pide «respuesta fundada primero; la ficha solo si el directivo la
pide», y describe el texto: **qué se encontró, los reparos, y la
propuesta**.

`[!]` **Y no lleva modelo, que es una corrección al plan.** El recorrido
de `arquitectura.html` pone al Normativo redactando. Mirado campo por
campo, no hay nada que redactar: el título sale de la hoja, los días de
`Supported.value` con su artículo, los reparos del motivo que la política
ya escribió, y la propuesta del `Outcome`. Todo está resuelto y citado.

Un modelo en esa posición solo puede **agregar riesgo**: convertir «diez
(10) días laborables» en «diez días hábiles» es cambiar de término legal,
y §C2 mide que el fallo peligroso de estos sistemas es exactamente prosa
que se lee bien — 17% en Lexis+ y 33% en Westlaw. Una plantilla no
alucina, y cada palabra de lo que sigue se puede rastrear a un campo.

`[!]` **Y el recorrido no lo llama: redacta `interfaces/wording.py`.**
Las dos arman la respuesta de campos ya resueltos y sin modelo, y la
segunda ganó porque la arma en **ranuras fijas** —qué, de dónde, bajo
qué supuesto, qué hacer— que es lo que la interfaz dibuja y lo que el
borde traduce. Tener dos redactores es el `derived()` implementado dos
veces, en la capa de presentación: el día que una cambie, la otra queda
describiendo una respuesta que nadie ve.

Queda **implementado y medido, no descartado**, igual que `soonest`,
HyDE y la configuración alternativa del reordenador. Lo que sostiene —
que no hace falta un modelo para redactar esto— es la medición de §M28,
y borrarlo borraría cómo se obtuvo.

El modelo se queda en el único lugar donde gana algo que ninguna
plantilla puede: el juicio del Verificador sobre si la ficha contesta lo
que se preguntó, que §M28 midió cazando 2 de 4 fichas equivocadas en la
forma de pregunta que **es** una pregunta, sin rechazar ninguna correcta.
"""

from __future__ import annotations

from kg.graph import Graph
from policies.gate import Outcome

#: Las columnas que un directivo pregunta primero, en ese orden. El resto
#: está en la ficha, que se ofrece y no se vuelca: el plan dice «la ficha
#: solo si el directivo la pide».
FIRST = ("days", "day_kind", "paid", "seniority", "code")

LABELS = {
    "days": "Días",
    "day_kind": "Tipo de días",
    "paid": "Goce de haberes",
    "seniority": "Antigüedad requerida",
    "code": "Código a informar",
}

#: Qué proponer según lo que la política decidió.
PROPOSAL = {
    Outcome.EMIT: "Si querés, te muestro la ficha completa con las doce columnas.",
    Outcome.ASK: "Decime ese dato y lo resuelvo.",
    Outcome.REFER: "Conviene derivarlo a Dirección de Personal antes de resolver.",
}


def draft(graph: Graph, state) -> str:  # noqa: ANN001
    """El texto que el directivo lee, armado de campos ya resueltos.

    Nunca afirma más de lo que la evidencia sostiene: si la política no
    emite, el texto **dice qué encontró y qué reparo tiene**, en ese
    orden, porque la ficha se muestra igual y lo que el directivo necesita
    saber es qué tan lejos está de poder firmar.
    """
    answer, verdict = state.answer, state.verdict
    lines: list[str] = []

    titles = sorted(
        {
            graph.nodes[node].get("title")
            for node in (answer.ficha.supports if answer and answer.ficha else ())
            if graph.nodes.get(node, {}).get("kind") == "sheet"
            and graph.nodes[node].get("title")
        }
    )
    if titles:
        lines.append(f"Lo más parecido que encontré es **{titles[0]}**.")
        if len(titles) > 1:
            lines.append(
                f"El Manual la documenta en {len(titles)} hojas y las leí todas juntas."
            )
    elif answer and answer.entry:
        lines.append(
            f"No hay ficha del Manual para esto. Lo que dice la norma está en "
            f"`{answer.entry}`."
        )
    else:
        lines.append("No encontré nada en el Manual ni en el Régimen para esta pregunta.")

    if answer and answer.ficha:
        for column in FIRST:
            if field := answer.ficha.fields.get(column):
                lines.append(f"- {LABELS[column]}: {field.value}")

    # El reparo va **antes** de la propuesta y nunca se omite: una
    # respuesta que no lo dice afirma más de lo que sabe.
    #
    # `or verdict.caveat` porque desde §M41 hay un motivo que **califica**
    # una emisión en vez de ocupar el lugar de la respuesta —la vigencia
    # que no se pudo verificar—, y la condición anterior lo omitía en
    # cuanto el veredicto emitía: justo lo contrario de lo que dice el
    # comentario de arriba.
    if verdict and (not verdict.emits or verdict.caveat):
        lines.append(f"**Reparo:** {verdict.because}.")
    if state.checked and state.checked.missing_conditions:
        lines.append(
            "**Falta el artículo que la condiciona:** "
            f"{', '.join(state.checked.missing_conditions)}."
        )
    if answer and answer.notes:
        lines.extend(f"**Nota:** {note}" for note in answer.notes)

    if verdict:
        lines.append(PROPOSAL[verdict.outcome])
    return "\n".join(lines)
