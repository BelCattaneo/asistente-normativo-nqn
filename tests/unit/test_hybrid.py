"""Tests for the hybrid retriever.

The parts that need a model are measured in `scripts/measurements` and
pinned in §M10; what is tested here is everything else — the tokeniser
that decides what BM25 can match, the fusion that lets two incomparable
scales be combined, and the two places where a wrong default would
degrade the whole pipeline in silence.
"""

from rag.retrievers.hybrid import (
    RETRIEVABLE,
    Retrieved,
    fuse,
    load_corpus,
    tokenize,
    weave,
)


def layered(*layers: str) -> list[dict]:
    """A corpus where position `i` belongs to layer `layers[i]`."""
    return [{"corpus": name, "text": name} for name in layers]


def test_the_tokeniser_stems():
    """`deportivo` and `deportivas` have to be one word for BM25.

    The cátedra's `simple_tokenize` lowercases and splits, which leaves
    them as two. Measured in §M10: that costs BM25 a case of 24 and 79
    places of median on the hard questions.
    """
    assert tokenize("deportivo") == tokenize("deportivas")
    assert tokenize("Licencias") == tokenize("licencia")


def test_the_tokeniser_folds_the_diaeresis():
    """Which is the part the stemmer does **not** already do.

    Snowball's Spanish stemmer strips the accents of the suffixes it cuts,
    so `acordará` and `acordara` land on `acord` with folding or without —
    the folding step was justified here on an example that did not need
    it. What needs it is `ü`: counted over the corpus, `antigüedad`
    appears 505 times and `antiguedad` 15, and without folding those are
    two words. Seniority is a column of every ficha.
    """
    assert tokenize("antigüedad") == tokenize("antiguedad")


def test_the_tokeniser_keeps_different_words_apart():
    """Stemming that collapses everything matches everything."""
    assert tokenize("matrimonio") != tokenize("maternidad")
    assert tokenize("docente") != tokenize("decreto")


def test_fusion_ranks_by_position_and_not_by_score():
    """BM25 returns an unbounded sum and the dense arm a cosine.

    There is no honest way to add those, and every normalisation
    smuggles in an assumption about their distributions.
    """
    assert fuse([1, 2, 3], [1, 9, 8])[0] == 1, "agreed at the top wins"


def test_fusion_keeps_what_only_one_arm_found():
    """Losing those is losing the reason for having two arms."""
    assert set(fuse([1, 2], [3, 4])) == {1, 2, 3, 4}


def test_fusion_prefers_two_mediocre_mentions_to_one_good():
    """Which is the whole bet of RRF: agreement beats confidence.

    `1` is third in both lists and `9` is first in one of them. The
    reciprocal ranks have to **add up** for `1` to win — 2/63 against
    1/61 — and a fusion that overwrites instead of accumulating gets this
    backwards while still looking like a fusion.
    """
    assert fuse([9, 8, 1], [7, 6, 1])[0] == 1


def test_the_flat_layer_and_the_forms_are_not_retrievable():
    """A ficha is twelve fields and a circuito is a drawing: neither has

    prose to match. They are reached from the passage that grounds them,
    through the graph, not by similarity.
    """
    assert "licencias" not in RETRIEVABLE
    assert "procedimientos" not in RETRIEVABLE
    assert "indice" not in RETRIEVABLE


def test_only_records_with_text_enter_the_index(tmp_path):
    """One without it would take a position in the vector matrix and

    pair every later passage with another's vector.
    """
    import json

    (tmp_path / "regimen.json").write_text(json.dumps([
        {"text": "con texto", "article": 1},
        {"article": 2},
        {"text": "", "article": 3},
    ]))
    found = load_corpus(tmp_path)
    assert [r["article"] for r in found] == [1]
    assert found[0]["corpus"] == "regimen"


def test_a_result_says_which_arm_found_it():
    """`Weighted/RRF gain` of the rubric needs it reported, and it is

    what tells whether an arm is earning its latency.
    """
    found = Retrieved(record={"text": "x", "citation": "Art. 1°"}, rank=1, found_by=("bm25",))
    assert found.found_by == ("bm25",)
    assert found.citation == "Art. 1°"


# --- the weave -----------------------------------------------------------
#
# What makes it the right instrument here is not its hit count — that moved
# by single cases over 28 questions — but two properties a `per_doc_cap`
# does not have, and both are testable without a model.


