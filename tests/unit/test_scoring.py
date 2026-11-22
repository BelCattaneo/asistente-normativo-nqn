"""Tests for the ficha verdict.

Every assertion here is a way the previous scoring was too generous. A
scoring function that errs generous is worse than no scoring: it reports
a precision the system does not have, and the error survives every later
measurement that trusts the number.
"""

from answer import Answer
from evaluation.scoring import (
    HIT,
    NO_ENTRY,
    NO_SHEET,
    OTHER_ESCALAFON,
    UNSCORABLE,
    WRONG,
    escalafon_of,
    sheets_of,
    verdict,
)
from kg.build import Graph
from kg.ficha import Case

#: The real collision: the Manual writes the Docente sheet as the General
#: one plus a parenthesis, so one title is a proper prefix of the other.
NODES = {
    "sheet:G:63:0": {
        "kind": "sheet",
        "title": "LICENCIA POR MATRIMONIO DEL AGENTE",
        "escalafon": "General",
    },
    "sheet:D:5:0": {
        "kind": "sheet",
        "title": "LICENCIA POR MATRIMONIO DEL AGENTE (Con goce de haberes)",
        "escalafon": "Docente",
    },
    "sheet:G:64:0": {
        "kind": "sheet",
        "title": "LICENCIA ORDINARIA",
        "escalafon": "General",
    },
    "provision:ANEXO_II:6:g": {"kind": "provision"},
    "form:002": {"kind": "form"},
    # Hoy solo las hojas llevan `title` (86 de 86). El chequeo de `kind`
    # fija ese supuesto: si otro tipo de nodo gana un título, no se cita.
    "procedure:M:63": {
        "kind": "procedure",
        "title": "LICENCIA POR MATRIMONIO DEL AGENTE",
    },
}
GRAPH = Graph(NODES, ())

GENERAL = "LICENCIA POR MATRIMONIO DEL AGENTE"
DOCENTE = "LICENCIA POR MATRIMONIO DEL AGENTE (Con goce de haberes)"


class FakeFicha:
    """Only what the verdict reads: which nodes the ficha rests on."""

    def __init__(self, *supports: str):
        self.supports = supports


def answered(*supports: str) -> Answer:
    return Answer(case=Case(asked="me caso"), ficha=FakeFicha(*supports))


# ----- the verdict -----------------------------------------------------


def test_the_exact_sheet_is_a_hit():
    assert verdict(GRAPH, answered("sheet:G:63:0"), GENERAL) == HIT


def test_the_same_licence_of_the_other_escalafon_is_not_a_hit():
    """The error prefix matching forgave, on six of the 99 cases.

    Every field is supported and the citation resolves; the answer simply
    does not hold for the person asking. That is the dangerous failure.
    """
    got = verdict(GRAPH, answered("sheet:D:5:0"), GENERAL)
    assert got != HIT
    assert got == OTHER_ESCALAFON


def test_it_holds_in_the_other_direction_too():
    """Expecting the Docente sheet and getting the General one."""
    assert verdict(GRAPH, answered("sheet:G:63:0"), DOCENTE) == OTHER_ESCALAFON


def test_a_different_licence_is_plainly_wrong():
    assert verdict(GRAPH, answered("sheet:G:64:0"), GENERAL) == WRONG


def test_an_empty_expected_title_is_not_a_pass():
    """`"".startswith` is true of every title: that is how «3 of 4» happened."""
    assert verdict(GRAPH, answered("sheet:G:64:0"), "") == UNSCORABLE
    assert verdict(GRAPH, answered("sheet:G:64:0"), None) == UNSCORABLE


def test_no_graph_entry_and_no_sheet_are_different_abstentions():
    """`sweep` collapsed these into one and hid which half to work on."""
    assert verdict(GRAPH, Answer(case=Case(asked="x"), ficha=None), GENERAL) == NO_ENTRY
    answer = answered("provision:ANEXO_II:6:g", "form:002")
    assert verdict(GRAPH, answer, GENERAL) == NO_SHEET


def test_a_ficha_citing_the_right_sheet_among_others_is_a_hit():
    answer = answered("provision:ANEXO_II:6:g", "sheet:G:63:0", "form:002")
    assert verdict(GRAPH, answer, GENERAL) == HIT


# ----- the helpers -----------------------------------------------------


def test_only_sheets_the_graph_holds_are_cited():
    cited = sheets_of(GRAPH, ("sheet:G:63:0", "form:002", "sheet:NOT_THERE:1:0"))
    assert cited == {GENERAL: "General"}


def test_a_titled_node_that_is_not_a_sheet_is_not_cited():
    """A procedure carrying the licence's title is not the licence's sheet."""
    assert sheets_of(GRAPH, ("procedure:M:63",)) == {}
    assert verdict(GRAPH, answered("procedure:M:63"), GENERAL) == NO_SHEET


def test_a_title_in_one_escalafon_resolves_and_an_ambiguous_one_does_not():
    assert escalafon_of(GRAPH, GENERAL) == "General"
    assert escalafon_of(GRAPH, "LICENCIA QUE NO EXISTE") is None
    both = Graph(
        NODES | {"sheet:D:9:0": {"kind": "sheet", "title": GENERAL, "escalafon": "Docente"}},
        (),
    )
    assert escalafon_of(both, GENERAL) is None
