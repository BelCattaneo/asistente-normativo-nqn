"""El grafo como **valor**: su forma, y cómo se lee y se escribe.

Vivía dentro de `kg/build.py`, que son mil cuatrocientas líneas de
parseo y auditoría de OCR, y lo importaban quince módulos —`answer`,
`ficha`, `query`, `verifier`, `scoring`, `rubric`, `draw`, las tools—.
O sea que cualquiera que necesitara el **tipo** se arrastraba el
**constructor**, con sus expresiones regulares del escaneo del 95 y sus
nueve funciones de auditoría. La flecha iba del núcleo estable al borde
volátil, que es al revés de como tiene que ir.

Acá adentro no entra nada que sepa de dónde salió el grafo: este módulo
importa `kg.vocabulary` y la biblioteca estándar, y nada más. Eso es lo
que lo vuelve verificable de un vistazo en vez de una promesa.

`save` y `load` vienen con el tipo y no con el constructor por la misma
razón: serializar un grafo no es construirlo, y quien lo lee —la API al
arrancar, el arnés de evaluación, las mediciones— no quiere el parser.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from kg.vocabulary import Edge, EdgeKind


@dataclass(frozen=True)
class Graph:
    """Nodes with their attributes, and the edges between them.

    A plain structure and not a `networkx` object on purpose: this is
    what gets serialised, diffed in git and read by a person.

    `[!]` **And this docstring used to end «the `networkx` view is built
    from it when a query needs one», which was never true.** No query
    needs one: `query.closure` walks `self.edges` directly, and the
    library is not a dependency — it was one of the eight that nobody
    imported (`tests/unit/test_dependencias.py`). A sentence promising a
    mechanism that does not exist is worse than no sentence, because it
    is the kind a reader believes.
    """

    nodes: dict[str, dict]
    edges: tuple[Edge, ...]

    def neighbours(self, node: str, kind: EdgeKind | None = None) -> tuple[str, ...]:
        """What this node reaches, in the order the edges were built."""
        return tuple(
            edge.end
            for edge in self.edges
            if edge.start == node and (kind is None or edge.kind == kind)
        )

    @property
    def by_kind(self) -> dict[str, int]:
        counted: dict[str, int] = defaultdict(int)
        for edge in self.edges:
            counted[edge.kind] += 1
        return dict(sorted(counted.items()))

    @property
    def orphans(self) -> tuple[str, ...]:
        """Nodes no edge touches.

        Not an error on its own — a harvested norm nothing cites yet is
        still worth finding — but a count that grows is the signature of
        a builder that stopped matching.
        """
        touched = {end for edge in self.edges for end in (edge.start, edge.end)}
        return tuple(sorted(set(self.nodes) - touched))


GRAPH = Path("data/graph/normativa.json")


def save(graph: Graph, path: Path = GRAPH) -> str:
    """Write the graph where git can keep it, and say what was written.

    Versioned, unlike the corpus, for the reason #19 gives: the graph's
    errors are silent — a missing edge makes the closure come back short
    and the verifier, which checks against the graph, cannot see it. A
    file in git is the only thing that makes a lost edge show up as a
    diff somebody reads.

    Sorted throughout and written with one node or edge per line, so
    that a diff shows the edge that changed and not a reflowed blob.
    """
    payload = {
        "nodes": dict(sorted(graph.nodes.items())),
        "edges": [
            {
                "kind": edge.kind,
                "start": edge.start,
                "end": edge.end,
                "source": edge.source,
                **({"escalafon": edge.escalafon} if edge.escalafon else {}),
            }
            for edge in sorted(graph.edges, key=lambda e: (e.kind, e.start, e.end))
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"{path}: {len(graph.nodes)} nodes, {len(graph.edges)} edges"


def load(path: Path = GRAPH) -> Graph:
    """Read back what `save` wrote, so a consumer need not rebuild it."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    return Graph(
        payload["nodes"],
        tuple(
            Edge(e["kind"], e["start"], e["end"], e["source"], e.get("escalafon"))
            for e in payload["edges"]
        ),
    )
