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

from kg.build import load, provision_id  # noqa: E402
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
#:
#: The target is the **node** the answer lives in and not an `(article,
#: inciso)` pair, which was the first version and assumed one statute.
#: With the EPCAPP in the corpus there are two that number from 1, so a
#: pair names a passage in each and the resolver had to pick a layer by
#: hand — which it did, silently, by requiring `regimen`.
BY_HAND = [
    ("un profesor fue convocado a un torneo, que licencia le corresponde",
     "provision:ANEXO_II:7:h"),
    ("me caso el mes que viene, cuantos dias me dan", "provision:ANEXO_II:6:g"),
    ("tengo que rendir una materia de la facultad", "provision:ANEXO_II:6:c"),
    ("mi mama esta internada y tengo que acompanarla", "provision:ANEXO_II:4:e"),
]

#: What reaches the drafter. Read together with `WINDOW`, which is what
#: reaches the reranker: a case inside the window and outside the top ten is
#: one a reordering stage could still rescue, and a case outside the window is
#: lost to every later stage.
TOP = 10

#: The cap the rubric prescribes, kept here as the rejected alternative. The
#: measurement is the only record of why it was rejected.
CAP = 3


def derived() -> list[tuple[str, str]]:
    """The cases the graph already knows, so the sample is not four by hand.

    One per `grounded_in` edge, deduplicated by (title, target). Reading
    the **edge's target node** rather than its article and inciso is what
    keeps the two statutes apart: 15 of the 46 edges now point into the
    EPCAPP, and the first version of this function turned them into
    `(article, inciso)` pairs that the resolver then dropped for not
    being in the Regimen — **13 cases discarded without a word**, while
    the sample still reported 24.
    """
    graph = load()
    seen, found = set(), []
    for edge in graph.edges:
        if edge.kind != "grounded_in":
            continue
        case = (graph.nodes[edge.start].get("title"), edge.end)
        if case[0] and case not in seen:
            seen.add(case)
            found.append(case)
    return found


def node_of(record: dict) -> str | None:
    """The graph node a retrievable passage is, if it is one.

    Only the two statutes have provision nodes: the harvested layer is
    whole pages and the Estatuto del Docente is not in the graph. A
    passage with no node is a dead end for the closure, and **how often
    the retriever returns one is itself a result** (§M14), so this says
    `None` rather than raising.
    """
    if not record.get("article") or not record.get("nature"):
        return None
    try:
        return provision_id(record)
    except (KeyError, TypeError):
        return None


