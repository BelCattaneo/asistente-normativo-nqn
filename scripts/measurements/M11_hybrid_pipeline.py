"""M11 - Does each stage of the hybrid earn its place?

The pipeline has four stages and the project took them from the Teoría 1
rubric, not from a measurement over this corpus. This is the measurement. It
reports `Weighted/RRF gain` — what fusing adds over each arm alone — which is
the number that rubric asks for by name, and it reports two stages that did
not survive it.

Everything here calls the shipped `rag.retrievers.hybrid`, never a copy of it.
M10 kept its own BM25 and that is exactly how the tokeniser handicap stayed
hidden: a measurement of a reimplementation measures the reimplementation.

Two samples, because neither alone is the real distribution:

  4 escritas a mano   as a director writes them, sharing no word with the
                      answer. BM25 cannot reach these by construction.
  24 derivadas        the title of each sheet against the provision that
                      grounds it, read off the `grounded_in` edges. Lexically
                      easy — the title repeats the article's words.

Both are small, and a move of one case is not a result. What they settle is
the *direction* of each stage, and they only settle it where the direction is
the same on both: the magnitude waits for the 70-80 of #36.
"""

from __future__ import annotations

import statistics
import sys

sys.path.insert(0, "src")

from kg.build import load  # noqa: E402
from rag.retrievers.hybrid import (  # noqa: E402
    PER_ARM,
    RERANKER,
    WINDOW,
    Hybrid,
    fuse,
    weave,
)

#: Written as a director writes them: «me caso el mes que viene» against
#: «matrimonio del agente». The point is that no word is shared.
BY_HAND = [
    ("un profesor fue convocado a un torneo, que licencia le corresponde", 7, "h"),
    ("me caso el mes que viene, cuantos dias me dan", 6, "g"),
    ("tengo que rendir una materia de la facultad", 6, "c"),
    ("mi mama esta internada y tengo que acompanarla", 4, "e"),
]

#: What reaches the drafter. Read together with `WINDOW`, which is what
#: reaches the reranker: a case inside the window and outside the top ten is
#: one a reordering stage could still rescue, and a case outside the window is
#: lost to every later stage.
TOP = 10

#: The cap the rubric prescribes, kept here as the rejected alternative. The
#: measurement is the only record of why it was rejected.
CAP = 3


def derived() -> list[tuple[str, int, str | None]]:
    """The cases the graph already knows, so the sample is not four by hand."""
    graph = load()
    seen, found = set(), []
    for edge in graph.edges:
        if edge.kind != "grounded_in":
            continue
        sheet, provision = graph.nodes[edge.start], graph.nodes[edge.end]
        case = (sheet.get("title"), provision.get("article"), provision.get("inciso"))
        if case[0] and case[1] and case not in seen:
            seen.add(case)
            found.append(case)
    return found


def targets(hybrid: Hybrid, article: int, inciso: str | None) -> set[int]:
    """Which corpus positions answer this case.

    A set and not one index: the same provision can appear as more than one
    record, and reaching any of them is reaching the answer.
    """
    return {
        i
        for i, r in enumerate(hybrid.records)
        if r.get("article") == article and r.get("inciso") == inciso
    }


def dropped(order: list[int], records: list[dict], cap: int = CAP) -> list[int]:
    """`per_doc_cap` as it is usually written: the overflow is discarded.

    Rejected. It loses the answer when the answer is the fourth passage of
    its layer, which on the hand-written four costs two cases of the window
    that the weave keeps. Discarding in silence is the failure this project
    has already paid for twice.
    """
    kept, seen = [], {}
    for i in order:
        layer = records[i].get("corpus", "")
        seen[layer] = seen.get(layer, 0) + 1
        if seen[layer] <= cap:
            kept.append(i)
    return kept


def promoted(order: list[int], records: list[dict], cap: int = CAP) -> list[int]:
    """The same cap, pushing the overflow back instead of dropping it.

    Rejected for the opposite reason: it keeps everything, and so barely
    changes anything. Only the first `cap` of each layer move, the rest keep
    their places, and the harvested layer still takes 61% of the window.
    """
    kept, pushed, seen = [], [], {}
    for i in order:
        layer = records[i].get("corpus", "")
        seen[layer] = seen.get(layer, 0) + 1
        (kept if seen[layer] <= cap else pushed).append(i)
    return kept + pushed


def place(order: list[int], wanted: set[int]) -> int | None:
    """Where the first answering passage lands, 1-based, or None."""
    for position, i in enumerate(order, start=1):
        if i in wanted:
            return position
    return None


def reorder(hybrid: Hybrid, question: str, order: list[int]) -> list[int]:
    pairs = [(question, hybrid.records[i]["text"]) for i in order]
    scores = hybrid.reranker.predict(pairs)
    return [i for i, _ in sorted(zip(order, scores, strict=True), key=lambda s: -s[1])]


def shape(hybrid: Hybrid) -> None:
    """Why diversity is a stage at all: the layers are not comparable."""
    layers: dict[str, list[int]] = {}
    for record in hybrid.records:
        layers.setdefault(record["corpus"], []).append(len(record["text"].split()))
    print("capa          registros   mediana de palabras")
    for name, lengths in layers.items():
        print(f"  {name:12} {len(lengths):7}   {statistics.median(lengths):11.0f}")
    print()


def run(hybrid: Hybrid, cases: list, name: str) -> None:
    """Every variant over one sample, as hits, window and median."""
    variants: dict[str, list[int | None]] = {}
    harvested: dict[str, int] = {}
    for question, article, inciso in cases:
        wanted = targets(hybrid, article, inciso)
        if not wanted:
            continue
        lexical = hybrid.lexically(question, PER_ARM)
        dense = hybrid.densely(question, PER_ARM)
        fused = fuse(lexical, dense)
        woven = weave(fused, hybrid.records)
        orders = {
            "bm25": lexical,
            "denso": dense,
            "fusión": fused,
            "fus.+descarta": dropped(fused, hybrid.records),
            "fus.+promueve": promoted(fused, hybrid.records),
            "fus.+tejido": woven,
            "+reordenador": reorder(hybrid, question, woven[:WINDOW]),
        }
        for key, order in orders.items():
            variants.setdefault(key, []).append(place(order, wanted))
            inside = order[:WINDOW]
            harvested[key] = harvested.get(key, 0) + sum(
                1 for i in inside if hybrid.records[i]["corpus"] == "cosechadas"
            )

    total = len(variants["fusión"])
    print(f"=== {name}: {total} casos sobre {len(hybrid.records)} pasajes")
    header = f"{'top-' + str(TOP):>8} {'top-' + str(WINDOW):>8} {'mediana':>8} {'cosech.':>8}"
    print(f"    {'':15} {header}")
    for key, places in variants.items():
        found = sorted(p for p in places if p)
        print(
            f"    {key:15} {sum(1 for p in places if p and p <= TOP):>4}/{total:<3}"
            f" {sum(1 for p in places if p and p <= WINDOW):>4}/{total:<3}"
            f" {found[len(found) // 2] if found else '—':>8}"
            f" {harvested[key] / (total * WINDOW) * 100:7.0f}%"
        )
    print()


def main() -> None:
    hybrid = Hybrid(reranker=RERANKER)
    print(f"corpus: {len(hybrid.records)} pasajes retornables\n")
    shape(hybrid)
    run(hybrid, BY_HAND, "escritas a mano (ninguna comparte palabra con su respuesta)")
    run(hybrid, derived(), "derivadas del grafo (el título de la hoja vs. su artículo)")


if __name__ == "__main__":
    main()
