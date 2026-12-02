"""Tests de la desambiguación: cuál de las hojas hermanas es la del caso.

Lo que fijan es sobre todo **cuándo no hay que tocar nada**: cero
aceptadas y más de una aceptada son dos formas de que el modelo no haya
desambiguado, y elegir igual sería inventar la decisión que no tomó.
"""

from dataclasses import dataclass

import pytest

from agents import verifier
from graphs import flow
from graphs.flow import State, disambiguate, siblings
from kg.ficha import Case
from kg.graph import Graph
from kg.vocabulary import Edge

AGENTE = "LICENCIA POR MATRIMONIO DEL AGENTE"
HIJOS = "LICENCIA POR MATRIMONIO DE HIJOS DEL AGENTE"

#: El `Art. 6° g)` del Régimen, que funda las dos hojas en un solo inciso.
NODES = {
    "provision:ANEXO_II:6:g": {"kind": "provision"},
    # **Normas distintas a propósito**, una en el corpus y otra no: es lo
    # que distingue decidir sobre la hoja elegida de decidir sobre la
    # clausura entera, y sin eso las dos hojas son indistinguibles para
    # la política.
    "sheet:M:63:0": {"kind": "sheet", "title": AGENTE, "days": "Diez (10) días",
                     "article": "Art. 6 g", "escalafon": "Docente",
                     "ruled_by": "norm:ley:1:-"},
    "sheet:M:64:0": {"kind": "sheet", "title": HIJOS, "days": "Dos (2) días",
                     "article": "Art. 6 g", "escalafon": "Docente",
                     "ruled_by": "norm:ley:2:-"},
    "norm:ley:1:-": {"kind": "norm", "held": True, "citation": "Ley 1",
                    "rank": 3, "year": None},
    "norm:ley:2:-": {"kind": "norm", "held": False, "citation": "Ley 2",
                    "rank": 3, "year": None},
}
GRAPH = Graph(NODES, (
    Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),
    Edge("grounded_in", "sheet:M:64:0", "provision:ANEXO_II:6:g", "l.json"),
))
SOLA = Graph({k: v for k, v in NODES.items() if k != "sheet:M:64:0"},
             (Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),))


@dataclass
class FakeFicha:
    supports: tuple[str, ...] = ()


@dataclass(frozen=True)
class FakeAnswer:
    case: Case
    ficha: object = None
    entry: str | None = None
    notes: tuple[str, ...] = ()
    verdict: object = None
    by_elimination: bool = False


def state(graph_entry="provision:ANEXO_II:6:g", ficha=None):
    caso = Case(asked="una docente titular se casa", escalafon="Docente")
    return State(case=caso, answer=FakeAnswer(caso, ficha or FakeFicha(), graph_entry))


@pytest.fixture
def juez(monkeypatch):
    """Reemplaza al modelo: **elige** el título que se le diga, o ninguno.

    Dobla `chooses` y no `judges`: desambiguar no es preguntar sí/no por
    cada hermana —eso daba «sí» a las dos cuando las dos trataban del
    mismo tema y la ambigüedad nunca se resolvía— es elegir viendo las
    dos juntas.
    """
    def responder(elige, porque=None):
        elegido = next(iter(elige), None) if elige else None
        monkeypatch.setattr(flow, "chooses", lambda q, titles: (elegido, porque))
    return responder


def desenlaces(got):
    """En qué terminó cada nodo, que es lo que la traza ahora guarda."""
    return [(paso.node, paso.outcome, paso.detail) for paso in got.trace]


def test_one_sheet_is_not_an_ambiguity():
    assert siblings(SOLA, "provision:ANEXO_II:6:g") == {}


def test_two_sheets_on_one_provision_are_siblings():
    assert set(siblings(GRAPH, "provision:ANEXO_II:6:g")) == {AGENTE, HIJOS}


def test_with_no_model_it_changes_nothing_and_says_so(juez):
    """La ambigüedad que no se resolvió tiene que verse en el recorrido."""
    got = disambiguate(state(), GRAPH, ask=False)
    assert got.answer.notes == ()
    assert desenlaces(got) == [("desambigua", flow.NO_MODEL, "2 hojas")]