def targets(hybrid: Hybrid, node: str) -> set[int]:
    """Which corpus positions **are** that node — and only those.

    Keyed by the node's name, which is what the first version of this
    measurement got wrong twice. It matched on `(article, inciso)` over
    the whole corpus, so the Estatuto's own `Art. 6°` counted: 17
    unrelated passages were targets for `LICENCIA PARA AUSENTARSE DEL
    PAIS`, 16 for `SERVICIO MILITAR` and 16 for `LICENCIA ORDINARIA`, and
    reaching any one scored as a hit. Narrowing it to `regimen` fixed
    that and created the next error: the EPCAPP arrived and its 15 cases
    were dropped for not being in the Regimen.

    `provision_id` settles both, because it is the name the graph itself
    uses — annex or statute, article, inciso, and nature. Still a set:
    one provision can be split over more than one record, and reaching
    any of them is reaching it.
    """
    return {i for i, r in enumerate(hybrid.records) if node_of(r) == node}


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
    offered: dict[str, int] = {}
    for question, node in cases:
        wanted = targets(hybrid, node)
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
            # Over what the variant actually offered, not over `WINDOW`:
            # an arm that returns 12 candidates has no 30 to be a third of,
            # and dividing by 30 would report its composition as thinner
            # than it is.
            offered[key] = offered.get(key, 0) + len(inside)
            harvested[key] = harvested.get(key, 0) + sum(
                1 for i in inside if hybrid.records[i]["corpus"] == "cosechadas"
            )

    total = len(variants["fusión"])
    print(f"=== {name}: {total} casos sobre {len(hybrid.records)} pasajes")
    header = (
        f"{'top-' + str(TOP):>8} {'top-' + str(WINDOW):>8}"
        f" {'mediana':>9} {'fuera':>6} {'cosech.':>8}"
    )
    print(f"    {'':15} {header}")
    for key, places in variants.items():
        found = sorted(p for p in places if p)
        # The median is over the cases the variant **found at all**, and a
        # variant that returns fewer candidates is flattered by it: the
        # ones it dropped are the ones that would have raised it. So the
        # count it leaves outside its own budget goes next to it, and the
        # median is withheld when that is most of the sample.
        outside = total - len(found)
        median = found[len(found) // 2] if len(found) > total / 2 else None
        print(
            f"    {key:15} {sum(1 for p in places if p and p <= TOP):>4}/{total:<3}"
            f" {sum(1 for p in places if p and p <= WINDOW):>4}/{total:<3}"
            f" {median if median else '—':>9} {outside:>6}"
            f" {harvested[key] / max(offered[key], 1) * 100:7.0f}%"
        )
    print()


def tokenisers(hybrid: Hybrid, cases: list, name: str) -> None:
    """Folding and stemming separated, which §M10 never did.

    §M10 compared the cátedra's raw tokeniser against folded **and**
    stemmed together and credited the gain to both. Separated over the
    full corpus the two steps do not behave alike: folding is neutral
    and stemming **costs** a case. The mechanism is IDF — collapsing
    distinct words onto one stem raises that stem's document frequency,
    so the terms that discriminate lose weight, and the harvested layer
    added 744 long pages for every stem to appear in.
    """
    import re
    import unicodedata

    import numpy as np
    import snowballstemmer
    from rank_bm25 import BM25Okapi

    stem, word = snowballstemmer.stemmer("spanish"), re.compile(r"\w+")

    def fold(text: str) -> str:
        decomposed = unicodedata.normalize("NFD", text)
        return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")

    ways = {
        "crudo (la cátedra)": lambda t: word.findall((t or "").lower()),
        "solo plegado (el nuestro)": lambda t: word.findall(fold((t or "").lower())),
        "solo lematizado": lambda t: [
            stem.stemWord(w) for w in word.findall((t or "").lower())
        ],
        "plegado + lematizado": lambda t: [
            stem.stemWord(w) for w in word.findall(fold((t or "").lower()))
        ],
    }
    print(f"=== el tokenizador del brazo léxico · {name}")
    for label, tokenise in ways.items():
        index = BM25Okapi([tokenise(r["text"]) for r in hybrid.records])
        places = []
        for question, node in cases:
            wanted = targets(hybrid, node)
            if not wanted:
                continue
            scores = np.asarray(index.get_scores(tokenise(question)))
            order = np.argsort(-scores)
            places.append(min(int(np.where(order == w)[0][0]) + 1 for w in wanted))
        found = sorted(places)
        print(
            f"    {label:26} top-{TOP}: {sum(1 for p in places if p <= TOP):>3}/{len(places):<3}"
            f" top-{WINDOW}: {sum(1 for p in places if p <= WINDOW):>3}/{len(places):<3}"
            f" mediana {found[len(found) // 2]:>5}"
        )
    print()


def main() -> None:
    hybrid = Hybrid(reranker=RERANKER)
    print(f"corpus: {len(hybrid.records)} pasajes retornables\n")
    shape(hybrid)
    by_hand, from_graph = BY_HAND, derived()
    run(hybrid, by_hand, "escritas a mano (ninguna comparte palabra con su respuesta)")
    run(hybrid, from_graph, "derivadas del grafo (el título de la hoja vs. su artículo)")
    tokenisers(hybrid, from_graph, "derivadas del grafo")
    tokenisers(hybrid, by_hand, "escritas a mano")


if __name__ == "__main__":
    main()
