"""Tests for the closure: what else necessarily applies.

What matters here is as much what the closure does *not* reach. The
whole value of the graph is that landing anywhere in the right
neighbourhood completes the answer; a closure that drags in the
neighbourhood of the neighbourhood gives back noise with the authority
of a rule.
"""

from kg.build import welded
from kg.graph import Graph
from kg.query import closure
from kg.vocabulary import Edge

NODES = {
    "provision:A:6:h": {"kind": "provision"},
    "provision:A:7:h": {"kind": "provision"},
    "provision:A:7:h:reglamentacion": {"kind": "provision"},
    "sheet:M:43:0": {"kind": "sheet"},
    "sheet:other:9:0": {"kind": "sheet"},
    "form:002": {"kind": "form"},
    "procedure:M:43": {"kind": "procedure"},
}
EDGES = (
    Edge("conditions", "provision:A:6:h", "provision:A:7:h", "r.json"),
    Edge("regulates", "provision:A:7:h:reglamentacion", "provision:A:7:h", "r.json"),
    Edge("grounded_in", "sheet:M:43:0", "provision:A:6:h", "l.json"),
    Edge("supported_by", "sheet:M:43:0", "form:002", "l.json"),
    Edge("has_procedure", "sheet:M:43:0", "procedure:M:43", "p.json"),
    Edge("supported_by", "sheet:other:9:0", "form:002", "l.json"),
)
GRAPH = Graph(NODES, EDGES)


def test_landing_on_the_granting_article_reaches_the_whole_answer():
    """It says `Sin reglamentación` and points nowhere on its own."""
    found = closure(GRAPH, "provision:A:6:h")
    assert found.complete
    assert set(found.of("provision")) == {
        "provision:A:6:h", "provision:A:7:h", "provision:A:7:h:reglamentacion"
    }
    assert found.of("sheet") == ("sheet:M:43:0",)
    assert found.of("form") == ("form:002",)


def test_landing_on_the_sheet_reaches_the_same_answer():
    """The index only has to land in the right neighbourhood.

    If the closure depended on which node the retriever happened to hit,
    the property the architecture rests on would not hold.
    """
    from_provision = closure(GRAPH, "provision:A:6:h")
    from_sheet = closure(GRAPH, "sheet:M:43:0")
    assert from_sheet.complete
    assert set(from_sheet.of("provision")) >= {"provision:A:6:h", "provision:A:7:h"}
    assert from_sheet.of("form") == from_provision.of("form")


def test_a_form_does_not_drag_in_every_sheet_that_asks_for_it():
    """`Form. N° 002` is required by thirty sheets that share nothing else."""
    assert closure(GRAPH, "form:002").reached == {}


def test_the_node_being_asked_about_counts_as_covered():
    """A closure entered from a sheet could never be complete otherwise:

    the only sheet in it is the one the question is about.
    """
    found = closure(GRAPH, "sheet:M:43:0")
    assert "sheet:M:43:0" in found.of("sheet")
    assert found.of("procedure") == ("procedure:M:43",)


def test_the_closure_says_why_it_reached_each_node():
    """An answer has to be able to cite the rule, not just assert it.

    The edge itself and not the step that found it: half are walked
    backwards, and the regulation of a provision is reached *from* the
    provision while the edge runs the other way.
    """
    found = closure(GRAPH, "provision:A:6:h")
    assert found.why["provision:A:7:h"].kind == "conditions"
    assert found.why["provision:A:7:h"].source == "r.json"

    backwards = found.why["provision:A:7:h:reglamentacion"]
    assert (backwards.start, backwards.end) == (
        "provision:A:7:h:reglamentacion", "provision:A:7:h"
    )


def test_a_closure_that_reaches_only_one_half_is_not_complete():
    """Law without the sheet says what is owed and not what to do."""
    alone = Graph({"provision:A:1:a": {"kind": "provision"}}, ())
    assert not closure(alone, "provision:A:1:a").complete


def test_an_unknown_node_closes_over_nothing():
    assert closure(GRAPH, "provision:nope").reached == {}


# --- the index lines the OCR welded together ----------------------------

def test_a_name_carrying_a_whole_second_row_is_refused():
    """The index wraps, and the escalafón of one row meets the heading

    of the next. Matching on such a name claims both licences' sheets.
    """
    assert welded("para afecciones o lesiones de largo tratamiento   Docente "
                  "Licencia para atención de un familiar enfermo")
    assert welded("Licencia por designación en cargos docentes de Asesor "
                  "Licencia por ascenso escalafonario")


def test_a_long_name_is_not_a_weld_on_its_own():
    """A sound name reaches 140 characters, and `Estatuto del Docente`

    carries an escalafón word without being two rows.
    """
    assert not welded("Justificación de ausencia (Artículo 114 Estatuto del Docente)")
    assert not welded("Sanciones Art. 54 Estatuto del Docente")
    assert not welded(
        "Licencia por enfermedad de un miembro del grupo familiar que requiera "
        "atención personal del agente debidamente acreditada por el servicio médico"
    )


def test_a_regulation_reaches_the_provision_it_regulates():
    """`regulates` was walked backwards only, and that was a gap: a

    provision reached its regulation and a regulation reached **nothing
    at all** — 0 of the 38 could reach a sheet. Both directions are true
    here: «no requiere antigüedad determinada» cannot be read without the
    article it modifies. And unlike `supported_by` there is no fan-out —
    each regulation regulates exactly one provision — so measured, the
    maximum closure did not move (22) while 17 regulations gained a sheet.
    """
    graph = Graph(
        {
            "provision:A:4:e": {"kind": "provision", "nature": "norma"},
            "provision:A:4:e:reglamentacion": {"kind": "provision", "nature": "reglamentacion"},
            "sheet:M:1:0": {"kind": "sheet", "title": "LICENCIA"},
        },
        (
            Edge("regulates", "provision:A:4:e:reglamentacion", "provision:A:4:e", "t"),
            Edge("grounded_in", "sheet:M:1:0", "provision:A:4:e", "t"),
        ),
    )
    from_regulation = closure(graph, "provision:A:4:e:reglamentacion")
    assert "provision:A:4:e" in from_regulation.of("provision")
    assert from_regulation.of("sheet") == ("sheet:M:1:0",), "and on to the sheet"
    # and the other direction still works
    assert "provision:A:4:e:reglamentacion" in closure(graph, "provision:A:4:e").of("provision")