def test_the_chosen_sheet_becomes_the_ficha(juez):
    juez({HIJOS})
    got = disambiguate(state(), GRAPH, ask=True)
    assert got.answer.ficha.fields["days"].value == "Dos (2) días"
    assert desenlaces(got) == [("desambigua", flow.RESOLVED, "2 hojas")]
    assert str(got.trace[0]) == "desambigua(2 hojas, elegida)"


def test_a_clean_choice_is_not_announced(juez):
    """**Una elección limpia no es un supuesto.**

    El Verificador aceptó una hermana y rechazó la otra con su motivo, así
    que la pregunta no era ambigua. Aclarar «si fuera de un hijo serían
    dos días» sobre una consulta que no lo preguntó es ruido: la
    alternativa importa cuando el sistema **no** pudo decidir, y ahí lo
    que corresponde es preguntar, no aclarar.
    """
    juez({AGENTE})
    got = disambiguate(state(), GRAPH, ask=True)
    assert got.answer.ficha.fields["days"].value == "Diez (10) días"
    assert got.answer.notes == (), "una respuesta clara no arrastra la que no se preguntó"


def test_nothing_chosen_leaves_the_ambiguous_ficha_alone(juez):
    """No se eligió: la ficha ambigua es la respuesta honesta.

    Cubre las cuatro razones por las que `chooses` devuelve `None` —el
    modelo caído, el formato inesperado, el `NINGUNO` explícito y el
    número fuera de rango— porque desde acá las cuatro son la misma: no
    hay elección, no se toca nada.
    """
    juez(set())
    got = disambiguate(state(), GRAPH, ask=True)
    assert got.answer.notes == ()
    assert desenlaces(got) == [("desambigua", flow.NO_CHOICE, "2 hojas")]


def test_a_title_that_is_not_a_sibling_chooses_nothing(monkeypatch):
    """**Lo que el modelo devuelva se busca entre las hermanas o no vale.**

    Reemplaza al test de «dos aceptadas», que con el diseño viejo era el
    riesgo —el modelo no desambiguaba y quedarse con la primera habría
    inventado su decisión—. Ahora el riesgo es otro y es el de la regla 3:
    que la elección sea un título que nadie le ofreció, y que entonces se
    arme la ficha de una hoja que la clausura no alcanza.

    `chooses` ya lo filtra pidiendo el **número** de la lista, y esto lo
    fija también acá, donde se usa.
    """
    monkeypatch.setattr(flow, "chooses",
                        lambda q, titles: ("LICENCIA QUE NADIE OFRECIÓ", None))
    got = disambiguate(state(), GRAPH, ask=True)
    assert got.answer.notes == ()
    assert desenlaces(got) == [("desambigua", flow.NO_CHOICE, "2 hojas")]


def test_a_sheet_of_the_other_escalafon_does_not_become_a_500(juez):
    """`Ficha` se niega, y la ambigüedad queda sin resolver en vez de romper."""
    otro = Graph({**NODES, "sheet:M:64:0": {**NODES["sheet:M:64:0"], "escalafon": "General"}},
                 GRAPH.edges)
    juez({HIJOS})
    got = disambiguate(state(), otro, ask=True)
    assert desenlaces(got) == [("desambigua", flow.REJECTED, "2 hojas")]
    assert got.answer.notes == ()


def test_without_a_ficha_there_is_nothing_to_disambiguate(juez):
    juez({AGENTE})
    got = disambiguate(State(case=Case(asked="x"), answer=None), GRAPH, ask=True)
    assert got.trace == []


def test_the_policy_decides_on_the_chosen_ficha_and_not_on_the_one_replaced(juez):
    """`flow.policy` lee `answer.verdict.evidence`, y esa evidencia la

    calculó `resolve` con la ficha **ambigua**. Si la elección no la
    recalcula, la política decide sobre columnas que ya no están: cuenta
    las de la ficha que descartó, y desde §M41 decide con la hoja
    descartada si pone la salvedad de vigencia o no.
    """
    juez({HIJOS})
    got = disambiguate(state(), GRAPH, ask=True)
    assert got.answer.verdict is not None, "la elección deja un veredicto"
    assert got.answer.verdict.evidence.answered == len(got.answer.ficha.fields)


