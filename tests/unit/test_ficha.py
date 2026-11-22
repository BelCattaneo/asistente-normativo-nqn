"""Tests for the contract of the answer.

The rule the architecture rests on is that the model does not decide, it
writes. That only means something if a field cannot exist without
something holding it up, and if a column nobody could settle says so
instead of going quiet. Both are enforced here rather than hoped for.
"""

import pytest
from pydantic import ValidationError

from kg.build import Graph
from kg.ficha import Case, Ficha, Supported, fill
from kg.query import closure
from kg.vocabulary import Edge
from rag.ingestion.record import LICENCE_FIELDS


def sheet(page, row=0, **columns):
    return {
        "kind": "sheet", "title": "LICENCIA", "page": page, "row": row,
        **dict.fromkeys(LICENCE_FIELDS), **columns,
    }


def test_a_field_cannot_exist_without_support():
    """A value nobody can trace back is one the model could have invented."""
    with pytest.raises(ValidationError):
        Supported(value="Treinta (30) días", support=())


def test_a_support_of_blanks_is_not_support():
    """It would pass a length check and name nothing."""
    with pytest.raises(ValidationError, match="name a node"):
        Supported(value="30", support=("  ",))


def test_a_ficha_refuses_a_field_the_template_does_not_have():
    """A consumer reading the twelve columns would ignore it silently."""
    with pytest.raises(ValidationError, match="not columns of the template"):
        Ficha(
            case=Case(asked="x"), licence="licence:A:Docente",
            fields={"dias": Supported(value="30", support=("sheet:M:1:0",))},
        )


def test_a_column_cannot_be_answered_and_unanswered_at_once():
    with pytest.raises(ValidationError, match="at once"):
        Ficha(
            case=Case(asked="x"), licence="licence:A:Docente",
            fields={"days": Supported(value="30", support=("sheet:M:1:0",))},
            unanswered={"days": "blank"},
        )


def test_the_case_asks_for_the_escalafon_first():
    """Without it the question has two answers and picking one is the

    failure the Manual's own index is organised to prevent.
    """
    assert Case(asked="x").missing[0] == "escalafon"
    assert "escalafon" not in Case(asked="x", escalafon="Docente").missing


def test_a_licence_no_sheet_documents_answers_nothing_and_says_why():
    """Silence on every column would read as a licence with no conditions."""
    graph = Graph({"licence:A:Docente": {"kind": "licence"}}, ())
    made = fill(graph, closure(graph, "licence:A:Docente"), Case(asked="x"))
    assert not made.fields
    assert made.complete
    assert set(made.unanswered) == set(LICENCE_FIELDS)
    assert "no sheet" in made.unanswered["paid"]


def test_one_sheet_fills_every_column_it_carries():
    graph = Graph(
        {"sheet:M:43:0": sheet(43, days="Treinta (30)", paid="Con sueldo")},
        (),
    )
    made = fill(graph, closure(graph, "sheet:M:43:0"), Case(asked="x"))
    assert made.fields["days"].value == "Treinta (30)"
    assert made.fields["paid"].support == ("sheet:M:43:0",)
    assert made.unanswered["code"] == "the sheets leave it blank"


def test_sheets_that_disagree_leave_the_column_unanswered():
    """The same licence is printed for the capital and for the interior.

    Picking one is deciding which governs, which is a decision about
    norms and not something to do quietly while filling a form.
    """
    graph = Graph(
        {
            "sheet:M:58:0": sheet(58, days="Treinta (30)", paid="Con sueldo"),
            "sheet:M:59:0": sheet(59, days="Sesenta (60)", paid="Con sueldo"),
            "provision:A:4:b": {"kind": "provision", "article": 4, "inciso": "b"},
        },
        (
            Edge("grounded_in", "sheet:M:58:0", "provision:A:4:b", "l.json"),
            Edge("grounded_in", "sheet:M:59:0", "provision:A:4:b", "l.json"),
        ),
    )
    made = fill(graph, closure(graph, "provision:A:4:b"), Case(asked="x"))
    assert "disagree" in made.unanswered["days"]
    assert made.fields["paid"].value == "Con sueldo", "agreement is still an answer"


def test_every_field_names_the_nodes_it_rests_on():
    """So the verifier can check the support against the graph."""
    graph = Graph({"sheet:M:43:0": sheet(43, paid="Con sueldo")}, ())
    made = fill(graph, closure(graph, "sheet:M:43:0"), Case(asked="x"))
    assert made.supports == ("sheet:M:43:0",)
    assert made.fields["paid"].assumption


def test_a_field_names_only_the_sheets_that_say_it():
    """Support that covers every sheet the closure reached cannot be

    checked against anything, which is the one job it has.
    """
    graph = Graph(
        {
            "licence:A:Docente": {"kind": "licence"},
            "sheet:M:58:0": sheet(58, paid="Con sueldo", code="2000"),
            "sheet:M:59:0": sheet(59, paid="Con sueldo"),
        },
        (
            Edge("processed_by", "licence:A:Docente", "sheet:M:58:0", "i.json"),
            Edge("processed_by", "licence:A:Docente", "sheet:M:59:0", "i.json"),
        ),
    )
    made = fill(graph, closure(graph, "licence:A:Docente"), Case(asked="x"))
    assert made.fields["code"].support == ("sheet:M:58:0",), "only 58 says the code"
    assert set(made.fields["paid"].support) == {"sheet:M:58:0", "sheet:M:59:0"}


