"""Tests for the normative graph.

The graph fails silently: a missing edge makes the closure come back
short and the verifier, which checks against the graph, cannot see the
absence. So what these pin is the opposite of the usual — not that the
right edges exist, but that the wrong ones do not, and that an edge kind
nobody could build says so out loud.
"""

import pytest

from kg.build import Graph, _provisions, _sheets, build
from kg.vocabulary import UNPOPULATED, Edge, node_id


def provision(article, inciso, nature="norma", status="regulated"):
    return {
        "article": article, "inciso": inciso, "nature": nature,
        "annex": "ANEXO II", "citation": f"Art. {article}° inciso {inciso})",
        "regulation_status": status,
    }


def test_a_right_is_joined_to_its_condition_by_the_letter():
    """`Art. 6° inc. h)` grants the licence and says `Sin reglamentación`.

    What makes the answer true is in `Art. 7° inc. h)`, a different
    article with almost no words in common. No similarity has to bring
    both; this edge does, by rule.
    """
    nodes = {}
    edges = _provisions([provision(6, "h", status="unregulated"), provision(7, "h")], nodes)
    assert [(e.kind, e.start, e.end) for e in edges if e.kind == "conditions"] == [
        ("conditions", "provision:ANEXO_II:6:h", "provision:ANEXO_II:7:h")
    ]


def test_articles_that_merely_share_letters_are_not_joined():
    """The `Art. 3°` and the `Art. 4°` both run a, b, c.

    They are two families of licence, not a right and its condition, so
    pairing them by letter would invent edges the decree does not make.
    """
    edges = _provisions([provision(3, "a"), provision(4, "a")], {})
    assert not [e for e in edges if e.kind == "conditions"]


def test_a_regulation_is_its_own_node_and_not_a_self_loop():
    """It is a different legal text with different force, and the

    citation of a record leaning on it has to be able to say so.
    """
    nodes = {}
    edges = _provisions([provision(6, "h"), provision(6, "h", nature="reglamentacion")], nodes)
    regulates = [e for e in edges if e.kind == "regulates"]
    assert len(regulates) == 1
    assert regulates[0].start != regulates[0].end
    assert nodes[regulates[0].start]["nature"] == "reglamentacion"


def test_an_edge_knows_which_file_it_came_from():
    """An edge nobody can trace back is one nobody can check."""
    edges = _provisions([provision(6, "h"), provision(7, "h")], {})
    assert {e.source for e in edges} == {"regimen.json"}


def test_a_node_name_refuses_a_missing_part():
    """Names are built from what identifies the thing in the documents.

    A name with a hole in it collides with every other holed name, and
    two unrelated things become one node.
    """
    with pytest.raises(ValueError, match="every part"):
        node_id("sheet", "Manual", None, 0)


def test_the_kinds_nobody_could_build_are_reported_with_their_reason():
    """A graph that comes back quiet reads as complete."""
    assert set(UNPOPULATED) == {"expires_in", "governs_for"}
    assert "7 of 77" in UNPOPULATED["expires_in"]


def test_a_missing_corpus_is_said_and_not_crashed(tmp_path):
    graph, missing = build(tmp_path)
    assert graph.edges == ()
    assert "corpus missing" in missing[0]


def test_two_licences_on_one_page_are_two_sheets_sharing_a_procedure():
    """Four pages tabulate the same article twice, one per situación.

    Keyed by page alone the second would overwrite the first, and the
    diagram belongs to the page, so both rows reach it.
    """
    licence = {
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 57, "title": "LICENCIA", "code": "2404", "paid": "Con sueldo",
        "days": "Treinta (30)", "regulation": "Art. 4° a", "supported_by": "Form. N* 003",
        "citation": "pág. 57",
    }
    procedures = [{
        "source": {"document": "Manual_de_procedimientos.pdf"},
        "pdf_page": 57, "crop": "x.png", "steps": [],
    }]
    nodes = {}
    edges = _sheets([licence, dict(licence)], procedures, nodes)
    sheets = sorted(n for n in nodes if n.startswith("sheet:"))
    assert len(sheets) == 2
    assert [e.end for e in edges if e.kind == "has_procedure"] == [
        "procedure:Manual_de_procedimientos:57"
    ] * 2


def test_the_neighbours_of_a_node_can_be_asked_by_edge_kind():
    graph = Graph({"a": {}, "b": {}, "c": {}}, (
        Edge("conditions", "a", "b", "x.json"),
        Edge("supported_by", "a", "c", "x.json"),
    ))
    assert graph.neighbours("a", "conditions") == ("b",)
    assert set(graph.neighbours("a")) == {"b", "c"}