def test_the_affinity_survives_the_recalculation(juez):
    """La afinidad no se puede recalcular acá —sale del recuperador, no de

    la ficha— así que viaja de la evidencia vieja a la nueva. Perderla
    desactivaría el piso de §M22 en silencio: `fuera_de_dominio` es la
    primera regla de la política y mira exactamente ese número.
    """
    from policies.gate import Evidence, Outcome, Verdict

    inicial = Verdict(Outcome.REFER, "fuera_de_dominio", "x", Evidence(affinity=0.5))
    caso = Case(asked="una docente titular se casa", escalafon="Docente")
    partida = State(case=caso, answer=FakeAnswer(caso, FakeFicha(),
                                                 "provision:ANEXO_II:6:g", (), inicial))
    juez({HIJOS})
    got = disambiguate(partida, GRAPH, ask=True)
    assert got.answer.verdict.evidence.affinity == 0.5
    assert got.answer.verdict.outcome is Outcome.REFER, "y el piso sigue decidiendo"


def test_the_evidence_comes_from_the_chosen_sheet_and_not_from_the_closure(juez):
    """**Lo encontró una revisión, no un test.** `_evidence` lee las hojas

    de la clausura de la **entrada**, que alcanza las dos hermanas; así
    que recalcular pasándole sólo la ficha arreglaba el conteo de
    columnas y dejaba `governing` saliendo de la primera hoja de la
    clausura — la descartada. Y desde §M41 ese campo decide si la
    respuesta lleva la salvedad de vigencia.

    Las dos hojas de este grafo se fundan en normas distintas: la de
    `AGENTE` está en el corpus y la de `HIJOS` no.
    """
    juez({HIJOS})
    elegida_sin_norma = disambiguate(state(), GRAPH, ask=True)
    assert elegida_sin_norma.answer.verdict.evidence.governing == "Ley 2"
    assert not elegida_sin_norma.answer.verdict.evidence.governing_held

    juez({AGENTE})
    elegida_con_norma = disambiguate(state(), GRAPH, ask=True)
    assert elegida_con_norma.answer.verdict.evidence.governing == "Ley 1"
    assert elegida_con_norma.answer.verdict.evidence.governing_held



# ----- por qué no se eligió, que son tres cosas y no una --------------


def test_the_security_control_reaches_the_trace_as_itself(juez):
    """**El control de seguridad disparaba y no quedaba escrito.**

    `chosen` rechaza la entrada que trae un marcador del protocolo —es la
    inyección indirecta, porque los títulos vienen del OCR del corpus— y
    devolvía el mismo `None` que un modelo indeciso. La Clase 2 pide, en
    la lámina de Monitoreo, registrar «resultados de los controles de
    seguridad», y acá el resultado era indistinguible de un empate.
    """
    juez(set(), verifier.SMUGGLED)
    got = disambiguate(state(), GRAPH, ask=True)
    assert desenlaces(got) == [("desambigua", verifier.SMUGGLED, "2 hojas")]


def test_a_verifier_that_did_not_answer_is_not_a_verifier_that_could_not_choose(juez):
    """Un instrumento caído no es un empate, que es la misma distinción que

    `judges` ya hacía con su motivo: «el verificador no respondió» pide ir
    a mirar el servicio y «no eligió» no pide nada.
    """
    juez(set(), verifier.BROKE)
    got = disambiguate(state(), GRAPH, ask=True)
    assert desenlaces(got) == [("desambigua", verifier.BROKE, "2 hojas")]


def test_the_published_shape_of_a_transition_does_not_change():
    """`Reply.trace` publica `str(transición)`, así que la forma que la API

    ya mostraba es parte del contrato y no un detalle del `__str__`.
    """
    assert str(flow.Transition("desambigua", flow.NO_MODEL, "2 hojas")) == (
        "desambigua(2 hojas, sin modelo)")
    assert str(flow.Transition("normativo", "top=5")) == "normativo(top=5)"


def test_what_a_node_ended_in_is_the_last_time_it_ran():
    """`normativo` corre de nuevo cuando el reintento tiene presupuesto, y

    lo que describe al recorrido es en qué terminó y no cómo empezó.
    """
    recorrido = [flow.Transition("normativo", "top=5"),
                 flow.Transition("normativo", "top=20")]
    assert flow.ended(recorrido, "normativo").outcome == "top=20"
    assert flow.ended(recorrido, "desambigua") is None