def test_the_weave_discards_nothing():
    """A cap drops the answer when the answer is the fourth of its layer.

    Measured in §M11: `descarta 3` loses two cases of the window on the
    hand-written four that the weave keeps.
    """
    records = layered(*(["cosechadas"] * 5), "regimen")
    assert sorted(weave(list(range(6)), records)) == list(range(6))


def test_the_weave_lets_the_layers_take_turns():
    """The harvested layer is 744 whole pages against 124 provisions and

    wins the fusion on length, taking 63% of the window. Taking turns
    bounds that near a third with no constant to tune.
    """
    records = layered("cosechadas", "cosechadas", "cosechadas", "regimen")
    assert weave([0, 1, 2, 3], records) == [0, 3, 1, 2]


def test_the_weave_keeps_each_layer_in_its_own_order():
    """The fusion's ranking inside a layer is the only signal there is

    about which of its passages is better; reordering within a layer would
    throw that away in exchange for nothing.
    """
    records = layered("a", "b", "a", "b", "a")
    woven = weave([0, 1, 2, 3, 4], records)
    assert [i for i in woven if records[i]["corpus"] == "a"] == [0, 2, 4]


def test_a_layer_that_runs_out_does_not_hold_the_others():
    """Most questions touch one layer deeply and another barely."""
    records = layered("a", "b", "a", "a")
    assert weave([0, 1, 2, 3], records) == [0, 1, 2, 3]


def test_the_weave_does_not_care_how_many_layers_there_are():
    """`RETRIEVABLE` is three today and #27 may add one."""
    records = layered("a", "a", "b", "c")
    assert weave([0, 1, 2, 3], records) == [0, 2, 3, 1]


def test_the_reranker_is_off_by_default():
    """It was measured and it lost: on both samples of §M11 it costs cases

    in the top ten (2/4 to 1/4, 20/24 to 18/24) and gains none. The model
    stays available under `RERANKER`, which is what M11 passes to measure
    it, but a default that measures worse is not defensible because a
    rubric names the stage.
    """
    import inspect

    from rag.retrievers.hybrid import Hybrid

    assert inspect.signature(Hybrid).parameters["reranker"].default is None


# --- the filter ----------------------------------------------------------
#
# `keep` is the hook #26 fills with the escalafón, and it is the one place
# where a plausible implementation — filter the results — fails silently
# by returning fewer passages than asked for.


def indexed(*texts: str):
    """A retriever over hand-written texts. No dense model is touched:

    `lexically` needs only BM25, which is why the filter is testable here
    and the dense arm's half is left to §M11.
    """
    from rag.retrievers.hybrid import Hybrid

    return Hybrid(
        records=[{"text": t, "corpus": "a" if i < 3 else "b"} for i, t in enumerate(texts)],
        cache=None,
    )


def test_the_lexical_arm_picks_its_best_from_inside_the_filter():
    """And not from the global ranking, narrowed afterwards.

    Here the three best matches for `licencia` are all in layer `a`. A
    filter applied to the results would hand back nothing at all; the
    budget has to be spent inside what the predicate allows.
    """
    retriever = indexed(
        "licencia licencia licencia",
        "licencia licencia",
        "licencia",
        "licencia por matrimonio del agente",
        "antigüedad del agente",
    )
    only_b = {3, 4}
    found = retriever.lexically("licencia", top=2, allowed=only_b)
    assert found == [3], "the one passage of b that matches, not nothing"


def test_the_filter_does_not_invent_candidates_that_match_nothing():
    """A zero BM25 score means no term in common, inside the filter too."""
    retriever = indexed("licencia", "licencia", "licencia", "nada que ver", "tampoco")
    assert retriever.lexically("licencia", top=5, allowed={3, 4}) == []


def test_records_handed_in_never_touch_the_vector_cache():
    """The cache stamp is the model and the count, so two different lists

    of the same length share a file — and that hit would pair every text
    with another's vector with nothing downstream able to tell.
    """
    from pathlib import Path

    from rag.retrievers.hybrid import Hybrid

    mine = [{"text": "uno", "corpus": "a"}, {"text": "dos", "corpus": "a"}]
    assert Hybrid(records=mine, cache=Path("data/interim/vectors")).cache is None


def test_an_empty_corpus_says_so_instead_of_failing_later():
    import pytest

    from rag.retrievers.hybrid import Hybrid

    with pytest.raises(ValueError, match="parse-corpus"):
        Hybrid(records=[])
