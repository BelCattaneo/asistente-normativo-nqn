"""Tests del paso a paso: que cuente lo que pasó y nada que no haya pasado.

Lo que fijan es sobre todo dos cosas: que ninguna etapa se saltee cuando
no hubo nada que contar —un paso ausente deja al lector creyendo que el
sistema hizo algo que no hizo— y que ningún identificador de nodo llegue
a la pantalla cuando el grafo tiene la cita.
"""

from dataclasses import dataclass, field

import pytest

from agents.verifier import Checked
from interfaces.steps import STAGES, cited, steps_of
from kg.graph import Graph
from policies.gate import FLOOR, Evidence, Outcome, Verdict

NODES = {
    "provision:ANEXO_II:6:g": {
        "kind": "provision", "citation": "Decreto 1.429/73 ANEXO II · Art. 6° inciso g)",
    },
    "provision:ANEXO_II:7:f": {
        "kind": "provision", "citation": "Decreto 1.429/73 ANEXO II · Art. 7° inciso f)",
    },
    "form:001": {"kind": "form"},
}
GRAPH = Graph(NODES, ())


@dataclass
class FakePassage:
    record: dict


@dataclass
class FakeFicha:
    supports: tuple[str, ...] = ()
    fields: dict = field(default_factory=dict)


@dataclass
class FakeAnswer:
    ficha: FakeFicha | None = None
    entry: str | None = None
    found: str | None = None
    considered: tuple[str, ...] = ()
    passages: tuple = ()
    looked: int = 0
    why: str | None = None
    notes: tuple[str, ...] = ()


@dataclass
class FakeState:
    answer: FakeAnswer | None = None
    checked: Checked | None = None
    verdict: Verdict | None = None


def verdict(rule="completa", outcome=Outcome.EMIT, **evidence):
    return Verdict(outcome, rule, "porque sí", Evidence(**evidence))


def resolved(**kwargs):
    """Un recorrido que llegó hasta el final, para variar una etapa sola."""
    base = {
        "answer": FakeAnswer(
            ficha=FakeFicha(("provision:ANEXO_II:6:g",)),
            entry="provision:ANEXO_II:6:g",
            found="provision:ANEXO_II:6:g",
            considered=("provision:ANEXO_II:6:g",),
            passages=(FakePassage({"corpus": "regimen"}), FakePassage({"corpus": "cosechadas"})),
            # Un recorrido que miró lo que cita: el doble describe algo
            # que puede pasar, y así el paso del grafo tiene denominador.
            looked=2,
        ),
        "checked": Checked(complete=True, missing_conditions=(), answers=True,
                           because="La licencia es por matrimonio del agente."),
        "verdict": verdict(affinity=0.84, answered=11, expected=12),
    }
    return FakeState(**{**base, **kwargs})


def test_the_seven_stages_are_there_and_in_order():
    assert tuple(s.stage for s in steps_of(GRAPH, resolved())) == STAGES


def test_a_walk_that_died_at_the_floor_still_tells_every_stage():
    """Una etapa que se saltea deja al lector creyendo que el sistema la hizo."""
    corto = FakeState(
        answer=FakeAnswer(why="nothing in the corpus is close to this question"),
        verdict=verdict("fuera_de_dominio", Outcome.REFER, affinity=0.70),
    )
    pasos = steps_of(GRAPH, corto)
    assert tuple(s.stage for s in pasos) == STAGES
    assert all(s.says for s in pasos), "ninguna etapa queda muda"


def test_below_the_floor_says_the_floor():
    dicho = steps_of(GRAPH, FakeState(verdict=verdict(affinity=0.70)))[0]
    assert "0,700" in dicho.says and "0,800" in dicho.says
    assert f"{FLOOR:.3f}".replace(".", ",") in dicho.says


def test_the_reader_never_sees_a_node_id_the_graph_can_cite():
    """Mostrar `provision:ANEXO_II:6:g` a un directivo es `#103` con más pasos."""
    pasos = steps_of(GRAPH, resolved())
    todo = " ".join(s.says + s.detail for s in pasos)
    assert "provision:" not in todo
    assert "Art. 6° inciso g)" in todo


