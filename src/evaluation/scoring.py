"""One verdict for a ficha, in one place.

This lived twice. `sweep` scored three outcomes and `M17` five, and the
two disagreed on both halves of the question:

* **What counts as a hit.** Both matched the expected title by *prefix*,
  which looks harmless and is not: of the 99 cases, six expect a title
  that is a proper prefix of another sheet's, and in all six the other
  sheet belongs to **the other escalafón**. `LICENCIA POR MATRIMONIO DEL
  AGENTE` is the General sheet and `LICENCIA POR MATRIMONIO DEL AGENTE
  (Con goce de haberes)` is the Docente one, so a prefix match forgives
  exactly the error `Ficha.answered_for` exists to prevent. All 99
  expected titles are **exact** graph titles, so the tolerance bought
  nothing and cost that.

* **What counts as an abstention.** `sweep` collapsed «the retriever
  found no graph entry» and «the entry reaches no sheet» into one `sin
  ficha`. They are different failures: the first is retrieval, the second
  is a licence the Manual does not document. Counting them together hides
  which half to work on.

An empty expected title is **not scorable**, and saying so is the point:
`"".startswith` is true of every title, so the first version of §M17's
scoring passed 3 of 4 hand-written cases by accepting any sheet at all.
"""

from __future__ import annotations

from collections.abc import Sequence

from answer import Answer
from kg.build import Graph

#: Right licence, wrong escalafón — its own verdict and not a plain miss.
#: A ficha of the Docente sheet for a General case is the dangerous
#: failure: every field is supported, the citation resolves, and the
#: answer does not hold for the person asking.
OTHER_ESCALAFON = "FICHA DE OTRO ESCALAFON"

HIT = "acierta"
WRONG = "FICHA EQUIVOCADA"
NO_SHEET = "sin hoja — contesta desde la ley"
NO_ENTRY = "sin entrada en el grafo"
UNSCORABLE = "SIN ETIQUETA — no puntuable"

#: Every verdict, in the order a report should read them.
VERDICTS = (HIT, WRONG, OTHER_ESCALAFON, NO_SHEET, UNSCORABLE, NO_ENTRY)


def sheets_of(graph: Graph, supports: Sequence[str]) -> dict[str, str | None]:
    """The sheets a ficha cites, as title -> escalafón.

    Only nodes the graph actually holds and only those of kind `sheet`:
    `supports` carries provisions and forms too.
    """
    found: dict[str, str | None] = {}
    for node in supports:
        attrs = graph.nodes.get(node)
        if attrs and attrs.get("kind") == "sheet" and attrs.get("title"):
            found[attrs["title"]] = attrs.get("escalafon")
    return found


def escalafon_of(graph: Graph, title: str) -> str | None:
    """Which escalafón a sheet title belongs to, or `None` if they differ."""
    seen = {
        attrs.get("escalafon")
        for attrs in graph.nodes.values()
        if attrs.get("kind") == "sheet" and attrs.get("title") == title
    }
    return seen.pop() if len(seen) == 1 else None


def verdict(graph: Graph, answer: Answer, expected: str | None) -> str:
    """Which of `VERDICTS` this answer earns for a case expecting `expected`.

    Exact title match. A ficha that cites the same licence of the other
    escalafón gets `OTHER_ESCALAFON`, because grouping it with
    `FICHA EQUIVOCADA` loses the one distinction the escalafón filter and
    `Ficha.answered_for` were built around.
    """
    if answer.ficha is None:
        return NO_ENTRY
    cited = sheets_of(graph, answer.ficha.supports)
    if not cited:
        return NO_SHEET
    if not expected:
        # Nothing to compare against is not a pass, and this is the guard
        # for it: `"".startswith` is true of everything.
        return UNSCORABLE
    if expected in cited:
        return HIT
    wanted = escalafon_of(graph, expected)
    if wanted and any(
        title != expected
        and escalafon != wanted
        and _same_licence(title, expected)
        for title, escalafon in cited.items()
    ):
        return OTHER_ESCALAFON
    return WRONG


def _same_licence(title: str, expected: str) -> bool:
    """Whether two sheet titles name the same licence for two escalafones.

    The Manual writes the Docente sheet as the General one plus a
    parenthesis — `... (Con goce de haberes)`. That shared stem is what
    made prefix matching look right; here it is used to *name* the
    failure rather than forgive it.
    """
    return title.startswith(expected) or expected.startswith(title)
