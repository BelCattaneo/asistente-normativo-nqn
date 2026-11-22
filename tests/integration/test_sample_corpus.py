"""The evaluation sample held against the real graph and corpus.

The unit tests pin the *logic* on a two-node graph. These pin the
**assumptions about the real data** that the logic rests on, which is the
half nobody can see by reading: `BY_HAND_EXPECTS` was written by hand as
prefixes, and nothing said so until an exact match started failing.
"""

import pytest

from evaluation.sample import BY_HAND, BY_HAND_EXPECTS, derived, targets, untitled
from evaluation.scoring import escalafon_of
from kg.build import load
from rag.retrievers.hybrid import load_corpus


@pytest.fixture(scope="module")
def graph():
    try:
        return load()
    except FileNotFoundError:
        pytest.skip("no graph — run `make kg`")


@pytest.fixture(scope="module")
def records():
    try:
        return load_corpus()
    except (FileNotFoundError, ValueError):
        pytest.skip("no corpus — run scripts/fetch_corpus.sh")


def titles(graph) -> set[str]:
    return {
        attrs["title"]
        for attrs in graph.nodes.values()
        if attrs.get("kind") == "sheet" and attrs.get("title")
    }


def test_every_hand_written_case_names_a_node_the_graph_holds(graph):
    for case in BY_HAND:
        assert case.node in graph.nodes, case.node


def test_every_hand_written_expectation_is_an_exact_sheet_title(graph):
    """Written as prefixes once, which is how a Docente case passed on a
    General sheet and how a title the Manual does not hold went unnoticed."""
    for node, expected in BY_HAND_EXPECTS.items():
        assert expected in titles(graph), f"{node}: {expected!r} no es un título exacto"


def test_each_expectation_is_of_the_escalafon_its_node_asks_about(graph):
    """Right licence, wrong escalafón is the failure the ficha guards against.

    An expectation of the other escalafón would score that failure as a
    hit, which is exactly what the prefix form did for `ANEXO_II:6:g`.
    """
    for node, expected in BY_HAND_EXPECTS.items():
        asked = graph.nodes[node].get("escalafon")
        sheet = escalafon_of(graph, expected)
        if asked and sheet:
            assert asked == sheet, f"{node} pregunta por {asked} y espera una hoja {sheet}"


def test_every_hand_written_case_has_an_expectation():
    """A case with no label is not scorable, and §M17 passed three of them."""
    assert {case.node for case in BY_HAND} == set(BY_HAND_EXPECTS)


def test_the_derived_sample_resolves_and_nothing_is_lost_in_silence(graph, records):
    cases = derived(graph)
    assert cases, "la muestra derivada quedó vacía"
    assert untitled(graph) == [], "hay hojas sin título que no se pueden preguntar"
    for case in cases:
        assert targets(records, case.node), f"{case.node} no tiene pasaje recuperable"
