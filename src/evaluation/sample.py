"""Where an evaluation sample comes from, and what counts as its target.

Both halves of this module used to live inside the measurement scripts,
once per script, and that is where every sampling error of the project
came from. `derived` existed twice — M10 keyed a case by `(article,
inciso)` and M11 by the node the edge points at — and when the second was
fixed the first kept the bug, which is why §M10 and §M11 disagreed.
`targets` existed three times, counting `sweep`.

They were duplicated because they were **untestable where they lived**:
each one called `load()` and read the real graph off disk, so there was no
way to hand it a two-node graph and check the answer. Taking the graph and
the records as arguments is the whole fix; the tests follow from it.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from kg.build import from_documents, node_of
from kg.graph import Graph

#: The edge that makes a case: a sheet and the provision that grounds it.
GROUNDS = "grounded_in"


class Sampled(NamedTuple):
    """A question and the node that answers it.

    A `NamedTuple` and not a dataclass so that `question, node = case`
    keeps working: seven call sites across four measurements unpacked the
    pair this replaced, and converting them one by one is how one gets
    missed — `M17`'s was inside `main()`, which an import check cannot
    see.

    The target is a **node**, not an `(article, inciso)` pair. The pair
    assumed one statute, and with the EPCAPP there are two that number
    from 1: `provision:-:52:-` would name a provision in each. Keying by
    the node is what keeps them apart, because it is the name the graph
    itself uses.
    """

    question: str
    node: str


#: Written as a director writes them: «me caso el mes que viene» against
#: «matrimonio del agente». The point is that no word is shared, so BM25
#: cannot reach these by construction — which is what makes them the
#: other half of the distribution next to `derived`.
#:
#: Hand-written and therefore **declared**: the four exist because the
#: graph derives nothing like them, and §M17 once scored 3 of 4 as
#: correct while accepting any sheet at all for three of them.
BY_HAND = [
    Sampled("un profesor fue convocado a un torneo, que licencia le corresponde",
            "provision:ANEXO_II:7:h"),
    Sampled("me caso el mes que viene, cuantos dias me dan", "provision:ANEXO_II:6:g"),
    Sampled("tengo que rendir una materia de la facultad", "provision:ANEXO_II:6:c"),
    Sampled("mi mama esta internada y tengo que acompanarla", "provision:ANEXO_II:4:e"),
]


#: What each hand-written case should answer, as the **exact** sheet title.
#:
#: Hand-written because the graph derives no label for them, and declared
#: because §M17 once scored 3 of 4 as correct while accepting any sheet at
#: all for three. Exact and not by prefix: the prefix form is what let a
#: Docente case pass by citing the General sheet of the same licence, and
#: it is also what hid that `LICENCIA PARA ATENCION DE UN FAMILIAR
#: ENFERMO` is not a title the Manual holds — the sheet's title runs on,
#: truncated in the source, and two sheets share it.
#:
#: `tests/integration/test_sample_corpus.py` holds each of these against
#: the graph: exact title, and the escalafón of the sheet matching the
#: escalafón of the node asked about.
BY_HAND_EXPECTS = {
    "provision:ANEXO_II:7:h": "LICENCIA ESPECIAL DEPORTIVA",
    "provision:ANEXO_II:6:g": "LICENCIA POR MATRIMONIO DEL AGENTE (Con goce de haberes)",
    "provision:ANEXO_II:6:c": "LICENCIA PARA RENDIR EXAMEN",
    "provision:ANEXO_II:4:e": (
        "LICENCIA PARA ATENCION DE UN FAMILIAR ENFERMO O ACCIDENTADO QUE REQUIERA ATENC"
    ),
}


def derived(graph: Graph) -> list[Sampled]:
    """The cases the graph already knows, so the sample is not four by hand.

    One per `grounded_in` edge, deduplicated by (question, node). The
    question is the sheet's title — what a director would recognise — and
    the node is the provision the edge points at.

    These are **lexically easier** than hand-written questions: a title
    like `LICENCIA POR ACCIDENTE DE TRABAJO` shares words with its own
    article, which is why BM25 does well here and badly on `BY_HAND`.
    Neither sample alone is the real distribution.

    Raises if the graph holds no `grounded_in` edge, because an empty
    sample reports as "every variant scored 0" and reads like a result.

    `[!]` **Una arista declarada a mano no entra, y esta función la
    contaba.** «so the sample is not four by hand» es lo que este
    docstring promete, y `kg.build.SUPERSEDED` es exactamente a mano:
    afirma lo que ningún campo del Manual dice. La exclusión se escribió
    primero sólo en `evaluation.cases.build` y acá quedó sin poner —39
    casos donde debían ser 38—, que es el `derived()` duplicado una vez
    más. Ahora las dos preguntan lo mismo a `from_documents`.
    """
    grounding = [
        edge for edge in graph.edges if edge.kind == GROUNDS and from_documents(edge)
    ]
    if not grounding:
        raise ValueError(
            f"the graph holds no {GROUNDS!r} edge, so the sample would be empty"
        )

    seen: set[tuple[str, str]] = set()
    cases: list[Sampled] = []
    for edge in grounding:
        if edge.start not in graph.nodes or edge.end not in graph.nodes:
            raise ValueError(f"{GROUNDS} edge {edge.start} -> {edge.end} dangles")
        question = graph.nodes[edge.start].get("title")
        if not question:
            continue  # reported by `untitled`, never dropped in silence
        case = (question, edge.end)
        if case not in seen:
            seen.add(case)
            cases.append(Sampled(*case))
    return cases


def untitled(graph: Graph) -> list[str]:
    """The grounding edges that could not become a case, to be reported.

    A sheet with no title cannot be asked about, so `derived` skips it —
    but the count has to reach the report, or the sample silently shrinks
    and keeps claiming its old size. That is how 13 cases disappeared
    while the header still said 24.
    """
    return [
        edge.start
        for edge in graph.edges
        if edge.kind == GROUNDS and not graph.nodes.get(edge.start, {}).get("title")
    ]


def targets(records: Sequence[dict], node: str) -> set[int]:
    """Which corpus positions **are** that node — and only those.

    A set, because one provision can be split over more than one record
    and reaching any of them is reaching it.

    Keyed by the node's own name. Matching `(article, inciso)` over the
    whole corpus instead made the Estatuto's own `Art. 6°` count: 17
    unrelated passages were targets for `LICENCIA PARA AUSENTARSE DEL
    PAIS`, and hitting any one scored as a hit. Narrowing that to
    `regimen` created the next error, dropping the EPCAPP's 15 cases.

    An empty result is a finding and not an error — the node has no
    retrievable passage, and the caller must report it rather than score
    it as a miss. What is an error is a falsy `node`: `node_of` answers
    `None` for the 639 records that would have a name and have no node,
    so `node_of(r) == None` would match every one of them.
    """
    if not node:
        raise ValueError(
            "a falsy node matches every record without one — pass a node name"
        )
    return {i for i, record in enumerate(records) if node_of(record) == node}


def unreachable(records: Sequence[dict], cases: Sequence[Sampled]) -> list[Sampled]:
    """The cases with no corpus position, which no retriever could win.

    Scoring these as misses blames the retriever for an absent passage.
    They belong in the report as their own row.
    """
    return [case for case in cases if not targets(records, case.node)]
