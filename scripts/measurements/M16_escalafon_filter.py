"""M16 - ¿Filtrar por escalafón ayuda, y las etiquetas sirven de algo?

El escalafón no es un metadato cualquiera: decide **cuál de dos conjuntos
paralelos de reglas** se aplica, y no son intercambiables — la misma licencia
tiene otro artículo, otros días y otro trámite bajo cada uno. Contestarle a un
portero desde la hoja docente es la falla que el índice del propio Manual
existe para evitar.

El filtro era el ticket #26 y hasta §M15 era **inimplementable**: de los 1.507
pasajes recuperables, 763 eran docentes y **ninguno** general, así que
`keep(escalafon == "General")` vaciaba el corpus — la guarda de `search` dispara
exactamente ahí. Leído el EPCAPP son 1.667, con 160 generales.

Tres configuraciones, y la tercera es un **control negativo**:

  sin filtro      lo que mide §M11
  filtro correcto cada caso restringido a su propio escalafón
  filtro cruzado  cada caso restringido al **otro** — tendría que desplomarse,
                  y si no se desploma las etiquetas no están haciendo nada

El filtro es **inclusivo**: conserva lo que no lleva etiqueta, porque 744 de los
1.667 pasajes son normas cosechadas donde nada en el archivo dice a qué
escalafón sirven. `sources.py` las deja sin etiquetar a propósito, y descartarlas
sería una adivinanza de signo opuesto.
"""

from __future__ import annotations

import sys

sys.path.insert(0, "src")

from kg.build import Graph, load  # noqa: E402
from rag.retrievers.hybrid import PER_ARM, WINDOW, Hybrid, fuse, serves, weave  # noqa: E402

sys.path.insert(0, "scripts/measurements")
from evaluation.metrics import REPORTED_AT as TOP  # noqa: E402
from evaluation.metrics import place  # noqa: E402
from evaluation.sample import BY_HAND, derived, targets  # noqa: E402

OTHER = {"Docente": "General", "General": "Docente"}


def escalafones(graph: Graph) -> dict[str, str | None]:
    """Which escalafón each provision node serves, read off the graph.

    A node attribute and not something inferred from the text, which is
    what §4 of the architecture claims the graph is for — and which was
    true of sheets and false of provisions until §M15 carried it through.
    """
    return {
        name: node.get("escalafon")
        for name, node in graph.nodes.items()
        if node.get("kind") == "provision"
    }


def run(hybrid: Hybrid, cases: list, serving: dict[str, str | None], name: str) -> None:
    rows: dict[str, list[int | None]] = {}
    counted: dict[str, int] = {}
    for question, node in cases:
        wanted = targets(hybrid.records, node)
        if not wanted:
            continue
        own = serving.get(node)
        variants = {
            "sin filtro": None,
            "filtro correcto": own,
            "filtro cruzado": OTHER.get(own) if own else None,
        }
        for key, escalafon in variants.items():
            keep = serves(escalafon)
            allowed = (
                {i for i, r in enumerate(hybrid.records) if keep(r)} if keep else None
            )
            counted[key] = counted.get(key, 0) + (
                len(allowed) if allowed is not None else len(hybrid.records)
            )
            order = weave(
                fuse(
                    hybrid.lexically(question, PER_ARM, allowed),
                    hybrid.densely(question, PER_ARM, allowed),
                ),
                hybrid.records,
            )
            rows.setdefault(key, []).append(place(order, wanted))

    total = len(rows["sin filtro"])
    print(f"=== {name}: {total} casos")
    print(f"    {'':18} {'top-' + str(TOP):>8} {'top-' + str(WINDOW):>8} "
          f"{'mediana':>9} {'corpus medio':>13}")
    for key, places in rows.items():
        found = sorted(p for p in places if p)
        median = found[len(found) // 2] if len(found) > total / 2 else None
        print(
            f"    {key:18} {sum(1 for p in places if p and p <= TOP):>4}/{total:<3}"
            f" {sum(1 for p in places if p and p <= WINDOW):>4}/{total:<3}"
            f" {median if median else '—':>9} {counted[key] // total:>13}"
        )
    print()


def main() -> None:
    graph, hybrid = load(), Hybrid()
    serving = escalafones(graph)
    print(f"corpus: {len(hybrid.records)} pasajes")
    for escalafon in ("Docente", "General", None):
        keep = serves(escalafon)
        reach = len(hybrid.records) if keep is None else sum(1 for r in hybrid.records if keep(r))
        print(f"  serves({escalafon}): {reach} pasajes")
    print()

    # las 4 a mano apuntan todas al decreto, que es docente
    by_hand = [(q, n) for q, n in BY_HAND]
    run(hybrid, by_hand, serving, "escritas a mano (todas docentes)")
    from_graph = derived(load())
    run(hybrid, from_graph, serving, "derivadas del grafo (los dos escalafones)")

    split: dict[str | None, int] = {}
    for _, node in from_graph:
        own = serving.get(node)
        split[own] = split.get(own, 0) + 1
    print(f"las derivadas por escalafón: {split}")


if __name__ == "__main__":
    main()
