"""Tests del paso a paso: que cuente lo que pasó y nada que no haya pasado.

Lo que fijan es sobre todo dos cosas: que ninguna etapa se saltee cuando
no hubo nada que contar —un paso ausente deja al lector creyendo que el
sistema hizo algo que no hizo— y que ningún identificador de nodo llegue
a la pantalla cuando el grafo tiene la cita.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from agents.verifier import BROKE, SMUGGLED, Checked
from graphs.flow import NO_CHOICE, NO_MODEL, REJECTED, RESOLVED, Transition
from interfaces.steps import SORTED_OUT, STAGES, cited, steps_of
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
    #: La traza, que desde que es un registro tiene lector: el paso de
    #: desambiguación la lee en vez de deducir el desenlace del estado.
    trace: list = field(default_factory=list)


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


def test_every_stage_is_there_and_in_order():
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


# ----- la desambiguación, que es la etapa que el panel no tenía --------


def sorted_out(outcome, cuantas="2 hojas", **kwargs):
    """Un recorrido que pasó por la desambiguación y terminó así."""
    return resolved(trace=[Transition("desambigua", outcome, cuantas)], **kwargs)


def paso_de(state):
    return next(s for s in steps_of(GRAPH, state) if s.stage == "desambiguacion")


def test_the_disambiguation_step_reads_the_trace_and_does_not_re_derive_it():
    """**Es el único desenlace que no queda escrito en el estado final.**

    Una ficha apoyada en dos hojas puede ser una ambigüedad que nadie
    resolvió o una licencia que de veras se funda en dos, y desde afuera
    son iguales. `graphs.flow` lo anotaba y la traza no la leía nadie, así
    que el panel mostraba el síntoma —«llené 2 de 12 columnas»— y no la
    causa.
    """
    assert "no eligió ninguna" in paso_de(sorted_out(NO_CHOICE)).says
    assert "2 hojas" in paso_de(sorted_out(NO_CHOICE)).says


@pytest.mark.parametrize("outcome", [RESOLVED, NO_CHOICE, NO_MODEL, REJECTED, BROKE, SMUGGLED])
def test_each_outcome_is_told_apart_and_none_is_mute(outcome):
    """Los seis desenlaces llegaban al borde como la misma ausencia de hoja.

    Que cada uno tenga su línea es lo que separa «el verificador está
    apagado» de «miró los títulos y no pudo» de «la entrada traía un
    marcador del protocolo», que es el control de seguridad disparando.
    """
    paso = paso_de(sorted_out(outcome))
    assert paso.says and paso.detail, outcome
    assert not paso.quoted, "nada de esto son palabras del modelo"


def test_the_six_outcomes_say_six_different_things():
    dichos = {paso_de(sorted_out(o)).says + paso_de(sorted_out(o)).detail
              for o in (RESOLVED, NO_CHOICE, NO_MODEL, REJECTED, BROKE, SMUGGLED)}
    assert len(dichos) == 6, "dos desenlaces que se cuentan igual no se distinguen"


def test_the_security_control_is_named_as_such_and_not_as_an_undecided_model():
    """La Clase 2 pide registrar «resultados de los controles de seguridad»,

    y hasta acá el control frenaba la llamada devolviendo el mismo `None`
    que un modelo indeciso: una inyección por el título de una hoja del
    corpus era indistinguible de un empate.
    """
    paso = paso_de(sorted_out(SMUGGLED))
    assert "marcador del protocolo" in paso.detail
    assert "seguridad" in paso.detail


def test_an_outcome_with_no_prose_is_shown_and_not_a_500():
    """`.get` y no `[...]`, igual que `why_in_spanish` con un motivo que no

    sabe traducir. El día que `graphs.flow` agregue un séptimo desenlace,
    el panel tiene que mostrarlo crudo y no tirar un `KeyError`, que desde
    el borde es un 500 en la cara del directivo.
    """
    paso = paso_de(sorted_out("un desenlace que todavía no existe"))
    assert paso.says == "La entrada funda 2 hojas y así terminó la elección."
    assert paso.detail == "un desenlace que todavía no existe"


def test_every_outcome_the_walk_can_write_has_its_own_prose():
    """La otra mitad de la guarda: que hoy no falte ninguno.

    El `.get` evita el 500 y no avisa; esto avisa. Las claves se leen de
    donde se escriben, así que agregar un desenlace en `graphs.flow` sin
    darle línea pone rojo acá y no en producción.
    """
    fuente = Path("src/graphs/flow.py").read_text(encoding="utf-8")
    escritos = set(re.findall(r"Transition\(SORTING, ([A-Z_]+)", fuente))
    escritos |= set(re.findall(r"Transition\(SORTING, porque or ([A-Z_]+)", fuente))
    constantes = {"RESOLVED": RESOLVED, "NO_MODEL": NO_MODEL,
                  "NO_CHOICE": NO_CHOICE, "REJECTED": REJECTED}
    faltan = [nombre for nombre in escritos
              if constantes.get(nombre, nombre) not in SORTED_OUT]
    assert not faltan, f"desenlaces sin línea en el panel: {faltan}"
    # Y los dos que `chooses` devuelve, que no se escriben por nombre.
    assert {SMUGGLED, BROKE} <= set(SORTED_OUT)


def test_a_walk_with_one_sheet_says_there_was_nothing_to_choose():
    """La regla 10 en la ventana de depuración: una etapa que se saltea en

    silencio deja al lector creyendo que el sistema hizo algo que no hizo.
    """
    paso = paso_de(resolved())
    assert paso.says == "La entrada funda una sola licencia, así que no hubo nada que elegir."


def test_without_an_entry_it_does_not_claim_there_was_one_licence():
    """Sin entrada no hay hermanas, y decir «funda una sola» sería afirmar

    algo sobre un grafo en el que el recorrido nunca entró.
    """
    paso = paso_de(FakeState(verdict=verdict(affinity=0.84)))
    assert paso.says == "No llegué a desambiguar."


def test_the_interface_names_every_stage_it_can_receive():
    """El panel traduce `stage` con su propio diccionario, y una etapa que

    no esté ahí se dibuja con la clave cruda: `desambiguacion` en vez de
    `Desambiguación`. Son dos listas del mismo vocabulario, así que se
    pudren por separado.
    """
    página = Path("src/interfaces/index.html").read_text(encoding="utf-8")
    declaradas = re.search(r"const STAGES = \{(.+?)\};", página, re.S).group(1)
    faltan = [stage for stage in STAGES if f"{stage}:" not in declaradas]
    assert not faltan, f"la interfaz no sabe cómo llamar a {faltan}"


def test_without_a_ficha_it_does_not_claim_the_entry_founds_one_licence():
    """**No afirma una causa que no conoce**, que es la misma regla que el

    paso del verificador. `disambiguate` se va sin anotar por tres motivos
    y sólo uno es «hay una sola hoja»: con entrada y sin ficha, decir que
    la entrada funda una sola licencia es inventar lo que nadie miró.
    """
    paso = paso_de(resolved(answer=FakeAnswer(entry="provision:ANEXO_II:6:g", ficha=None)))
    assert paso.says == "No llegué a desambiguar."
    assert "No hubo ficha que corregir" in paso.detail
