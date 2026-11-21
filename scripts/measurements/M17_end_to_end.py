"""M17 - El sistema entero: de la pregunta a la ficha.

Las mediciones anteriores evalúan etapas. Ésta evalúa lo que el directivo
recibiría, con el único criterio que le importa: **¿la ficha sale sobre la
licencia correcta?** Un pasaje en el puesto 3 no sirve de nada si la ficha se
llena desde la hoja de al lado.

Y es la primera que puede fallar del modo que el proyecto más teme. Las etapas
fallan ruidosamente —no traen nada, o traen algo visiblemente ajeno— y esto
falla **lleno**: doce columnas con su cita y su soporte, todas de la licencia
equivocada. De ahí que la métrica no sea «acierta / no acierta» sino de tres
valores, y que la del medio sea la que cuenta.

  acierta             la ficha es de la licencia que el caso pedía
  ficha equivocada    se llenó, completa, desde otra hoja
  sin ficha           no hubo por dónde entrar, y lo dice

El set son los 42 casos de §M11, que es lo que hay hasta #36. Las 4 escritas a
mano son docentes; de las 38 derivadas, 24 son docentes y 14 generales.
"""

from __future__ import annotations

import collections
import sys

sys.path.insert(0, "src")

from answer import CONSIDERED, resolve  # noqa: E402
from kg.build import Graph, load  # noqa: E402
from kg.ficha import Case  # noqa: E402
from rag.retrievers.hybrid import Hybrid  # noqa: E402

sys.path.insert(0, "scripts/measurements")
from M11_hybrid_pipeline import BY_HAND, derived  # noqa: E402


def run(graph: Graph, hybrid: Hybrid, cases: list, expected: dict[str, str], name: str) -> None:
    tally: collections.Counter[str] = collections.Counter()
    fields, unanswered = [], []
    for asked, node in cases:
        # El escalafón se toma del grafo y no se adivina: es lo que el
        # directivo diría en una palabra, y §M16 lo mide valiendo un caso.
        escalafon = graph.nodes[node].get("escalafon")
        answer = resolve(Case(asked=asked, escalafon=escalafon), graph, hybrid)

        if answer.ficha is None:
            tally["sin entrada en el grafo"] += 1
            continue
        titles = {
            graph.nodes[sheet].get("title")
            for sheet in answer.ficha.supports
            if sheet in graph.nodes and graph.nodes[sheet].get("kind") == "sheet"
        }
        want = expected.get(node)
        if not titles:
            tally["sin ficha — ninguna hoja"] += 1
        elif (want in titles) if want else True:
            tally["acierta"] += 1
            fields.append(len(answer.ficha.fields))
            unanswered.append(len(answer.ficha.unanswered))
        else:
            tally["FICHA EQUIVOCADA"] += 1

    total = len(cases)
    print(f"=== {name}: {total} casos, entrando por {CONSIDERED} pasajes")
    for key in ("acierta", "FICHA EQUIVOCADA", "sin ficha — ninguna hoja",
                "sin entrada en el grafo"):
        if tally[key]:
            print(f"    {key:26} {tally[key]:3}/{total}")
    if fields:
        print(f"    de las que aciertan: {sum(fields) / len(fields):.1f} columnas contestadas "
              f"y {sum(unanswered) / len(unanswered):.1f} sin contestar, de 12")
    print()


def main() -> None:
    graph, hybrid = load(), Hybrid()
    from_graph = derived()
    expected = {node: title for title, node in from_graph}
    print(f"corpus: {len(hybrid.records)} pasajes · grafo: {len(graph.nodes)} nodos\n")
    run(graph, hybrid, list(BY_HAND), expected, "escritas a mano (todas docentes)")
    run(graph, hybrid, from_graph, expected, "derivadas del grafo")


if __name__ == "__main__":
    main()