def test_a_node_with_no_citation_keeps_its_id_instead_of_disappearing():
    """`form:001` no lleva cita, y una cadena vacía sería un paso que no dice nada."""
    assert cited(GRAPH, "form:001") == "form:001"
    assert cited(GRAPH, None) == ""


def test_the_layers_are_counted_and_named_in_spanish():
    dicho = steps_of(GRAPH, resolved())[1]
    assert "2 pasajes" in dicho.says
    assert "1 del Régimen de Licencias" in dicho.detail
    assert "1 de las normas cosechadas" in dicho.detail


def test_a_substituted_entry_says_what_the_question_had_matched():
    pasos = steps_of(GRAPH, resolved(answer=FakeAnswer(
        ficha=FakeFicha(), entry="provision:ANEXO_II:6:g", found="provision:ANEXO_II:7:f",
        considered=("provision:ANEXO_II:7:f",), passages=(FakePassage({"corpus": "regimen"}),),
    )))
    entrada = next(s for s in pasos if s.stage == "entrada")
    assert "Art. 6° inciso g)" in entrada.says
    assert "Art. 7° inciso f)" in entrada.detail, "dice qué matcheó la consulta"


def test_the_models_words_are_marked_as_the_models():
    """El sistema no redacta: si muestra texto del modelo, lo dice."""
    paso = next(s for s in steps_of(GRAPH, resolved()) if s.stage == "verificador")
    assert paso.quoted is True
    assert paso.detail == "La licencia es por matrimonio del agente."


def test_the_three_judgments_read_differently():
    dichos = {}
    for answers, because in ((True, "sí"), (False, "no corresponde"), (None, None)):
        state = resolved(checked=Checked(complete=True, missing_conditions=(),
                                         answers=answers, because=because))
        dichos[answers] = next(s for s in steps_of(GRAPH, state) if s.stage == "verificador").says
    assert len(set(dichos.values())) == 3, "los tres juicios no se pueden leer igual"
    assert "dijo que sí" in dichos[True]
    assert "dijo que no" in dichos[False]
    assert "no dio juicio" in dichos[None]


def test_no_verifier_at_all_is_said_and_not_implied():
    paso = next(s for s in steps_of(GRAPH, resolved(checked=None)) if s.stage == "verificador")
    assert "No llegué a consultar" in paso.says


def test_the_policy_step_carries_the_rule_and_the_reason():
    paso = next(s for s in steps_of(GRAPH, resolved()) if s.stage == "politica")
    assert "emitir" in paso.says
    assert "completa" in paso.detail and "porque sí" in paso.detail


def test_the_reason_there_is_no_ficha_is_said_in_spanish():
    """Lo encontró **correr la aplicación**: el paso mostraba el `why` crudo.

    `Answer.why` es del dominio y está en inglés. Mostrarlo tal cual es el
    mismo defecto que `IN_SPANISH` arregló en las columnas de la ficha, un
    archivo más allá.
    """
    from answer import NO_ENTRY

    state = FakeState(
        answer=FakeAnswer(why=NO_ENTRY),
        verdict=verdict("sin_entrada", Outcome.REFER, affinity=0.86, entered=False),
    )
    paso = next(s for s in steps_of(GRAPH, state) if s.stage == "ficha")
    assert "pasajes" in paso.detail and "grafo" in paso.detail
    assert "none of the passages" not in paso.detail


def test_the_floor_message_is_translated_even_though_it_carries_numbers():
    from answer import AFFINITY, NOT_CLOSE

    state = FakeState(
        answer=FakeAnswer(why=NOT_CLOSE.format(close=0.71, floor=AFFINITY)),
        verdict=verdict("fuera_de_dominio", Outcome.REFER, affinity=0.71),
    )
    paso = next(s for s in steps_of(GRAPH, state) if s.stage == "ficha")
    assert "Nada en el corpus se parece" in paso.detail


def test_no_ficha_to_judge_is_not_told_as_a_model_that_did_not_answer():
    """Lo encontró correrlo con el modelo prendido y ollama arriba.

    El paso decía «el modelo no está prendido o no respondió» cuando lo
    que había pasado era que no hubo ficha que juzgar — una explicación
    falsa en la ventana que existe para explicar.
    """
    state = FakeState(
        answer=FakeAnswer(why="x"),
        checked=Checked(complete=False, missing_conditions=()),
        verdict=verdict("sin_entrada", Outcome.REFER, affinity=0.86),
    )
    paso = next(s for s in steps_of(GRAPH, state) if s.stage == "verificador")
    assert "No hubo ficha que juzgar" in paso.detail
    assert "no respondió" not in paso.detail
    assert paso.quoted is False


