"""Cómo se nombra un pasaje y cuáles son los relevantes de un caso.

Vive acá y no en `scripts/sweep.py`, donde estaba, por la regla 9: esto
**decide** el denominador de Recall@k, nDCG y MRR de los cuatro brazos, y
lo que decide una medición lleva tests. Medido antes de moverlo:
`scripts/` tenía 357 líneas y cero tests (`grep -rn "from scripts" tests/`
no devolvía nada), y todos los errores de medición del proyecto vivían
ahí.
"""

from __future__ import annotations

from kg.build import node_of


def passage_ids(records: list[dict]) -> list[str]:
    """Un nombre **único** por pasaje, para que los rankings se comparen.

    El nodo del grafo cuando lo identifica sin ambigüedad, y `capa:posición`
    cuando no. Las dos mitades de esa condición hacen falta:

    El nodo, porque el brazo D inyecta nombres de nodo en su ranking y tienen
    que coincidir con el conjunto relevante.

    Y la posición, porque **el nombre de nodo no siempre es único**: medido,
    399 de los 1.667 pasajes comparten uno con otro, todos del Estatuto, y
    `provision:Ley_14.473:168:-:reglamentacion` lo comparten **43** — esa
    reglamentación son 43 ítems numerados y `provision_id` no tiene lugar
    para el ítem.
    """
    names = [node_of(record) for record in records]
    once = {name for name in names if name and names.count(name) == 1}
    return [
        name if name in once else f"{record['corpus']}:{position}"
        for position, (record, name) in enumerate(zip(records, names, strict=True))
    ]


def relevant_for(records: list[dict], names: list[str], provision: str) -> set[str]:
    """Los pasajes que **son** la provisión que el caso espera.

    Hoy no hay colisión en el conjunto relevante —los objetivos del set son
    provisiones del Régimen y del EPCAPP— pero eso es una propiedad de los
    datos de hoy y no del código, y mordería en cuanto el Estatuto entre al
    grafo, que es lo que §F lista como el próximo trabajo. Así que es una
    **guarda que dispara** y no la línea de docstring que era: un pasaje
    relevante nombrado por posición no lo puede nombrar el brazo del grafo,
    y el recall daría cero sin que nada esté mal.

    Un objetivo que **no está en el corpus** no es una colisión: devuelve
    vacío, y el reporte lo cuenta aparte en vez de como un cero (regla 10).
    """
    at = [i for i, record in enumerate(records) if node_of(record) == provision]
    if collided := sorted({names[i] for i in at if names[i] != provision}):
        raise ValueError(
            f"{provision} comparte nombre de nodo con otro pasaje, así que su conjunto "
            f"relevante quedó nombrado por posición ({collided}): el brazo del grafo "
            "nombra nodos y no podría acertarle ninguno, y el recall diría cero"
        )
    return {names[i] for i in at}
