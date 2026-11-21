"""M14 - Componer el índice con el grafo: la medición que el diseño pide.

Toda medición anterior evalúa **una** de las dos mitades. M10 a M13 miden el
`índice híbrido` y preguntan «¿está el pasaje exacto en el top-10?». M9 mide
el `grafo normativo` y cuenta nodos, aristas y conservación contra el corpus.
Ninguna mide lo que la arquitectura promete en §4:

    «el índice solo tiene que acertar **aproximadamente**; el grafo lo vuelve
     exacto. Si el retriever cae en cualquier nodo del vecindario correcto,
     el grafo cierra el resto sin error.»

Eso es un criterio **más laxo** que el de M11, y por lo tanto los números de
M11 son una **cota inferior** de lo que el sistema haría. Pero también
descansa en dos supuestos que nadie había medido: que el pasaje recuperado
tenga un nodo, y que desde ese nodo la clausura llegue al objetivo.

Se reportan tres criterios sobre los mismos 28 casos, de más estricto a más
laxo, y uno que no es un criterio sino el techo:

  exacto        el pasaje objetivo está en el top-k            (lo de M11)
  vecindario    el objetivo es alcanzable desde algo del top-k (lo del diseño)
  oráculo       entrando por el objetivo mismo, ¿qué agrega el grafo?
"""

from __future__ import annotations

import sys

sys.path.insert(0, "src")

from kg.build import Graph, load, provision_id  # noqa: E402
from kg.query import closure  # noqa: E402
from rag.retrievers.hybrid import PER_ARM, Hybrid, fuse, weave  # noqa: E402

sys.path.insert(0, "scripts/measurements")
from M11_hybrid_pipeline import BY_HAND, TOP, derived, targets  # noqa: E402


def node_of(record: dict) -> str | None:
    """El nodo del grafo que le corresponde a un pasaje, si existe.

    Solo los 124 del Régimen tienen uno: el Estatuto y lo cosechado no están
    en el grafo. Devolver `None` y no lanzar es parte de la medición — cuántas
    veces el índice entrega algo por donde no se puede caminar **es** uno de
    los resultados.
    """
    if record.get("corpus") != "regimen":
        return None
    try:
        return provision_id(record)
    except (KeyError, TypeError):
        return None


def reachable(graph: Graph, nodes: list[str]) -> set[str]:
    """Todo lo que se alcanza desde cualquiera de esos nodos, ellos incluidos."""
    found: set[str] = set()
    for node in nodes:
        if node not in graph.nodes:
            continue
        found.add(node)
        for kind_nodes in closure(graph, node).reached.values():
            found.update(kind_nodes)
    return found


def main() -> None:
    graph, hybrid = load(), Hybrid()
    print(f"corpus: {len(hybrid.records)} pasajes · grafo: {len(graph.nodes)} nodos\n")

    for label, cases in (("4 escritas a mano", BY_HAND), ("24 derivadas", derived())):
        exact = neighbourhood = complete = reaches_sheet = 0
        entries: list[int] = []
        total = 0
        for question, article, inciso in cases:
            wanted = targets(hybrid, article, inciso)
            if not wanted:
                continue
            total += 1
            goal = node_of(hybrid.records[min(wanted)])

            lexical = hybrid.lexically(question, PER_ARM)
            dense = hybrid.densely(question, PER_ARM)
            order = weave(fuse(lexical, dense), hybrid.records)[:TOP]

            if wanted & set(order):
                exact += 1
            nodes = [n for n in (node_of(hybrid.records[i]) for i in order) if n]
            entries.append(len(nodes))
            if goal and goal in reachable(graph, nodes):
                neighbourhood += 1

            # el techo del grafo: entrando por el objetivo mismo
            if goal and goal in graph.nodes:
                found = closure(graph, goal)
                complete += 1 if found.complete else 0
                reaches_sheet += 1 if found.reached.get("sheet") else 0

        print(f"=== {label}: {total} casos")
        print(f"    exacto      — el objetivo en el top-{TOP}        {exact:2}/{total}")
        print(f"    vecindario  — alcanzable desde el top-{TOP}      {neighbourhood:2}/{total}")
        print(f"    de los {TOP} devueltos, cuántos tienen nodo    "
              f"mediana {sorted(entries)[len(entries) // 2]} de {TOP}")
        print(f"    techo del grafo — clausura completa          {complete:2}/{total}")
        print(f"    techo del grafo — alcanza alguna hoja        {reaches_sheet:2}/{total}")
        print()


if __name__ == "__main__":
    main()
