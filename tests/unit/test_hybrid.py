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


def test_the_tokeniser_does_not_stem():
    """Which is the opposite of what this module did at first.

    Stemming `deportivas` to meet `deportivo` is the obvious move and it
    was measured out: over the 1.507-passage corpus it costs a case of
    24 in the top ten and in the window, because collapsing words onto
    one stem lowers the IDF of the terms that discriminate. The test is
    here so the step is not reintroduced on the strength of the argument
    that sounds right (§M11).
    """
    assert tokenize("deportivas") != tokenize("deportivo")
    assert tokenize("Licencias") == ["licencias"]


def test_the_tokeniser_drops_punctuation():
    """Which splitting on whitespace would not, and the corpus is made of

    `Art. 6°-`, `inciso h)` and `Decreto 1.429/73`. With the punctuation
    glued on, a query saying `art 7` never matches a passage saying
    `Art. 7°-`.
    """
    assert tokenize("Art. 6°- inciso h)") == ["art", "6", "inciso", "h"]
    assert tokenize("Decreto 1.429/73") == ["decreto", "1", "429", "73"]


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


def written(tmp_path, **layers) -> None:
    """Write one json file per layer, so `load_corpus` finds all three."""
    import json

    for name in RETRIEVABLE:
        (tmp_path / f"{name}.json").write_text(json.dumps(layers.get(name, [])))


def test_only_records_with_text_enter_the_index(tmp_path):
    """One without it would take a position in the vector matrix and

    pair every later passage with another's vector.
    """
    written(tmp_path, regimen=[
        {"text": "con texto", "article": 1},
        {"article": 2},
        {"text": "", "article": 3},
    ])
    found = load_corpus(tmp_path)
    assert [r["article"] for r in found] == [1]
    assert found[0]["corpus"] == "regimen"


def test_a_missing_layer_is_reported_and_not_skipped(tmp_path):
    """Skipping it would retrieve over 763 passages instead of 1.507 and

    answer every question without saying half the corpus was absent.
    """
    import pytest

    written(tmp_path, regimen=[{"text": "algo"}])
    (tmp_path / "cosechadas.json").unlink()
    with pytest.raises(FileNotFoundError, match="cosechadas"):
        load_corpus(tmp_path)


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
    """Measured in three setups and never once gaining a case.

    The first of the three defined each case's target by `(article,
    inciso)` over the whole corpus, so hitting any of 17 unrelated
    Estatuto passages counted; the second corrected that; the third
    dropped the stemming. The numbers moved every time — neutral on the
    derived sample in one of them — and the **direction never did**.
    That consistency is what carries two cases of 28; #36 re-decides.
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


def test_asking_for_more_than_the_window_is_refused():
    """The window is the cut, so the extra would never arrive — and the

    caller would get fewer passages than it asked for with nothing in
    the result saying why.
    """
    import pytest

    retriever = indexed("licencia", "matrimonio", "antigüedad", "estudio", "torneo")
    with pytest.raises(ValueError, match="window"):
        retriever.search("licencia", top=40, window=30)


def test_a_predicate_that_allows_nothing_is_refused():
    """This project has already shipped the bug it catches: `escalafon`

    accepting any string, so `'docente'` against a corpus storing
    `'Docente'` matched nothing. An empty result reads exactly like a
    question that has no answer.
    """
    import pytest

    retriever = indexed("licencia", "matrimonio", "antigüedad", "estudio", "torneo")
    with pytest.raises(ValueError, match="keep"):
        retriever.search("licencia", keep=lambda r: r["corpus"] == "no existe")


def test_the_fusion_is_asymmetric_and_that_is_on_purpose():
    """A passage found only by the first list at position p ties exactly

    with one found only by the second at the same p, and insertion order
    breaks it. Kept because `raglib/fusion.py:11` does the same —
    `sorted(..., reverse=True)` is stable — and measured in §M11 to
    change no hit count on either sample.
    """
    assert fuse([10, 11], [20, 21]) == [10, 20, 11, 21]
    assert fuse([20, 21], [10, 11]) == [20, 10, 21, 11]


def test_the_vector_cache_is_keyed_by_the_layers_and_not_just_the_count():
    """Adding `epcapp` in the middle of `RETRIEVABLE` moved every position

    after it, and only the changed total caught that. Two layers of the
    same size swapped would keep the total and pair every passage with
    another's vector, with nothing downstream able to tell.
    """
    from rag.retrievers.hybrid import RETRIEVABLE

    stamp = "-".join(name[:3] for name in RETRIEVABLE)
    assert stamp == "reg-est-epc-cos"
    assert len(set(name[:3] for name in RETRIEVABLE)) == len(RETRIEVABLE), (
        "two layers sharing a three-letter prefix would share a cache file"
    )


# --- el filtro por escalafón (#26) ---------------------------------------


def test_the_filter_keeps_what_carries_no_escalafon():
    """744 of the 1.667 passages are harvested norms, and nothing in the

    file says which set of rules they serve. `sources.py` leaves them
    unlabelled on purpose; dropping them would be a guess with the
    opposite sign — a filter quietly discarding the right answer.
    """
    from rag.retrievers.hybrid import serves

    keep = serves("General")
    assert keep({"escalafon": "General"})
    assert keep({"escalafon": None}), "the harvested layer stays"
    assert keep({}), "and so does a record that never had the field"
    assert not keep({"escalafon": "Docente"})


def test_no_escalafon_means_no_filter_and_not_a_default():
    """`Case` says it: when the escalafón is missing «the answer is a

    question, not a guess». Narrowing on a default would answer the wrong
    half of the staff without saying so.
    """
    from rag.retrievers.hybrid import serves

    assert serves(None) is None


def test_the_two_escalafones_are_not_interchangeable():
    """Which is the whole reason the filter exists: the same licence has

    another article, another day count and another procedure under each.
    """
    from rag.retrievers.hybrid import serves

    docente, general = serves("Docente"), serves("General")
    only_general = {"escalafon": "General"}
    assert general(only_general) and not docente(only_general)