def test_a_ficha_with_no_judgment_does_not_claim_to_know_why():
    """Con ficha y sin juicio hay dos causas y el paso no elige una."""
    state = resolved(checked=Checked(complete=True, missing_conditions=()))
    paso = next(s for s in steps_of(GRAPH, state) if s.stage == "verificador")
    assert "está apagado" in paso.detail and "no cita ninguna hoja" in paso.detail


def test_the_graph_step_counts_over_what_was_actually_looked_at():
    """**«Recuperé 5 pasajes» y «de esos, 18 están en el grafo».** Los dos

    números eran ciertos y el «de esos» era falso: `passages` son los que
    se citan —`CONSIDERED`, el punto de operación de §M19— y `considered`
    se arma recorriendo la **ventana entera**, que desde `191b065` es de
    30. Un panel que existe para que la respuesta se pueda creer no puede
    decir 18 de 5.
    """
    pasos = steps_of(GRAPH, resolved(answer=FakeAnswer(
        ficha=FakeFicha(("provision:ANEXO_II:6:g",)),
        entry="provision:ANEXO_II:6:g",
        found="provision:ANEXO_II:6:g",
        considered=("provision:ANEXO_II:6:g", "provision:ANEXO_II:7:f"),
        passages=(FakePassage({"corpus": "regimen"}),),
        looked=30,
    )))
    recuperacion, grafo = pasos[1], pasos[2]
    assert recuperacion.says == "Miré 30 pasajes y te cito el primero."
    assert grafo.says == "De esos 30, 2 están en el grafo normativo."


def test_with_nothing_beyond_what_it_cites_it_does_not_invent_a_window():
    """Si no se miró más que lo que se cita, el paso no nombra una ventana

    que no hubo: el denominador sale del recorrido y no de la constante.
    """
    pasos = steps_of(GRAPH, resolved(answer=FakeAnswer(
        ficha=FakeFicha(("provision:ANEXO_II:6:g",)),
        entry="provision:ANEXO_II:6:g",
        found="provision:ANEXO_II:6:g",
        considered=("provision:ANEXO_II:6:g",),
        passages=(FakePassage({"corpus": "regimen"}), FakePassage({"corpus": "cosechadas"})),
        looked=2,
    )))
    assert pasos[1].says == "Recuperé 2 pasajes."
    assert "De esos 2, 1 " in pasos[2].says, pasos[2].says


@pytest.mark.parametrize(
    ("looked", "cited", "retrieval", "graph"),
    [
        (30, 5, "Miré 30 pasajes y te cito los 5 primeros.",
         "De esos 30, 1 está en el grafo normativo."),
        (30, 1, "Miré 30 pasajes y te cito el primero.",
         "De esos 30, 1 está en el grafo normativo."),
        (3, 3, "Recuperé 3 pasajes.", "De esos 3, 1 está en el grafo normativo."),
        (1, 1, "Recuperé 1 pasaje.", "De esos 1, 1 está en el grafo normativo."),
    ],
)
def test_the_counts_are_said_as_a_person_would_say_them(looked, cited, retrieval, graph):
    """«Recuperé 1 pasajes», «te cito los 1 primeros», «1 están en el

    grafo». Las tres salían así y una es anterior a la ventana: con
    `top = 5` casi nunca se ven, y «casi nunca» es exactamente cuando se
    ven en la demo. El panel se lee en voz alta, así que se escribe como
    se dice.
    """
    pasos = steps_of(GRAPH, resolved(answer=FakeAnswer(
        ficha=FakeFicha(("provision:ANEXO_II:6:g",)),
        entry="provision:ANEXO_II:6:g",
        found="provision:ANEXO_II:6:g",
        considered=("provision:ANEXO_II:6:g",),
        passages=tuple(FakePassage({"corpus": "regimen"}) for _ in range(cited)),
        looked=looked,
    )))
    assert pasos[1].says == retrieval
    assert pasos[2].says == graph, pasos[2].says