def test_asking_about_one_sheet_answers_about_that_sheet():
    """Its siblings document the same licence for another region, and

    merging them turns a question that had an answer into a disagreement.
    """
    graph = Graph(
        {
            "sheet:M:58:0": sheet(58, days="Treinta (30)"),
            "sheet:M:59:0": sheet(59, days="Sesenta (60)"),
            "provision:A:4:b": {"kind": "provision"},
        },
        (
            Edge("grounded_in", "sheet:M:58:0", "provision:A:4:b", "l.json"),
            Edge("grounded_in", "sheet:M:59:0", "provision:A:4:b", "l.json"),
        ),
    )
    made = fill(graph, closure(graph, "sheet:M:58:0"), Case(asked="x"))
    assert made.fields["days"].value == "Treinta (30)"
    assert "provision:A:4:b" in made.fields["days"].support, "its ground still holds it up"


def test_the_ground_of_another_licence_is_not_support():
    """The closure reaches a neighbouring provision; it holds up nothing here."""
    graph = Graph(
        {
            "sheet:M:58:0": sheet(58, paid="Con sueldo"),
            "provision:A:4:b": {"kind": "provision"},
            "provision:A:4:e": {"kind": "provision"},
        },
        (
            Edge("grounded_in", "sheet:M:58:0", "provision:A:4:b", "l.json"),
            Edge("conditions", "provision:A:4:b", "provision:A:4:e", "r.json"),
        ),
    )
    made = fill(graph, closure(graph, "sheet:M:58:0"), Case(asked="x"))
    assert "provision:A:4:e" not in made.fields["paid"].support


# --- el escalafón, que es el supuesto bajo el que vale cada campo --------
#
# Medido: de los 61 títulos de hoja, **4 existen en los dos escalafones**, y
# en los cuatro difieren los días y la antigüedad. `LICENCIA POR ADOPCION` son
# 45 días sin requisito para un docente y 60 con diez meses para un agente
# del escalafón general. Una respuesta de la mitad equivocada no es
# aproximadamente correcta.


def test_the_ficha_says_which_escalafon_it_answered_for():
    """Without it, a ficha built from docente sheets for a case that never

    said its escalafón looks identical to one built for a known docente —
    and nothing in it says which half of the staff it applies to.
    """
    graph = Graph(
        {"sheet:M:43:0": {"kind": "sheet", "escalafon": "Docente", "days": "Diez (10)"}}, ()
    )
    made = fill(graph, closure(graph, "sheet:M:43:0"), Case(asked="x"))
    assert made.answered_for == "Docente"


def test_answering_the_other_escalafon_is_refused():
    """The failure the Manual's thematic index exists to prevent."""
    graph = Graph(
        {"sheet:M:43:0": {"kind": "sheet", "escalafon": "Docente", "days": "Diez (10)"}}, ()
    )
    with pytest.raises(ValidationError, match="escalafón General and answered from Docente"):
        fill(graph, closure(graph, "sheet:M:43:0"), Case(asked="x", escalafon="General"))


def test_sheets_that_disagree_on_the_escalafon_answer_for_neither():
    """Not resolvable by picking one: the four licences both escalafones

    document disagree on the days in all four, so choosing would invent
    an answer for half the staff. The graph cannot produce this today —
    no edge crosses the escalafones — which is why the ficha is where it
    is caught rather than assumed away.
    """
    from kg.ficha import _escalafon_of

    graph = Graph(
        {
            "sheet:M:1:0": {"kind": "sheet", "escalafon": "Docente"},
            "sheet:M:2:0": {"kind": "sheet", "escalafon": "General"},
        },
        (),
    )
    assert _escalafon_of(graph, ["sheet:M:1:0", "sheet:M:2:0"]) is None


def test_a_sheet_with_no_escalafon_answers_for_none():
    """Six of the 86 sheets sit before the Manual splits into its two

    parts, so they are common to both and the section cannot say.
    """
    from kg.ficha import _escalafon_of

    graph = Graph({"sheet:M:1:0": {"kind": "sheet"}}, ())
    assert _escalafon_of(graph, ["sheet:M:1:0"]) is None


def test_the_other_half_of_the_same_licence_is_support():
    """The Régimen splits a licence over two articles of the same inciso.

    `6:g` sets the days and `7:g` the pay. The Manual's sheet cites the
    second, so a `days` of «Diez (10) días» cited an article where no ten
    appears. Measured: 13 of 34 day-counts cited no article holding their
    own number.
    """
    graph = Graph(
        {
            "sheet:M:63:0": sheet(63, days="Diez (10) días"),
            "provision:ANEXO_II:7:g": {"kind": "provision"},
            "provision:ANEXO_II:6:g": {"kind": "provision"},
        },
        (
            Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:7:g", "l.json"),
            Edge("conditions", "provision:ANEXO_II:6:g", "provision:ANEXO_II:7:g", "r.json"),
        ),
    )
    made = fill(graph, closure(graph, "sheet:M:63:0"), Case(asked="x"))
    assert "provision:ANEXO_II:6:g" in made.fields["days"].support


def test_the_same_inciso_rule_is_what_separates_the_two():
    """Same inciso, different article is one licence; same article,
    different inciso is two."""
    from kg.ficha import _same_inciso

    assert _same_inciso("provision:ANEXO_II:6:g", "provision:ANEXO_II:7:g")
    assert not _same_inciso("provision:ANEXO_II:4:b", "provision:ANEXO_II:4:e")
    assert not _same_inciso("provision:ANEXO_II:6:g", "provision:EPCAPP:6:g")
    assert not _same_inciso("provision:ANEXO_II:6:g", "provision:ANEXO_II:6:g")
