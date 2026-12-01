"""Tests for how an evaluation sample is built and what counts as its target.

This module is the one the project got wrong most often, and always in
the same direction: **the sample looked bigger or easier than it was**,
so every variant scored above its real value. The tests below are the
four historical errors turned into assertions.
"""

import pytest

from evaluation.sample import Sampled, derived, targets, unreachable, untitled
from kg.graph import Graph
from kg.vocabulary import Edge

#: Two statutes that both number from 1 with no annex — the EPCAPP and the
#: Estatuto. `provision:-:52:-` would be one node in each, which is the
#: collision an `(article, inciso)` key could not see.
NODES = {
    "sheet:M:43:0": {"kind": "sheet", "title": "LICENCIA POR MATRIMONIO"},
    "sheet:M:44:0": {"kind": "sheet", "title": "LICENCIA ORDINARIA"},
    "sheet:M:45:0": {"kind": "sheet"},  # no title: cannot be asked about
    "provision:EPCAPP:52:-": {"kind": "provision"},
    "provision:Ley_14.473:52:-": {"kind": "provision"},
    "form:002": {"kind": "form"},  # so a dangling edge cannot mask the kind filter
}
EDGES = (
    Edge("grounded_in", "sheet:M:43:0", "provision:EPCAPP:52:-", "l.json"),
    Edge("grounded_in", "sheet:M:44:0", "provision:Ley_14.473:52:-", "l.json"),
    Edge("grounded_in", "sheet:M:45:0", "provision:EPCAPP:52:-", "l.json"),
    Edge("supported_by", "sheet:M:43:0", "form:002", "l.json"),
)
GRAPH = Graph(NODES, EDGES)


def record(article, nature="norma", inciso=None, norm="EPCAPP", annex=None):
    return {
        "article": article,
        "inciso": inciso,
        "nature": nature,
        "annex": annex,
        "source": {"norm": norm},
    }


# ----- derived ---------------------------------------------------------


def test_two_statutes_numbering_from_one_stay_apart():
    """The error that made §M10 and §M11 disagree.

    Both sheets ground in an `Art. 52` with no annex. Keyed by `(article,
    inciso)` they would be the same target and either sheet's passage
    would score as a hit for the other.
    """
    cases = derived(GRAPH)
    nodes = {case.question: case.node for case in cases}
    assert nodes["LICENCIA POR MATRIMONIO"] == "provision:EPCAPP:52:-"
    assert nodes["LICENCIA ORDINARIA"] == "provision:Ley_14.473:52:-"


def test_only_grounding_edges_make_a_case():
    assert all(case.node.startswith("provision:") for case in derived(GRAPH))


def test_a_sheet_with_no_title_is_skipped_but_reported():
    """Skipped silently is how the sample shrank 13 cases and kept its size."""
    assert "sheet:M:45:0" not in {case.question for case in derived(GRAPH)}
    assert untitled(GRAPH) == ["sheet:M:45:0"]


def test_the_same_question_and_node_is_not_counted_twice():
    twice = Graph(NODES, EDGES + (EDGES[0],))
    assert len(derived(twice)) == len(derived(GRAPH))


def test_a_graph_with_no_grounding_edge_raises_instead_of_scoring_zero():
    """An empty sample reports as «every variant scored 0» and reads real."""
    with pytest.raises(ValueError, match="empty"):
        derived(Graph(NODES, (EDGES[3],)))


def test_a_dangling_grounding_edge_raises():
    gone = Edge("grounded_in", "sheet:M:43:0", "provision:NOT_THERE:1:-", "l.json")
    with pytest.raises(ValueError, match="dangles"):
        derived(Graph(NODES, (gone,)))


# ----- targets ---------------------------------------------------------


def test_only_the_records_that_are_that_node_are_targets():
    """The 17-unrelated-passages error: same article, different statute."""
    records = [
        record(52, norm="EPCAPP"),
        record(52, norm="Ley_14.473"),
        record(6, norm="EPCAPP"),
    ]
    assert targets(records, "provision:EPCAPP:52:-") == {0}


def test_a_provision_split_over_records_has_every_one_as_a_target():
    records = [record(52), record(52), record(6)]
    assert targets(records, "provision:EPCAPP:52:-") == {0, 1}


