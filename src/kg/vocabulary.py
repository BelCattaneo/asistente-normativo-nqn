"""What the normative graph is allowed to say.

The graph's failure mode is silence. A retrieval index fails loudly — it
returns nothing, or it returns rubbish a person can see is rubbish — but
a missing edge makes the closure come back short and everything
downstream treats the short answer as complete. The verifier checks
against the graph, so an edge that was never built is invisible to it.

That is why the vocabulary is a closed set declared here rather than
whatever the builder happens to emit: an edge kind that is not in this
file cannot enter the graph, and one that is in it but was never
populated says so out loud.

The names are English, like the rest of the code. The things they name
keep their Spanish where the domain has no faithful translation —
`inciso`, `escalafon`, `anexo` — because renaming them would make the
graph harder to check against the decree it came from.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

#: What a node stands for. Each one is a thing a director can be shown
#: and can look up in a document, which is the test for whether it earns
#: being a node: `provision` is citable as `Art. 6° inciso h)`, `sheet`
#: is a page they can open, `form` is a piece of paper they have to fill.
NodeKind = Literal[
    "provision",  # one inciso of the Regimen, or an article without incisos
    "article",  # one article of the Estatuto, under the norm that gives its text
    "licence",  # what the Manual's index catalogues, per escalafón
    "sheet",  # one row of a procedure table: the ficha itself
    "procedure",  # the swimlane drawn below a sheet
    "form",  # `Form. N° 002` and the five others the Manual names
    "norm",  # a decree, law or resolution, as a whole
]

#: What an edge asserts. Closed on purpose — see the module docstring.
EdgeKind = Literal[
    "conditions",  # `Art. 6° inc. X` ← `Art. 7° inc. X`: the condition on a right
    "regulates",  # a provision ← the text that regulates it
    "processed_by",  # a licence ← the sheet that says how it is processed
    "has_procedure",  # a sheet ← the swimlane below it
    "supported_by",  # a sheet ← the form it requires
    "grounded_in",  # a sheet ← the provision it names as its own ground
    "governs_for",  # a licence ← the norm that rules it, for an escalafón
    "expires_in",  # a step ← the deadline that runs on it
]


@dataclass(frozen=True)
class Edge:
    """One assertion, with where it came from.

    `source` names the file the edge was derived from, because an edge
    nobody can trace back is one nobody can check, and checking is the
    only defence against the silent failure above.
    """

    kind: EdgeKind
    start: str
    end: str
    source: str
    escalafon: str | None = None


#: Edges the corpus cannot yet support, and why. Declared rather than
#: omitted: a vocabulary that simply lacks them reads as a graph that
#: does not need them, and the reader cannot tell a decision from an
#: oversight. `cli` reports these so a clean build never implies the
#: graph is complete.
UNPOPULATED: dict[EdgeKind, str] = {
    "expires_in": (
        "the deadlines live in the swimlane steps, and 7 of 77 swimlanes are "
        "transcribed — measured, 1 deadline across 37 steps, against 2 mentions "
        "in `notes` and 4 in `days` on the sheets themselves"
    ),
    "governs_for": (
        "which norm *rules* a case is a decision and not a reading — #60. What "
        "a sheet cites is a fact and is built as `grounded_in`; choosing between "
        "two that compete is not, and the sheets do not settle it: of the 86, "
        "31 cite the Regimen, 24 cite the EPCAPP and 31 cite some other norm "
        "— the deportiva among them, naming a `Res. 1405/88` the corpus does "
        "not hold"
    ),
}


def node_id(kind: NodeKind, *parts: object) -> str:
    """A node's name, stable across builds so the graph can be diffed.

    Built from what identifies the thing in the documents and not from a
    counter: the graph is serialised into git and read by eye, and an
    identifier that moves when the build order changes makes every diff
    unreadable.
    """
    if not parts or any(part is None or part == "" for part in parts):
        raise ValueError(f"a {kind} node needs every part of its name: {parts}")
    return f"{kind}:" + ":".join(str(part).strip().replace(" ", "_") for part in parts)
