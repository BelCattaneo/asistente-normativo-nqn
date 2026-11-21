"""What else necessarily applies, given one node.

This is the half of retrieval that similarity cannot do. Landing on the
right passage is a problem of resemblance and only the index solves it —
«competencia de escalada» shares no word with «actividades deportivas no
rentadas». Knowing what *else* applies once you are there is a rule, and
only the graph solves it: the condition on a right lives in a different
article, the sheet that processes it in a different document.

The property this buys is the one the architecture leans on: the index
only has to land **somewhere in the right neighbourhood**, and the
closure makes the answer complete from there. So a closure must start
from any kind of node — a passage, a sheet, a catalogued licence — and
reach the same set.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from kg.build import Graph
from kg.vocabulary import Edge, EdgeKind

#: Which way each relation carries necessity, which is not the way the
#: edge points. A sheet's form is required *by* the sheet, so that is
#: followed forward. Both directions only where both are true.
#:
#: `supported_by` is forward only on purpose: from a form, walking back
#: would reach the thirty sheets that also ask for `Form. N° 002`, none
#: of which has anything to do with the case.
#:
#: `regulates` was `back` and that was a gap, not a design: a provision
#: reached its regulation and a regulation reached **nothing at all**.
#: Both directions are true here — «no requiere antigüedad determinada»
#: cannot be read without the article it modifies, exactly as the article
#: cannot be applied without it — and unlike `supported_by` there is no
#: fan-out to fear: counted, each of the 38 regulations regulates exactly
#: one provision. Measured on changing it, and the maximum is what says
#: it does not overflow:
#:
#:                              back    both
#:   reglamentaciones con hoja   0/38   17/38
#:   clausuras completas          161     178
#:   clausuras vacías             292     254
#:   alcance máximo                22      22
#:
#: It mattered because the retriever returns regulation passages — the
#: witness case's best graph hit was one — and they were dead ends.
WALK: dict[EdgeKind, str] = {
    "conditions": "forward",
    "regulates": "both",
    "grounded_in": "both",
    "processed_by": "both",
    # Both ways: a swimlane reaches the one or two sheets it belongs to,
    # which is bounded. A form does not reach back — `Form. N° 002` is
    # asked for by thirty sheets that share nothing else.
    "has_procedure": "both",
    "supported_by": "forward",
    "governs_for": "forward",
    "expires_in": "forward",
}


@dataclass(frozen=True)
class Closure:
    """Everything the graph says necessarily applies, grouped by what it is."""

    entry: str
    entry_kind: str | None = None
    reached: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: The edge each node was reached by — the edge itself and not the
    #: step that found it, because half are walked backwards and a
    #: drawing of the walk would assert the opposite of the graph.
    why: dict[str, Edge] = field(default_factory=dict)

    def of(self, kind: str) -> tuple[str, ...]:
        """Everything of this kind the closure covers, the entry included.

        The entry counts. Leaving it out made a closure entered from a
        sheet unable to be complete however much law it reached, because
        the only sheet in it was the one being asked about.
        """
        found = self.reached.get(kind, ())
        return (self.entry, *found) if kind == self.entry_kind else found

    @property
    def complete(self) -> bool:
        """Whether the closure covers both halves of the corpus.

        A passage without its sheet answers what the law says and not
        what to do; a sheet without its passage answers what to do with
        no ground to stand on. Either alone is the half-answer this
        project exists to avoid.
        """
        return bool(self.of("provision")) and bool(self.of("sheet"))


def closure(graph: Graph, entry: str, hops: int = 4) -> Closure:
    """Walk out from `entry` over the relations that carry necessity.

    Breadth first and bounded, because the graph is small and a bound is
    what keeps a future cycle from hanging a request. `why` records the
    edge each node was reached by, so an answer can say *because the
    `Art. 7°` conditions the `Art. 6°`* instead of asserting it.
    """
    if entry not in graph.nodes:
        return Closure(entry)
    kind = graph.nodes[entry]["kind"]

    seen = {entry}
    reached: dict[str, list[str]] = {}
    why: dict[str, Edge] = {}
    queue: deque[tuple[str, int]] = deque([(entry, 0)])

    while queue:
        node, depth = queue.popleft()
        if depth >= hops:
            continue
        for edge in graph.edges:
            way = WALK.get(edge.kind, "forward")
            if edge.start == node and way in ("forward", "both"):
                other = edge.end
            elif edge.end == node and way in ("back", "both"):
                other = edge.start
            else:
                continue
            if other in seen:
                continue
            seen.add(other)
            why[other] = edge
            reached.setdefault(graph.nodes[other]["kind"], []).append(other)
            queue.append((other, depth + 1))

    return Closure(entry, kind, {k: tuple(v) for k, v in sorted(reached.items())}, why)