def test_the_regulation_of_an_article_is_a_different_target():
    records = [record(52, nature="norma"), record(52, nature="reglamentacion")]
    assert targets(records, "provision:EPCAPP:52:-") == {0}
    assert targets(records, "provision:EPCAPP:52:-:reglamentacion") == {1}


def test_a_falsy_node_raises_instead_of_matching_every_record_without_one():
    """`node_of` answers `None` for 639 records, which a falsy node matches.

    Hitting any of them would have scored as reaching the target.
    """
    records = [record(52), {"text": "una pagina cosechada, sin articulo"}]
    with pytest.raises(ValueError, match="falsy"):
        targets(records, "")
    with pytest.raises(ValueError, match="falsy"):
        targets(records, None)


def test_a_record_the_graph_cannot_hold_is_never_a_target():
    records = [{"text": "pagina cosechada"}, record(52)]
    assert targets(records, "provision:EPCAPP:52:-") == {1}


# ----- unreachable -----------------------------------------------------


def test_a_case_with_no_passage_is_reported_not_scored_as_a_miss():
    """Blaming the retriever for an absent passage flatters nothing but noise."""
    cases = [Sampled("LICENCIA POR MATRIMONIO", "provision:EPCAPP:52:-")]
    assert unreachable([record(6)], cases) == cases
    assert unreachable([record(52)], cases) == []


def test_a_case_unpacks_as_a_pair_and_reads_by_name():
    """Both, on purpose: the measurements unpack it and the new code names it."""
    case = Sampled("me caso", "provision:EPCAPP:52:-")
    question, node = case
    assert (question, node) == (case.question, case.node)


# ----- la arista declarada a mano no es una etiqueta -------------------


def test_a_hand_declared_grounding_is_not_a_sample_case():
    """`[!]` **Esta función la contaba, y el defecto lo introdujo el
    arreglo de otra cosa.** La exclusión se escribió primero sólo en
    `evaluation.cases.build`; acá quedó sin poner y el muestreo pasó de
    38 a 39 casos — con seis scripts de medición (§M10–§M17) que lo
    consumen. Es el `derived()` implementado dos veces, otra vez.

    Lo que decide es `kg.build.from_documents`, una sola vez: `SUPERSEDED`
    afirma lo que ningún campo del Manual dice, así que puntuar contra
    ella sería medir el sistema contra una etiqueta que él mismo trae.
    """
    from evaluation.sample import derived
    from kg.build import BY_DECLARATION
    from kg.graph import Graph

    nodes = {
        "sheet:M:1:0": {"kind": "sheet", "title": "LICENCIA POR MATERNIDAD"},
        "provision:ANEXO_II:4:d": {"kind": "provision"},
        "provision:Ley_2622:2:-": {"kind": "provision"},
    }
    del_manual = Edge("grounded_in", "sheet:M:1:0", "provision:ANEXO_II:4:d", "licencias.json")
    declarada = Edge("grounded_in", "sheet:M:1:0", "provision:Ley_2622:2:-", BY_DECLARATION)

    assert [c.node for c in derived(Graph(nodes, (del_manual, declarada)))] == [
        "provision:ANEXO_II:4:d"
    ]


def test_the_two_notions_of_derived_ask_the_same_question():
    """`[!]` **La lección que este repo lleva escrita en seis docstrings.**
    `sample.derived` y `cases.build` son dos muestreos distintos del mismo
    grafo, y lo único que comparten —qué arista cuenta como «de los
    documentos»— se define **una** vez. Si alguien vuelve a escribir el
    `!=` en uno solo, esto se pone rojo.
    """
    import inspect

    from evaluation import cases, sample

    for modulo in (sample, cases):
        fuente = inspect.getsource(modulo)
        assert "from_documents" in fuente, f"{modulo.__name__} no usa el predicado"
        assert "!= BY_DECLARATION" not in fuente, (
            f"{modulo.__name__} volvió a escribir la exclusión a mano"
        )


def test_the_declared_edge_is_still_walkable_by_the_closure():
    """No se excluye del grafo: se excluye del **muestreo**. La clausura
    tiene que poder caminarla —es cómo se llega a la hoja docente de
    maternidad— y son dos preguntas distintas."""
    from kg.query import WALK

    assert WALK["grounded_in"] == "both"
