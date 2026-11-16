"""Tests for the drawings.

A diagram is an audit tool here, and a wrong one is worse than none: it
is believed. So what these pin is that the picture says what the graph
says — the arrows in the direction the edges assert, and the boxes
telling nodes of one kind apart.
"""

from kg.build import Graph
from kg.draw import draw, shape
from kg.query import closure
from kg.vocabulary import Edge

NODES = {
    "provision:A:4:b": {"kind": "provision", "article": 4, "inciso": "b", "nature": "norma"},
    "provision:A:4:b:reglamentacion": {
        "kind": "provision", "article": 4, "inciso": "b", "nature": "reglamentacion",
    },
    "sheet:M:58:0": {"kind": "sheet", "title": "LICENCIA PARA AFECCIONES", "page": 58, "row": 0},
    "sheet:M:58:1": {"kind": "sheet", "title": "LICENCIA PARA AFECCIONES", "page": 58, "row": 1},
}
EDGES = (
    Edge("regulates", "provision:A:4:b:reglamentacion", "provision:A:4:b", "regimen.json"),
    Edge("grounded_in", "sheet:M:58:0", "provision:A:4:b", "licencias.json"),
    Edge("grounded_in", "sheet:M:58:1", "provision:A:4:b", "licencias.json"),
)
GRAPH = Graph(NODES, EDGES)


def test_an_arrow_points_the_way_the_graph_asserts_it():
    """`regulates` runs from the regulation to what it regulates.

    The closure reaches it by walking that edge **backwards**, and a
    drawing of the walk would state the reverse of the law.
    """
    drawn = draw(GRAPH, closure(GRAPH, "provision:A:4:b"))
    assert "provision_A_4_b_reglamentacion -->|regulates| provision_A_4_b" in drawn
    assert "provision_A_4_b -->|regulates|" not in drawn


def test_sheets_of_one_licence_do_not_all_read_the_same():
    """Three sheets of a licence share its title, and a truncated title

    leaves three identical boxes, which is a diagram that says nothing.
    """
    drawn = draw(GRAPH, closure(GRAPH, "provision:A:4:b"))
    labels = [line.split('["')[1].rstrip('"]') for line in drawn.splitlines() if '["' in line]
    assert len(labels) == len(set(labels)), labels


def test_a_provision_is_named_by_its_article_and_not_by_the_decree():
    """Every citation of the decree opens the same way, so truncating

    one leaves every box reading `Decreto 1.429/73 ANEXO II · …`.
    """
    drawn = draw(GRAPH, closure(GRAPH, "provision:A:4:b"))
    assert '["Art. 4° b)"]' in drawn
    assert '["Art. 4° b) regl."]' in drawn


def test_the_shape_shows_what_was_declared_and_never_built():
    """A picture with nothing missing in it reads as a complete graph."""
    drawn = shape(GRAPH)
    assert "provision<br/>2" in drawn
    assert "sheet -->|grounded_in 2| provision" in drawn
    assert "expires_in<br/>not built" in drawn
    assert "governs_for" not in drawn, "it is built now, and a stale gap misleads"


def test_a_label_cannot_break_the_diagram():
    """Titles come from a 1995 scan and carry quotes and brackets."""
    awkward = Graph(
        {"sheet:M:1:0": {"kind": "sheet", "title": 'LICENCIA "A" [sic]', "page": 1, "row": 0}}, ()
    )
    drawn = draw(awkward, closure(awkward, "sheet:M:1:0"))
    body = drawn.splitlines()[1].split('["')[1]
    assert '"' not in body.rstrip('"]')
    assert "[" not in body and "]" not in body.rstrip('"]')
