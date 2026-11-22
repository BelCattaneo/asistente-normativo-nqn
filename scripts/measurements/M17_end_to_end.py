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

from answer import CONSIDERED, resolve, retriever  # noqa: E402
from kg.build import Graph, load  # noqa: E402
from kg.ficha import Case  # noqa: E402
from rag.retrievers.hybrid import Hybrid  # noqa: E402

sys.path.insert(0, "scripts/measurements")
from M11_hybrid_pipeline import BY_HAND, derived  # noqa: E402

#: Which sheet of the Manual each hand-written question should come back
#: with. **Written by hand, and that is the point of writing it down.**
#:
#: The first version of this measurement took the expected sheet from the
#: `grounded_in` edges, as the derived cases do — and **three of these
#: four provisions have no such edge**, so `expected.get(node)` was
#: `None` and the scoring accepted *any* sheet as correct. The «3 of 4»
#: it reported meant «3 of 4 produced some ficha», and the witness case,
#: which comes back with the form for scientific research, counted as a
#: hit.
#:
#: Why the three have no edge is §M9's finding arriving here: the sheet
#: exists — `LICENCIA ESPECIAL DEPORTIVA` is page 43 of the first volume
#: — and its `REGLAMENTACION VIGENTE` column cites `Res. 1405/88`, one of
#: the 29 of 38 norms the corpus does not hold. So for these three
#: **the right ficha cannot be built**, and the honest outcome is a
#: licence with its conditions and no procedure, not a neighbour's form.
#:
#: Matched as a prefix because two of them are printed on more than one
#: sheet, one per situación de revista.
BY_HAND_EXPECTS = {
    "provision:ANEXO_II:7:h": "LICENCIA ESPECIAL DEPORTIVA",
    "provision:ANEXO_II:6:g": "LICENCIA POR MATRIMONIO DEL AGENTE",
    "provision:ANEXO_II:6:c": "LICENCIA PARA RENDIR EXAMEN",
    "provision:ANEXO_II:4:e": "LICENCIA PARA ATENCION DE UN FAMILIAR ENFERMO",
}


def matches(expected: str, titles: set[str | None]) -> bool:
    """Whether any sheet the ficha cites is the one expected, by prefix."""
    return any(title and title.startswith(expected) for title in titles)


def run(graph: Graph, hybrid: Hybrid, cases: list, expected: dict[str, str], name: str) -> None:
    tally: collections.Counter[tuple[str, str]] = collections.Counter()
    fields, unanswered = [], []
    for asked, node in cases:
        # El escalafón se toma del grafo y no se adivina: es lo que el
        # directivo diría en una palabra, y §M16 lo mide valiendo un caso.
        escalafon = graph.nodes[node].get("escalafon")
        answer = resolve(Case(asked=asked, escalafon=escalafon), graph, hybrid)

        how = "por descarte" if answer.by_elimination else "directo"
        if answer.ficha is None:
            tally[("sin entrada en el grafo", how)] += 1
            continue
        titles = {
            graph.nodes[sheet].get("title")
            for sheet in answer.ficha.supports
            if sheet in graph.nodes and graph.nodes[sheet].get("kind") == "sheet"
        }
        want = expected.get(node)
        if not titles:
            tally[("sin hoja — contesta desde la ley", how)] += 1
        elif want is None:
            # Nothing to compare against is not a pass. The first version
            # of this scored it as one and that is how «3 of 4» came out.
            tally[("SIN ETIQUETA — no puntuable", how)] += 1
        elif matches(want, titles):
            tally[("acierta", how)] += 1
            fields.append(len(answer.ficha.fields))
            unanswered.append(len(answer.ficha.unanswered))
        else:
            tally[("FICHA EQUIVOCADA", how)] += 1

    total = len(cases)
    print(f"=== {name}: {total} casos, entrando por {CONSIDERED} pasajes")
    print(f"    {'':34} {'directo':>9} {'por descarte':>14}")
    for key in ("acierta", "FICHA EQUIVOCADA", "sin hoja — contesta desde la ley",
                "SIN ETIQUETA — no puntuable", "sin entrada en el grafo"):
        if tally[(key, "directo")] or tally[(key, "por descarte")]:
            print(f"    {key:34} {tally[(key, 'directo')]:9} "
                  f"{tally[(key, 'por descarte')]:14}")
    if fields:
        print(f"    de las que aciertan: {sum(fields) / len(fields):.1f} columnas contestadas "
              f"y {sum(unanswered) / len(unanswered):.1f} sin contestar, de 12")
    print()


def main() -> None:
    graph, hybrid = load(), retriever()
    from_graph = derived()
    expected = {node: title for title, node in from_graph}
    print(f"corpus: {len(hybrid.records)} pasajes · grafo: {len(graph.nodes)} nodos\n")
    run(graph, hybrid, list(BY_HAND), BY_HAND_EXPECTS, "escritas a mano (todas docentes)")
    run(graph, hybrid, from_graph, expected, "derivadas del grafo")


if __name__ == "__main__":
    main()
