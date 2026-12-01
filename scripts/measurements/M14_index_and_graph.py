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

from kg.graph import Graph, load
from kg.query import closure
from rag.retrievers.hybrid import PER_ARM, Hybrid, fuse, weave

sys.path.insert(0, "scripts/measurements")
from evaluation.metrics import REPORTED_AT
from evaluation.sample import BY_HAND, derived, targets
from kg.build import node_of

#: El corte en que se **reporta**, importado de donde vive. Era un `10`
#: escrito acá con el comentario «lo que llega al redactor», y eso es
#: falso: al redactor llegan `WINDOW = 30` y después `CONSIDERED = 5`
#: (`answer.py`). Confundir el corte de reporte con el punto de operación
#: **es** el error que §M19 encontró, y `metrics.py:49-55` lo dice.
#:
#: El razonamiento viejo —«importarlo de M11 ataba un script a otro, y el
#: muestreo ya vive en `src/evaluation`»— era correcto y apuntaba al lugar
#: equivocado: no hay que importarlo de M11, hay que importarlo de
#: `src/evaluation/metrics.py`, que es donde ese mismo comentario dice que
#: viven estas cosas.
TOP = REPORTED_AT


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

    for label, cases in (("escritas a mano", BY_HAND), ("derivadas del grafo", derived(graph))):
        exact = neighbourhood = complete = reaches_sheet = 0
        entries: list[int] = []
        phantom: list[int] = []
        total = 0
        for question, node in ((c.question, c.node) for c in cases):
            wanted = targets(hybrid.records, node)
            if not wanted:
                continue
            total += 1
            goal = node_of(hybrid.records[min(wanted)])

            lexical = hybrid.lexically(question, PER_ARM)
            dense = hybrid.densely(question, PER_ARM)
            order = weave(fuse(lexical, dense), hybrid.records)[:TOP]

            if wanted & set(order):
                exact += 1
            # Three states, not two, and the middle one was a bug in the
            # first version of this line: `node_of` answers what a
            # passage's node **would be called**, and the Estatuto del
            # Docente's 639 passages all have an article and a nature, so
            # they get a name — and no node, because nobody built them.
            # Counting those as reachable overstated the graph's reach.
            named = [n for n in (node_of(hybrid.records[i]) for i in order) if n]
            nodes = [n for n in named if n in graph.nodes]
            entries.append(len(nodes))
            phantom.append(len(named) - len(nodes))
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
        print(f"    de los {TOP} devueltos, cuántos están en el grafo "
              f"mediana {sorted(entries)[len(entries) // 2]} de {TOP}")
        print(f"    y cuántos tienen nombre de nodo y no nodo    "
              f"mediana {sorted(phantom)[len(phantom) // 2]} de {TOP}  (el Estatuto)")
        print(f"    techo del grafo — clausura completa          {complete:2}/{total}")
        print(f"    techo del grafo — alcanza alguna hoja        {reaches_sheet:2}/{total}")
        print()


if __name__ == "__main__":
    main()
