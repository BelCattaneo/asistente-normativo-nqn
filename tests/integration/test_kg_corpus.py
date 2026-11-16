"""The graph built from the corpus on disk.

What this pins is the closure the whole design rests on: that landing on
the article which grants a licence reaches the article that conditions
it, the sheet that processes it, the form it needs and the diagram of
its circuit — none of which share enough words to be found by similarity.

Needs `cli build` to have run.
"""


import pytest

from kg.build import CORPUS, build, load, save

pytestmark = pytest.mark.corpus


@pytest.fixture(autouse=True)
def _require_corpus():
    if not (CORPUS / "regimen.json").exists():
        pytest.skip("corpus missing — run `cli build`")


@pytest.fixture(scope="module")
def graph():
    built, _ = build()
    return built


def test_the_sports_licence_closes_over_four_documents(graph):
    """The case that justifies the épica, walked end to end.

    `Art. 6° inc. h)` grants it and carries `Sin reglamentación`, so on
    its own it answers that the licence corresponds — which is true and
    administratively wrong.
    """
    granting = "provision:ANEXO_II:6:h"
    assert graph.nodes[granting]["regulation_status"] == "unregulated"

    conditioning = graph.neighbours(granting, "conditions")
    assert conditioning == ("provision:ANEXO_II:7:h",)

    regulating = [e.start for e in graph.edges
                  if e.kind == "regulates" and e.end == conditioning[0]]
    assert len(regulating) == 1, "the condition carries its own regulation"

    deportiva = [n for n in graph.nodes if n.startswith("licence:") and "deportiva" in n.lower()]
    sheets = [s for licence in deportiva for s in graph.neighbours(licence, "processed_by")]
    assert sheets, "the index has to reach the sheet that processes it"
    assert any(graph.neighbours(s, "supported_by") for s in sheets)
    assert any(graph.neighbours(s, "has_procedure") for s in sheets)


def test_every_inciso_of_the_granting_article_has_its_condition(graph):
    """Measured: the two articles carry 11 incisos each and every letter pairs.

    A letter present in one and missing in the other is a provision the
    parse lost, and the closure would come back short with nothing to
    announce it.
    """
    granted = {n for n in graph.nodes if n.startswith("provision:ANEXO_II:6:")
               and not n.endswith(":-") and not n.endswith("reglamentacion")}
    joined = {e.start for e in graph.edges if e.kind == "conditions"}
    assert granted == joined, sorted(granted ^ joined)


def test_no_edge_points_at_a_node_that_does_not_exist(graph):
    """A dangling edge is a closure that returns a name and no content."""
    dangling = [
        (e.kind, e.start, e.end) for e in graph.edges
        if e.start not in graph.nodes or e.end not in graph.nodes
    ]
    assert not dangling


def test_no_edge_is_a_self_loop(graph):
    """A node that relates to itself asserts nothing and hides a key collision."""
    assert not [e for e in graph.edges if e.start == e.end]


def test_the_graph_round_trips_through_its_file(graph, tmp_path):
    """It is versioned to be audited, so what is read back has to be what was built."""
    path = tmp_path / "normativa.json"
    save(graph, path)
    back = load(path)
    assert back.nodes == graph.nodes
    assert set(back.edges) == set(graph.edges)


def test_the_file_is_written_in_a_stable_order(graph, tmp_path):
    """Versioned without a stable order, every build is an unreadable diff."""
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    save(graph, first)
    save(build()[0], second)
    assert first.read_text(encoding="utf-8") == second.read_text(encoding="utf-8")
